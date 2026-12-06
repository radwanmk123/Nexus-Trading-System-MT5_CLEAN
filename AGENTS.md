# AGENTS.md — Nexus Trader (MT5)

## Orientation
- Python 3.11 + FastAPI + Next.js 14. `MetaTrader5` is Windows-only: off Windows the services boot but `nexus-data`/`nexus-executor` cannot get live data or trade, and preflight skips its MT5 test.
- Nine uvicorn services (`services/nexus_<name>/main.py`, ports 9000–9008) + dashboard (:3100) + Redis (:6379). `run.py`'s `SERVICE_REGISTRY`, `STARTUP_ORDER`, `SERVICE_TO_MODULE` are the launch source of truth; services exchange market data over Redis streams, not direct calls. `services/nexus_backtest`, `nexus_decision`, `nexus_economic` are not in that registry — not part of the running stack.
- `shared/` holds models/constants/Redis client; `config/` holds YAML/JSON rules; `models_store/` (gitignored) holds per-symbol models; `data/` holds DuckDB state.
- `docs/RESUME_STATE.md` top section is a handoff **snapshot**, not live truth — it still claims no registry/delegation while `.env` now sets both. Read it for constraints, then verify `.env`, the DuckDB `dataset_registry` and the gate code. `docs/DECISIONS.md` → `docs/progress.json` for the decision log.

## Run / stop
- Use `.venv\Scripts\python.exe`. `run.py` re-execs itself into `.venv` automatically (`NEXUS_NO_VENV=1` disables that).
- `python run.py` = preflight + all services + dashboard. Flags: `--services nexus-api,nexus-risk`, `--no-frontend`, `--reload`, `--paper`, `--live --confirm-live` (live refuses without both), `--stop`, `--preflight`, `--skip-preflight`, `--docker`.
- Preflight: `python preflight.py` (full), `--quick` skips MT5, `--no-services` skips port probe. `run.py` separately hard-requires `NEXUS_SECRET_KEY` + `REDIS_URL` in `.env`; preflight requires `MT5_LOGIN`/`MT5_PASSWORD`/`MT5_SERVER`/`STREAM_SYMBOLS`.
- `.env.example` ships `NEXUS_TRADING_MODE=live` and blank MT5 credentials. Set `NEXUS_TRADING_MODE=paper` before launching anything.
- Managed launcher is a distinct path: `START-NEXUS.ps1`/`.bat` → `nexus_stack_manager.py`, which forces paper, passes `--skip-preflight`, starts all 9 services via `run.py --no-frontend`, and starts the **production** dashboard from `dashboard\.next` via `npm run start` (so `npm run build` is required after dashboard edits; `tsc` alone is not enough). It requires an exact `NEXUS_TRADING_MODE=paper` line in `.env`, `dashboard\.next\BUILD_ID`, WSL `Ubuntu-24.04`, and Redis 7 reachable from Windows via `netsh portproxy`. Only `STOP-NEXUS.ps1`/`.bat` stops this stack; never blind-kill python/node processes. Refresh one service with `restart_nexus_service.ps1 -Port 9004` (agents), `9003` (ML), or `9001` (data).
- A stack launched as a child of a short-lived shell is killed when that server restarts. Recovery is now automatic: `ops/nexus_watchdog.ps1` (one-shot) + `ops/nexus_watchdog_loop.ps1` (60 s loop) check ports 9000/9003/3100 and do a managed STOP→START if any is down; the loop is also registered in `HKCU\...\Run` (`NexusWatchdog`) so it restarts at logon. Spawn the loop with WMI (`Invoke-CimMethod Win32_Process Create`) — a normal `Start-Process` loop is killed with the OpenCode shell; a WMI-created one lives outside that process tree (verified 2026-11-30). `schtasks` is unavailable (no admin rights), so Task Scheduler was not used. To stop intentionally, create `.nexus-runtime/maintenance.flag` before `STOP-NEXUS.bat` and delete it when you want the stack back — the watchdog skips while that file exists. Verified 2026-11-30: after a managed STOP the stack came back `state=running` in ~5 minutes without manual action.
- `.nexus-runtime/state.json` is the last written snapshot, not live truth — confirm with `/health` and actual listeners. Redis volume/AOF, `data/*.duckdb` and `models_store/` survive a managed stop; do not delete them for a "clean" restart. ML often takes minutes to load models before :9003 listens.
- `docker compose up -d redis` works. Full `docker compose up --build` is stale: its service Dockerfile paths use old names (`services/data_engine/...`) vs real `services/nexus_data/...`. Don't trust `run.py --docker` without fixing those paths.

## Tests / verification
- No `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`, Makefile or lint config. Run from repo root with `.venv\Scripts\python.exe -m pytest tests/test_... -q`. Gate tests: `tests/test_ml/test_p0_dataset_gate.py` (temp DuckDB only, ~17 tests; env allowlist matters).
- `.venv` already has pytest / pytest-asyncio / httpx, but `requirements.txt` does not declare them — install explicitly in a fresh env. `tests/conftest.py` provides FakeRedis and async fixtures, so unit tests need no Redis, DuckDB or MT5.
- Dashboard checks from `dashboard/`: `npx tsc --noEmit`, `npm run lint`, `npm run build` (build needed for the production dashboard). First hit on a dev server compiles routes on demand.

## Data / trading conventions
- `NEXUS_DATA_SYNTHETIC_FALLBACK=0` means real MT5 data only; don't flip it (or `NEXUS_ALLOW_SYNTHETIC_TRAINING`) on for real-data work.
- `nexus-data` must open DuckDB for write before other services open it read-only; `run.py` gates startup on its `/health`. Preserve that order when starting services manually.
- Missing models are not an error: the ensemble falls back to rule-based, and `nexus-ml` health may flap during bootstrap training.
- Account performance comes from real closed MT5 trades (`live_account_metrics.py`). Pickle/backtest figures live under `backtest_metrics` with `source=in_sample_backtest_cache` — never label them account PnL.
- Strategy Lab is wired into decisions, not just UI: `research/researcher.py` writes `nexus:strategy:*` in Redis, `agents/arbitrator.py` reads `nexus:strategy:active:{symbol}` as an A7 rule, and the API proxies `/api/strategies` to nexus-agents. Treat edits there as trading-behavior changes.
- Live signal dedupe is content-based (`symbol, direction, confidence, sl_pips, tp_pips, reasoning`), not timestamp-based; `BACKTEST` signals are filtered from recent-signal lists.

## Training gate (dataset_gate.py)
- Upstream `MirandaCR/Nexus-Trading-System-MT5@main` (last pushed 2026-10-28) trains on **live Redis history**: `nexus:features:history:<SYMBOL>` is appended from processed feature events (label = close > previous close, timestamp = event arrival), `_fetch_training_data` reads that list, and `_auto_retrain_loop` retrains it on a timer. No `dataset_id`, no gate. This local checkout deliberately diverges: `_fetch_training_data` uses `dataset_gate.get_authorized_bundle()` and auto/force retrain is disabled, so training uses the frozen archived DuckDB dataset, not the live stream.
- `NEXUS_TRAINING_DB` (`.env`) selects the DB; default is `data/training.duckdb`. The gate is fail-closed: `dataset_registry` row + recomputed `dataset_id`, content/schema/label hashes, row count, status `approved`, identity (`approved_by`/`approved_at`) and strict physical `f_*` column equality (`dataset_gate.py:425-431`) are all checked before any `fit()`.
- The original `data/training.duckdb` has **44** `f_*` columns (`f_spread_real` extra) but only the 43/40 build contracts are allowed → it is rejected at `feature_columns` no matter the approval. Do **not** loosen the gate to accept it. The working DB is `data/training_contract43.duckdb` (43 `f_*`, no `f_spread_real`, registry hashes recomputed).
- Current approved DB is `data/training_v3_ticks.duckdb` (`NEXUS_TRAINING_DB`), id `ds_96988a771ed28e9e1a2d7a87` / XAUUSD / M5, window `2025-06-29 20:00` → `2026-11-20 21:45` UTC (broker epochs corrected by -2h), `f_eco_*` zeroed, plus tick-derived `f_spread_real` + `f_tick_intensity` (49,816 / 99,762 rows covered; others explicitly 0). Build contract 45 / model input 42, hashes `a8c18a179fa9aefb`/`bfaae0d3b51ddffe` added to `KNOWN_FEATURE_HASHES`. Approved via `OWNER_DELEGATION:handbook_boot_20261129`; prior DBs and original `training.duckdb` untouched.
- `C:\Users\rd66\Downloads\بيانات حقيقيه\XAUUSDs_*_TICKS.csv` is 3.84 GB / 90,701,249 ticks (`2026-01-28` → `2026-10-28`, broker time). `import_broker_data.py` skips TICKS; v3 aggregates them point-in-time per minute. Live `nexus-features` publishes `spread`/`tick_intensity` from `nexus:tick:latest:*` so train/serve match.
- Broker feed frozen at `2026-11-27 21:45:54Z` was a market holiday, not a bug. `NEXUS_MT5_BROKER_UTC_OFFSET_HOURS=2` aligns new live epochs with corrected history.
- Authority is task-scoped: `consume_authorization()` clears it; no fallback bundle, no auto/scheduled training (`_auto_retrain_loop` and force-retrain are deliberately disabled). `get_authorized_bundle()` returns `None` without an in-request gate pass.

## Training buttons (dashboard → ML)
- `/dashboard/models` (ML/DL/RL/HMM/LSTM/Sentiment tabs) and `/dashboard/ml-models` are the training screens. Buttons POST `dataset_id` + `symbols` + `timeframes` from `dashboard/src/lib/training-dataset.ts`; omitting `dataset_id` gives an immediate 422.
- Path chain: dashboard `POST /api/ml/traders/train` (nexus-api :9000) → `_require_dataset_id` → nexus-ml `POST /api/traders/train` (note dropped `/ml`). `_run_training` only trains `ml`/`dl`/`rl`; HMM/LSTM/Sentiment tabs have no train endpoint (HMM retrain is disabled in P0), so don't fake a button that posts an unsupported model_type. Unsupported types now get 400 before any "started".
- Since 2026-11-30 the UI trainer fits on the registry `train` split (69,833 rows) and backtests on the held-out `test` split (14,965 rows); `direction_train_acc` in logs is still explicitly in-sample. Verified out-of-sample: WR 0.51 / PF 1.04 — no edge. Dashboard headline WR/PF still come from closed demo-account trades, not this backtest.
- PAPER is now an execution interlock, not just config: `services/nexus_executor/main.py` blocks real broker sends on both REST and stream paths when `NEXUS_TRADING_MODE != live`, and REST also checks the kill switch. `NEXUS_AUTONOMOUS_ML=false` in `.env` disables the unapproved autonomous ML order loop.
- The synchronous gate check takes ~35s; nexus-api's train proxy timeout was raised to 180s (`services/nexus_api/routers/ml.py`) so the UI no longer shows a false 502 while training actually starts.
- Standalone isolated training: `scripts/train_ensemble_from_dataset.py --db <db> --symbol XAUUSD --dataset-id <id> --out <dir>`. Under PowerShell, `Tee-Object` converts LightGBM stderr warnings into `NativeCommandError` and exit code 1 despite `DONE` — check the log/models, not the exit code.

## Edge audit (2026-12-06) — read before trusting any PF the UI shows
- **`models_store/XAUUSD` points at a quarantined bundle.** `xgboost_direction.json`, `lgbm_regime.txt`, `rf_features.joblib`, `isolation_anomaly.joblib` and `traders_metadata.json` were moved (not deleted) to `models_store/XAUUSD/quarantine/pre_gate_20261130/` with a SHA-256 `MANIFEST.json`. Restore = copy back. The ensemble now falls back to rule-based + `lstm_sequence.pt`; `feature_names.json` was kept because it is the alignment schema.
- **Why:** that bundle cannot be tied to an approved dataset. Metadata named `ds_2873c9c9c4f6c5bdc68ca862` (**40** model inputs), the artifact consumes **42**, and `trained_at` 2026-11-23 precedes that dataset's approval 2026-11-29. Its advertised WR 0.699 / PF 3.62 / Sharpe 42.5 are **in-sample**; the same artifact scores AUC 0.512 and PF 0.82–1.02 on the approved `test` split with real spread.
- **Backtest costs are now measured, not assumed.** `shared/spread_reference.py` holds the measured median spread (`XAUUSD = 0.2486 USD/oz`, from `spread_by_minute`, 83.1M ticks) and every backtester derives `spread_pips` from it. The old default `1.5 pip = 0.015 USD/oz` understated gold costs by **16.6×**. Overrides: `NEXUS_BT_SPREAD_PRICE` / `NEXUS_BT_SPREAD_PIPS`.
- **Serving is guarded.** `services/nexus_ml/model_provenance.py` checks `traders_metadata.json` against `dataset_registry` before `load_all_models()`. `rejected` (dataset missing / not approved / contract mismatch) refuses to load; `unverifiable` (registry unreadable) fails open and logs. Override only deliberately: `NEXUS_ALLOW_UNVERIFIED_MODELS=1`.
- **11 of 42 model inputs are constant zero in `ds_aeac...`** (`trend_strength`, `trend_score`, and 9 cross-asset columns) because `build_training_dataset.py` fills them at build time. The quarantined tree model had **zero splits** on all 11, so this was harmless *for it* — but it blocks any future model from learning trend or cross-asset structure. `tick_intensity` is also zero in the stored dataset; the deployed artifact had 475 splits on it, which is further proof it was trained elsewhere.
- **Live tick staleness is explicit (2026-12-06).** When `nexus:tick:latest:{symbol}` is absent (300s TTL + unchanged-tick suppression in the MT5 connector), `nexus-features` writes `spread/spread_pips/spread_real/tick_intensity = None` with `tick_stale=true` — never a silent `0.0`. `spread_filter_ok`/`market_quality_gate` reject `None`, and the autonomous cycle + predict endpoints skip/block on it. Regression tests: `tests/test_ml/test_tick_stale_features.py`.
- **`ds_aeac0989781c07b48734354a` verdict:** no directional edge. Use it for measurement, not for a promotion argument.

## Current handoff constraints (verify in `docs/RESUME_STATE.md`)
- PAPER/demo only — no LIVE, new trades, human signature, or acceptance. H10 remains open. No external LLM/API key without separate permission; no git write operations (`add/commit/push/checkout/stash/restore`) — work stays uncommitted. No service start/stop/restart without explicit owner permission (a start/restart was explicitly authorized on 2026-11-29).
- DDL / `dataset_registry` creation and PAPER training on the contract-43 DB are covered by that owner's explicit 2026-11-29 exception, coordinator-written only; they do not authorize LIVE, signature, acceptance or git operations. Training results so far show no tradeable edge (PF 1.253 < 1.40, WR 0.4074 < 0.52; no active strategies).
- Agent batch `handbook_boot_20261129` is exactly 62 agents; reports only under `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\`, project writes by the coordinator only.
---

# Permanent Agent Operating Rules — Data, Dataset, ML & Dashboard

The following sections are permanent project instructions. They supplement the repository-specific facts above. If a dated fact above conflicts with current code, runtime configuration, or database evidence, verify the current state and report the discrepancy; do not silently assume either value is current.

## 1. Mission and scope

For every task involving market data, database synchronization, Feature Engineering, Dataset construction, Dataset Gate, model training, model evaluation, model registry, Ensemble, Agents, Decision Engine, monitoring, or related dashboard controls:

1. Work inside the existing Nexus architecture.
2. Preserve the existing data flow, service boundaries, Redis streams, database responsibilities, and execution safeguards.
3. Extend existing components where practical.
4. Do not create a parallel pipeline, duplicate database, duplicate service, duplicate API, duplicate screen, or duplicate button.
5. Do not remove working functionality merely to simplify implementation.
6. Prefer small, traceable, reversible changes.
7. Inspect the actual implementation before proposing or changing it.
8. Distinguish verified facts, historical notes, assumptions, and recommendations in every report.

## 2. Authorization and safe execution

The restrictions in the sections above remain mandatory and take precedence over these development goals.

Unless the owner explicitly authorizes the exact operation, do not:

- Enable LIVE trading or change the trading mode to LIVE.
- Open, close, modify, or submit real broker orders.
- Change risk limits, position sizing, execution rules, or kill-switch behavior.
- Enable `NEXUS_AUTONOMOUS_ML`.
- Start, stop, restart, or reload services or the managed stack.
- Run production historical imports or large production data backfills.
- Modify production DuckDB data, schema, registry rows, approvals, or checkpoints.
- Run production training or promote a model in the live/runtime environment.
- Perform Git write operations (`add`, `commit`, `push`, `checkout`, `stash`, `restore`).
- Use external LLMs, external APIs, or external API keys without separate permission.
- Bypass authorization checks, Dataset Gate, database locks, or service ownership rules.

A previous authorization is not blanket or permanent authorization. Task-scoped authorization must be verified for the specific operation. Respect `consume_authorization()` and the fail-closed behavior. Never invent, reuse, or broaden an authorization token or approval.

### Required execution sequence

For a new task:

1. Begin with READ-ONLY inspection.
2. Read the applicable project instructions and handoff constraints.
3. Identify the requested operations and their impact.
4. Classify each operation as read-only, isolated test, local development change, or production/runtime mutation.
5. Verify that the exact operation is authorized.
6. Run only permitted work.
7. Stop before any unauthorized operation and report exactly what permission is needed.

Do not describe a proposed operation as completed. Do not imply that a production database, service, model, or dashboard was updated unless that outcome was actually verified.

## 3. Canonical data architecture and database responsibilities

Preserve the existing Nexus data flow. Verify the actual implementation, but use this logical flow as the intended responsibility map:

`MT5 OHLCV + Real Tick Data → Market Data Store → Feature Engineering → Dataset Builder → Training Dataset → Dataset Registry → Dataset Gate → Model Training → Model Evaluation → Model Registry → Ensemble → Agents → Decision → Risk → Executor → MT5`

The flow must remain integrated with the original Nexus architecture and services.

### Database rules

- `data/nexus.duckdb` is the market/raw-data database unless current configuration and code prove otherwise.
- `NEXUS_TRAINING_DB` selects the training database; verify the effective runtime value, not merely the text in `.env`.
- The documented current target is `data/training_v3_ticks.duckdb`, but verify the actual environment, resolved path, database contents, registry, and gate before using it.
- Never silently fall back to `data/training.duckdb` or another database.
- Never create a new training database just to avoid a schema or gate failure.
- Do not overwrite, delete, rename, or mutate an approved Dataset or its historical artifacts in place.
- Do not weaken Dataset Gate to make an incompatible database pass.
- Preserve existing databases and backups.
- Respect DuckDB single-writer/read-only ownership and startup ordering.
- Do not open a second writer connection where the service architecture does not permit it.
- Do not use synthetic data for real-data work. Keep `NEXUS_DATA_SYNTHETIC_FALLBACK=0` and do not enable `NEXUS_ALLOW_SYNTHETIC_TRAINING` unless the owner explicitly requests a separate synthetic test.

## 4. Incremental market-data synchronization

The synchronization process must be incremental, idempotent, and checkpoint-based.

For every symbol, timeframe, and data source, determine from the database itself:

- The latest stored timestamp.
- The latest fully completed candle.
- The latest stored tick timestamp, where applicable.
- The source and timezone convention.
- Missing intervals and gaps.
- Duplicate records.
- Whether late-arriving or corrected records exist.
- Whether the market was closed or the feed was genuinely unavailable.

Do not infer the last stored candle from the current clock, a UI label, a log message, or a previous import report.

### Incremental import requirements

1. Start from the verified last stored timestamp, with a configurable overlap window where required to detect late or corrected data.
2. Fetch only the missing interval plus the required overlap.
3. Use stable natural keys and idempotent UPSERT/merge behavior.
4. Prevent duplicate candles and ticks.
5. Preserve original timestamps and broker/server timezone semantics.
6. Apply the documented broker UTC offset only after verifying the actual feed convention.
7. Do not mistake a market holiday or closed session for a feed failure.
8. Do not mark an interval complete until its data has been validated and committed.
9. Maintain independent checkpoints by symbol, timeframe, and source.
10. Record import start/end, requested range, received range, inserted/updated/skipped counts, gaps, errors, and final status.
11. Make retries safe: repeating a completed import must not duplicate records or corrupt data.
12. Do not advance a checkpoint after a failed or partially validated import.

### OHLCV and Tick Data

Treat OHLCV and Real Tick Data as different data sources with different coverage.

- Do not fabricate tick records from OHLCV.
- Do not infer `spread_real` or `tick_intensity` from OHLCV.
- Preserve point-in-time aggregation of ticks.
- Track tick coverage explicitly by time range and source.
- A missing tick-derived value must remain explicitly missing/unknown or use the documented missing-value policy; do not silently manufacture a value.
- Report tick coverage and missing coverage separately from candle coverage.

## 5. Dataset maintenance and historical integrity

New valid market data must be incorporated into the appropriate training Dataset while preserving its usable historical context.

The intended lifecycle is:

`Validated New Data → Raw Database Update → Feature Update → Dataset Build/Update → Dataset Validation → Registry/Version Record → Authorized Training`

Requirements:

1. Update the existing training data history; do not replace the Dataset with only the newest records.
2. Preserve valid historical rows and labels.
3. Include newly validated rows without duplicates.
4. Handle corrected and late-arriving source data deterministically.
5. Recompute affected features and labels when upstream corrections require it.
6. Record the exact source range and build parameters.
7. Generate a new Dataset version or immutable snapshot when content changes.
8. Record Dataset ID, schema hash, content hash, label hash, feature contract, row count, symbol, timeframe, time window, and source provenance.
9. Do not mutate the content of an already approved Dataset in place.
10. Preserve the currently approved Dataset as a recoverable historical artifact.
11. Compare old and new Dataset versions and report added, removed, corrected, and unchanged rows.
12. Keep train/validation/test splits chronological and reproducible.
13. Prevent overlap and leakage between splits.
14. Ensure labels use only information available at the decision timestamp.
15. Do not use future prices, future events, or future-derived indicators in historical features.
16. Do not use arrival time as a substitute for market event time unless the feature/label design explicitly requires it and documents the reason.

### Dataset Gate

Dataset Gate is fail-closed and must remain so.

Before any model `fit()`:

- Verify Dataset registry identity.
- Recompute and verify Dataset ID.
- Verify content, schema, and label hashes.
- Verify row count.
- Verify approval status and approver identity/time.
- Verify exact physical feature columns and their order/contract as required by the current gate.
- Verify symbol, timeframe, source, and time window.
- Verify data quality, missingness, duplicates, and label integrity.
- Verify chronological split integrity and leakage checks.
- Verify that the current request has valid task-scoped authorization.

A Dataset that fails any required check must not reach `fit()`.

Do not loosen the gate, skip checks, forge registry approval, reuse expired authorization, or introduce a hidden fallback bundle.

## 6. Feature contract: build features versus model inputs

The documented state distinguishes a 45-column Feature Build contract from a 42-feature model input contract. Do not assume that these counts must be identical.

For every contract change or review:

1. Extract the exact ordered list of build features.
2. Extract the exact ordered list of model input features.
3. Identify the three-column difference by exact names.
4. Determine whether each excluded column is metadata, target/label, leakage-prone, unavailable at inference, redundant, or a valid predictive feature.
5. Trace every feature from its source through training and live inference.
6. Verify type, precision, timezone, null handling, calculation, warm-up behavior, and ordering.
7. Verify that training and live inference produce equivalent feature values for the same market event.
8. Verify that the model receives exactly the features it was trained to receive.
9. Document the reason for every excluded or transformed feature.
10. Change the contract only when evidence supports the change and the affected tests, artifacts, and compatibility paths are understood.

Do not add or remove features merely to force 45 and 42 to match. Do not change known hashes or gate allowlists simply to make a Dataset pass.

## 7. Training capability inventory — no assumed four-model support

Never assume that all model tabs or model families have a functioning training implementation.

Inspect the actual implementation, API routes, service handlers, trainer classes, dependencies, persistence, and tests for every model family.

The currently documented UI training route supports `ml`, `dl`, and `rl`. The HMM, LSTM, and Sentiment tabs must not be represented as trainable unless a real, supported end-to-end training path is implemented and tested. HMM retraining is documented as disabled in P0.

For each model family, produce a capability matrix containing:

- Model family and actual implementation.
- Training entry point.
- API endpoint and request schema.
- Supported symbol/timeframe.
- Dataset source and split usage.
- Full retraining support.
- Incremental/partial-fit support, if genuinely implemented.
- Warm-start support, if genuinely implemented.
- Model artifact format and output path.
- Evaluation implementation.
- Registry/version integration.
- Inference integration.
- Tests and their results.
- Current limitations.

Do not create a fake training button or report "training started" for an unsupported model type.

Return an explicit unsupported response before starting a job when a model type is not implemented.

Do not label a model family as one of the four production models until the actual repository confirms which four models are intended and demonstrates their working training and inference paths.

## 8. Training lifecycle and future automation

The desired long-term capability is an integrated lifecycle in which validated new data can trigger Dataset refresh and, when authorized and configured, model retraining.

However, the current automatic and scheduled retraining mechanisms are deliberately disabled. Do not enable them merely because this document describes the desired future behavior.

First audit and document:

1. Which training triggers currently exist.
2. Which triggers are disabled and why.
3. How task-scoped authorization is consumed.
4. How the Dataset Gate authorizes a training request.
5. Which model types can actually train.
6. Whether a job queue, lock, progress state, cancellation, and recovery mechanism exist.
7. Whether the training process can run without blocking the live trading stack.
8. How candidate models are evaluated and registered.
9. How promotion is controlled.
10. What owner authorization is needed to implement or activate automation.

Only after the audit and explicit authorization may the agent implement or activate a future automated lifecycle.

### Training method selection

Select the method separately for each actual model implementation:

- Incremental learning only if the model and implementation genuinely support it.
- `partial_fit` only if the estimator exposes and correctly uses it.
- Warm start only if supported and validated for the model.
- Full retraining when required by the algorithm or implementation.

Do not pretend that a full retrain is incremental learning.

Do not reuse stale model state without validating compatibility.

Use a suitable historical training window to reduce catastrophic forgetting while preserving chronological integrity and regime coverage.

Do not train on every incoming tick. Use validated completed batches and an explicitly configured cadence, with concurrency protection.

### Training isolation

Training must not:

- Block market-data ingestion.
- Hold the production database writer lock unnecessarily.
- interrupt live inference or order execution.
- replace active model artifacts while they are being read.
- change trading decisions before a candidate has passed evaluation and authorized promotion.

Use isolated candidate artifacts and atomic deployment mechanisms where supported.

## 9. Model evaluation and promotion

Every candidate model must be evaluated against the currently active model using chronological out-of-sample data.

Evaluation must distinguish in-sample training metrics from out-of-sample metrics.

At minimum assess:

- Directional performance.
- Precision/recall or suitable task-specific metrics.
- Win rate, profit factor, expectancy, and trade count where a valid trading backtest exists.
- Maximum drawdown and risk exposure.
- Performance by market regime.
- Stability across different time periods.
- Spread, commission, slippage, and execution-cost sensitivity.
- Robustness to missing data and changing volatility.
- Leakage and overfitting.
- Reproducibility and model artifact integrity.

Do not equate training accuracy with trading performance.

Do not label cached in-sample backtest metrics as account PnL.

Do not claim a tradeable edge unless the out-of-sample evidence supports it and the relevant acceptance criteria are met.

### Promotion rules

- Never promote an unvalidated candidate.
- Never overwrite the active model artifact in place.
- Preserve the previous valid model version.
- Use atomic promotion only if the existing registry and runtime support it.
- Record candidate version, Dataset ID/hash, code version, parameters, metrics, evaluation period, and promotion decision.
- Provide rollback to a known valid version where supported.
- Do not automatically promote a model merely because training completed.
- Do not introduce new performance thresholds without documenting their source and obtaining required approval.
- If no candidate meets the established acceptance criteria, keep the active model unchanged and report why.

Any production/runtime model promotion requires the applicable explicit authorization.

## 10. Ensemble, Agents, Decision, Risk, and Execution integration

After a valid model version is registered, verify how the existing Nexus components consume it.

Inspect:

- Model Registry.
- Ensemble.
- Agent arbitration and confluence.
- Decision Engine.
- Risk Engine.
- Executor.
- Model loading and health reporting.

Requirements:

1. Verify that each component uses a compatible model version.
2. Record model version and Dataset identity used for each evaluated prediction/decision where the architecture supports it.
3. Preserve rule-based fallback behavior.
4. Never interpret missing models as permission to bypass risk controls.
5. Never change execution behavior as a side effect of Dataset construction or training.
6. Never allow an unvalidated candidate to reach live inference.
7. Verify that PAPER mode continues to block real broker sends.
8. Keep kill-switch and risk checks intact.

Treat modifications to Strategy Lab, agents, arbitrator, decision logic, risk, or executor as potential trading-behavior changes requiring special review and authorization.

## 11. Drift and market-regime monitoring

Audit existing monitoring before adding anything.

Where supported, monitor:

- Feature drift.
- Prediction drift.
- Label/performance drift.
- Market regime changes.
- Data source interruptions.
- Missing or stale features.
- Model degradation.
- Training failures.
- Dataset quality changes.

Do not automatically retrain or promote a model solely because a drift alert fires.

A drift alert must be traceable to the affected symbol, timeframe, feature/model version, observation window, and evidence.

## 12. Dashboard and existing buttons — mandatory audit

Do not create a new dashboard screen simply because a required function is missing.

Inspect the existing screens and related routes, including where present:

- Data Import.
- Market Data.
- Data Management.
- Database Management.
- Feature Engineering.
- Dataset Builder.
- Dataset Registry.
- Dataset Gate.
- ML Training.
- Model Evaluation.
- Model Registry.
- Ensemble.
- Agents.
- Decision Engine.
- System Health.
- Monitoring.

Also inspect any other existing screens that perform these functions.

### Button inventory

For every relevant screen, create a complete inventory of:

- Screen and route.
- Button label.
- Component file and exact path.
- Click handler.
- Frontend API client.
- API endpoint and HTTP method.
- Backend router.
- Service/function invoked.
- Database/model operation performed.
- Permission and authorization checks.
- Loading, progress, success, and error states.
- Whether the button is functional, partial, duplicated, unsupported, or decorative.

### End-to-end button testing

Test each existing button from the UI action through the backend response and actual resulting state, using isolated test data or mocks where possible.

Test:

- Market data update.
- OHLCV incremental import.
- Tick data import/aggregation where supported.
- Symbol and timeframe selection.
- Missing candle/gap handling.
- Latest stored candle and timestamp display.
- Database integrity and duplicate prevention.
- Feature update/build.
- Dataset build/update.
- Dataset comparison and versioning.
- Dataset Gate validation.
- Training supported model types.
- Unsupported model-type rejection.
- Training status and progress.
- Safe cancellation/resume where implemented.
- Model evaluation.
- Model Registry listing and comparison.
- Model validation and promotion controls, without performing unauthorized production promotion.
- Rollback controls, using isolated tests only.
- Full lifecycle operation, if it exists.

Check API request parameters carefully. In particular, the training route requires `dataset_id`, `symbols`, and `timeframes` as documented in the current implementation. Verify the actual schema rather than guessing.

Verify the complete route chain from dashboard to `nexus-api` and then to `nexus-ml`, including the actual endpoint path and proxy timeout.

Do not send unsupported `model_type` values.

### Repair and completion rules

1. Repair existing broken buttons.
2. Complete partially implemented actions.
3. Add a missing button only when the function genuinely exists in the backend or is implemented and tested.
4. Add a missing backend function only when required and authorized.
5. Do not add duplicate buttons or duplicate endpoints.
6. Do not leave decorative buttons that imply an operation occurred.
7. Do not show success before the backend confirms success.
8. Prevent accidental double submission and concurrent duplicate jobs.
9. Display real progress and final backend state.
10. Explain unavailable operations clearly rather than simulating them.

If a full lifecycle control is absent, determine the most appropriate existing screen for it. Add it there only after the underlying lifecycle is implemented, authorized, and tested. Do not create a separate screen just for this control.

## 13. User-visible lifecycle status

The dashboard must distinguish these states and must not collapse them into a generic "Success":

- `DATA_RECEIVED`
- `DATA_VALIDATED`
- `DATA_UPDATED`
- `FEATURES_UPDATED`
- `DATASET_BUILT`
- `DATASET_VALIDATED`
- `DATASET_APPROVED`
- `TRAINING_AUTHORIZED`
- `TRAINING_STARTED`
- `MODEL_TRAINED`
- `MODEL_EVALUATED`
- `MODEL_VALIDATED`
- `MODEL_REGISTERED`
- `MODEL_PROMOTED`
- `MODEL_ACTIVE`
- `FAILED`
- `BLOCKED`
- `CANCELLED`

Show only states supported by verified backend events.

For each job, display where available:

- Job ID.
- Symbol and timeframe.
- Source and time range.
- Last stored timestamp.
- Records inserted/updated/skipped.
- Data gaps and tick coverage.
- Dataset ID and hashes.
- Feature contract version.
- Model family and version.
- Training/evaluation metrics.
- Start/end time and duration.
- Current state and progress.
- Failure reason and relevant logs.

Do not label a Dataset as updated when only raw market data changed.

Do not label a model as trained when a training request merely entered a queue.

Do not label a model as active when it is only a candidate artifact.

## 14. API, authorization, and reliability

For every relevant API:

- Verify request and response schemas.
- Validate symbol, timeframe, Dataset ID, and model type.
- Enforce authentication and authorization.
- Enforce Dataset Gate before fitting.
- Return accurate HTTP status codes.
- Return a clear error for unsupported operations.
- Handle timeouts without falsely reporting failure if the backend job is still running.
- Make retry behavior safe and idempotent.
- Prevent duplicate concurrent jobs.
- Persist job state where the architecture supports it.
- Log operation IDs and relevant provenance without exposing secrets.

Never expose credentials, passwords, tokens, account identifiers, or full `.env` contents in logs or reports.

Do not request or print the complete `.env` file. Inspect only the specific variable names and redact their values.

## 15. Testing requirements

Use the repository's actual test conventions and environment.

Run permitted tests from the repository root using the configured virtual environment.

### Backend tests

Where relevant, cover:

- Incremental synchronization.
- Duplicate prevention and UPSERT.
- Timestamp and timezone correctness.
- Gap detection.
- Tick aggregation and coverage.
- Dataset versioning.
- Dataset hash verification.
- Dataset Gate pass/fail.
- Feature contract and ordering.
- Training authorization.
- Supported/unsupported model types.
- Training isolation.
- Evaluation correctness.
- Registry and version integrity.
- Atomic promotion/rollback logic.
- Job state and failure recovery.

### Dashboard tests

Where relevant, cover:

- Component tests.
- API integration.
- Loading/progress states.
- Success/error states.
- Permission handling.
- Duplicate clicks.
- Unsupported actions.
- Real backend result display.
- End-to-end UI-to-backend flow.

Use isolated temporary databases and test fixtures for tests. Do not use production database files for destructive tests.

Do not claim all tests passed when only a subset was executed.

Report exact commands, test counts, pass/fail/skip results, and relevant failure messages.

Dashboard verification should include, where applicable:

- `npx tsc --noEmit`
- `npm run lint`
- `npm run build`

A successful TypeScript check alone does not prove that the production dashboard build succeeds.

Do not install dependencies or change environment configuration without checking the project constraints and obtaining permission where required.

## 16. Database and service safety

- Preserve the established `nexus-data` writer ownership and service startup ordering.
- Do not work around a DuckDB lock by killing a process.
- Do not delete database, Redis, model, or runtime directories to obtain a clean test.
- Do not assume `.nexus-runtime/state.json` proves the current state.
- Verify `/health` and actual listeners only when access is available and doing so does not require an unauthorized service operation.
- Remember that ML bootstrap may take time; do not repeatedly restart it.
- Never run two writers against the same DuckDB file unless the implementation explicitly supports it.

## 17. Documentation and change management

For every code change:

1. Identify the reason and expected behavior.
2. Record affected files and functions.
3. Explain compatibility implications.
4. Add or update focused tests.
5. Update relevant technical documentation.
6. Record any new decision in the project's established decision log when authorized.
7. Do not edit handoff snapshots as if they were live runtime evidence.
8. Do not perform Git write operations without explicit permission.

Keep changes uncommitted unless the owner explicitly authorizes Git operations.

## 18. Required final report

Every substantial task must end with a structured report.

### A. Executive summary
- What was inspected.
- What was changed.
- What was not changed.
- Overall result.

### B. Data and database
- Effective database paths.
- Actual last stored timestamps by symbol/timeframe/source.
- Import ranges.
- Inserted/updated/skipped counts.
- Gaps, duplicates, and tick coverage.
- Database integrity result.

### C. Dataset
- Dataset ID and version.
- Source database.
- Row count and time range.
- Feature build contract.
- Model input contract.
- Exact feature differences and explanations.
- Hash and Gate results.
- Train/validation/test split details.
- Leakage and label checks.

### D. Model training
For every model family:
- Supported or unsupported.
- Actual training implementation.
- Training method.
- Dataset used.
- Whether training was actually executed.
- Artifact/version created.
- Evaluation results.
- Limitations.

### E. Model lifecycle
- Active model version.
- Candidate version.
- Validation result.
- Promotion status.
- Rollback availability.
- Whether any runtime model was changed.

### F. Dashboard and buttons
For every audited button:
- Screen.
- Button.
- File path.
- Handler.
- API endpoint.
- Backend service/function.
- Test performed.
- Actual result.
- Repair or missing work.

### G. Tests
- Exact commands.
- Passed, failed, skipped, and blocked tests.
- Build/type/lint results.
- Outstanding defects.

### H. Safety and authorization
- Operations not performed because authorization was absent.
- Any required owner decision.
- Confirmation that no unauthorized LIVE trade, service restart, database mutation, model promotion, or Git write occurred.

### I. Remaining work
List unresolved defects in priority order, with evidence and exact file paths.

Never hide failures or describe a blocked operation as successful.

## 19. Acceptance criteria

A task is complete only when all applicable criteria are demonstrated with evidence:

1. The existing Nexus architecture is preserved.
2. Effective database paths are verified.
3. Incremental synchronization uses actual database checkpoints.
4. Repeated imports do not create duplicates.
5. Historical Dataset content is preserved.
6. Dataset versions and provenance are traceable.
7. Dataset Gate remains fail-closed.
8. The 45/42 feature contract difference is explained by exact feature names and implementation evidence.
9. Training is executed only for genuinely supported model types and with valid authorization.
10. Training and evaluation results are distinguished.
11. Candidate models cannot replace active models without passing validation and authorization.
12. Ensemble and downstream components use compatible registered model versions.
13. Existing dashboard buttons are inventoried and tested end-to-end where feasible.
14. Broken controls are repaired and missing controls are added only where necessary.
15. No duplicate screen, API, service, or pipeline is introduced.
16. PAPER execution safeguards and risk controls remain intact.
17. No unauthorized service, database, model, trading, or Git operation is performed.
18. The final report contains verifiable evidence.

## 20. Priority when instructions appear to conflict

Apply this order:

1. Explicit owner authorization and safety restrictions.
2. The current repository `AGENTS.md` operational constraints.
3. Actual code, runtime configuration, and database evidence.
4. Current project decision records.
5. These permanent lifecycle and dashboard instructions.
6. Historical reports and handoff snapshots.

If a conflict remains unresolved, do not guess. Stop the affected operation, explain the conflict, and request the minimum clarification or authorization required.
---

# 21. GitHub Research & Reporting — Permanent Instructions

## 21.1 Purpose

For owner-requested Nexus research, repository inspection, code review, testing, training review, data audit, or defect investigation, the agent must use the project's GitHub repository as an evidence source when repository access is available.

The objective is to produce detailed, traceable reports that the owner can share in ChatGPT for independent review.

These instructions supplement the existing Git and operational restrictions. They do not authorize code changes, production operations, or Git publication by themselves.

## 21.2 GitHub research and repository inspection

When the task requires repository research, inspect the relevant GitHub repository and the local working copy where available.

Repository:
`radwanmk123/Nexus-Trading-System-MT5_CLEAN`

Inspect as relevant:

- Branches and current HEAD commit.
- Recent commits and changed files.
- Relevant historical commits and diffs.
- Source files, configuration, documentation, and tests.
- API routes and frontend-to-backend request chains.
- Data ingestion, database schemas, Dataset construction, feature contracts, and Dataset Gate.
- Training implementations, model artifacts metadata, evaluation logic, and model registry.
- Ensemble, Agents, Decision, Risk, and Executor integration.
- Existing dashboard screens, buttons, handlers, and API connections.
- Existing CI/test workflows and available test evidence.

Do not assume GitHub `main`, the local branch, or a previous report is identical to the currently deployed runtime. Record the exact branch and commit SHA inspected, and distinguish repository state from runtime state.

Do not claim access to private repository content unless access was actually successful. If access is unavailable, state the limitation and work only from the sources actually accessible.

## 21.3 Code, tests, data, and training review

For each requested audit:

1. Review the relevant implementation and trace behavior across the complete call chain.
2. Review tests and determine what they actually cover.
3. Inspect training code and distinguish implemented, disabled, unsupported, and merely displayed UI functions.
4. Inspect Dataset and database evidence only through authorized, safe, read-only access unless a specific mutation has been authorized.
5. Identify defects, regressions, security issues, data-integrity risks, missing tests, and architectural inconsistencies.
6. Support every material finding with exact file paths, symbols/functions, line numbers where available, commit references, test output, or database evidence.
7. Classify findings by severity and operational impact.
8. Separate confirmed defects from hypotheses and recommendations.
9. Never invent execution, training, test, or runtime results.
10. Never treat an old report, handoff snapshot, or commit message as proof of current behavior without verification.

## 21.4 Report creation and local storage

Save requested audit reports inside the project under:

`reports/`

Use a dedicated subfolder where useful, for example:

`reports/agent-audits/`

Use descriptive date-stamped Markdown filenames, for example:

`reports/agent-audits/2026-12-06_full_nexus_audit.md`

Each report should include, as applicable:

- Report title and date/time with timezone.
- Repository, branch, and exact source HEAD commit SHA.
- Audit scope and exclusions.
- Files, modules, APIs, database tables, and tests inspected.
- Executive summary.
- Findings with severity, evidence, exact paths, and line references.
- Commands actually executed.
- Test results: passed, failed, skipped, blocked, and not run.
- Data/Dataset/model findings that were actually verified.
- Known limitations and unverified assumptions.
- Required owner decisions or permissions.
- Prioritized recommendations and next steps.

The report must clearly distinguish:
- Verified facts.
- Historical information.
- Inferences.
- Recommendations.
- Operations not performed.

Before saving or sharing a report, inspect it for secrets and sensitive information.

Never include:
- Passwords or access tokens.
- Private keys or credentials.
- Full `.env` files or unredacted environment values.
- Personal/account identifiers.
- Sensitive account or trading data.
- Raw databases, broker tick dumps, model binaries, or unrelated large artifacts.

Redact sensitive values and include only the minimum sanitized evidence necessary.

## 21.5 GitHub publication — explicit permission required

The agent may research GitHub and prepare reports locally as described above.

**Uploading or pushing a report to GitHub requires the owner's explicit permission for that publication.**

The agent must not interpret this section as standing permission to run `git add`, `git commit`, or `git push`.

Before any publication:

1. Complete the report and save it locally.
2. Tell the owner the exact report path and proposed GitHub destination.
3. State that publication requires Git write operations.
4. Wait for the owner's explicit approval to publish that report.
5. After approval, verify the exact files to be published.
6. Publish only the approved report file(s).
7. Do not include code, configuration, `.env`, databases, model artifacts, logs with secrets, or unrelated files.
8. Do not use broad staging commands such as `git add .` or `git add -A`.
9. Do not amend commits, rewrite history, force-push, delete branches, or overwrite unrelated content.
10. If branch protection, authentication, conflicts, or permissions block publication, stop and report the reason. Do not bypass protections.

A report-only publication does not authorize code publication.

Code changes, configuration changes, other repository files, and their commits/pushes continue to require separate explicit authorization.

If the owner approves publication of a report, use the destination and branch agreed for that publication. Do not assume a dedicated branch exists or create one without verifying the repository state and obtaining any required approval.

## 21.6 Publication verification and final handoff

After an explicitly approved publication, verify that the report is present on the remote GitHub repository.

Only then report publication as successful.

The final response must include:

- Local report path.
- GitHub repository and branch.
- Exact report path on GitHub.
- Report commit SHA.
- Exact GitHub URL to the report.
- Source commit SHA that was audited.

Never invent a commit SHA or URL.

A local report file or local commit is not proof of a successful remote push.

If publication was not approved or could not be completed, state that the report remains local and provide its verified local path where available.

## 21.7 ChatGPT review workflow

Prepare reports in readable Markdown so the owner can share the report or its GitHub URL in ChatGPT for detailed review.

When the owner later provides a report URL or file:

- Read the report itself.
- Verify its source commit and scope.
- Distinguish the report's claims from independently verified facts.
- Identify missing evidence, contradictions, stale findings, and unresolved risks.
- Request additional repository evidence only when necessary.
- Do not assume that a published report means its recommendations were implemented.

The report is an evidence handoff for review, not automatic approval to change code, databases, models, services, or trading behavior.
