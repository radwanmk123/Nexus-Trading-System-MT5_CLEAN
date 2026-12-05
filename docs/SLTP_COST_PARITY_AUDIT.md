# SL/TP and Execution-Cost Parity Audit

**Date:** 2026-12-05  
**Branch:** `main`  
**Audited HEAD:** `deb6d8f44eb870ea57acbbad3e8d53413a9c69dc`  
**Scope:** XAUUSD-first review of live SL/TP, labels, dataset construction, backtests, broker specifications, and tests.  
**Status:** Audit evidence recorded; migration intentionally not applied because the current paths encode materially different cost and barrier semantics. No live settings or numeric defaults were changed.

## 1. Executive finding

Nexus does not yet have one effective SL/TP and execution-cost contract across live trading, labels, dataset generation, and backtesting. The implementations are not interchangeable: they differ in ATR geometry, session/volatility scaling, spread treatment, slippage, commission, and even pip-unit assumptions.

A mechanical replacement with one set of constants would silently change historical labels and backtest economics. The safe next step is to approve a canonical *definition and source of each input* while retaining a compatibility mode for historical datasets. Do not claim parity until the same input fixture produces matching effective levels and net costs in each applicable path.

## 2. Evidence by path

### 2.1 Live agent execution

Files:
- `services/nexus_agents/agents/trade_executor.py`
- `shared/sl_tp.py`
- `config/risk_rules.yaml`
- `shared/asset_specs.py`

Observed behavior:
- The agent obtains the live bid/ask and uses ask for BUY, bid for SELL before calling `compute_sltp()`.
- `compute_sltp()` applies session scaling and volatility-regime scaling.
- YAML `sl_atr_multiplier` is 0.75, but the calculator imposes an SL floor of 1.5 × current ATR. The effective stop is therefore not simply 0.75 × ATR.
- YAML minimum R:R is 1.5.
- XAUUSD YAML execution caps: max SL 300 pips, max TP1 500 pips, max TP2 900 pips. With XAUUSD pip size 0.01 these correspond to price distances of 3.00, 5.00, and 9.00 respectively.
- The XAUUSD built-in asset spec has pip size 0.01 and minimum ATR 3.0; `config/assets.yaml` may override built-in values and must be included in the final contract review.

### 2.2 Triple-barrier labels

File: `services/nexus_ml/labels.py`

Observed defaults:
- TP = 1.5 × ATR.
- SL = 1.0 × ATR.
- `cost` defaults to 0.0.
- Entry is modeled as `close + cost`, i.e. a long-only entry adjustment.
- Intrabar simultaneous TP/SL is resolved conservatively as SL by default.
- Timeout compares gross close-to-close movement with cost once.

This is not equivalent to live `compute_sltp()`: it does not currently consume session scaling, volatility-regime scaling, the 1.5 ATR SL floor, YAML max-distance caps, or the live minimum-R:R construction.

### 2.3 Dataset builder

File: `scripts/build_training_dataset.py`

Observed defaults and behavior:
- CLI default label mode is `future1`, not `triple_barrier`.
- Default horizon is the one-bar `live_history` contract unless explicitly overridden.
- CLI `--cost` defaults to 0.30 price units and is passed to the label function.
- In `future1`, labels are directional close-to-close outcomes after cost; they are not trade-outcome labels with SL/TP.
- `--with-spread` adds `spread_real` as a feature from `spread_by_minute`; this does not replace the separate `--cost` argument used for labeling.
- The dataset identity includes label mode, horizon, ATR multipliers, cost, and spread/economic flags. A changed policy must therefore create a new dataset identity/version; old datasets must not be relabeled silently.

### 2.4 Main backtest engine

File: `services/nexus_backtest/engine.py`

Observed defaults:
- Spread = 25 pips (0.25 price units at the file's hard-coded XAUUSD pip size 0.01).
- Slippage = 1 pip (0.01 price units).
- Commission = 0 by default.
- BUY entry adds spread + slippage; SELL entry subtracts slippage and pays spread at exit.
- SL/TP are fixed at 1.0 × ATR / 1.5 × ATR, not calculated through `shared/sl_tp.py`.
- Cost accounting reports spread + commission separately while net PnL derives from side-aware fill prices and commission. Any shared-cost extraction must preserve this accounting convention and avoid subtracting spread twice.

### 2.5 Strategy backtest

File: `scripts/backtest_strategy.py`

Observed behavior:
- Reads `config/broker_specs.json`; the captured XAUUSD record has point 0.01 and spread_points 7.
- Entry uses half spread (0.035 price units) plus 2 points of slippage (0.02 price units).
- Labels are generated with half spread only (0.035); the slippage assumption used by simulated fills is not passed into the label cost.
- The strategy simulation uses TP 1.5 × ATR and SL 1.0 × ATR.
- Its risk percentage default is 1%, which is distinct from the already-approved 0.5% runtime risk cap. This audit does not change that value; it must be reconciled before comparing risk-adjusted performance.

### 2.6 ML SL/TP backtester

File: `services/nexus_ml/traders/sl_tp_backtester.py`

Observed behavior:
- Constructor defaults include `spread_pips=1.5` and `pip_value=0.0001`.
- For XAUUSD, the shared asset spec pip size is 0.01, not 0.0001. The constructor's default distance conversion therefore needs explicit review when the caller does not override `pip_value`.
- USD PnL uses the asset spec's pip value per lot, but spread is subtracted in the backtester's pip domain. Do not assume this path is dimensionally consistent for XAUUSD without a focused regression test.

## 3. Material parity gaps

| Dimension | Live | Labels / dataset | Backtests |
|---|---|---|---|
| SL geometry | ATR floor + session/vol scaling + caps | 1.0 ATR default (Triple Barrier) or no SL/TP (future1) | fixed 1.0 ATR |
| TP geometry | tiered TP1/2/3 + minimum R:R + caps | 1.5 ATR default | generally fixed 1.5 ATR |
| Spread | current live bid/ask | cost scalar; optional spread feature is separate | 25 pips in main engine; broker half-spread in strategy test; 1.5 pips in ML SL/TP tester |
| Slippage | broker execution deviation / fill outcome | not represented in current label cost | 1 pip main engine; 2 points strategy test; absent in ML SL/TP tester |
| Commission | broker deal/account dependent | not explicit in label cost | zero default in main engine; not consistently modeled elsewhere |
| Symbol units | shared asset spec + broker quote | scalar price cost | hard-coded or constructor defaults in multiple paths |

## 4. Required implementation decisions (do not guess)

Before code migration, explicitly define:
1. Whether the canonical cost contract is based on observed per-bar spread, broker-spec fallback, or a conservative fixed scenario when historical spread is unavailable.
2. Whether the cost scalar means one-way entry cost, round-trip spread, or total round-trip cost including slippage and commission. The current paths use these concepts inconsistently.
3. How commission is normalized (per lot, per side, or round trip) and converted into price units per symbol.
4. Whether labels are intended to remain directional `future1` labels, or whether production model training should use a separate trade-outcome label contract. Do not conflate the two.
5. Whether the canonical SL/TP geometry should exactly mirror the live calculator (including its 1.5 ATR floor, regime/session factors, caps, and tiered targets) or retain a separately versioned research label geometry. Historical labels must remain reproducible.
6. Which XAUUSD point/pip/tick units are authoritative for each broker symbol alias and how captured broker metadata is refreshed.

## 5. Safe implementation sequence

1. Add a typed, versioned shared cost/geometry contract without changing defaults.
2. Add unit tests for price/pip/tick/commission conversions using the captured XAUUSD broker spec and at least one non-XAU symbol.
3. Add parity fixtures: identical symbol, side, entry, ATR, session, volatility regime, spread, slippage, commission, and lot must yield matching policy outputs.
4. Migrate consumers one at a time, preserving an explicit legacy mode for historical dataset/backtest reproduction.
5. Bump dataset policy/schema identity when label semantics change; never silently overwrite existing training data.
6. Run unit/integration tests and XAUUSD M5 replay/backtest comparison before considering rollout.

## 6. Explicit non-actions

- No SL/TP, R:R, spread, slippage, commission, risk percentage, or broker setting was changed.
- No service was restarted and no live order was sent.
- No pytest, training run, or backtest was executed in this audit session.
- The risk-budget migration remains partial; this document does not claim live/runtime verification.

## 7. Cost contract v1 added (2026-12-05)

The approved cost definition is now represented by `shared/execution_costs.py` and documented in `docs/EXECUTION_COST_CONTRACT_V1.md`. It requires explicit bid/mid price basis, entry/exit spread, adverse entry/exit slippage, round-trip commission per standard lot, lot size, currency agreement and separate provenance for each cost component. For bid candles it charges entry spread to BUY and exit spread to SELL; for mid candles it uses half of each spread. The helper rejects unsupported non-USD PnL currency because the current `AssetSpec.pip_value_per_lot` is USD-denominated.

Tests were added in `tests/test_risk/test_execution_costs.py`. The helper is not yet consumed by labels, dataset building, or either backtest engine. This is a contract foundation, **not end-to-end parity**. Existing numeric defaults and live behavior remain unchanged.
