# Nexus ML Repair Execution Report

**Repository:** radwanmk123/Nexus-Trading-System-MT5_CLEAN  
**Branch:** main  
**Baseline:** f25ab62c06554f36666943acef541ca2dbe4a50d  
**Current head before this report:** d4d5102155a1f4b94945846e197cc38ffa1b7ff8  
**Execution mode:** source changes through GitHub; no local project runtime was available.

## 1. Changes committed

Ten implementation/test commits were added to main. No branch was created.

| Area | Changes |
|---|---|
| Point-in-time cross-asset data | DXY/US10Y daily features are shifted by one completed observed session before intraday alignment. Rows without prior completed-session data remain unavailable instead of being fabricated. |
| Label cost semantics | future1 applies round-trip price cost symmetrically. Moves inside the cost-neutral band are marked -1 and excluded, rather than being mislabeled as DOWN. With zero cost, historical equality behavior remains unchanged. |
| Triple-barrier cost | Timeout compares gross price movement with cost once; it no longer double-counts cost after entry already includes it. Negative/non-finite costs are rejected. |
| Horizon metadata | horizon_bars stores the actual configured horizon, not a fixed one-bar value. |
| Split leakage | Dataset construction purges the final H labelled rows of Train and Validation before storing the split. Dataset Gate checks that Train/Val and Val/Test boundaries contain the required horizon gap. |
| Walk-forward models | LSTM training is now called with Train windows only and evaluated on the external Validation fold. LightGBM receives an outer Validation evaluation. |
| Model persistence | Walk-forward outputs are staged under challenger/; they no longer overwrite production model files. Auxiliary HMM/LSTM training also writes pending challenger artifacts rather than replacing live files without economic evaluation. |
| Champion selection | Trader training uses Validation metrics for the Champion Gate. Test is evaluated only after the gate decision and is reporting-only. Undefined profit factor remains None. |

## 2. Commits

1. 1ef1475 — lag cross-asset daily features to prevent same-session leakage.
2. fdded47 — align label costs and persist actual label horizon.
3. 154ba7b — stage walk-forward and auxiliary models as challengers; activate LSTM fold training and outer regime validation.
4. 2e0ed47 — purge label horizons at dataset split boundaries and enforce embargo in Dataset Gate.
5. eeb618a — correct the embargo dataset test row-count assertion.
6. fdef685 — update Dataset Gate test fixture to contain valid embargo gaps.
7. ce14759 — use Validation for Champion Gate and reserve Test for post-selection reporting.
8. c37fbcbb — clarify Validation and pending auxiliary promotion policy.
9. 010b527 — exclude cost-neutral future1 labels.
10. d4d5102 — document cost-adjusted direction and neutral-label handling.

## 3. Important compatibility consequence

Datasets built before the split-embargo change do not contain the required gap and will now be rejected by Dataset Gate. They must not be reused for new training. A new Dataset must be built, registered, reviewed, and explicitly approved after local tests pass.

Existing production models were not replaced. New WalkForward, HMM, and LSTM outputs are staged as challengers pending appropriate economic evaluation.

## 4. Risk contract — intentionally not changed

The static risk review identifies unresolved differences between risk controls and evaluation/label assumptions, including:

- 0.5% operational risk-per-trade cap versus 1% in some evaluation paths.
- Daily/weekly loss limits and their runtime/default sources.
- Live SL floor of at least 1.5×ATR versus 1.0×ATR in some label/backtest paths.
- TP and minimum risk/reward differences.
- Cost assumptions that differ by symbol and source.

No live risk percentage, risk rule, stop-loss, take-profit, or broker setting was changed. These values require one explicit approved risk/label contract before they can be safely unified. Until then, old backtest performance must not be treated as proof that the live risk contract has been validated.

## 5. Verification status

**Source changes:** committed; the latest branch head was re-read from GitHub.

**Tests:** new/updated tests were committed, but were not executed. The repository currently has no workflow files under .github/workflows/, and the Actions API returned zero workflow runs. Therefore there is no passing CI result to report.

Run locally from the project root after pulling main:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_ml/test_label_contract.py tests/test_ml/test_labels.py tests/test_ml/test_training_dataset.py tests/test_ml/test_p0_dataset_gate.py tests/test_ml/test_walkforward_unified.py -q
```

Do not rebuild the production training database, run training, or promote a challenger until these tests pass and a backup of the relevant DuckDB files has been made.

## 6. Not performed

- No local Pytest execution.
- No Dataset rebuild or registry insertion.
- No Dataset approval.
- No model training or backtest execution.
- No challenger promotion.
- No live service restart or broker connection.
- No modification to live risk settings or trading execution.

**Current conclusion:** important data-integrity and model-promotion safeguards have been committed to main; runtime verification and the unresolved risk-contract decision remain outstanding.
