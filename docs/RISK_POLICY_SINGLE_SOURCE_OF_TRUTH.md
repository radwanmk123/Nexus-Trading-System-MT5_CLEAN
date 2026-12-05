# Nexus Risk Policy — Single Source of Truth

**Status:** Policy approved; partial code migration committed; verification and remaining migration pending  
**Approved authority:** `shared/runtime_settings.py`  
**Branch:** `main`  
**Scope:** XAUUSD first; all symbols must use the same policy contract with symbol-specific cost/specification inputs where required.

## 1. Decision

The project adopts `shared/runtime_settings.py` as the canonical runtime authority for user-configurable risk limits. Its Redis key is `nexus:runtime:settings`. Services must not maintain independent, conflicting copies of mutable risk-budget values.

This approval establishes the configuration authority; it does not authorize increasing risk, changing broker execution parameters, or silently changing the current numeric limits.

## 2. Existing baseline observed on main

The current `shared/runtime_settings.py` defaults are:

| Setting | Current default | Current bound |
|---|---:|---:|
| Risk per trade | 0.5% | 0.1–0.5% |
| Daily loss limit | 2.0% | 0.1–3.0% |
| Weekly drawdown limit | 6.0% | 1.0–6.0% |
| Maximum open positions | 5 | 1–20 |
| Maximum daily trades | 5 | 1–100 |

These are observed repository defaults, not a new instruction to change a deployed Redis value. The current settings module falls back to process-local defaults when Redis cannot be read; this behavior must be reviewed before claiming a fail-safe central authority.

## 3. Conflicting sources that must be migrated

| Area | Current source / behavior | Required destination |
|---|---|---|
| Per-trade, daily, weekly risk budgets | `runtime_settings.py`, `risk_rules.yaml`, and hard-coded caps in `services/nexus_risk/rules_engine.py` | Canonical runtime settings plus non-bypassable validation bounds |
| Decision/backtest risk fraction | `services/nexus_decision/__init__.py` uses `NEXUS_DECISION_RISK_PCT` defaulting to 0.01 | Read canonical risk setting; remove independent 1% default |
| ML trading modes | `services/nexus_ml/traders/trading_mode.py` contains mode-specific 1% and 2% risk values and differing loss limits | Resolve from canonical policy; mode may not raise approved caps |
| SL/TP geometry | `config/risk_rules.yaml`, `shared/sl_tp.py`, risk-manager floor and ML label configurations | Add a versioned, centrally validated execution-risk contract; reconcile before changing behavior |
| Minimum R:R | YAML and execution validation paths | One canonical policy value, enforced consistently |
| Costs | Dataset labels, backtest, live labeling and broker specifications use different assumptions | Shared symbol-aware cost contract; no universal hard-coded XAUUSD cost |
| Lot caps / exposure / trade limits | YAML, runtime settings and service-specific logic | Explicit ownership and consistent read path |

## 4. Known mismatches requiring resolution

1. The ML decision path has a 1% default risk fraction, while the approved operational default is 0.5%.
2. ML trading modes contain 1% and 2% risk settings and daily/weekly limits that differ from the operational policy.
3. The live SL implementation applies an ATR floor of 1.5×ATR, while label and configuration paths contain 1.0×ATR or 0.75×ATR inputs. The effective stop must be calculated consistently, not inferred from a single multiplier.
4. TP multipliers and minimum R:R differ between label, mode, YAML and execution paths.
5. Cost assumptions differ between dataset construction, production labels, backtests and live execution.
6. `runtime_settings.py` currently covers the risk budget and trade-count/position caps, but does not own the complete SL/TP, minimum R:R, spread, slippage, or symbol-cost contract.

## 5. Required implementation sequence

1. Inventory every read/write path, environment override, YAML fallback, Redis key and hard-coded default affecting risk.
2. Define a typed, versioned risk-policy schema in the existing shared configuration layer. Keep the existing Nexus architecture; do not create a parallel risk service.
3. Move approved mutable values into the canonical runtime policy. Preserve hard safety bounds in validation code so a dashboard, agent, environment variable or Redis payload cannot loosen them.
4. Make risk manager, executor, decision, ML labels, dataset builder and backtest consume the same policy contract.
5. Make missing, malformed or stale policy data fail closed for new order admission. Do not silently treat a Redis outage as permission to trade using an unverified fallback.
6. Add parity tests asserting that live, labels, dataset and backtest derive the same effective SL/TP, risk budget and costs for identical inputs.
7. Run unit/integration tests, static checks and XAUUSD M5 parity/backtest validation before any live rollout.
8. Deploy only after a reviewed release; do not restart services or alter live broker settings as part of a repository-only change.

## 6. Guardrails

- No numeric risk limit is raised by this policy decision.
- No live SL/TP, lot sizing, broker, spread or slippage setting is changed by this document.
- Do not disable or bypass kill switches, circuit breakers, or risk gates.
- `NEXUS_CHAMPION_GATE` is a model-promotion control, not a risk-budget setting; it remains outside this migration unless separately audited.
- Historical datasets and model results calculated under different risk assumptions must not be represented as directly comparable.
- Any unresolved policy field remains explicitly pending; do not invent a value.

## 7. Acceptance criteria

The migration is complete only when:
- `runtime_settings` is the sole runtime authority for approved mutable risk policy values.
- No consumer has an independent, looser fallback or environment override.
- All consumers produce the same effective policy for the same symbol, account, session and market inputs.
- Redis/policy failure prevents new risk-increasing orders until a validated policy is available.
- Tests prove caps cannot be loosened and parity holds across live, ML, labels, dataset and backtest.
- A release report records exact commit, tests, residual risks and rollout status.

## 8. Implementation progress (2026-12-05)

The following changes have been committed to `main` after approval:

- `services/nexus_risk/rules_engine.py`: applies the canonical runtime per-trade risk budget in addition to daily and weekly limits.
- `services/nexus_decision/__init__.py`: removes the independent 1% / 20% environment defaults and reads risk-per-trade, daily-loss and open-position limits from the shared runtime cache.
- `services/nexus_ml/traders/trading_mode.py`: SCALPING and SWING risk budget, daily/weekly loss limits, daily trade cap and open-position cap now derive from the shared runtime cache; strategy-specific SL/TP and R:R values remain unchanged.
- `services/nexus_agents/agents/risk_manager.py`: refreshes the shared runtime settings and uses them for per-trade risk, daily/weekly loss, open positions and daily trade count.
- `tests/test_r01_risk_caps.py`: adds checks for runtime per-trade cap application and ML-mode policy consumption.

Commits:
- `c7d6635e2efcdaaef4b34fa7dcc5d13469c33f27`
- `a838c6926c1f8b7a4e1f39cab090bfa573f802db`
- `4e748f013a5b20547b164feff3460911b59c780c`
- `195edea755e1f61802f99fce9cd51110c0814d84`
- `6fa29c398944d0f7b026600e1817a51dd017f22d`

### Remaining work / limitations

- Decision and ML mode consumers use the process-local runtime cache. Their refresh lifecycle and behavior during Redis outage still need to be made explicit and tested.
- SL/TP geometry, minimum R:R, spread, slippage and symbol-aware costs have **not** been unified.
- YAML remains a source for non-budget risk controls and sizing factors.
- Backtest and dataset builder have not yet been migrated to the shared risk-policy contract.
- No local pytest, integration test, training, backtest, deployment, service restart or broker action has been performed in this session.

**Current implementation status:** Partial migration only. Do not mark the risk policy as fully unified or live-verified until all acceptance criteria in section 7 pass.


### SL/TP and cost parity audit (2026-12-05)

A source-level audit was committed as `docs/SLTP_COST_PARITY_AUDIT.md`. It records the observed differences across live execution, Triple Barrier labels, the default `future1` dataset path, the main backtest engine, the strategy backtest, and the ML SL/TP backtester. It also identifies the XAUUSD pip-unit review required in the ML SL/TP backtester.

This audit deliberately did **not** change code or numeric defaults: the current paths do not share the same definition of one-way versus round-trip cost, and they use materially different spread/slippage assumptions and barrier geometry. A mechanical unification would alter training labels and reported backtest economics without an approved cost/label definition. The next implementation gate is to define those semantics and preserve legacy dataset reproducibility before migrating consumers.

Audit commit: `f457b26fb56843eca8c4225c7d6a280b4d5ebb9f`.

### Approved execution-cost definition and v1 foundation (2026-12-05)

The owner approved a cost definition based on observed historical spread where available, adverse entry/exit slippage, and actual broker commission, normalized to symbol price units while preserving historical reproducibility. A versioned calculation foundation is committed in `shared/execution_costs.py`; its semantics and limitations are documented in `docs/EXECUTION_COST_CONTRACT_V1.md`. Separate component provenance is required, and no guessed numeric defaults are supplied.

This helper is not yet wired into Triple Barrier labels, dataset identity, or either backtest engine. The cost migration therefore remains pending; no existing live/backtest defaults were changed.
