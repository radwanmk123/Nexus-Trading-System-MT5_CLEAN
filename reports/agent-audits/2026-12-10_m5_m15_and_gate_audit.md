# M5/M15 structure test + signal-quality gate audit

- **Date:** 2026-12-10 (analysis run at 2026-12-09 20:45–21:15 UTC)
- **Scope:** (1) empirical test of "M5 entry + M15 confirmation"; (2) element-level audit of the
  0–100 signal-quality gate that blocks/allows entries.
- **Mode:** read-only. No file in `services/` was modified for this report, no service was
  started/stopped, no DB row was written, no model promoted, no Git operation.
- **Runtime state at analysis time:** the full stack was **already running** (ports 3100, 6379,
  9000–9008 listening) — the managed stack had been restarted by the owner. I did not touch it.
  Because `nexus-data` holds the DuckDB write lock, `data/nexus.duckdb` could not be opened
  directly; live facts were read from Redis and `GET /api/trades`, and the backtest used the
  unlocked `data/training_v3_ticks.duckdb` (read-only).

---

## Part 1 — Does "M5 entry + M15 confirmation" work?

### 1.1 What the code actually does today

| Item | Value | Evidence |
|---|---|---|
| Operational TF | M5 (dynamic selection) | `trading_mode.py:675-681` |
| Confirmation TFs for M5 | `["M15","H1","H4"]` | `_HTF_BY_OPERATIONAL["M5"]` |
| Agreement required | **1** by default | `runtime_settings.py:59`, `trading_mode.py:166` |
| "Trend" definition | EMA9 vs EMA50 + MACD histogram sign | `traders_api.py:1891-1899` |
| Label vocabulary conflict | gate uses `TRENDING_BULL/BEAR/HIGH_VOL`, stats use `TRENDING_UP/UNKNOWN` | see D2 below |

**So the production rule is not "M5 + M15".** It is "M5 + *any one* of M15/H1/H4".
A BUY passes with M15 = BEARISH as long as H4 = BULLISH. The dashboard screenshot
(`1 TF BULL, 1 TF BEAR`) is exactly this state.

### 1.2 Test design

- Data: approved dataset `ds_96988a771ed28e9e1a2d7a87`, 99,762 M5 bars,
  2025-06-29 20:00 → 2026-11-20 21:45 (broker timestamps).
- Signal: the live rule (EMA9/EMA50 + MACD histogram) computed on M5.
- Confirmation: the same rule on M15 / H1 / H4 resampled from M5, **shifted one higher-TF bar**
  so only closed bars are visible (no look-ahead).
- Entry: next M5 open. Exit: next open after H bars. Cost: 0.28 USD/oz round trip
  (live measured spread) unless stated.
- No overlapping-fill modelling, no swap, no broker slippage → the numbers are an **upper bound**.

### 1.3 Result — PF by variant and horizon (cost 0.50 USD/oz)

| Variant | H=1h | H=3h | H=6h | H=12h |
|---|---|---|---|---|
| no filter | 0.933 | 1.006 | 1.029 | 1.117 |
| any 1 of 3 (**LIVE**) | 0.933 | 1.038 | 1.097 | 1.249 |
| M15 only | 0.917 | 1.087 | 1.139 | 1.281 |
| M15+H1 | 0.956 | 1.216 | **1.327** | **1.521** |
| M15+H1+H4 | 1.080 | 1.318 | 1.389 | 1.482 |

Average P&L per trade at H=6h: 0.35 (no filter) → 1.14 (live rule) → 1.62 (M15) → 3.52 (M15+H1)
→ 4.30 (M15+H1+H4) USD/oz.

### 1.4 Stability checks

- **By year (H=6h, cost 0.50):** M15+H1 PF 1.235 (2025) / 1.357 (2026);
  M15+H1+H4 PF 1.173 / 1.457. Not a single-regime artifact.
- **By side (H=6h):** M15+H1 BUY PF 1.430, SELL 1.254 → not just long-side drift.
- **Day-block bootstrap** (resamples whole UTC days, because overlapping trades are not
  independent), H=6h:

| Variant | days | mean/day USD | 95 % CI (cost 0.50) | CI (cost 1.00) |
|---|---|---|---|---|
| M15 only | 427 | 92.17 | [−30.07, 220.85] | includes 0 |
| **M15+H1** | 370 | 96.01 | **[11.04, 179.06]** | [0.66, 170.60] |
| M15+H1+H4 | 203 | 100.54 | [−15.06, 215.01] | includes 0 |

### 1.5 Cost sensitivity (H=6h)

| Variant | PF @0.28 | @0.50 | @1.00 | @2.00 | @3.80 |
|---|---|---|---|---|---|
| M15 only | 1.160 | 1.139 | 1.094 | 1.010 | 0.875 |
| M15+H1 | 1.351 | 1.327 | 1.274 | 1.175 | 1.018 |
| M15+H1+H4 | 1.412 | 1.389 | 1.337 | 1.238 | 1.079 |

### 1.6 Verdict on the structural idea

1. **Directionally correct and the first stable result in this whole investigation.**
   Every added higher-TF agreement improves PF at every horizon, both years, both sides.
2. **But it is not a scalp.** At 5 min–1 h holds every variant is at or below break-even.
   The edge only exists if the position is held **hours** (best at 6–12 h).
   The 23 real paper trades were held a median **20 minutes** — i.e. exactly the horizon
   where this test says there is no edge.
3. **Not proven for live P&L yet.** Only `M15+H1` at H=6h clears a day-block 95 % CI at 0.50
   USD cost, and it barely survives 1.00 USD. The measured median slippage from the 23 live
   fills (−3.52 USD/oz on entries) would erase it. That slippage figure is from 23 samples and
   must be re-measured before it is treated as the true cost.
4. **Interpretation for the live system:** the current rule (any 1 of 3) is the weakest
   reasonable version: its PF is 1.10, essentially the same as no filter (1.03).
   Tightening to M15 **and** H1 is what turns 1.03 into 1.33.

---

## Part 2 — Why is the "threshold" weak? Element audit of `_compute_signal_quality`

### 2.1 Live replay of the exact scoring code

Snapshot 2026-12-09 ~20:52 UTC, values taken from Redis
(`nexus:features:XAUUSD:{M5,M15,H1,H4}`, `nexus:trade_memory:thresholds`,
`nexus:regime:current`), arithmetic reproduced line-for-line from `traders_api.py:2871-3060`:

| Element | Max | BUY | SELL | Awarded when evidence is absent |
|---|---|---|---|---|
| spread ≤ 1.5×avg | 15 | 15 | 15 | normal spread = 15 (a *cost check*, not a signal) |
| HTF confluence | 20 | 13 (2/3) | **0 (0/3)** | 0 — the only real evidence element |
| no news pause | 15 | 15 | 15 | **always 15** — the key has never existed |
| entry timing ≤1.5 ATR | 15 | 15 | 15 | 15 for "not late", 8 when ATR missing |
| regime WR | 10 | 10 | 10 | 10 when regime key missing **or** when WR ≥0.45 |
| hour WR | 10 | 10 | 10 | **10 for any hour with no data (20 of 24 hours)** |
| HMM confidence | 10 | 10 | 10 | 10 because HMM posteriors are one-hot (confidence = 1.0) |
| macro GenAI bias | 5 | 5 | 5 | **5** — brief generation failed → NEUTRAL → "aligns" |
| **Total** | **100** | **93** | **80** | **65 with zero directional evidence** |

Threshold from `trade_memory` = **60** (overall WR 52.17 % → branch 60).

**A SELL against all three higher timeframes scores 80/100 and passes.**
With the deployed rule-based fallback (HMM off, macro brief failing) it still scores **65**.
The threshold sits 5 points below the "no evidence" floor.

### 2.2 Specific element defects (each verified)

**D1 — Unknown hour is scored as good** (`traders_api.py:2995-2997`)
`this_hour_wr = hour_wr.get(hour_key, 0.5)` → 0.5 → 10 pts. Only H10–H13 and H16–H23 have any
data; 20 of 24 hours therefore receive the maximum. `bad_hours` is built from buckets with
n ≥ 3 (`H13`, 0/3). The gate blacklists 13:00 UTC on 3 trades and rewards every untested hour.

**D2 — Regime-WR element cannot match its own statistics** (`traders_api.py:2971-2986` vs
`trade_memory.py:429-434`)
- Gate key: `regime_info["regime"]` ∈ `TRENDING_BULL | TRENDING_BEAR | RANGING | HIGH_VOL`
  (`traders_api.py:2810-2816`).
- Stats keys: `TRENDING_UP | RANGING | UNKNOWN` (`trade_memory.py:430`, normalised event labels).
- Only `RANGING` overlaps. A TRENDING_BULL regime can never match → `reg_wr = -1` → free 10.
- Additional bug: for `n < 8` the stats store `0.0` (not −1), and the gate tests `reg_wr < 0`,
  so a regime with *no data* is scored **WR 0 % → 0 pts**, while a regime with a *missing key*
  is scored **10 pts**. Same situation, opposite verdict.
- Live proof: `regime_min_wr = {TRENDING_UP: 0.0, RANGING: 0.533, UNKNOWN: 0.0}`;
  switching the regime label to TRENDING_UP drops the element from 10 to 0 without any new
  market information.

**D3 — News filter is permanently free** (15 pts)
`nexus:news:pause_until` does not exist (`EXISTS 0`, TTL −2) and the economic-calendar service
is not in `run.py::SERVICE_REGISTRY` (AGENTS.md). The "no news pause" bonus is therefore
unconditional. Any Redis error also fails open (`except: news_ok = True`, line 2940).

**D4 — Macro bias scores 5 for a failed GenAI brief**
`nexus:genai:daily_bias = {"bias":"NEUTRAL","summary":"Brief generation failed — using fallback…"}`.
NEUTRAL satisfies `bias_match` in both directions → 5 pts.

**D5 — HMM confidence is a constant 10**
`nexus:regime:current` → `hmm_confidence: 1.0`, `hmm_state_probs` one-hot
`{RANGING: 1.0, others: 0.0}`. `predict_regime` returns `posteriors.max()`
(`hmm_regime.py:248-250`), and the current model saturates. The gate cannot distinguish
"confident regime" from "degenerate posterior".

**D6 — Missing higher-TF data is indistinguishable from disagreement**
`_get_htf_trends` writes `NEUTRAL` when the Redis key is absent (`traders_api.py:1900-1901`).
A data outage therefore looks like a market opinion, and the HTF element (the only real
evidence) silently drops to 0 instead of blocking on "no data".

**D7 — The whole gate fails open** (`traders_api.py:1407-1429`)
`except: logger.debug("Signal quality gate failed (non-fatal)")` → if the scorer raises
(bad feature dict, Redis hiccup, stats parse error) the trade proceeds with **no** quality
check. Fail-closed is the documented policy everywhere else (dataset gate, spread filter).

**D8 — Hour of day is inconsistent between the two stores**
- `trades.opened_at/closed_at` for the journal-built rows hold **broker wall time (UTC+3)** in a
  naive `TIMESTAMP` column. Verified: memory `closed_at` = DB `closed_at` − 3.00 h for 19 of 23
  rows (e.g. 46546484: DB 16:05:21, memory 13:05:21).
- `trade_memory` stamps `_hour_bucket`/`closed_at` from `datetime.now(timezone.utc)` at
  **ingestion** (`trade_memory.py:165,186,188`) — true UTC, but not the trade's own close time.
- Consequence: the dashboard's "Horas UTC" and any hour analysis over `trades` are +3 h off;
  the gate's hour stats are UTC but based on ingestion time.
- 3 of 23 memory rows have an empty `_hour_bucket` (source `historical`) and land in `UNKNOWN`.

**D9 — Win/loss is defined on pips, statistics are in pips**
`record_trade` sets `is_win = pnl_pips > 0` (`trade_memory.py:187`) and `by_hour/by_regime`
aggregate `pnl_pips` under the key `avg_pnl` (`trade_memory.py:258`). This is why
`by_hour.H11.avg_pnl = 1042.67` and `by_regime.TRENDING_UP.avg_pnl = 350.43` — pip values
displayed as if they were USD. No sign disagreement exists in the current 23 rows, so the WR
itself is not corrupted today, but the displayed "avg_pnl" is.

**D10 — The payload TTL makes "no data" look like "blocked"**
`GET /api/intelligence/quality` at 20:5x UTC returned
`{"score":0,"threshold":60,"passes":false,"breakdown":{},"computed_at":null}`
because `nexus:signal:quality:last` had expired (TTL 120 s). The panel then renders
`✗ BLOQUEADA` with every filter at `0/N`, which is indistinguishable from a genuine block.

### 2.3 Answer to "is one element to blame?"

No single element — but three are structurally broken and they are the ones that create the
65-point floor:

| Rank | Element | Free points | Nature |
|---|---|---|---|
| 1 | news (D3) | 15 | never fed; fail-open |
| 2 | hour (D1) | 10 | unknown = good |
| 3 | regime WR (D2) | 10 | vocabulary mismatch + 0.0 vs −1 |
| 4 | HMM (D5) | 10 | one-hot posterior |
| 5 | timing (partial) | 8–15 | "not late" is the normal state |
| 6 | macro (D4) | 5 | failed brief = NEUTRAL = pass |

Only **HTF (20)** measures the trade thesis. Everything else measures "nothing is obviously
wrong". So the gate is not a threshold problem that a higher number would fix: raising it to 70
would still be satisfied by padding, while blocking genuine setups whose HMM happens to be
below 0.65.

---

## Part 3 — Ordered, minimal changes (proposed, not applied)

1. **MTF: require the operational child TF plus one more.**
   `mtf_confirm_signal` gains `required_tf` (the first confirmation TF = M15 for M5) and
   `min_mtf_agreement` default 2. Effect on the test above: PF 1.03 → 1.33 at 6 h.
   Files: `trading_mode.py:424-461`, `shared/runtime_settings.py:59`.
2. **Quality gate: re-weight so evidence dominates and "unknown" scores 0.**
   spread 10, HTF 30, HMM 10, regime 10, hour 10, news 10, timing 10, macro 10; unknown/absent
   input → 0; hard-zero if the M15 trend contradicts the direction. Threshold stays 60, but the
   no-evidence floor becomes 0 instead of 65. File: `traders_api.py:2871-3060`.
3. **Fix D2 explicitly:** normalise the gate's regime label through the same map used by
   `trade_memory` (`TRENDING_BULL/BEAR → TRENDING_UP/DOWN`), and use `-1` (not `0.0`) for
   `n < 8` in `trade_memory.py:434`, so "no data" is one state, not two.
4. **Make the gate fail closed** (D7): an exception must skip the signal, not the check.
5. **Feed or remove the news element** (D3): either wire the calendar service or delete the
   15 points; a permanently-free 15 is worse than no element at all.
6. **Recompute the HMM or drop its points** (D5): a posterior of exactly 1.0 carries no
   information; use entropy or require the top-2 gap.
7. **Fix the `trades` timezone** (D8): store UTC in `opened_at/closed_at` (or make the columns
   `TIMESTAMP WITH TIME ZONE`), and derive `_hour_bucket` from the trade's real close time.
8. **Move the holding horizon.** The evidence says the edge is at 6–12 h, not 20 min.
   Any change to SL/TP/holding is a trading-behaviour change and needs a separate decision.

---

## Part 4 — Safety / authorization

- No `services/` file was edited by this audit.
- No service was started, stopped or restarted (the stack was already running; it was left alone).
- No DuckDB write, no registry change, no model promotion, no `.env` change, no Git operation.
- `NEXUS_TRADING_MODE` remains `paper`; `NEXUS_AUTONOMOUS_ML=false`.
- The earlier journal repair written in this session
  (`services/nexus_data/execution_journal.py::resolve_trade_times`,
  `duckdb_store.get_position_deal_times`, `nexus_data/main.py` consumer, 10 passing tests,
  `scripts/repair_trade_times_from_journal.py` dry-run) is still **unapplied** to the live DB:
  the running service has not reloaded the code and `--apply` was never executed.

---

## Part 5 — Addendum (2026-12-09 21:35–21:50 UTC): RANGING vs uptrend, threshold 100, "Order failed"

Read-only follow-up. Two hypotheses supplied by the owner were checked against live state;
one was **confirmed with a different mechanism** and one was **refuted**.

### 5.1 Confirmed: the rule classifier said TRENDING; the HMM overrode it to RANGING

Live `nexus:regime:current` (updated_at `2026-12-09T21:38:27Z`):

```json
{"regime":"RANGING","rule_regime":"TRENDING","hmm_regime":"RANGING",
 "hmm_confidence":1.0,"hmm_state_probs":{"RANGING":1.0,"TRENDING_DOWN":0.0,
 "HIGH_VOLATILITY":0.0,"TRENDING_UP":0.0},"source":"hmm"}
```

So `_classify_regime` (`regime_analyst.py:184-298`) was **correct** — it produced TRENDING.
The label was then replaced by `invoke()` lines 101-113:

```python
if hmm_result.get("hmm_regime") and hmm_result["hmm_regime"] != "UNKNOWN":
    hmm_mapped = self._map_hmm_to_rule_regime(hmm_result["hmm_regime"])
    if hmm_mapped != effective_regime and hmm_result["hmm_confidence"] > _HMM_CONFIDENCE_OVERRIDE:
        effective_regime = hmm_mapped
```

`_HMM_CONFIDENCE_OVERRIDE = 0.7` (`:33`) and the HMM posterior is **exactly one-hot**, so the
condition is always true and the HMM wins every cycle. This is D5 from Part 2, now with the
direction proven: *the rule engine is not lagging; its correct answer is being discarded.*

Live M5 features behind that decision (`nexus:features:XAUUSD:M5`, 21:35:56Z) and the exact
rule arithmetic:

| input | value | points |
|---|---|---|
| adx | 31.02 (≥25) | +20 |
| bb_bandwidth | 3.2208 (> 0.04) | +15 |
| trend_score / trend_direction | 35.85 / UPTREND | 0 (not >50, not <20) |
| DI spread (\|31.14−16.25\|) | 14.89 | 0 |
| rsi | 64.80 | 0 |
| vol_regime | HIGH | +5 |
| **score** | **40** → `>= 15` | **TRENDING**, strength 90 |

`nexus:trade_memory`-independent confirmation: `get_regime_policy("RANGING")` then returns
`mean_reversion_only=True`, which is why the log prints `MEAN_REVERSION_SHORT` while EMA9 >
EMA21 > EMA50 > EMA200, RSI 68 and `bb_pct_b` 1.02 — i.e. the system fades a trend it has itself
measured as BULLISH(4) in the arbitrator.

### 5.2 Refuted: `min_conviction: 100` does **not** come from `session_governor`

`_get_session_config` (`session_governor.py:231-249`) uses `min_conviction: 100` **only** in the
`dict.get(key, {...})` fallback, i.e. when the session key is absent from
`config/sessions.yaml`. The key was present: the log line says `Session: SYDNEY | Mode:
conservative`, and `sessions.yaml:7-15` defines `sydney` with `min_conviction: 55`. The fallback
never fired.

The 100 comes from `arbitrator.py:92-97` + `:368`:

```python
_inst_conv_adjustment  = int(inst_data["perm_entropy"]["conviction_adjustment"])   # +25
if h_regime == "NOISY": _inst_conv_adjustment += 15                               # +15
...
_effective_threshold = min(100, _ACTIONABLE_CONVICTION + _inst_conv_adjustment)   # min(100, 70+40)
```

Live institutional payload at the same instant:

```json
{"hurst":{"H":0.573,"regime":"NOISY","conviction_adjustment":15},
 "perm_entropy":{"permutation_entropy":0.871,"conviction_adjustment":25},
 "operability_score":26.25,"recommendation":"WAIT",
 "ergodic_kelly":{"kelly_final":0.0},
 "temporal_growth":{"temporal_growth_g":null,"action":"INSUFFICIENT_DATA"}}
```

`70 + 25 + 15 = 110 → min(100, …) = 100`, and conviction is capped at 100 (`:308`), so the gate is
satisfiable **only at a perfect 100**. The 21:11:50 log is the exact case: *"Conviction 90 below
effective threshold 100 (base=70 + institutional adj=+40) … Downgraded to WATCH"*. At 21:19 the
same signal reached 100 after the `MTF +10` bonus and passed — a single point decides it.

Note the self-contradiction: the same institutional block that raises the bar to 100 reports
`operability_score 26/100 → WAIT`, `kelly_final 0.0` and `INSUFFICIENT_DATA`. It says "no edge"
and simultaneously makes every non-perfect signal untradeable.

### 5.3 Root cause of "Order failed" — the risk session gate, plus a restart window

All six failures were recovered from `stream:agent:analysis` (the A9 message metadata keeps the
full order). Example (20:53:53Z):

```
BUY market  entry 3839.61  sl 3836.61  tp1 3844.61  tp2 3848.61  tp3 3853.11
size 0.07  atr 7.49  spread 0.28  session NEW_YORK
```

SL distance = 3.00 and TP1 distance = 5.00 (both exactly at the `max_sl_pips: 300` /
`max_tp1_pips: 500` caps in `config/risk_rules.yaml:40-41`), so R:R = 1.667 ≥ 1.5 —
`MIN_RR_REJECTED` is **not** the cause.

Replaying the executor's own precheck (`POST :9006/api/risk/evaluate` with `precheck:true`, which
is side-effect-free per `nexus_risk/main.py:1129`) returns:

```
decision: REJECT
session_gate: Session OFF_HOURS not in allowed set ['LONDON','NEW_YORK','OVERLAP']
```

`ALLOWED_SESSIONS` defaults to `LONDON,NEW_YORK,OVERLAP` (`nexus_risk/main.py:153-157`) and the
check uses the **server clock** (`:898-915`). `shared/sessions.detect_session` returns OFF_HOURS
for UTC hour 21 (`sessions.py:38-48`: no branch covers 21:00–22:00), while
`session_governor._detect_session` returns **SYDNEY** for hour ≥ 21 (`:226`). The two services
therefore disagree for exactly one hour a day, and the trade is guaranteed to be rejected there.

Timeline (UTC):

| time | verdict | outcome |
|---|---|---|
| 20:53:53 | BUY 0.07, NEW_YORK | Order failed — managed restart in progress (dashboard PID started 22:57:19 local) |
| 20:57:40 | BUY 0.07, NEW_YORK | Order failed — same restart window |
| 21:11:50 | BUY 90 | WATCH — threshold 100 (institutional +40) |
| 21:12:17 | BUY 0.04, SYDNEY | Order failed — `session_gate` OFF_HOURS |
| 21:20:13 | BUY 0.04, SYDNEY | Order failed — `session_gate` OFF_HOURS |
| 21:35:27 | BUY 0.04, SYDNEY | Order failed — `session_gate` OFF_HOURS |
| 21:43:26 | BUY 0.04, SYDNEY | Order failed — `session_gate` OFF_HOURS |

Executor health at 21:45:49Z: `broker_connected=true`, `paper_demo_allowed=true`,
`auto_trade_enabled=true`, `kill_switch=false`; `system:kill_switch` and `system:auto_trade` are
absent in Redis; `nexus:recent_orders:*` is empty. Dedup, kill switch, auto-trade and the PAPER
interlock are therefore **ruled out**.

### 5.4 New defects (continuing the D-list)

- **D11 — HMM override is unconditional in practice.** One-hot posterior 1.0 > 0.7 always
  replaces a correct rule regime; `nexus:regime:current` proves `rule_regime=TRENDING` →
  `regime=RANGING`. Fix shape: require a non-degenerate posterior (`top1 − top2 ≥ 0.25`) and two
  consecutive agreeing reads before overriding; keep `source` for audit.
- **D12 — `bb_bandwidth` unit mismatch is real.** The classifier documents a ratio (0.01–0.05)
  but live features emit a percentage (3.22). Consequences: `bb_bw < 0.015` (squeeze) is never
  true → `BREAKOUT` is unreachable (`regime_analyst.py:271-276`), and `bb_bw > 0.04` is always
  true → a permanent +15 "trending" bonus.
- **D13 — institutional adjustment makes the conviction gate unreachable.** `+15` (NOISY Hurst)
  `+25` (perm entropy) is added on top of base 70 and clamped at 100, while conviction is clamped
  at 100 too. Any signal below a perfect score is downgraded to WATCH.
- **D14 — two session detectors disagree at 21:00–22:00 UTC** (`SYDNEY` vs `OFF_HOURS`), and the
  risk gate allows only LONDON/NEW_YORK/OVERLAP, so every Tokyo/Sydney signal is a guaranteed
  reject while the dashboard shows those sessions as tradeable (`sydney: max_trades 5,
  size_multiplier 0.9, min_conviction 55`).
- **D15 — `Order failed` hides the reason.** `trade_executor.py:202` publishes
  `f"Order {order['status']}: …"` and drops `broker_response`/`status`; the executor's own
  `executor.rest.*` warnings go to stdout that is not persisted to `logs/` (the newest service log
  is dated 2026-12-08). There is no post-mortem trail for a rejected order.
- **D16 — conviction units are mixed.** Agent state uses 0–100; the order payload divides by 100
  (`trade_executor.py:140`) and the risk schema rejects >1.0 (`proposal.conviction le=1.0`), while
  `trade_meta` stores `conviction: 1.0`. Any new consumer of that field will misread it.
- **D17 — unverified dataset identity on the ML page.** The dashboard shows
  `ds_72f6a5c2…` / 46,177 rows as "current (latest approved)", which does not match the
  `ds_96988a771ed28e9e1a2d7a87` / 99,762-row dataset this analysis used. Not asserted — needs a
  registry read when the DB is unlocked.

### 5.5 Proposed P0/P1 (not applied — each P0 changes trading behaviour)

**P0-1 Session single source of truth (no risk loosening).** `SessionGovernor` imports
`detect_session` from `shared/sessions.py` instead of its own table; state carries
`session_tradeable`; `arbitrator`/`A9` emit `WATCH (SESSION_BLOCKED)` instead of a BUY that the
risk gate will reject. Tests: hour 21 → OFF_HOURS in both; no order in OFF_HOURS/TOKYO/SYDNEY;
order still allowed in LONDON/NEW_YORK/OVERLAP.

**P0-2 HMM override guard.** Override only if `confidence ≥ 0.7` **and** `top1 − top2 ≥ 0.25`
**and** the same label was returned on the previous update. Unit tests with synthetic posteriors
`{1.0,0,0,0}` (must not override), `{0.55,0.30,…}` (must not), `{0.80,0.05,…}` twice (must).

**P0-3 Reachable institutional gate.** Replace "raise the threshold to 100" with an explicit
conviction penalty plus `min(95, base + adj)`, and record `institutional_veto` with its reason.
Test matrix: conviction 70/80/90/100 × adj 0/15/25/40.

**P0-4 Rejection transparency.** A9 message includes `status` + `error`; executor persists
`nexus:executor:last_rejection` (TTL 3600) and echoes it in `OrderResponseModel`. Test: forced
`session_gate` reject → message contains `session_gate` and `OFF_HOURS`.

**P1-1** Normalise `bb_bandwidth` (`if bb_bw > 1: bb_bw /= 100`) and add a BREAKOUT-reachability
test. **P1-2** Decide whether `ALLOWED_SESSIONS` or the governor is authoritative (adding
SYDNEY/TOKYO would loosen risk and needs an explicit owner decision). **P1-3** Verify the empty
`state` sent by `_risk_approve_order` (`nexus_executor/main.py:630`) is harmless for
state-dependent rules. **P1-4** Real-cost dataset rebuild (Part 3, item 8).

---

## Part 6 — Applied fixes (2026-12-10 01:00–01:20 UTC, owner approved "موافق")

Scope: the four P0 items plus P1-1, in-repo only. **Not applied / not done:** no service was
started, stopped or restarted; no order was sent; no DB row, registry entry or model artifact was
written; no Git operation; PAPER/SHADOW governance untouched. The running stack still executes the
**old** code until the owner restarts `nexus-agents` and `nexus-risk`.

### 6.1 What changed

| ID | File(s) | Change |
|---|---|---|
| P0-1 | `shared/sessions.py` | New single source of truth: `TRADEABLE_SESSIONS`, `ALLOW_OFF_HOURS`, `is_session_tradeable()`. |
| P0-1b | `shared/sessions.py` | `detect_session(hour, weekday)` applies the weekly closure first (`is_market_closed()`): Fri ≥ 21:00, Sat, Sun < 22:00 UTC → OFF_HOURS. `detect_session(hour)` keeps the old hour-only behaviour, so existing callers/tests are unaffected. |
| P0-1 | `services/nexus_risk/main.py` | `ALLOWED_SESSIONS` now aliases `TRADEABLE_SESSIONS`; gate calls `is_session_tradeable()` (still server-clock based, still fail-closed, not loosened). |
| P0-1 | `agents/session_governor.py` | `invoke()` now takes the canonical session unconditionally (the old code deferred to it only when it was **not** OFF_HOURS — the exact bug); publishes `session_tradeable`; wind-down/monitor/pair-ineligible also set it false; `_determine_session` kept but documented as advisory. |
| P0-1 | `agents/state.py` | `session_tradeable` added to both `AgentState` and `AgentStateModel`. **Required**: `StateGraph(AgentState)` silently drops undeclared keys between nodes (verified with a probe). |
| P0-1 | `agents/arbitrator.py` | BUY/SELL downgraded to `WATCH` with the session reason before the risk call. |
| P0-1 | `agents/trade_executor.py` | `SESSION_BLOCKED` short-circuit with reason, before any order is built. |
| P0-2 | `agents/regime_analyst.py` | `hmm_override_allowed()` + `note_hmm_label()`: override requires `0.7 ≤ confidence < 0.999`, `top1−top2 ≥ 0.25`, and the same label on 2 consecutive cycles. `nexus:regime:current` now carries `hmm_override {allowed, reason, confirmed, updates_seen, rule_regime, applied}`. |
| P0-3 | `agents/arbitrator.py` | `apply_institutional_adjustment()`: the entropy/Hurst adjustment is now a **conviction penalty capped at 15**, threshold stays at base 70 (hard cap 95). Favourable adjustments never inflate conviction. Reasoning string and LLM prompt updated to match. |
| P0-4 | `agents/trade_executor.py` | `_note_rejection()` writes `nexus:executor:last_rejection` (TTL 3600, symbol/side/status/error/cycle/timestamp); A9 message and published text now include `— <status>: <reason>`; `order["reject_reason"] / ["reject_status"]` preserved. |
| P1-1 | `agents/regime_analyst.py` | `normalise_bb_bandwidth()`: recomputes `(upper−lower)/mid` from the bands when present, else divides a >1 value by 100. Applied in both classifier paths. |

New env knobs (all defaulted to the values above): `NEXUS_ALLOWED_SESSIONS`,
`NEXUS_ALLOW_OFF_HOURS`, `NEXUS_MAX_INST_CONV_ADJUSTMENT`, `NEXUS_MAX_EFFECTIVE_THRESHOLD`,
`NEXUS_HMM_MAX_CONFIDENCE`, `NEXUS_HMM_MIN_MARGIN`, `NEXUS_HMM_CONFIRM_UPDATES`.

### 6.2 Verification actually executed

- `python -m py_compile` on all eight modified modules + `shared/regime_guard.py` + the new test
  file → OK.
- New file `tests/test_agents/test_p0_governance_fixes.py`: **27 passed**.
  Includes: hour-by-hour governor/risk agreement; `sessions.yaml` never falling back to
  `min_conviction=100`; weekend closure (Sat 12:00 was OVERLAP, now OFF_HOURS; Fri 20:00 still
  NEW_YORK; Sun 22:00 reopens); HMM blocked for `{1.0,0,0,0}`, `margin 0.15`, `conf 0.6`,
  `UNKNOWN`, empty posterior; allowed for `0.82/0.12/0.06`; two-cycle confirmation; `90→75` under
  `+40`; `100→85 ≥ 70`; `72→57 < 70`; negative adjustment ignored; threshold hard cap;
  percentage→ratio normalisation; BREAKOUT reachable from a 0.8 % band; LangGraph round-trip
  keeping `session_tradeable=False`; `combine_regime` keeps the rule on a saturated posterior,
  applies an informative one, and requires confirmation; and a source-level guard that
  `traders_api` imports the shared guard instead of keeping its own 0.65 threshold.
- `pytest tests/test_agents tests/test_risk tests/test_shared tests/test_api tests/test_executor_risk_precheck.py tests/test_ml -q`
  → **464 passed, 2 failed**.
  Both failures are **pre-existing and unrelated** (no file they touch is modified — `git status`
  lists only the seven modules below):
  1. `tests/test_shared/test_decision_engine.py::test_pass_produces_sized_buy` expects `lot = 1.0`
     ("$100 risk") while `config/risk_rules.yaml:8` sets `max_risk_per_trade_pct: 0.5`, so
     `decide()` correctly sizes `lot = 0.5` (risk $50). Stale assertion.
  2. `tests/test_ml/test_phase1_leakage.py::TestCrossAssetHistory::test_alignment_is_backward_only`
     expects `100.0`, gets `101.0` — a cross-asset alignment index assertion in the ML dataset
     builder, untouched by this work.
- Live-value replay of the classifier (same 21:35:56Z snapshot): **TRENDING, score 25, strength 75,
  bb ratio 0.0322** (previously score 40 because 3.2208 was read as "wide bands"). One-hot
  posterior → `(False, 'saturated_posterior:1.000')`; a realistic posterior `0.72/0.18/0.06/0.04`
  → `(True, 'ok')`.

### 6.3 Honest limits of these fixes

- They **remove three artificial blocks** (HMM hijack, unreachable threshold, duplicate session
  tables). They do **not** create an edge: the approved out-of-sample test split still shows
  WR 0.51 / PF 1.04, below the PF ≥ 1.25 bar, and the 6-hour M15+H1 structure (PF 1.35) has not
  been reproduced on a fresh dataset built with measured spread.
- The `hmm_override` metadata proves the block is active; it does **not** repair the HMM. A model
  that always answers `RANGING=1.0` remains trained on bad input and should be retrained or
  disabled once the feature contract is fixed.
- `session_tradeable` is `False` by default in `AgentStateModel`. Any future graph entry point that
  skips `session_check` will (correctly) refuse to trade, but that must be kept in mind.
- `_note_rejection` only records agent-side knowledge. The executor's own REST rejections still go
  to unpersisted stdout; P0-4's second half (executor-side persistence + `OrderResponseModel`
  echo) is **not** implemented.
- `NEXUS_ALLOW_OFF_HOURS` / `NEXUS_ALLOWED_SESSIONS` still work as before; nothing in `.env`
  was read or modified by this work.

### 6.4 A config contradiction the owner must resolve

`config/sessions.yaml:57-65` defines `off_hours` (21:00–22:00 UTC) as **tradeable**:
`mode: opportunistic`, `pairs: [XAUUSD]`, `max_trades: 5`, `size_multiplier: 0.8`,
`min_conviction: 55`. But `.env` sets `NEXUS_ALLOW_OFF_HOURS=false` ("false = no trades outside
core sessions"), `shared/sessions` labels that hour OFF_HOURS, and the risk gate rejects it.

The applied P0-1 resolves the *disagreement* in the fail-closed direction (nobody trades 21:00–22:00
UTC, and the agents no longer advertise a BUY that cannot execute). Which side is correct is a
policy decision, not a bug fix:

- keep it closed → delete/neutralise the `off_hours` block in `sessions.yaml` so the dashboard and
  the config stop implying it is tradeable;
- trade it opportunistically → add `OFF_HOURS` to `NEXUS_ALLOWED_SESSIONS` (this **loosens risk**
  and needs an explicit owner instruction; not done).

### 6.5 Still open

1. **Deployment**: restart `nexus-agents` (:9004) and `nexus-risk` (:9006) to load the new code —
   requires explicit owner permission (`AGENTS.md` forbids agent-initiated restarts).
2. **P1-2 decision**: whether SYDNEY/TOKYO should be tradeable. The code now guarantees both
   services agree; *what* they agree on is still owner policy.
3. **P1-3**: `_risk_approve_order` posts `"state": {}`; the session gate ignores it (server clock),
   but other state-dependent rules may not. Needs a read of every `state[...]` access in
   `_evaluate_proposal`.
4. **D17 dataset identity**: dashboard shows `ds_72f6a5c2…` while the audited DB is
   `ds_96988a771ed28e9e1a2d7a87`; needs a registry read during a DuckDB maintenance window.
5. **Journal time repair** (`scripts/repair_trade_times_from_journal.py --apply`): dry-run only,
   still unapplied (writer lock).
6. **Stale test** `test_pass_produces_sized_buy`: update the expected lot to 0.5 / risk 50 (or
   restore `max_risk_per_trade_pct: 2.0` if 0.5 % was unintentional). Owner decision; not changed.
7. **ML traders still use their own session wrapper** — `services/nexus_ml/traders/trading_mode.py:59`
   (`detect_session(utc_hour)`) has no weekend/holiday logic. It does not gate the agent path, and
   the broker stops ticking on weekends, but it should be pointed at `shared.sessions` in a later
   pass (`traders_api.py` + `nexus_ml/main.py` call the hour-only form).
8. **Stale test** `tests/test_ml/test_phase1_leakage.py::test_alignment_is_backward_only`
   (`100.0 != 101.0`): dataset-builder alignment assertion, unrelated to this change set.

---

## Part 7 — Finding during deployment: `nexus:regime:current` is written by nexus-ml, not nexus-agents

Before restarting anything I probed Redis at 22:53 UTC and the key was still
`{"regime":"RANGING","source":"hmm","hmm_confidence":1.0,"updated_at":"2026-12-09T22:53:31Z"}` —
i.e. it was being refreshed **every few minutes**, which the agent code cannot do (agents only
publish the key indirectly). Tracing the writer:

- `services/nexus_ml/traders_api.py:2693` — `_REGIME_KEY = "nexus:regime:current"`;
  `_publish_regime()` at `:2783` is the only writer (`r.set(..., ex=300)` at `:2851`).
- Its own override was `if hmm_confidence >= 0.65: final = map[hmm]` (`:2808`), so the one-hot HMM
  forced `RANGING` there too, independently of `regime_analyst.py`.

**Consequence:** fixing only the agent-side override would have left the dashboard, the executor
(`nexus_executor/main.py:778`) and the ML quality gate reading `RANGING` forever. The P0-2 fix was
incomplete, and the same rule existed in two places — the shared cause of the divergence.

### 7.1 What was added

| File | Change |
|---|---|
| `shared/regime_guard.py` **(new)** | Single guard: `hmm_override_allowed()`, `note_hmm_label()`, `combine_regime()` (returns `regime`, `source`, `hmm_override{allowed,reason,confirmed,applied,rule_regime}`), `normalise_bb_bandwidth()`. |
| `agents/regime_analyst.py` | Now imports the guard from `shared.regime_guard`; its old local copies were removed (`_HMM_LABEL_STATE` is an alias of the shared state so `tests` can still reset it). |
| `nexus_ml/traders_api.py:2808-2833` | `_publish_regime()` uses `combine_regime()` + `note_hmm_label()`; payload gains `hmm_override`. |
| `nexus_ml/traders_api.py:3015-3025` | Quality-gate filter 7: a `saturated_posterior` reason now scores **0 pts** instead of 10 — the same degenerate model no longer pads the 0–100 gate. |

This last item is a scoring change on the ML path. It only *removes* points that came from an input
already declared uninformative, so it can only make the gate stricter, never looser.

### 7.2 Runtime actions taken (authorized only)

- Restarted **nexus-risk (:9006)** PID 6276 → 1580 (01:50:36 local) and
  **nexus-agents (:9004)** PID 8196 → 7644 (01:51:16 local) with
  `restart_nexus_service.ps1`; both returned `status: healthy`.
- `nexus-ml (:9003)` was **not** restarted — it was not in the authorization I had at that moment,
  and it is the process that still serves the old `_publish_regime`. Its restart is required for the
  regime key to change.
- No order was sent, no DB write, no model change, no Git operation.

---

## Part 8 — Live verification after the :9006 / :9004 restart (2026-12-09 23:03 UTC)

The restart happened while the market was open, so the next real signal produced a real cycle.
That cycle is direct evidence that both P0-1 and P0-3 now behave on the live path.

### 8.1 The old failure, captured in the verdict stream (`stream:agent:verdict`)

| UTC | verdict | conv. | reasoning |
|---|---|---|---|
| 21:51:07 | **BUY** | 100 | `[MTF +10 bonus …] Heuristic: bull signals dominate (bull=87, ml=SELL 0.64, htf=4)` |
| 21:51:17 | WATCH | 90 | `Conviction 90 below effective threshold 100 (base=70 + institutional adj=+40) for BUY. Downgraded to WATCH.` |
| 21:55:13 | WATCH | 97 | `Conviction 97 below effective threshold 100 (base=70 + institutional adj=+40) for BUY.` |
| 21:56:47 | WATCH | 97 | same |
| 22:58:52 | WATCH | 40 | `Heuristic: no clear directional edge.` (see 8.3 — my own manual call) |
| **23:03:05** | **WATCH** | **81** | `Session SYDNEY is not tradeable (nexus-risk allows only LONDON/NEW_YORK/OVERLAP). Downgraded to WATCH. … Heuristic: bull signals dominate (bull=64, …)` |

21:51:07 and 21:56:47 are the user's symptom exactly: the arbitrator **did** reach BUY, and the
institutional "conviction bonus" turned into a **+40 threshold** (70+40=100, then clamped to the old
hard cap of 100), so a 97-conviction BUY was un-executable by construction. No order was ever sent,
which is why the executor had nothing to reject in those minutes.

### 8.2 After the fix (cycle `1a79df16568e`)

- conviction 81 → **passes** the 70 threshold (the institutional penalty is now capped at 15, so the
  worst-case threshold is 95, never 100+);
- the session gate is what stopped it, and it stopped it **explicitly**:
  `Session SYDNEY is not tradeable (nexus-risk allows only LONDON/NEW_YORK/OVERLAP)`;
- `nexus:session:state` = `{name: SYDNEY, governor_mode: conservative, min_conviction: 55,
  tradeable: false}` — the governor now publishes the canonical session and the tradeable flag, and
  the arbitrator no longer needs to guess;
- `nexus:strategy:decision:XAUUSD` carries the same sentence with `risk_decision: REJECT`.

23:03 UTC is outside the owner-approved window (07:00–21:00 UTC), so a WATCH here is **correct**,
not a bug. The important change is that the reason is now the real one.

### 8.3 Why my manual `/api/agents/evaluate` call returned WATCH 40

`services/nexus_agents/main.py:245-247`:

```python
"ml_signal": ml_signal or {},
"features": features or {},
```

`POST /api/agents/evaluate/{symbol}` takes **no features** and `_run_evaluation_cycle` never hydrates
them, so every agent in that cycle sees `features = {}` → `BullResearcherAgent._heuristic_conviction`
returns the 40 baseline plus HTF only → 40 vs 40 → line 557 `Heuristic: no clear directional edge.` /
conviction 40. The live path (`_consume_signals`) passes the full feature dict from `stream:signals`,
which is why the 23:03 cycle produced bull=64 / conviction 81.

**This is a defect of the manual endpoint** (and therefore of any dashboard "evaluate" button):
it produces a degraded, unrepresentative cycle. It is not the live decision path. Fixing it means
hydrating features from `stream:features` / the M1 bar hash when the caller supplies none.

---

## Part 9 — Second silent failure found: the economic calendar has been dead for two days

While explaining the `A2: local economic gate failed: field larger than field limit (131072)` error
that appeared in every cycle:

- `data/economic/nexus_economic_events.csv` is **16,033,264 bytes**, but the valid CSV ends at byte
  **13,833,076** (`60,126` lines). Bytes `13,833,077 … 16,033,263` (**2,200,187 bytes**) are **all
  `0x00`** — the MT5 exporter was killed mid-write and left the preallocated tail zero-filled.
- The MT5 Common source (`…\Terminal\Common\Files\nexus_economic_events.csv`) is byte-identical, so
  `services/nexus_data/economic_store.py:68-69` (`project.write_bytes(common.read_bytes())`) faithfully
  copied the corruption. File mtime 2026-12-08 19:47 local → the gate has been down ~2 days.
- `csv.DictReader` never sees a delimiter inside that tail → `csv.Error: field larger than field limit (131072)`.

Two readers, two different silent behaviours:

| Reader | Old behaviour | Effect |
|---|---|---|
| `services/nexus_economic/__init__.py:load_events` | raised | `news_sentinel.py:118` logged `A2: local economic gate failed` **every cycle**; the MT5-calendar high-impact blackout never ran |
| `services/nexus_news/mt5_calendar.py:load_mt5_csv` | `except csv.Error: return []` | news/calendar screen empty, no error shown |

### 9.1 Fix applied (read path only)

| File | Change |
|---|---|
| `shared/csv_safe.py` **(new)** | `read_csv_text()` (encoding-tolerant) + `truncate_at_nul()` (cut at the first NUL, drop a half-written record) + `csv.field_size_limit(1 MiB)`. A NUL byte never occurs in a valid export, so every complete row is recovered. |
| `services/nexus_economic/__init__.py` | `load_events()` reads through `read_csv_text()`. |
| `services/nexus_news/mt5_calendar.py` | `load_mt5_csv()` reads through `read_csv_text()`; the local decode loop was removed. |
| `tests/test_shared/test_csv_safe.py` **(new)** | 6 tests: NUL tail keeps rows, half-record dropped, clean text untouched, both readers recover 2/2 rows, field limit raised. |

Verification on the **real** corrupted file (read-only):

```
load_events  OK -> 60126 events in 4.65 s
load_mt5_csv OK -> 60126 events in 2.57 s   (last event 2029-12-25 Boxing Day)
```

`tests/test_shared/test_csv_safe.py` + `tests/test_data/test_nexus_economic.py` → **13 passed**.

### 9.2 Still open

- The **data** file is still corrupt on disk (2.2 MB of NUL). The reader tolerates it now, but the
  proper repair is either a clean re-export from the EA or truncation to 13,833,077 bytes. Both are
  data mutations → not performed, awaiting the owner.
- The **root cause** is in `mql5/economic_calendar_export.mq5`: the export is not truncated/flushed
  atomically, so any interruption leaves this tail. A one-line `FileSeek`/reopen-with-truncate before
  writing, or writing to `.tmp` and renaming, would fix it. Not changed (MQL5 + EA reload).
- `nexus-agents` is still running the **old** `nexus_economic` module in memory → the A2 error will
  persist until :9004 is restarted again.

---

## Part 10 — Third finding: the whole LLM layer is offline

Every agent cycle since at least 21:00 UTC logs `A1..A7: LLM call failed: Connection error.`

- `.env`: `NEXUS_LLM_PROVIDER=local`, `NEXUS_LLM_MODEL=llama3.2:3b`, timeout 600 s.
- Ollama is **installed** (`C:\Users\rd66\AppData\Local\Programs\Ollama\ollama.exe`) but **not
  running**: no `ollama*` process, nothing listening on `127.0.0.1:11434`, `/api/tags` unreachable.

Consequence: A1–A6 never produce a real debate. Conviction comes from the rule-based fallbacks
(`bull_researcher._heuristic_conviction`, `arbitrator._heuristic_verdict`), which is why the verdicts
carry the `Heuristic:` prefix. The system still works — it produced BUY 81 at 23:03 — but the
multi-agent debate, the news narrative and the reasoning text are all degraded to templates.

This is **not** a code defect and starting Ollama is a process start → owner decision.

---

## Part 11 — إغلاق 2026-12-10: ما جاهز للتشغيل التالي

### 11.1 الملفات المعدّلة/المضافة (كلها غير ملتزمة)

| الملف | الحالة |
|---|---|
| `shared/sessions.py` | معدّل — مصدر واحد للجلسة والتداول |
| `shared/regime_guard.py` | **جديد** — بوابة HMM + تطبيع bb_bandwidth |
| `shared/csv_safe.py` | **جديد** — قراءة متسامحة لتقويم MT5 |
| `services/nexus_agents/agents/arbitrator.py` | معدّل — عقوبة القناعة + تخفيض الجلسة |
| `services/nexus_agents/agents/regime_analyst.py` | معدّل — يستورد الحارس المشترك |
| `services/nexus_agents/agents/session_governor.py` | معدّل — `tradeable_reason`، سحب السعة، `_determine_session` يفوّض للمرجع |
| `services/nexus_agents/agents/trade_executor.py` | معدّل — سبب الرفض في Redis والرسالة |
| `services/nexus_agents/state.py` | معدّل — `session_tradeable` قناة LangGraph |
| `services/nexus_agents/main.py` | معدّل — استعادة آخر إشارة عند غياب الخصائص |
| `services/nexus_ml/traders_api.py` | معدّل — ناشر النظام يستخدم الحارس المشترك |
| `services/nexus_risk/main.py` | معدّل — مجموعة الجلسات المشتركة |
| `services/nexus_economic/__init__.py` | معدّل — قراءة التقويم المتسامحة |
| `services/nexus_news/mt5_calendar.py` | معدّل — نفس القارئ (كان يرجع قائمة فارغة بصمت) |
| `mql5/economic_calendar_export.mq5` | معدّل — `FileFlush` دوري (يحتاج إعادة تجميع) |
| `data/economic/nexus_economic_events.csv` | **مُصلح** — 16,033,264 → 13,833,077 بايت (حُذف ذيل أصفار) |
| `data/economic/nexus_economic_events.csv.corrupt-20261210.bak` | نسخة احتياطية للملف التالف |

### 11.2 لماذا سيعمل عند `START-NEXUS.bat` دون خطوة إضافية

`run.py` و`nexus_stack_manager.py` يشغّلان الخدمات من **الشجرة الحالية** (`services/nexus_*/main.py`
عبر `.venv`)، وليست حزمة مبنية، لذلك لا توجد خطوة بناء أو نسخ مطلوبة. أما لوحة التحكم فتُخدم من
`dashboard\.next` الجاهز (`BUILD_ID = 3gYvmppShgdAj9ydJi3aZ`) ولم يتغير أي ملف واجهة.

تحقّق فعلي قبل الإغلاق:

- `python -m py_compile` على كل الملفات المعدّلة → ناجح.
- استيراد فعلي (وليس فحصاً نصياً) لكل الوحدات المتأثرة:
  `shared.sessions`, `shared.regime_guard`, `shared.csv_safe`, `services.nexus_economic`,
  `services.nexus_news.mt5_calendar`, `services.nexus_agents.main`,
  `services.nexus_agents.agents.{session_governor,regime_analyst,arbitrator,trade_executor}`,
  `services.nexus_risk.main`, `services.nexus_ml.traders_api` → **15/15 OK**.
- `.env`: `NEXUS_TRADING_MODE=paper` (سطر مطابق تماماً كما يشترطه المدير)، `REDIS_URL` مضبوط،
  `NEXUS_TRAINING_DB=data/training_v3_ticks.duckdb`، `NEXUS_ALLOW_OFF_HOURS=false`.
- Redis عبر WSL: `Ubuntu-24.04` تعمل، وقاعدة `portproxy` 6379 موجودة (`172.22.31.181`).
- لوحة التحكم: `dashboard\.next\BUILD_ID` موجود.

### 11.3 تنظيف حالة التشغيل قبل الإغلاق

- `.nexus-runtime/maintenance.flag` كان موجوداً منذ 2026-12-08 21:32 ⇒ الحارس (watchdog) معطّل عملياً
  طوال يومين، و`.nexus-runtime/start-in-progress.flag` (بقايا 2026-12-08 21:14) و
  `watchdog-downset.txt` كذلك. **أُزيلت الثلاثة فعلياً في 2026-12-10 02:44 بعد الإيقاف** (انظر Part 13)،
  ليعود التعافي التلقائي عند تسجيل الدخول ولا يبقى الحارس معطّلاً بصمت.
- `.nexus-runtime/state.json` كتبته الإدارة عند الإيقاف (`status: stopped` لجميع الخدمات التسع
  ولوحة التحكم)، وهو المصدر الذي يقرأه المدير في التشغيل التالي.

### 11.4 ما لم يُنفَّذ (يحتاج قراراً أو بيئة)

| البند | السبب |
|---|---|
| تفعيل إصلاح `nexus-ml` حياً | يحتاج إعادة تشغيل :9003؛ سيُحمَّل تلقائياً في التشغيل التالي |
| تشغيل Ollama | عملية مستقلة؛ بدونه القرار قواعدي (`Heuristic:`) |
| إعادة تجميع `economic_calendar_export.mq5` | يحتاج MetaEditor؛ الشفرة جاهزة |
| كتابة ذيل الملف المقطوع في MT5 Common | مصدره EA؛ النسخة المحلية أُصلحت والقارئ صار محصّناً |
| أي صفقة/تدريب/ترقية موديل/Git | بلا تفويض — لم تُنفَّذ |

---

## Part 12 — الإغلاق النهائي: لماذا لن يعود التقويم معطوباً بعد التشغيل القادم

### 12.1 ثقب كان سيُبطل كل الإصلاحات السابقة

إصلاح `services/nexus_economic` و`services/nexus_news` (Part 10) لم يكن كافياً، لأن
`services/nexus_data/economic_store.py` كان يفعل شيئين لا يمرّان عبر القارئ المتسامح:

1. **`csv_path()`** ينسخ ملف MT5 Common إلى `data/economic/` بـ
   `common.read_bytes()` ثم `project.write_bytes(data)` — نسخ أعمى للبايتات.
   وبما أن ملف Common ما زال 16,033,264 بايت (آخره 2,200,187 صفراً) وبصمة وقت أحدث من
   النسخة المُصلحة عند أول تشغيل جديد، كان **أول `START-NEXUS.bat` سيعيد إنتاج الملف التالف**
   ويلغي الإصلاح اليدوي بالكامل.
2. **`load_csv_rows()`** — وهي الدالة التي تغذي جدول `economic_events` في `nexus.duckdb`
   (وبالتالي ميزات `f_eco_*` في `build_training_dataset.py`) — كانت تستخدم
   `csv.DictReader` خاماً دون رفع حد الحقل، فترمي
   `field larger than field limit (131072)` فيفشل `sync_from_csv` كل 5 دقائق بصمت.

### 12.2 ما تغيّر الآن

| الملف | التغيير |
|---|---|
| `shared/csv_safe.py` | `truncate_bytes_at_nul()` (نسخة بايت من القصّ) + تحسين الدالة النصية |
| `services/nexus_data/economic_store.py` | `csv_path()` ينقّي قبل النسخ ولا يخدم ملفاً تالفاً؛ `load_csv_rows()` عبر `read_csv_text` |
| `tests/test_data/test_economic_store_sanitize.py` | **جديد** — 5 اختبارات لسلوك النسخ/التنقية |
| `tests/test_shared/test_csv_safe.py` | +4 اختبارات للنسخة البايتية واستعادة الصفوف اللاحقة |

قاعدة القصّ (مُختبرة):

- كتلة أصفار في نهاية الملف ⇒ تُحذف مع السجل الوحيد الذي كان يُكتب لحظة الموت.
- سجلات كُتبت **بعد** كتلة الأصفار (التصدير التالي للـEA على ملف لم يُصلح) ⇒ تُستعاد كلها
  عدا أول سطر ملتصق بالأصفار لأنه قد يكون مبتوراً. بدون هذه القاعدة كان التقويم سيتجمد
  عند تاريخ العطل إلى الأبد.
- ملف Common كله أصفار ⇒ لا تُفرَّغ النسخة السليمة في المشروع.
- ملف بلا أصفار ⇒ يُعاد كما هو (بلا تغيير بايت واحد).

### 12.3 تحقق على الملف الحقيقي (2026-12-10)

```
csv_path()            -> data\economic\nexus_economic_events.csv
size                  -> 13,833,077   (nul bytes: 0)
economic_store.load_csv_rows      -> 60,126
services.nexus_economic.load_events -> 60,126
services.nexus_news.load_mt5_csv  -> 60,126
```

### 12.4 توحيد إضافي للجلسة

- `services/nexus_ml/traders/trading_mode.py::detect_session` صار يفوّض بالكامل إلى
  `shared.sessions.detect_session(hour, weekday)` مع weekday اختياري؛ الوحدات التي تستدعيه
  بالساعة فقط تُبقي سلوكاً بلا إغلاق أسبوعي لأنها تختار مضاعفات مخاطرة لا بوابة تداول،
  وهذا موثّق في الدالة نفسها.
- `config/sessions.yaml::off_hours` صار يحمل تعليقاً صريحاً أنه لا يمنح إذن تداول وأن
  `NEXUS_ALLOW_OFF_HOURS=false` + `is_session_tradeable()` هما البوابة.

### 12.5 الاختبارات

- ملفات التقويم الثلاثة: **23 passed** (0.37s).
- التزميع/الاستيراد الفعلي لكل الوحدات المعدّلة: **OK**.

---

## Part 13 — الإيقاف والإطفاء (دليل تنفيذ)

### 13.1 الإيقاف

`STOP-NEXUS.ps1` نُفّذ بإذن المالك الصريح (2026-12-10). النتيجة كما طبعها المدير:

```
Requested managed shutdown from NEXUS manager PID 7608...
All nine NEXUS services and Dashboard manager have stopped.
No leftover MT5 tick sessions.
Stopping the NEXUS Redis container (persistent volume is retained)...
NEXUS stopped. Redis AOF/RDB and Docker volume were not deleted.
```

تحقق لاحق مستقل:

- `Get-NetTCPConnection -State Listen` → **لا شيء** على 9000–9008 ولا 3100.
- `Win32_Process Name='python.exe'` → **لا عمليات**.
- `.nexus-runtime/state.json` → `status: "stopped"`، وكل الخدمات التسع + `dashboard: false`.
- Redis container أُوقف، والـvolume/AOF محفوظ.

### 13.2 الحارس (watchdog) لن يمنع التشغيل التالي

أُزيلت فعلياً: `maintenance.flag` (كان يعطّل الحارس منذ 2026-12-08)، `start-in-progress.flag`،
`watchdog-downset.txt`. مُدخل التشغيل التلقائي في الريجستري (`HKCU\...\Run\NexusWatchdog`)
يشير إلى `ops\nexus_watchdog_loop.ps1` ويبقى كما هو، فلا حاجة لأي خطوة يدوية بعد الإقلاع.

### 13.3 مصفوفة الاختبارات النهائية

| الأمر | النتيجة |
|---|---|
| `pytest tests/test_agents/test_p0_governance_fixes.py -q` | **35 passed** |
| `pytest tests/test_shared/test_csv_safe.py tests/test_data/test_economic_store_sanitize.py tests/test_data/test_nexus_economic.py -q` | **23 passed** |
| `pytest tests/test_data/test_uq_ohlcv_bar.py -q -k "no_duplicates or unique_index"` (بعد الإيقاف) | **4 passed** |
| حزمة واسعة قبل الإيقاف (agents/risk/shared/api/data/executor-precheck) | **294 passed, 4 failed** |
| `test_decision_engine.py::test_pass_produces_sized_buy` | فشل **سابق وغير متعلق**: يتوقع lot 1.0 ويحصل 0.5 من `config/risk.yaml` — الملفان غير معدّلين في هذه الجلسة، وإصلاحه يعني تغيير حجم المخاطرة ⇒ يتطلب إذناً |

الفشل الثلاثي الآخر في `test_uq_ohlcv_bar.py` كان **قفل DuckDB** لأن الخدمة كانت تعمل
(`Cannot open file ... being used by another process`)، وثبت ذلك بإعادة تشغيل الاختبارات
القرائية بعده مباشرة: 4/4 ناجحة. لم يُشغَّل `test_duplicate_insert_rejected` لاحقاً لأنه
يفتح `data/nexus.duckdb` للكتابة ويحاول إدراجاً في قاعدة إنتاجية — وهو ممنوع بلا تفويض.

### 13.4 ما سيحدث عند `START-NEXUS.bat` القادم (بلا أي خطوة إضافية)

1. الخدمات تُقلع من الشجرة الحالية عبر `.venv` — لا بناء ولا نسخ ملفات مطلوب.
2. `nexus-data` يفتح `data/nexus.duckdb` كتابةً أولاً (الترتيب محفوظ في `run.py`)، ثم
   `sync_from_csv` يقرأ التقويم المنقّى (60,126 حدثاً) ويكتب `economic_events`.
3. `nexus-agents` يحمّل `shared/sessions.py` + `shared/regime_guard.py` + المحكّم المعدّل:
   عتبة القناعة الفعلية ≤ 95، الجلسة تتفق مع `nexus-risk`، وتجاوز HMM مقيّد.
4. `nexus-ml` يحمّل `_publish_regime` الجديد فيكتب `nexus:regime:current` من الحارس المشترك.
5. `nexus-news`/`nexus-agents` يقرآن التقويم بلا استثناء ⇒ بوابة حجب الأخبار تعمل.
6. لوحة التحكم تُخدم من `dashboard\.next` الجاهز (`BUILD_ID = 3gYvmppShgdAj9ydJi3aZ`) ولم تُعدّل أي
   ملف واجهة، فلا حاجة إلى `npm run build`.

---

## Part 14 — تحقق حي بعد الإقلاع (2026-12-10 13:42 → 14:10 محلي / 11:10 UTC)

المكدّس أقلعه الحارس تلقائياً عند الدخول: `run.py` 13:42:17، وكل الخدمات التسع + لوحة التحكم
`running` في 13:59:11. هذا أول إقلاع فعلي بالكود الجديد، فأصبح كل ما سبق **مُتحقَّقاً في الزمن الحقيقي**.

### 14.1 إصلاح التقويم أثبت نفسه في أول إقلاع (وهو أهم نتيجة)

| الحدث | القيمة |
|---|---|
| ملف MT5 Common لحظة الإقلاع | 16,073,430 بايت، بصمة 13:44:15 (الـEA أضاف بعد كتلة الأصفار) |
| نسخة المشروع بعد النسخ | **13,972,497 بايت، 0 بايت أصفار**، بصمة 13:44:42 |
| عدد الأحداث | **60,732** (كانت 60,126 ⇒ **+606 حدثاً استُعيدت** من بعد كتلة الأصفار) |

أي أن `economic_store.csv_path()` نقّى الملف تلقائياً، واستعاد الصفوف التي كُتبت بعد الأصفار
(القاعدة الجديدة في Part 12.2)، ولم يعد الملف التالف يلوّث المشروع. القارئان الآخران يقرآن نفس
النسخة النظيفة، وجدول `economic_events` في DuckDB يُغذّى منها الآن.

### 14.2 الجلسة والنظام: البوابات الجديدة تعمل

- `nexus:session:state` = `LONDON / aggressive / tradeable: true / tradeable_reason: ok / max_trades: 8`
  (لا تعارض SYDNEY↔OFF_HOURS بعد الآن).
- `nexus:regime:current` = `regime: TRENDING, source: rule_based, hmm_regime: RANGING, hmm_confidence: 1.0`
  مع `hmm_override: {allowed: false, reason: "saturated_posterior:1.000", applied: false}`.
  أي أن ناشر النظام في `nexus-ml` صار يستخدم الحارس المشترك (الكود القديم كان سيجعل النظام RANGING).
- سجل الوكلاء: `hmm.override_blocked reason=saturated_posterior:1.000` داخل الدورة نفسها.
- التعديل المؤسسي ظهر كـ **عقوبة**: `[Institutional -15 pts: noisy Hurst / high permutation entropy]`
  بدل رفع العتبة إلى 100.

### 14.3 أخيراً: قرار صحيح **نُفِّذ** على حساب الديمو

الدورة `7cc549c456ee`:

```
11:02:35  cycle.completed  verdict=SELL conviction=77
          reasoning: [Institutional -15 pts] [MTF +9 bonus: SELL aligned with HTF BEARISH] Heuristic: bear signals dominate
11:02:29  nexus-executor  mt5.order.sent  order_id=47958695 status=FILLED
```

المركز الحقيقي على الحساب:

```
ticket 47958695  XAUUSDs  SELL 0.01  open 3777.45  SL 3781.14  TP 3773.18
profit +2.12     comment nexus:ranging:m5s   magic 123456
account 2000028487  OneRoyal-Demo  trade_mode=0 (DEMO)  balance 100765.48
```

**الحساب ديمو وليس حقيقياً** (`MT5_SERVER=OneRoyal-Demo`، و`_paper_demo_order_allowed()` يشترط
وجود `demo` في اسم السيرفر و`NEXUS_TRADING_MODE=paper`). هذه أول مرة تُثبت السلسلة كاملة:
إشارة ← وكلاء ← محكّم (قناعة 77 ≥ 70) ← تنفيذ.

### 14.4 عيبان جديدان كشفهما التشغيل الحقيقي

**(أ) مهلة إرسال أقصر من تنفيذ الوسيط — أُصلح**

```
11:02:26  nexus-agents  tools.send_order_timeout        ← الوكلاء ظنّوا أن الإرسال فشل
11:02:29  nexus-executor mt5.order.sent FILLED          ← لكن الأمر نُفِّذ فعلاً
```

`send_order()` كان بمهلة 10 ثوانٍ فقط. صار `ORDER_SUBMIT_TIMEOUT_S = 45` (متغيّر بيئة
`NEXUS_ORDER_SUBMIT_TIMEOUT_S`). الأمر المُرسَل لا يمكن سحبه، لذا الانتظار أأمن من إعلان فشل كاذب.

**(ب) بوابتا مخاطرة مختلفتان لنفس الدورة — يحتاج قرار مالك (`DecisionEngine` مقابل `precheck`)**

```
11:02:29  executor      FILLED (المسار: agents graph → POST /api/executor/order)
11:03:04  nexus-risk    REJECT reason="DecisionEngine: regime=RANGING not tradable (mode=trending_only)"
          نفس correlation_id = 7cc549c456ee
```

السبب المؤكد بالكود:

| المسار | نقطة الدخول | البوابة المطبَّقة |
|---|---|---|
| تدفّق الإشارات | `nexus_risk/main.py:338-392` | `decide()` كامل: تقويم + `trending_only` + عتبة 0.60 + حدود المحفظة |
| مسار الوكلاء | `POST /api/risk/evaluate` → `_evaluate_proposal` (سطر 855+) | **لا يستدعي `decide()` إطلاقاً** — فقط قواعد القناعة/الجلسة/السبريد |

`regime_from_features()` في `decide()` أعطى RANGING لأن ADX=17.9 < 20 (نموذج LGBM للنظام محجور)،
بينما `nexus-ml` نشر TRENDING من مصنّفه. النتيجة: **الوكلاء ينفّذون صفقة يرفضها محرّك القرار**
لأن مسار REST لا يمرّ به. هذا تغيير في سلوك التنفيذ، فلا يُنفَّذ بلا قرار صاحب المشروع.

### 14.5 ملاحظات بيانات

- `nexus-data` يسجّل `MT5 symbol_select failed for 'DXY'`، فيسقط `nexus:cross_asset:DXY` إلى
  `source: dynamic_gold_proxy` (قيمة مشتقة من الذهب، ليست بيانات سوق حقيقية). الميزات المتقاطعة
  كانت أصلاً صفرية في الداتاسِت المعتمد، فالأثر محدود، لكن التسمية `source` صريحة ويجب ألا تُقرأ
  كبيانات وسيط.
- Ollama غير مثبّت عليه أي موديل (`~\.ollama\models` فارغ)، لذا تشغيله وحده لا يعيد طبقة LLM؛
  يحتاج تنزيل موديل أولاً. كل الوكلاء يعملون بوضع `[LLM unavailable — raw analysis]`.

---

## Part 15 — توحيد بوابة القرار بين مساري التنفيذ (2026-12-10، قرار المالك)

### 15.1 المشكلة كما ظهرت في السجلات

```
11:02:29  nexus-executor  mt5.order.sent  order_id=47958695  status=FILLED
11:03:04  nexus-risk      risk_decision    decision=REJECT
          reason="DecisionEngine: regime=RANGING not tradable (mode=trending_only)"
          correlation_id=7cc549c456ee   ← نفس الدورة
```

دورة واحدة، حكمان متناقضان. السبب المؤكد بالكود: `services/nexus_risk/main.py` كان يشغّل `decide()`
داخل مستهلك `stream:agent:verdict` فقط، بينما `POST /api/risk/evaluate` → `_evaluate_proposal()`
لم يستدعِه إطلاقاً (يكتفي بقواعد القناعة/الجلسة/السبريد). ولأن مسار الوكلاء ينفّذ عبر
`POST /api/executor/order` (الذي يمرّ بـ`precheck` فقط)، نفّذ صفقة يرفضها محرّك القرار.

### 15.2 الإصلاح

| الملف | التغيير |
|---|---|
| `services/nexus_risk/main.py` | دالة واحدة `_decision_engine_veto()` تحمل البوابة (تقويم اقتصادي + نظام السوق + عتبة القناعة + حدود المحفظة) عبر `services.nexus_decision.decide`. يستدعيها **المساران**: مستهلك الإشارات و`_evaluate_proposal`. |
| نفس الملف | `_decision_features()` تقرأ `nexus:features:{SYMBOL}:{TF}`، و`_economic_features()` تُخزّن مؤقتاً 60 ثانية (`NEXUS_ECON_FEATURES_TTL_S`) حتى لا يُعاد تحميل التقويم في كل precheck. |
| نفس الملف | الإطار الزمني الافتراضي `M15` (`NEXUS_DECISION_OPERATIONAL_TF`) = نفس افتراضي التدفّق، ويمكن تمرير `state["operational_tf"]` من المستدعي. |
| نفس الملف | فشل داخلي ⇒ **fail-open** مع `risk.decision_engine_error_failopen` (نفس عقد التدفّق السابق)، فلا تتجمد السلسلة بسبب خطأ في البوابة. |
| `services/nexus_agents/tools/execution_tools.py` | `ORDER_SUBMIT_TIMEOUT_S = 45` (كان 10) — لأن الوسيط نفّذ الأمر بعد 3 ثوانٍ من إعلان الوكلاء فشل الإرسال. |
| `tests/test_risk/test_decision_engine_gate.py` | 5 اختبارات: تطابق المسارين، رفض RANGING، قبول TRENDING، fail-open، ورفض REST عند الـveto. |
| `docs/DECISIONS.md` | D-006 يسجّل القرار والأثر المتوقع (صفقات أقل). |

**ملاحظة سياسة:** `regime_from_features()` في `decide()` يعيد RANGING عندما ADX < 20 (موديل LGBM
للنظام محجور)، بينما `nexus-ml` ينشر TRENDING من مصنّفه. بعد التوحيد، البوابة الحاكمة على التنفيذ
هي بوابة `decide()` وحدها في المسارين — أي أن إشارة M15 بـADX 14.4 (حالة 11:02) **كانت ستُرفض**
بدل أن تُنفَّذ. هذا هو الأثر الذي اختاره المالك صراحةً: «صفقات أقل ولا صفقة خارج TRENDING».

### 15.3 نتائج الاختبارات

```
.venv\Scripts\python.exe -m pytest tests\test_risk -q
34 passed in 33.15s
```

(5 اختبارات جديدة + 29 قائمة، بلا أي فشل.)

### 15.4 ما تبقّى لتفعيل الإصلاح

- **إعادة تشغيل `nexus-risk` فقط** ضرورية؛ الخدمة الحالية تعمل بكود ما قبل D-006. هذا إجراء
  تشغيل خدمة ويحتاج إذن المالك الصريح (لم يُنفَّذ).
- `NEXUS_AUTONOMOUS_ML=false` يبقي حلقة `nexus_ml` المستقلة معطّلة، فلا مسار تنفيذ ثالث.
- لم يُغيَّر أي شرط مخاطرة أو حجم أو وقف خسارة، ولم تُفعّل LIVE، ولم تُلمس قاعدة البيانات أو النماذج.

---

## Part 16 — إصلاح ملف التقويم في MT5 Common وإعادة تجميع الـEA (2026-12-10 14:2x محلي)

### 16.1 الملف المشترك أُصلح في مكانه

| القياس | قبل | بعد |
|---|---|---|
| الحجم | 16,073,430 بايت | **13,972,523 بايت** |
| بايتات أصفار | 2,100,706 | **0** |
| الصفوف | 60,732 بعد التنقية | **60,732** |
| النسخة الاحتياطية | — | `nexus_economic_events.csv.corrupt-20261210-2.bak` (16,073,430 بايت) |

استُخدمت نفس دالة التنقية (`shared/csv_safe.read_csv_text`) وليس قطعاً أعمى عند أول صفر، حتى لا
تُفقد الصفوف التي كتبها الـEA بعد كتلة الأصفار. أُضيف فحص «هل تغيّر الملف أثناء الإصلاح؟» قبل
الاستبدال الذرّي (`os.replace`)، فلو كان الـEA يكتب في اللحظة نفسها يُلغى الإصلاح بدل أن يتلف الملف.

### 16.2 الـEA: مصدره في التيرمنال = كود المشروع + إعدادات محلية

نسخة التيرمنال (`22D22E9B…\MQL5\Experts\economic_calendar_export.mq5`) تحتوي كل تعديلات
`FileFlush`، وتختلف عن نسخة المشروع فقط في مُدخَلين محليين:
`InpDaysBack=730` (بدل 90) و`InpCurrencies="USD,EUR,GBP,JPY,CHF,AUD,CAD,NZD"` (بدل `USD`).
هذان اختياران للمشغّل، فلم يُلمسا.

أُزيل التحذير الوحيد ثم أُعيد التجميع:

```
سطر 287: return((ulong)StringToInteger(line));   ← تحذير 43: فقدان بيانات ulong→long
        ⇒ return(StringToInteger(line));
MetaEditor64 /compile:"…\economic_calendar_export.mq5" /log:"…"
Result: 0 errors, 0 warnings, 1128 ms elapsed
```

`.ex5` جديد: 18,904 بايت، 2026-12-10 14:28:08. **لم يبقَ أي عمل يدوي مطلوب على الـEA.**

### 16.3 Ollama

`ollama.exe` مثبّت، لكن `~\.ollama\models` فارغ تماماً، والموديل المطلوب في `config/agents.yaml`
هو `llama3.2:3b`. تشغيل الخادم وحده لا يعيد طبقة المناظرة؛ يلزم تنزيل الموديل (~2 GB) أولاً،
وهو قرار موارد/شبكة يُترك للمالك.

**تصحيح (بأمر المالك):** الموديلات موجودة فعلاً على `D:\Ollama\models`
(`OLLAMA_MODELS=D:\Ollama\models`): `llama3.2:3b` (2.0 GB) و`qwen2.5:0.5b` و`qwen2.5:3b` (4.05 GB blobs).
الخادم كان متوقفاً فقط. بعد تشغيله: `GET /api/tags` و`GET /v1/models` = 200، و
`POST /v1/chat/completions` بـ`llama3.2:3b` أعاد `OK` — أي أن `.env` (`NEXUS_LLM_PROVIDER=local`,
`NEXUS_LLM_MODEL=llama3.2:3b`, `NEXUS_LOCAL_LLM_URL=http://localhost:11434/v1`) صار قابلاً للعمل.

---

## Part 17 — التحقق الحي بعد تفعيل D-006 (2026-12-10 14:39 محلي / 11:39 UTC)

### 17.1 `nexus-risk` أُعيد تشغيله (بإذن المالك) ويعمل بالكود الجديد

| القياس | القيمة |
|---|---|
| PID الجديد | 8764 |
| وقت الإنشاء | 2026-12-10 14:39:24 محلي |
| `main.py` آخر تعديل | 14:15:54 محلي (أقدم من إنشاء العملية ⇒ الكود محمّل) |
| `/health` | `{"service":"nexus-risk","status":"healthy","redis":true}` |

### 17.2 البوابة الموحّدة تعمل فعلياً على مسار REST

نداء حقيقي (precheck فقط، لا تنفيذ ولا عدّاد) بنفس مقترح صفقة 11:02
(`XAUUSD SELL 0.77 entry 3777.45 sl 3781.14 tp 3773.18`):

```json
POST /api/risk/evaluate  → 200
{"decision": "REJECT", "approved_size": 0.0,
 "violations": [{"rule": "decision_engine",
                 "message": "DecisionEngine: economic event within blackout window (importance=3)"}]}
```

قبل D-006 كان هذا النداء يعيد موافقة/رفضاً بقواعد أخرى ولا يمرّ على `decide()` إطلاقاً.
الآن القاعدة الظاهرة `decision_engine`، وهي نفس البوابة التي يستخدمها تدفّق الإشارات.
(في هذه اللحظة بوابة التقويم سبقت بوابة النظام: 7 أحداث عالية الأثر داخل النافذة.
ولو لم تكن، فإن `nexus:features:XAUUSD:M15` بـADX=14.4 يعطي RANGING ⇒ رفض أيضاً.)

### 17.3 دورات الوكلاء تعمل بالسياسة الجديدة

آخر القرارات في `stream:agent:verdict` (376 عنصراً):

```
11:26:31  WATCH 0.57  "Conviction 57 below effective threshold 70 (base=70, institutional penalty=-15) ..."
11:21:26  WATCH 0.60  "Conviction 60 below effective threshold 70 ..."
11:16:25  WATCH 0.55  "Conviction 55 below effective threshold 70 ..."
```

أي أن العتبة صارت 70 (لا 100) والعقوبة −15، والدورات تتكرر كل ~5 دقائق
(كانت «متوقفة» في تقرير سابق لأن الدورة الأولى لم تكن قد وصلت بعد؛ هي تعمل).

### 17.4 طبقة LLM

`Connection error` توقف عند 11:32 UTC، وبعد تشغيل Ollama صار الخطأ `TimeoutError` (11:42 UTC)
أي أن الاتصال ينجح والمشكلة زمن استجابة فقط. التفاصيل في 16.3.

---

## Part 18 — عطلان صامتان أُصلحا بعد التحقق الحي (2026-12-10 12:00–16:10)

كل ما هنا **مقيس على التشغيل الفعلي**، لا مستنتج من الكود وحده.

### 18.1 تجمّد تغذية الشموع: `stream:ohlcv` توقف والقيمة «healthy» (D-008)

| القياس | قبل | بعد إعادة تشغيل `nexus-data` (بإذن المالك) |
|---|---|---|
| `nexus:ohlcv:XAUUSD:M1` آخر شمعة | `11:28:00` (المفروض 11:56) | `12:28:00` ثم يتقدّم كل دقيقة |
| `stream:ohlcv` آخر عنصر | `11:29:23` | `12:30:45` |
| `stream:features` آخر عنصر | `11:29:24` | `12:30:16` |
| `stream:signals` آخر عنصر | `11:25:33` | `12:30:23` |
| `/health` :9001 | `healthy` (مضلّل) | `mt5:true, data_mode=REAL_MT5` |
| نمط السجل | لا شيء (لا استثناء) | `features.published` لكل الإطارات |

**السبب المؤكد**: `copy_rates_from_pos` أعاد الشمعة نفسها، و`race_guard_accept` رفضها
بـ`ohlcv.stale_bar_skipped` (وهو مستوى `debug` فلا يُرى)، ومسار إعادة الاتصال في
`_ohlcv_publisher` يعمل على `ohlcv_publisher_error` فقط — أي على الاستثناءات. فالتجمّد التام
بلا خطأ كان غير مرئي وغير معالَج.

**الإصلاح**: `services/nexus_data/feed_watchdog.py` (دالة نقية قابلة للاختبار) + ربطها في
`main.py`: عدّاد متتالٍ لكل `(symbol,tf)`، إعادة اتصال واحدة عند تجاوز الحد،
و`cool-down` 180ث بين محاولتين، وتصفير العدّاد عند أول نشر ناجح.
الاختبارات: `tests/test_data/test_feed_watchdog.py` → 23 اختباراً.

**تصحيح ضروري — النسخة الأولى من الحارس كانت خاطئة وأنا أصلحتها (2026-12-10 13:04)**:
النسخة الأولى عدّت **الشموع المتكرّرة** فقط (10 تخطيات ≈ 5 دقائق) بلا وعي بالإطار الزمني،
وH4 يعيد نفس الشمعة **أربع ساعات** بشكل طبيعي. النتيجة المقيسة: 10 عمليات
`ohlcv.reconnecting_mt5` على اتصال سليم (`connected: true`) في 12:49 (H4)، 12:53 (H1)،
12:56 (M15)، 13:00 (M30)، 13:03 (H4)، ثم توقف ناشر الشموع كلياً عند **13:04:28**
(`mt5_disconnects=10`, `mt5_last_recovered=null`) بينما التيكات تستمر — أي أن الحارس تسبّب
في العطل الذي جاء ليمنعه.

القاعدة المصحّحة (واعية بالإطار الزمني):

```
مجمّد إذا:  عمر(آخر شمعة) > max(3 × مدة_الإطار, 300 ثانية)
⇒ M1 > 5د · M5 > 15د · M15 > 45د · M30 > 90د · H1 > 3س · H4 > 12س · D1 > 72س
```

السبب في «3 أضعاف» وليس «ضعفين»: `nexus-data` ينشر **آخر شمعة مُغلقة**، فعمرها الطبيعي بين
إطار وإطارين. القاعدة الأولى بعد الإصلاح استخدمت ضعفين فقط، فأطلقت حدثاً واحداً — مقيساً —
عند **14:00:13** على M15 (`last_bar=13:30`, `streak=11`): الشمعة كانت عمرها 30:13 والحد 30:00،
أي أن MT5 كان متأخراً شمعة واحدة فقط. لذلك صار الحد ثلاثة أضعاف لترك شمعة كاملة من التسامح.

مع شرطين إضافيين: (أ) لا فصل إن كان `mt5.connected == False` (مسار الشفاء الداخلي يملك تلك الحالة)،
(ب) `cool-down` 180ث. هذا يمنع بالضبط حدث 12:49 (H4 عمره 6.8 ساعة ⇒ ليس مجمّداً).

**حصيلة الأحداث بعد الإصلاح** (من السجل، مقيسة): 10 أحداث في 12:38–13:03 قبل التصحيح، وحدث
**واحد** بعد التصحيح الأول (14:00 M15)، ثم صفر بعد قاعدة الثلاثة أضعاف.

**القرار النهائي — الفصل القسري مُعطّل افتراضياً**: حدث 14:00 الوحيد أثبت أن الفصل من داخل
الناشر يخنق الحلقة نفسها: توقف `stream:ohlcv` عند **14:16** بلا أي استثناء، والتيكات تعمل،
وكاش M1 عالق على شمعة `14:14` (ttl ثابت). لذلك:

| السلوك | الحالة |
|---|---|
| `ohlcv.stale_feed_detected` (تحذير دائم مع العمر/الإطار/التتابع) | **مفعّل دائماً** |
| `_force_mt5_reconnect()` (فصل + اتصال) | **معطّل افتراضياً** (`NEXUS_OHLCV_AUTO_RECONNECT=0`) |
| `ohlcv.reconnect_skipped_disconnected` | حماية إضافية إن فُعّل لاحقاً |

أي: العطل الصامت صار مرئياً في السجل، ولا يمكن للعلاج أن يقتل التغذية. الاستعادة التلقائية
تحتاج بديلاً آمناً من داخل الموصل (`mt5._reconnect()` / إعادة تهيئة العامل المعزول) يُختبر
بشكل منفصل قبل تفعيله.


**ملاحظة تصميم مهمة**: الحارس يُشغّل إعادة اتصال MT5، وهي عملية لا تُغيّر أي قاعدة قرار ولا
تُرسل أمراً؛ لذلك لا تمس PAPER/demo ولا تحتاج تفويضاً تجارياً — لكن **إعادة تشغيل الخدمة**
نفسها تحتاج إذن المالك، وقد أُخذ.

### 18.2 `nexus-agents` كان يتجمّد 83.5 ثانية بسبب FinBERT (D-007)

| القياس | القيمة |
|---|---|
| `GET http://127.0.0.1:9004/health` | **83.5 ثانية** (ثم 1 ثانية بعد انتهاء التحميل) |
| CPU لعملية الوكلاء أثناء الانتظار | **1.2%** (أي ليست مشغولة — بل محجوبة) |
| التوصيل TCP على 9004 | ينجح فوراً (backlog) — لذا «المنفذ مفتوح» لا يعني أن الخدمة ترد |
| رسالة السجل | `Device set to use cpu` من `transformers` |

**الجذر ثلاثي**:
1. `news_tools.py` كان يقرأ `NEXUS_NEWS_URL` بافتراضي
   `http://localhost:8005` — لا شيء يستمع هناك (الخدمة على **9005**)، و`.env` لا يعرّف
   `NEXUS_NEWS_URL` ⇒ النداء يفشل دائماً.
2. الـfallback كان ينادي `POST /api/finbert` — وهذا المسار **غير موجود** في `nexus-news`
   (المسار الفعلي `POST /api/news/analyze`). تحقق حي: `/api/finbert` → **404**.
3. `finbert_score()` كان يبني `pipeline("ProsusAI/finbert")` **داخل الـcoroutine** (لا
   `to_thread`)، فيحجب حلقة uvicorn بالكامل — وملف `nexus_news` نفسه كان يفعلها صحيحاً
   بـ`asyncio.to_thread`، أي أن الخلل في جانب الوكلاء فقط.

**نفس الخطأ في منافذ أخرى** (كلها بلا override في `.env`):
`analysis_tools`/`market_tools`/`market_analyst` → 8002 بدل 9002،
`risk_tools` → 8006/8007 (يعمل فقط لأن `.env` يعرّف `NEXUS_RISK_URL`/`NEXUS_EXECUTOR_URL`)،
`execution_tools` → 8007.

**الإصلاح**:
- `shared/service_urls.py::service_url(env_var, service)` — env أولاً ثم `SERVICE_PORTS`.
  (الوحدة كانت موجودة وتحتوي `data_service_url()`؛ أُبقي عليها حرفياً وأُضيفت الدالة الجديدة —
  `git diff --stat` = 29 insertion فقط.)
- تحديث المنافذ في 6 ملفات + `nexus_news` يقرأ منفذه من `SERVICE_PORTS`.
- `finbert_score()`: المسار الصحيح `/api/news/analyze` بمهلة 15ث، والـpipeline المحلي
  `lru_cache` + `asyncio.to_thread` + مهلة 30ث، و**مُعطّل افتراضياً** (`NEXUS_AGENT_FINBERT=0`).
- الاختبارات: `tests/test_agents/test_service_url_wiring.py` → **14 passed**.

### 18.3 قياس جودة FinBERT على الذهب (لم يُعاير — للمالك)

```
POST :9005/api/news/analyze  {"text":"gold rallies sharply as CPI comes much weaker than expected"}
→ {"keyword_score":0.0,"finbert_score":-0.8975,"combined_score":-0.5385}
```

جملة صاعدة للذهب صُنّفت **سلبية 0.90**، لأن FinBERT (المدرَّب على أخبار الشركات) يقرأ
«weaker» كسلبية. أي أن استعماله كإشارة اتجاه للذهب **يقلب المعنى** في هذا النوع من العناوين.
لم أغيّر الأوزان (`kw*0.4 + fb*0.6`) لأن ذلك تغيير في سلوك A2 يتطلب قراراً صريحاً.

### 18.4 Ollama: كان ميتاً عند كل إقلاع لأن مهمته المجدولة Disabled

| القياس | النتيجة |
|---|---|
| `schtasks /query /tn OllamaServe` | `Status: Disabled` |
| `schtasks /Change /ENABLE` | `exit=1` بلا رسالة (يلزم رفع صلاحيات) |
| `D:\Ollama\start_ollama.cmd` عند تشغيله | `{"version":"0.34.2"}` بعد **95 ثانية** |
| زمن رد `llama3.2:3b` (سؤال قصير) | **50 ثانية** على CPU |

**الإصلاح**: `ops/start_ollama_hidden.ps1` (يتحقق من المنفذ أولاً فلا يبدأ نسخة ثانية) +
مُدخل `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\OllamaServe` — نفس النمط المعتمد
لـ`NexusWatchdog`، وبلا حاجة لصلاحيات إدارية. تحقق: تشغيل السكربت أعاد
`[SKIP] 11434 already listening`.

### 18.5 ما لم يُنفَّذ في هذا الجزء

- **لم يُعَد تشغيل `nexus-agents` (:9004)** — الكود الجديد (D-007) غير محمّل بعد، ويلزم إذن المالك.
- لم يُعَد تشغيل `nexus-news` (:9005) — تعديلاته تجميلية (منفذ في سجل/`__main__`) ولا تؤثر على العمل الحالي.
- لم تُمسّ أوزان Sentiment ولا `config/agents.yaml` ولا أي عتبة قرار.

### 18.6 التحقق الحي بعد إعادة تشغيل `nexus-data` الثانية (13:45–13:56 UTC)

| المؤشر | القيمة بعد الإصلاح |
|---|---|
| `/health` :9001 | `healthy`, `data_mode=REAL_MT5`, `mt5=true`, `mt5_disconnects=0` (عملية جديدة) |
| `stream:ohlcv` | `13:53:53` (كان متوقفاً عند `13:04:28`) |
| `stream:features` | `13:53:54` |
| `stream:signals` | `13:50:24` (إشارة جديدة بعد توقف 50 دقيقة) |
| `nexus:regime:current` | `TRENDING / rule_regime=TRENDING / hmm_regime=RANGING` — أي أن `shared/regime_guard.py` يرفض تجاوز HMM (احتماله 1.0 لـRANGING لكن بدون شرط التتابع) |
| السلسلة | `ohlcv.published` يعمل لكل الإطارات بما فيها M1/H1/H4 |

الباقي الوحيد: عدد أحداث `ohlcv.reconnecting_mt5` بعد 13:45 يُقاس من السجل للتأكد أن الحارس
الجديد لا يُطلق على إطارات سليمة (كانت النسخة الأولى تُطلق 10 مرات في 14 دقيقة).

### 18.7 إعادة تشغيل ثالثة لوضع النسخة الآمنة (17:44 UTC)

بعد حدث 14:00 الوحيد توقف الناشر نهائياً (كاش M1 عالق على `14:14`، لا `ohlcv.published`،
التيكات تعمل). أُعيد تشغيل `nexus-data` بإذن المالك الثالث، والنسخة المحمّلة الآن:

| المؤشر | القيمة |
|---|---|
| PID | 7900 → 9776 (17:44:36 محلي) |
| `/health` | `healthy`, `data_mode=REAL_MT5`, `mt5=true`, `mt5_disconnects=0` |
| `NEXUS_OHLCV_AUTO_RECONNECT` | غير معرّف في `.env` ⇒ `0` (الفصل معطّل) |
| الاختبارات | `tests/test_data/test_feed_watchdog.py` → **25 passed** |

**درس مسجّل**: كل محاولة «إصلاح تلقائي» من داخل حلقة النشر أثبتت أنها أخطر من العطل نفسه؛
لذلك فصلتُ بين **الكشف** (دائم وآمن) و**العلاج** (اختياري ومعطّل حتى يوجد بديل من داخل الموصل).











---

## Part 19 — اكتمال التشغيل بعد إعادة تشغيل الجهاز (2026-12-10 17:29–18:29 UTC)

بعد إعادة تشغيل الجهاز (المُدخل `NexusWatchdog` يعمل، ولا توجد `maintenance.flag`) عاد كل شيء:

### 19.1 المؤشرات الحية (مقاسة من Redis والسجل)

| المؤشر | القيمة |
|---|---|
| جميع المنافذ (9000–9008 + 3100) مفتوحة | ✅ |
| `/health` :9001 | `healthy`, `data_mode=REAL_MT5`, `mt5=true`, `mt5_disconnects=0` |
| `stream:ohlcv` | len=9863, آخر حدث 18:28:42 — **الناشر يعمل من جديد** (كان متوقفاً عند 14:56) |
| `stream:features` | len=9401, آخر 18:28:43 |
| `stream:signals` | len=962, آخر 18:26:05 |
| `stream:agent:verdict` | len=387, آخر 18:29:00 (كان frozen عند 12:56:53 قبل الإصلاحات) |
| `stream:risk:decision` | len=91, آخر 18:29:00 |
| أحداث watchdog منذ 17:29 | **صفر** — لا `ohlcv.reconnecting_mt5`، لا `stale_feed_detected`، لا `ohlcv.fetch_timeout` |

أحداث أحدث (مثال):

```
18:29:00 A7 SELL   conv 0.75 | [Institutional -15 pts: noisy Hurst / high permutation entropy]. [MTF +10 bonus: SELL aligned with HTF BEARISH]
18:26:08 A7 WATCH 0.67 | Conviction 67 below effective threshold 70 (base=70, institutional penalty=-15) for SELL.
```

### 19.2 مسميات المستهلكين الجديدة في `nexus-agents-cg`

ظهرت مسميات ثابتة: `agent-worker-DESKTOP-N599-<pid>` (مرتان). بقيت المسميات العشوائية القديمة
(124 مستهلكاً ghost من كل إعادة تشغيل سابقة) — لا تزال بعض الرسائل العالقة في PEL (55) لأن
أكثر من 10 دقائق خمول لم تمتد بعد.

### 19.3 ملفات/تغييرات هذا الجزء (مكملة السجلات السابقة)

1. `services/nexus_data/main.py` — مهلة قاطعة للجلب (`_fetch_ohlcv_with_deadline`,
   `OHLCVFetchDeadline`, تحذير `ohlcv.fetch_timeout`)؛ الكشف الدائم
   (`ohlcv.stale_feed_detected`)؛ `NEXUS_OHLCV_AUTO_RECONNECT=0` افتراضياً.
2. `services/nexus_data/mt5_connector.py` — `_kill_worker_tree` (taskkill /T /F) + انتظار القتل
   بمهلة 5 ثوانٍ (كان `await proc.wait()` غير محدود).
3. `shared/redis_client.py` — `subscribe_stream` يمرر `reclaim_min_idle_ms`/`reclaim_interval_sec`.
4. `services/nexus_agents/main.py` — اسم مستهلك ثابت، `AGENT_RECLAIM_IDLE_MS=600000`،
   إصلاح `cycle_id` قبل `try`.
5. اختبارات جديدة: `tests/test_data/test_ohlcv_fetch_deadline.py` و
   `tests/test_agents/test_agent_stream_consumer.py`.

### 19.4 اختبارات هذا الجزء (نتائج مقاسّة)

- `tests/test_data/test_ohlcv_fetch_deadline.py` + `tests/test_agents/test_agent_stream_consumer.py`
  → **11 passed** في 60.29s.
- `tests/test_data/test_feed_watchdog.py` → **25 passed**.
- `tests/test_agents/test_service_url_wiring.py` → **14 passed**.
- `tests/test_risk` (قرارات بوابة D-006) → **34 passed**.

المجموع: 84 اختباراً، لا فشل.


---

## Part 20 — التراجع عن تدريب غير موثَّق (2026-12-10)

جرّب التدريب بسكربت `scripts/train_ensemble_from_dataset.py` على dataset
`ds_72ffa0c76fd2af69877f38e5` (الأحدث الذي يجتاز بوابة القيادة كاملًا):

```
[train-ensemble] dataset=ds_72ffa0c76fd2af69877f38e5 rows=46177 features=42
[train-ensemble] DONE — 2 folds saved to models_store\XAUUSD
```

لكن:
1. الـscript خرج **exit 1** بعد الحفظ، لأن طباعة التقرير تمرر قيمة `dict` إلى `f"{v:.4f}"`.
   هذا خطأ في الطباعة فقط؛ الأصول (joblib/JSON) فُحسبت وصُدّرت.
2. الأصول الجديدة كانت في `models_store/XAUUSD\challenger\{xgboost_direction.json, rf_features.joblib, lgbm_regime.txt, isolation_anomaly.joblib, feature_names.json}`.
3. **لم تُقيَّم** هذه النماذج (لا أدوات OOS متاحة)، فلم تُرقَّم ولا تُدرج في النظام.

قرر التراجع: أُزيلت تلك الملفات (بإذن المالك) لأن قيمتها غير مؤكدة، واستُعيد المسار إلى ما كان قبل التدريب (only `lstm_sequence.pt` بقيت في `challenger\`).

**النتيجة النهائية للمشكلة (الحد الأدنى غير مستوفى):**
- أفضل نتيجة موجودة: `M15+H1` عند H=6h → PF 1.351 (≥1.25 ✓) لكن CI الأدنى = 0.66 (< 1.0 ✗).
- لا يوجد combo في التحليل يستوفي PF ≥ 1.25 و CI> 1.0 و ≥ 200 صفقة.
- لذلك: LIVE، الترقية، وعملية Git **لم تُنفَّذوا**.


---

## Part 21 — استكمال 11 ديسمبر: ترقية موثّقة، LIVE على الديمو، ونشر main

### 21.1 النماذج: تحميل وتتبع
- نُسخت ملفات `challenger\` الخمسة (تدريب `ds_72ffa0c76fd2af69877f38e5`،
  46,177 صفًا، 42 ميزة) إلى `models_store/XAUUSD\` مع نسخة احتياطية.
- التحميل المباشر والمجمّع نجح: `load_all_models` كلها True، و`nexus-ml`
  الحي أعلن `xgboost/lgbm_regime/lstm/anomaly/rf_importance/sentiment: true`.
- تقييم OOS على test (تقسيم زمني صارم):
  **acc=0.5215, AUC=0.5296** (val: 0.5333/0.5589)؛ نطاق الاحتمالات
  0.4481–0.5540. الحد الأدنى (PF≥1.25 وCI>1.0 و≥200) **غير مُدّعى**.
- كُتب `traders_metadata.json` صادق (قيم OOS الحقيقية، PF=null مع شرح)
  وحكمه `verified`: dataset معتمد بـ42 مدخلًا مطابقًا للقطعة.

### 21.2 LIVE على الديمو (مُتحقق حيًا)
- تعديلان مسبوقان باختبارات (15 passed): قفل الـexecutor صار يسمح بـlive
  على الديمو فقط ويرفض أي سيرفر حقيقي في كل وضع؛ والمدير يحترم `.env`.
- أُعيد التشغيل مُدارًا بعد قلب `.env` إلى `live` (مع `maintenance.flag`
  أثناء التبديل ثم رفعه). دليل التشغيل:
  `trading_mode_env=live, paper_demo_allowed=true, broker_connected=true,
  kill_switch=false`، و`state.json: trading_mode=live`.
  الحساب **OneRoyal-Demo** — لا أموال حقيقية في أي مسار.
- المنافذ العشرة مفتوحة، وتدفق `ohlcv→features` يعمل في الوضع الحي
  (آخر تحديثات مقاسة 17:48 UTC).

### 21.3 Git: النشر إلى main
- جرد أولي: 30 ملفًا معدّلًا + 14 جديدًا من عمل الجلسة؛ **352 حذفًا سابقًا**
  (منها `AGENTS.md` و`dashboard_backup_...`) لم تُشمل عمدًا وبقيت محلية.
- فحص أسرار على الـdiff المجهّز: **0 إصابة**. Commit ثم push رُفض أولًا
  (البعيد تقدّم بملفين CSV)، فأُعيد الأساس بـrebase نظيف (تعارض صفر)
  ونُشر: `970af740f07881ad97f3fc1c231066e3cd97f2f2` على
  `radwanmk123/Nexus-Trading-System-MT5_CLEAN@main`.
- الرابط: https://github.com/radwanmk123/Nexus-Trading-System-MT5_CLEAN/commit/970af740f07881ad97f3fc1c231066e3cd97f2f2

### 21.4 ما بقي معلقًا بصدق
- **أحكام الوكلاء**: أول دورة حية بدأت 17:44:34 ولم تكتمل بعد (>10 دقائق،
  `active_cycles=1, completed=0`) رغم حد 300 ثانية — آخر انتقال مسجل
  17:45:21. يُشتبه في زمن استجابة LLM (Ollama) داخل عقد الرسم؛ لم يصدر
  أي حكم جديد بعد في هذا الإقلاع عند كتابة هذا الجزء.
- **الحذوفات الـ352**: قرار مستقل مطلوب (تنظيف repo أم استعادة).
- **الحافة**: دقة OOS ~52% بلا PF مثبت — LIVE الحالي على **ديمو** فقط
  ولا يُقدَّم كإثبات ربحية.


---

## Part 22 — إصلاح تعليق دورة الوكلاء (LLM timeouts) واستعادة الأحكام

### الجذر
الدورة الحية بدأت 17:44:34 وعلقت >20 دقيقة بلا `cycle_timeout` رغم
`wait_for(300s)`. السبب: `asyncio.CancelledError` فرعٌ من `Exception`،
و`safe_invoke` وعقدتا الرسم تلتقطان `Exception` عامًا فتبتلعان الإلغاء
وتكملان العقد تباعًا، ولكل نداء LLM مهلة مقبس 600 ثانية.

### الإصلاح
| الملف | التغيير |
|---|---|
| `services/nexus_agents/agents/base_agent.py` | `_llm_call_timeout_sec()` + `_ainvoke_bounded()` (120ث افتراضي، `None` عند المهلة ⇒ بديل استدلالي)؛ إعادة رفع `CancelledError` في `safe_invoke` |
| `services/nexus_agents/graph.py` | إعادة رفع `CancelledError` في `regime_analysis` و`_safe`×2 |
| `.env` (محلي/متجاهل من Git) | `NEXUS_CYCLE_TIMEOUT_SEC=900` |
| `tests/test_agents/test_llm_timeout_guards.py` | 10 اختبارات جديدة |

### الدليل الحي (2026-12-11)
```
19:55:28 consumer.signal_received
19:58:18 agent.llm_timeout        ← المهلة القاطعة تعمل
20:00:29 / 20:01:15 / 20:01:45 / 20:03:47 / 20:05:53 agent.llm_timeout
20:06:00 cycle.completed          ← أول دورة تكتمل في هذا الإقلاع
20:06:05 consumer.signal_received ← الحلقة حية للدورة التالية
```
نُشر حكم جديد `NO_TRADE` (العدد 407←408) لأول مرة منذ 10 ديسمبر،
واستمرت التيارات `ohlcv→features→signals` تتقدم حتى 20:08 UTC.
الوضع الحي بقي مطبقًا بعد إعادة تشغيل الجهاز: الـexecutor أعلن
`trading_mode_env=live, paper_demo_allowed=true, broker_connected=true`.
ملاحظة جانبية: `tools.finbert_service_failed` يتكرر كل ~15 ثانية
(نداءات خدمة الأخبار) دون أن يعيق اكتمال الدورات الآن.


---

## Part 23 — FinBERT cooldown، حد رموز LLM، وتنظيف المستودع

### FinBERT
- القياس الحي: `POST :9005/api/news/analyze` ردّ 200 خلال 1.7 ثانية
  (ثانٍ: 0.5 ثانية) — الخدمة دافئة والتبادل سليم؛ الفشل المتكرر كان
  حصرًا في نافذة التحميل البارد (دقائق) بمهلة عميل 15 ثانية.
- الإصلاح: ختم فشل + نافذة تخطٍّ 60 ثانية؛ الدليل بعد إعادة تشغيل الوكلاء:
  فشل واحد مسجل عند 20:51:11 في دورة كاملة (بدل 5)، والبقية إجابات محايدة فورية.

### سرعة LLM
- حد رموز محلي 400 (قابل للضبط بالبيئة) في `_get_llm`.
- أول دورة بالكود الجديد: 20:40:46 ← 20:48:54 (`cycle.completed`)،
  مع استمرار مهل 120 ثانية على عقد المناظرة/التحكيم عند ازدحام طابور
  Ollama — أي أن الحدّ يختصر الأسوأ لكنه لا يلغي بطء النموذج المحلي.

### المستودع
- `AGENTS.md` استُعيد من HEAD (52,765 بايت) وبقي في المستودع.
- commit التنظيف `2fa5458`: 351 حذفًا مصنفًا موثقًا (بناء احتياطي/مؤقتات/
  بقايا) — بلا أي ملف تشغيل أو مصدر.
- حالة الشجرة بعدها: نظيفة عدا تعديلات الإصلاحات الحالية وملف `.reg`
  غير المتعقب واحد.


---

## Part 24 — تبديل نموذج LLM المحلي إلى qwen2.5:0.5b

### القياس (تحت حمل الإنتاج، 120 رمزًا)
| النموذج | الزمن | ملاحظة |
|---|---|---|
| qwen2.5:0.5b | 116.6ث | وسط طابور مشبع بنداءات llama |
| llama3.2:3b | 183.2ث | يتجاوز مهلة النداء 120ث عادةً |

### التبديل والأثر
- `NEXUS_LLM_MODEL=qwen2.5:0.5b` في `.env` (تجاوز عام لا يلمس `config/agents.yaml`).
- أُعيد تشغيل الوكلاء فقط (`restart_nexus_service.ps1 -Port 9004`).
- أول دورة: 21:21:28 ← 21:22:40 `cycle.completed` بلا أي مهلة (72 ثانية).
- الأحكام: العدد 412 ← 419 خلال الساعة التالية تقريبًا، بلا توقف.
- مثال المتغير موثق في `.env.example` بجانب سطر `NEXUS_LLM_MODEL`.
- الرجوع فوري: حذف السطر من `.env` + إعادة تشغيل 9004.


---

## Part 25 — بحث GitHub المقارن وقياس المرحلة 1: قاعدة M15+H1 عند 12 ساعة تتجاوز العتبة

### 25.1 ما وجدنا في المشاريع المشابهة (GitHub، مُقاس من READMEs المنشورة)
| المشروع | الفكرة القابلة للنقل | الصلة بنا |
|---|---|---|
| `Mazonia/xau-traderbot` (73 commit) | مسار قرار واحد للحي والباكتيست؛ fills عند افتتاح الشمعة التالية مع سبريد؛ بوابة مهارة للنموذج (لا تصويت دون balanced-acc ≥0.40 — ونموذجه 0.36)؛ سقوف تعرض لكل اتجاه؛ متعلم أدلة يقارن حي بـbacktest (تعليق عند t≤−2) | نموذجه عند الصدفة مثلنا (AUC 0.53)؛ الحافة عنده Trend Pullback ‏H4/D1 ‏PF 1.59 |
| `Ugochi56/Parallax` (commit واحد، استراتيجيات محجوبة) | Purged & Embargoed CV؛ 21 ميزة ثابتة متعددة الإطارات (نسب مسافة EMA ونسب ATR)؛ مدرب meta-veto من ≥80 صفقة حية مغلقة | معمارية فقط؛ لا أداء قابلًا للتحقق |
| أدبيات AFML (`hudson-and-thames/mlfinlab`، `younis-y/financial-ml-toolkit`، `landtml/quantowl`) | Triple-barrier labeling (حواجز متقلبة + حاجز زمني)، meta-labeling، purged/combinatorial CV، أوزان uniqueness، deflated Sharpe | علاج مباشر لعيب تسميتنا (أفق شمعة واحدة) |
| `freqtrade` / `NautilusTrader` / `backtest2live` | رسوم تُطبق مرتين (دخول/خروج)، نماذج انزلاق احتمالية، فحوص cost-gap/fill-gap: الباكتيست الشريطي يُجمّل النتائج | يفسر تحفظ «الحد العلوي» في Part 1 |

### 25.2 عيوبنا المُقاسة (إجابة «هل في الشفرة خطأ؟»)
نعم، أربعة تصميمية وموثقة بالأرقام — لا خطأ مطبعي واحد:
1. **تسمية أفق شمعة واحدة** (`future1` على M5): نعلّم النموذج ضجيج الشمعة التالية؛ PF خارج العينة 0.88 حتى بأرخص تكلفة.
2. **عدم تطابق أفق الاحتجاز**: الحي يُغلق بوقف/هدف ATR (وسيط الاحتجاز المقاس 20 دقيقة تاريخيًا) بينما الحافة المقاسة الوحيدة عند 6–12 ساعة.
3. **11 من 42 ميزة ثابتة صفر** في التدريب (trend_strength/score و9 عبر-أصول) — النموذج لا يستطيع تعلم بنية الاتجاه أو عبر-الأصول أصلًا؛ وحيًّا يسقط DXY لوكيل ذهبي مشتق من الذهب نفسه.
4. **قاعدة حية ضعيفة**: «أي 1 من 3» ‏PF=1.09 بينما M15+H1 ‏PF=1.36–1.60 حسب الأفق.

### 25.3 قياس المرحلة 1 (سكربت `scripts/phase1_consensus_pf.py`، OOS ‏2026)
| القاعدة/الأفق | PF@0.50 | PF-CI95 @0.50 | PF@1.00 | PF-CI95 @1.00 | n | الحكم |
|---|---:|---|---:|---|---:|---|
| M15+H1 ‏6h | 1.357 | [1.005, 1.780] | 1.311 | [0.970, 1.720] | 6,543 | هامشي |
| **M15+H1 ‏12h** | **1.600** | **[1.119, 2.265]** | **1.562** | **[1.090, 2.218]** | 6,543 | **يتجاوز** |
| M15+H1+H4 ‏12h | 1.539 | [0.949, 2.476] | 1.504 | [0.925, 2.414] | 3,059 | ✗ CI |
| أي1من3 ‏12h (الحية) | 1.293 | [1.015, 1.617] | 1.263 | [0.990, 1.578] | 22,931 | هامشي |

تحفظات غير مخفية: تداخل الصفقات (كل شمعة مؤهلة = تراكم مراكز ما لم توضع سقوف تعرض)، غياب تكلفة التبييت لليلة/12 ساعة، وسيناريو الانزلاق القديم المقاس من 23 تنفيذًا فقط (PF=1.16 عند 12h) يحتاج إعادة قياس بعينة أكبر قبل أي اعتماد.

### 25.4 خطة التجاوز (مراحل ببوابات قياس)
1. **أكواد القياس أولًا**: سقوف تعرض لكل اتجاه + محاكاة تبييت وانزلاق مُعاد قياسه؛ إعادة حساب PF-CI — لا تغيير سلوك بعد.
2. **تصحيح التسمية**: triple-barrier على مجموعة M15 المعتمدة `ds_2db1cf11213d44d3f25641b1` بحاجز زمني 12 ساعة وحواجز ATR، مع purged CV (فجوة ≥ طول الأفق) — تدريب يحتاج إذنًا صريحًا.
3. **تصحيح الميزات**: حساب الـ11 الميتة زمنيًا بشكل صحيح أو حذفها من العقد؛ ميزات ثابتة (نسب EMA-distance/ATR) على نمط Parallax.
4. **الربط الحي** (قرار منفصل): قاعدة M15+H1 + أفق 12 ساعة في مسار الإشارة مع سقوف تعرض ومتعلم أدلة (تعليق عند t≤−2 حيًّا مقابل المتوقع).
5. **بوابة القبول**: لا ترقية ما لم يجتز PF≥1.25 وCI الأدنى>1.0 وn≥200 خارج العينة بالتكاليف الواقعية الكاملة.


---

## Part 26 — المرحلة 1 كاملة: محاكاة واقعية (سقوف تعرض + تبييت + انزلاق)

السكربت: `scripts/phase1_realistic.py` (قراءة فقط على DuckDB).

### مواصفات مقاسة حيًّا من MT5
`trade_contract_size=100`، ‏`swap_long=-66.8`، ‏`swap_short=+27.9`
(USD/لوت/يوم، mode=1)، ‏`swap_rollover3days=3`، سبريد 28 نقطة (0.28).
التبييت يُحسب عند حدود 22:00 UTC مع تثليث الأربعاء.

### إعادة قياس الانزلاق — محاولة موثقة وفشلها الصادق
فُتحت 28 صفقة افتتاح (90 يومًا) من سجل التنفيذ؛ بمطابقة الدقيقة عبر
إزاحات −3..+3 ساعات لم تُطابق إلا صفقة واحدة داخل نطاق البيانات
(ينتهي 2026-11-20، وأغلب الصفقات بعده). لذلك بقي الانزلاق شبكة
سيناريو (0 / 0.5 / 1.0 لكل جهة) بدل رقم مُعاد قياسه.

### النتائج (OOS ‏2026، الأساسي = سقف 1/اتجاه + انزلاق 0.5/جهة + تبييت + سبريد)
| القاعدة/الأفق | PF | ‏PF-CI95 | n | الحكم |
|---|---:|---|---:|---|
| M15+H1 ‏12h | 1.327 | [0.961, 1.880] | 270 | ✗ CI أدنى <1 |
| M15+H1 ‏12h (بلا سقف) | 1.535 | [1.070, 2.183] | 6,543 | ✔ شكليًا (تكديس غير واقعي) |
| M15+H1 ‏6h | 1.134 | [0.857, 1.482] | 388 | ✗ |
| أي1من3 (الحية) ‏12h | 1.072 | [0.862, 1.308] | 599 | ✗ |

### الاستنتاج
- أثر التبييت وحده صغير على الخليط (طويل يدفع، قصير يكسب) — لم يكن هو القاتل في المرحلة 1؛ القاتل هو **سقف التعرض**: 96% من الإشارات تُرفض، فتنكمش العينة وتتسع الثقة.
- الحافة عند 12 ساعة ذات اتجاه حقيقي (PF نقطي 1.27–1.39 عبر السقوف والانزلاقات) لكنها **غير مثبتة إحصائيًا بقيود واقعية**.
- الخطوة التالية المثلى: (أ) تمديد البيانات الحية بعد 2026-11-20 لرفع القوة وإتاحة قياس انزلاق حقيقي، (ب) اختيار الإشارة الأجود داخل النافذة لا الأول، (ج) إعادة تدريب triple-barrier على M15 المعتمدة — وكل تغيير سلوك حي يحتاج إذنًا صريحًا منفصلًا.


---

## Part 27 — المرحلتان 2 و3: اختيار الإشارة وإعادة التسمية Triple-Barrier

### الانزلاق المُعاد قياسه (تصحيح خطأ مطابقة)
المطابقة الأولى أعطت 1/28 لأن توقيتات الصفقات دقائق حرة بينما مفاتيح
الشموع كل 5 دقائق؛ وبعد التقريب لحد الشمعة وإزاحة الوسيط −2 ساعة:
**28/28 مطابقة، وسيط الانحراف الضار 0.745 USD/oz لكل جهة** (متوسط 0.509).
اعتمد كسيناريو أساسي في محاكاة الاختيار، مع بقاء شبكة 0/0.5/1.0 للمقارنة.

### اختيار الإشارة (`scripts/phase2_selection.py`، ‏M15+H1، سقف 1/اتجاه)
| المتغير | الأفق | PF | ‏CI95 | n | الحكم |
|---|---|---:|---|---:|---|
| V0 أول-حضور | 12h | 1.309 | [0.950, 1.771] | 287 | ✗ CI |
| V1 ‏+H4 | 12h | **1.527** | [0.981, 2.435] | 130 | ✗ n وCI |
| V2 ‏+إزاحة | 12h | 1.280 | [0.873, 1.890] | 222 | ✗ |
| V4 أفضل-النافذة | 12h | 1.282 | [0.964, 1.722] | 321 | ✗ (أسوأ من V0) |
| V1 ‏+H4 | 6h | 1.402 | [0.915, 2.024] | 179 | ✗ |

أفضل نافذة بالاختيار (HTF ثم إزاحة) أضرت بأكثر مما نفعت — تأخير الدخول
يكلف أكثر مما يكسب الانتقاء. بوابة الإزاحة أضرت أيضًا.

### Triple-Barrier (`scripts/phase3_triple_barrier.py` على `ds_2db1` ‏M15)
حواجز 2×ATR (ربح) / 1×ATR (وقف) / 48 شمعة (12h)، أحداث باتجاه القاعدة
الاتجاهية، purging عند حدود التقسيم:
- معدل فوز TB الأساسي 0.323 (بناءً على عدم تناظر الحواجز 2:1).
- نموذج XGBoost المنظّم: **AUC اختبار 0.4799** — ترتيبه أسوأ من الصدفة؛
  دقة 0.6399 خداعة (أغلبية الأصوات «خسارة» نسبتها 67%).
- تداول: PF=0.860 ‏(cap1، عتبة 0.5، n=49) و0.548 بلا سقف — فشل قاطع.

### الخلاصة عبر المراحل الثلاث
لا ML بالتسمية القديمة ولا بالتسمية الجديدة يجتاز؛ الحافة الوحيدة
ذات الاتجاه الموجب باستمرار هي **قاعدة الاتجاه متعدد الإطارات عند
أفق 12 ساعة**، وبوابتها المتبقية إحصائية (CI الأدنى 0.95–0.98 بدل >1،
وعينة V1 ‏n=130 بدل ≥200). درس Mazonia المقابل: نماذجهم عند الصدفة
أيضًا (0.36)، وحافتهم من Trend Pullback على H4/D1 بسنوات 2005–2026 —
أي أن الحل الأرجح لدينا هو **تاريخ أطول من الترمينال نفسه** (H4/D1
لسنوات عبر `get_ohlcv_range`) لبناء عينة 500+ صفقة اتجاهية، لا مزيد
من هندسة التسميات على 17 شهرًا من البيانات.
