# Agent 02 — Dataset Builder Deep Audit (RETRY)

**Target run:** dataset-builder audit in `D:\Nexus-Trading-System-MT5_CLEAN`
**Scope:** `scripts/build_training_dataset.py`, `scripts/export_training_db.py`, `scripts/verify_dataset.py`, `scripts/build_spread_feature.py`, `services/nexus_ml/labels.py`, `shared/label_contract.py`
**Date:** 2026-11-27
**Status:** source-only read-only audit (no build/export/training executed against live DBs; scratch only in `_diag_tmp`)

---

## (a) Previous run status (retry context)

- The prior attempt did **not** complete: the session died with *"Free usage limit reached. Connect a provider or subscribe to OpenCode Go to keep going, or switch models."*
- No `agent02_dataset_builder.md` was produced in `_diag_reports` (directory is currently empty).
- Nothing in this retry session was finished beyond the source reading below; remaining items from the prior plan (live-DB row-count inspection of `training_dataset`, DuckDB open-mode probes) were **skipped** per constraints (no build against live `nexus.duckdb`, which is lock-contended by the running `nexus-data` writer — PID 13132, see `logs/build_ds_eco_v2.log`).
- What was accomplished in this session: full read of all six audited files plus the immediate consumers (`services/nexus_ml/training.py::_generate_folds`, `scripts/train_baseline.py::walk_forward_splits`, `scripts/train_traders_clean.py::load_from_training_dataset`, `services/nexus_ml/traders_api.py::_load_dataset_training_data`, `services/nexus_ml/main.py::_fetch_training_data`).

## (b) Audit focus → findings

### 1. Walk-forward fold grid: built from *unique months present in the data* → fold windows shift over holes (TOP CAUSE CANDIDATE)

- `services/nexus_ml/training.py:204-226` — `WalkForwardTrainer._generate_folds`:
  - `ts = np.array(timestamps, dtype="datetime64[M]")`
  - `unique_months = np.unique(ts)`
  - windows sliced as `unique_months[i : i + train_len]` / `[i + train_len : i + train_len + val_len]`.
- `scripts/train_baseline.py:80-87` — `walk_forward_splits`: identical pattern on `timestamps.dt.to_period("M")`.
- **Defect:** fold boundaries are derived from the *set of months with at least one surviving row*, not from calendar months of a validated continuous series. Any month filtered out before fold generation (dropna, dead-horizon rows, spread-window truncation, NaN row drops) silently renumbers/skips folds, so a fold's val period can jump ~21 months past the train end instead of following contiguously.

**Corroborating in-repo evidence of the jump:** `docs/BACKBASELINE_XAUUSD_h60.md:29-34` (baseline h60 walk-forward):
```
| 22 | 2023-10→2024-03 | 2026-01→2026-01 |   ← val month jumped from expected 2024-04 to 2026-01
| 23 | 2023-11→2026-01 | 2026-02→2026-02 |   ← train itself spans 2023-11→2026-01 (22 months!)
```
Fold 23's *train* window spanning Nov 2023 → Jan 2026 is only possible if the unique-month list had a hole; the val month after a train ending 2024-03 appearing as 2026-01 is precisely the reported **~21-month gap (2024-04 → 2026-01)** seen in walk-forward folds.

### 2. Dataset builder: silent row filtering via `dropna` + spread merge behaves as an INNER JOIN (`scripts/build_training_dataset.py`)

- `scripts/build_training_dataset.py:152-153`:
  - `data = feats.dropna(subset=["label"] + [c for c in feature_names if c not in later_added]).reset_index(drop=True)`
  - then `data = data[data["label"] >= 0]...` → not-computable / NaN rows dropped.
- `scripts/build_training_dataset.py:156-177` (`--with-spread`):
  - left merge on `data_ts.dt.floor("min") == spr["minute]`, then `data = data.dropna(subset=["spread_real"]).reset_index(drop=True)` at **line 173** → **left join + dropna == silent inner-join semantics**; every bar before the first spread tick (first tick file coverage starts **2026-01-28**, per `scripts/build_spread_feature.py:19,24` and `docs/EDGE_SEARCH_REPORT.md:32`) is discarded with no warning.
- `scripts/build_training_dataset.py:132-135`: `later_added` hides spread/eco columns from the required-column check, deferring them to later stages — combined with the dropna above, coverage silently starts at the spread window start.

**Net effect:** any retraining dataset built with `--with-spread` (or consumed after the spread drop) has `ts_min` pinned to the first available spread bar instead of true candle start; the honest/eco retraining runs (`logs/train_eco_v3.log` → dataset `ds_bf6bab9b… rows=49,816`) inherit a corpus that cannot cover pre-spread history.

### 3. Split ratios / split assignment (`scripts/build_training_dataset.py:39-40, 259-264, 343-344`)

- `SPLIT_RATIOS = (0.70, 0.15, 0.15)` (line 40); stored split computed as `int(n * 0.70)`, `int(n * 0.15)`, remainder → test (lines 262-264).
- **Defects:** integer truncation instead of exact ratio flooring; split assigned positionally after all row filtering (so ratios apply to the *filtered* corpus, not to the full candle history); no validation that split boundaries respect actual timestamp gaps (they only respect row order).

### 4. Label handling (`scripts/build_training_dataset.py:137-150`, `services/nexus_ml/labels.py`, `shared/label_contract.py`)

- `build_training_dataset.py:146-150` (future1): `label[:-horizon] = [future_label(close[i], close[i + horizon]) for i in range(len(close) - horizon)]` with `label` initialized to `-1` (line 147) — last `horizon` rows correctly become dead (-1) and are dropped later.
- `services/nexus_ml/labels.py:56` — `for t in range(n - horizon)` (dead rows beyond window) and line 54 `-1 = not computable`; line 89 timeout branch.
- **`shared/label_contract.py:109-114` (`_dt`)**: naive datetimes are re-labeled with `datetime.now().astimezone().tzinfo` — i.e., *current local time* — instead of assuming UTC. Any comparison/merge of naive-UTC stamps with tz-aware values is silently inconsistent (label contract validation can pass/fail wrongly; fold month bucketing via `_dt` is affected).
- `shared/label_contract.py:29-38` — `future_return` raises `ValueError` if `prev_close <= 0`; a single zero close during import fills (see below) can abort label validation.

### 5. NaN rows dropped / feature-engine gaps (`scripts/build_training_dataset.py:110-135, 152-153`, `services/nexus_ml/traders_api.py:1811-1844`)

- `build_training_dataset.py:115-130`: cross-asset features (`dxy_*`, `us10y_*`, `gold_dxy_divergence`, `corr_*`, `cross_asset_signal_pts`) **filled with `0.0`** when the production engine lacks them (documented silent fill); tick imbalance filled `0.5`.
- `services/nexus_ml/traders_api.py:1836-1844` — `np.isfinite(X).all(axis=1) & np.isfinite(ohlcv).all(axis=1)` → rows with any NaN feature are dropped (this is where `f_*` columns from legacy schemas get filtered to the canonical `feature_names.json` set at lines 1817-1830).

### 6. Read-only / locking defects in the audited set

- `scripts/build_spread_feature.py:27` — `duckdb.connect(str(DB_PATH))` **read-WRITE** against `data/nexus.duckdb` while `nexus-data` holds the persistent writer lock → root cause of `logs/build_ds_eco_v2.log`:
  `duckdb.IOException: Cannot open data/nexus.duckdb - being used by another process (PID 13132)`.
- `scripts/build_training_dataset.py:65,87,158,196` — reads use `read_only=True` (good), but `store_dataset` at **line 266** opens the **same live DB read-WRITE** (expected for writing, but must run during downtime; `main()` line 410 opens read-write again for `DELETE`).
- `scripts/train_traders_clean.py:81-82` — fallback/unified loader opens `data/nexus.duckdb` with `read_only=True` and has **no snapshot-copy fallback** (unlike `services/nexus_ml/traders_api.py:1741-1786`, which has `_snapshot_copy` + retry loop + `"LOCKED"` sentinel at lines 1775-1857). Consequence: while `nexus-data` is live, the honest clean trainer hits the same IO error instead of the snapshot path.

### 7. Export / verify scripts

- `scripts/export_training_db.py:34-49` — export reads via `ATTACH ... (READ_ONLY)`; copies table into `data/training.duckdb`. OK mechanism, but note it copies **all** dataset_ids (no per-dataset filter) and the consumer picks latest `created_at`.
- `scripts/verify_dataset.py:5,10,15` — hard-coded DB path (`data/training.duckdb`), hard-coded `dataset_id='ds_d6e2b85575af7f37a90bf22e'`, hard-coded expected row count `99762`. Any drift in dataset id/row count fails incorrectly.

### 8. Supporting data-coverage facts (context for the gap)

- `docs/REAL_DATA_AUDIT.md:15-16` — M5 import coverage 2025-06-24 → 2026-11-18 (17 months, truncated at 100k MT5 export cap); **M15/M5 history only from 2026** (`database_model_data_audit.json:71` — `"time_gaps": "natural weekend gaps; XAUUSD M15/M5 history only from 2026"`).
- `docs/DATASET_T6.json` — current golden dataset: `stored_rows=99,762`, `ts_min="2025-06-29 22:00:00"`, `ts_max="2026-11-20 23:45:00"` → M5 corpus only covers **2025-06 → 2026-11**.
- `logs/train_honest_t8.log:1-2`, `logs/train_eco_v3.log:1-2` — honest-retention datasets: H1 `rows=8,253` and eco `rows=49,816`; both show train/val/test totals consistent with the split logic.

## (c) Top root-cause hypothesis

**Primary:** the ~21-month hole (2024-04 → 2026-01) in walk-forward folds is most plausibly produced by the combination of
`scripts/build_training_dataset.py:152-153` (dropna of label+features) **and** `scripts/build_training_dataset.py:173` (`dropna(subset=["spread_real"])` after a left merge → inner-join semantics), which truncate/shift the training corpus before fold generation. Once the surviving row set has a month-hole, `services/nexus_ml/training.py:204-226::_generate_folds` slices windows over `unique_months` and the val window lands ~21 months after the train window instead of contiguously — exactly the pattern in `docs/BACKBASELINE_XAUUSD_h60.md` (folds 22-27).

**Secondary (lock/data-source):** `scripts/build_spread_feature.py:27` holds a read-write connection to the contended live DuckDB → `logs/build_ds_eco_v2.log` lock error; and the eco/honest retraining datasets were built against M5/M15 coverage that only begins ~2025-06 / 2026-01 in the imported store, so walk-forward windows cannot cover the intended 2024-04+ history.

## (d) Concrete defect list (file:line + symptom)

1. `scripts/build_training_dataset.py:152-153` — `dropna` over label+features silently drops rows (no coverage accounting).
2. `scripts/build_training_dataset.py:168-173` — left merge + `dropna(subset=["spread_real"])` = implicit inner join → dataset start pinned to first spread bar (2026-01-28).
3. `scripts/build_training_dataset.py:259-264` — split via `int()` truncation + positional split without timestamp validation.
4. `services/nexus_ml/training.py:204-226` — folds from unique months → holes shift windows (direct cause of jumpy fold periods).
5. `services/nexus_ml/labels.py:56`, `shared/label_contract.py:109-114` — horizon-dead rows and naive-tz handling.
6. `services/nexus_ml/traders_api.py:1836-1844` — blanket `np.isfinite` row drop over the whole matrix.
7. `scripts/build_spread_feature.py:27` — read-write DuckDB connect → lock error (observed in `logs/build_ds_eco_v2.log`).
8. `scripts/train_traders_clean.py:81-82` — read-only connect to live writer DB, no snapshot fallback.
9. `scripts/verify_dataset.py:10-15` — hard-coded dataset id / expected count.

## (e) Recommended next steps (for the parent session)

1. Rebuild the eco/honest dataset **without** `--with-spread` (or with spread merged and *kept* as nullable) to restore pre-2026-01 coverage.
2. Change `_generate_folds` to iterate over calendar months derived from min/max timestamps and validate contiguity (`unique_months[i+1] - unique_months[i] <= 1 month`), failing loudly on holes.
3. Make split ratios explicit (`floor` + remainder distribution) and store per-timestamp split rather than positional.
4. Fix `_dt` in `shared/label_contract.py` to treat naive input as UTC.
