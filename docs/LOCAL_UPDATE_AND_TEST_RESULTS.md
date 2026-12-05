# Local Update and Verification Report

- **Date:** 2026-12-06
- **Repository path:** `D:\Nexus-Trading-System-MT5_CLEAN`
- **Branch:** `main`
- **Remote:** `origin` → `radwanmk123/Nexus-Trading-System-MT5_CLEAN`

## 1. Synchronization

| Item | Value |
|---|---|
| Commit before | `f25ab62` |
| Commit after | `89f6d1134ae68fe5ee583fefa01b3e7662451430` (`89f6d11`) |
| Method | `git fetch origin` then `git pull --ff-only origin main` |
| Commits pulled | 36 (ML dataset/labels, risk policy, execution costs, registry diagnostic) |
| Result | **SUCCESS** — fast-forward only, no conflicts, no force push |
| Working tree after pull | 0 modified tracked files; only pre-existing untracked scratch files (not staged, not pushed) |

No local tracked file was deleted or overwritten by the pull. `.env` and all environment
settings were untouched. No database migration was performed.

## 2. Test results

### 2.1 Targeted run (requested first)

Command: `pytest tests/test_ml/test_approved_dataset_listing.py tests/test_risk/test_execution_costs.py -q`

- **14 passed, 0 failed** (113.45s) → **PASS**

### 2.2 Full suite

Command: `pytest tests -q` → `logs/pytest_full_20261205.txt`

- **576 passed, 16 failed, 0 skipped, 1 warning** (1085.86s / 18m05s)

Classification of the 16 failures:

| # | Test | Classification | Root cause (with file paths) |
|---|---|---|---|
| 1-10 | `tests/test_backtest/test_chunked_continuity.py::test_chunked_run_equals_continuous_run`, `tests/test_backtest/test_engine_mechanics.py` (5 tests), `tests/test_backtest/test_feature_mode.py::test_default_run_uses_full_live_feature_vector`, `tests/test_backtest/test_no_lookahead.py` (2 tests), `tests/test_backtest/test_precomputed_features.py::test_precomputed_features_are_used_verbatim` | **FAIL (update regression)** | `ImportError: cannot import name 'RISK_PCT' from 'services.nexus_decision'`. The update removed `RISK_PCT` from `services/nexus_decision/__init__.py` (replaced by `shared.runtime_settings` policy read) but `services/nexus_backtest/engine.py:349` still does `from services.nexus_decision import RISK_PCT`. The update did not touch `engine.py`. Reproduced directly with `python -c "from services.nexus_decision import RISK_PCT"`. |
| 11-13 | `tests/test_data/test_uq_ohlcv_bar.py` (3 tests) | **FAIL (environmental / BLOCKED)** | `_duckdb.IOException: Cannot open file "data/nexus.duckdb": being used by another process` — the running `nexus-data` service (PID 9356) holds the lock; these tests read production databases while the stack is up. |
| 14 | `tests/test_r01_risk_caps.py::test_ml_modes_use_shared_runtime_risk_policy` | **FAIL (bug in new test)** | `NameError: name 'pytest' is not defined` at `tests/test_r01_risk_caps.py:95` — the file added by this update uses `pytest.approx` without `import pytest`. |
| 15 | `tests/test_ml/test_phase1_leakage.py::TestCrossAssetHistory::test_alignment_is_backward_only` | **FAIL (behavior change)** | `AssertionError: 100.0 != 101.0` at `tests/test_ml/test_phase1_leakage.py:311` — cross-asset (DXY) history alignment now yields a different value than the test expects. |
| 16 | `tests/test_shared/test_decision_engine.py::test_pass_produces_sized_buy` | **FAIL (behavior change)** | `assert 0.5 == 1.0` at `tests/test_shared/test_decision_engine.py:61` — sizing now uses the shared runtime policy `risk_per_trade_pct: 0.5` (`shared/runtime_settings.py:42`) instead of the removed env default `RISK_PCT = 0.01`, so the lot halves. The old test was not updated. |

Not counted as passing: only tests that actually executed and asserted are reported;
nothing was marked PASS without execution.

## 3. Static / build checks

| Check | Result | Evidence |
|---|---|---|
| `python -m compileall -q services shared scripts` | **PASS** | exit code 0 |
| Import of 9 changed modules (`shared.execution_costs`, `shared.label_contract`, `services.nexus_ml.*`, `services.nexus_risk.rules_engine`, `services.nexus_decision`) | **PASS** | `IMPORTS OK: 9 changed modules` |
| `npx tsc --noEmit` (dashboard) | **PASS** | exit code 0 |
| `npm run lint` (dashboard) | **BLOCKED** | No ESLint config exists in `dashboard/` (`.eslintrc*` / `eslint.config.*` absent); `next lint` prompts interactively instead of linting. |
| `npm run build` (dashboard, isolated copy under `%TEMP%\opencode\dashboard_build_test`) | **PASS** | exit code 0, `BUILD_ID=IErfAe38J8SKEkTKBqsyr`. Run on a copy so the production `.next` (`ModCfza9xSSJbo-BLaCZ9`) and the running dashboard were not disturbed. |

## 4. Dataset Registry inspection (read-only)

Command: `PYTHONPATH=<repo> python scripts/inspect_training_registry.py` →
`logs/registry_inspect_20261206.json`

- Status: **ok**; database: `data/training.duckdb` (the value of `NEXUS_TRAINING_DB` in `.env`);
  `dataset_registry` table exists.
- `training_dataset` holds **12** dataset ids; `dataset_registry` has **2** rows:
  - `ds_2873c9c9c4f6c5bdc68ca862` — 99,762 rows, `status=valid`, `approved_by=null`
  - `ds_d6e2b85575af7f37a90bf22e` — 99,762 rows, `status=valid`, `approved_by=null`
  - **No dataset in `training.duckdb` is approved.**
- `data/training_v3_ticks.duckdb` (read-only check) contains the approved dataset
  `ds_96988a771ed28e9e1a2d7a87` — `status=approved`,
  `approved_by=OWNER_DELEGATION:handbook_boot_20261129`,
  `approved_at=2026-11-30 02:07:45`.
- Script quirk: running it exactly as documented
  (`.venv\Scripts\python.exe scripts\inspect_training_registry.py`) fails with
  `ModuleNotFoundError: No module named 'shared'`; it requires `PYTHONPATH` set to the
  repo root.
- No dataset was created, approved, rebuilt, or deleted (read-only run).

## 5. Runtime checks (stack left as found)

- `.nexus-runtime/state.json`: `status=running`, `trading_mode=paper`.
- Redis `PING`: `True`. HTTP `/health`: ports 9000, 9003, 9004 all OK.
- The new endpoint `GET /api/ml/traders/datasets/approved`
  (`services/nexus_api/routers/ml.py:92`) returns **404** through both the gateway (9000)
  and nexus-ml (9003): the running services were started before the pull and still execute
  the pre-update code. Applying the pulled code to the running stack requires a service
  restart, which was **not** performed (no restart permission in this task).

## 6. Remaining issues

1. **Update regression (high):** `services/nexus_backtest/engine.py:349` imports the removed
   `RISK_PCT`; all 10 backtest tests fail until `engine.py` is migrated to
   `shared.runtime_settings` (the update shipped without touching it).
2. **New test defect:** `tests/test_r01_risk_caps.py` lacks `import pytest`.
3. **Behavior changes not reflected in tests:** decision sizing now uses
   `risk_per_trade_pct = 0.5` (was 1.0), and cross-asset history alignment changed —
   `tests/test_shared/test_decision_engine.py` and
   `tests/test_ml/test_phase1_leakage.py` still assert the old behavior.
4. **Environmental test failures:** 3 DuckDB tests cannot read production databases while
   `nexus-data` holds the write lock.
5. **No ESLint configuration** in `dashboard/` → lint step cannot run non-interactively.
6. **Running stack executes pre-pull code** (new endpoint 404) until services are restarted
   with owner permission.
7. **Registry script import quirk** (needs `PYTHONPATH`).

## 7. Local fixes made in this task

**None.** Per the task constraints this change set is report-only: no code fixes were mixed
with the report, no files were modified other than creating this document, `.env` was not
touched, no training was run, no trades were placed, and no dataset was registered or
approved.
