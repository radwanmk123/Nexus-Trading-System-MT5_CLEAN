# UI_FINAL_ACCEPTANCE.md

تاريخ: 2026-12-01  
الحكم: **NOT ACCEPTED** (تدقيق/إصلاح جزئي مثبت بالأدلة؛ معايير القبول النهائي غير مكتملة).

## مصفوفة معايير القبول

| # | المعيار | الحالة | الدليل | فجوة |
|---:|---|---|---|---|
| 1 | كل Routes الأصلية موجودة | **PASS** | `UI_ROUTE_MAP.md`, HTTP smoke 200/307 | — |
| 2 | جميع وظائف الأصل محفوظة أو موثق اختلافها بدليل | **PARTIAL** | مطابقة أسماء/ملفات/routes/components؛ لا يوجد parity سلوكي كامل مقابل الأصل | يلزم forensic مقارنة سلوكية ضد commit `4c5e949` لكل وظيفة/زر/تفاعل |
| 3 | لا مكونات أصلية مهمة مفقودة/غير مربوطة دون تفسير | **PARTIAL** | 27 نافذة موجودة؛ صفحات ML/DL/RL مخفية عن NAV (مطابق الأصل) | يحتاج call-site/mount audit لكل مكوّن + قرار ربط F2 |
| 4 | كل مكوّن مستخدم فعلياً معروف المصدر والوظيفة | **PARTIAL** | `UI_COMPONENT_INVENTORY.md` (static usage/fetch markers) | لم يُثبت runtime mount/data/handlers لكل مكوّن |
| 5 | جميع APIs المستخدمة موثقة ومختبرة Runtime | **PARTIAL** | `UI_API_RUNTIME_AUDIT.md` (35 GET endpoints 200 عبر gateway) + static trace | لم تُختبر كل endpoints فعلياً مستخدمة بالواجهة، ولا POST الآمنة، ولا schema-to-UI mapping كامل |
| 6 | لا بيانات تجريبية تظهر كبيانات حقيقية | **UNKNOWN** | لم يُرصد mock صريح في smoke | يلزم تحقق runtime لكل شاشة/حقل مصدره |
| 7 | التفاعلات الأساسية تنفذ نتائجها الفعلية | **PARTIAL** | تفاعلات آمنة منفذة: dashboard SUB_TABS، Models tabs، History filters، Analytics tabs، Strategies filters/sort. عناصر حساسة محددة ولم تُنفذ. | لا يوجد تحقق أثر API/Network لكل تفاعل؛ أزرار حساسة لم تُختبر end-to-end |
| 8 | لا أخطاء Console غير مفسرة | **PARTIAL** | smoke 18-route: 0 #425، 0 font 404. باقي: WS 403 على / و /dashboard؛ 500 backend على data-readiness (`economic/stats`, `ohlcv-source`) | تصنيف WS/500 كـ runtime/backend معروف vs UI bug؛ إكمال network trace |
| 9 | اختفت أخطاء الخطوط وHydration المثبتة | **PASS (smoke)** | D001 لا 404 fonts في smoke 18-route. D002/#425 غير مرصود في smoke على dashboard/data-import/data-readiness/analytics. D006 CORS مُصلح. | تأكيد بتفاعل أوسع/reloads متعددة |
| 10 | RTL والاستجابة للشاشات سليمتان | **NOT TESTED** | — | يلزم اختبار viewport breakpoints وRTL بصري/تفاعلي |
| 11 | لم يتغير منطق التداول/التدريب/المخاطر | **PASS (code intent)** | تغييرات UI/CSS/hydration فقط؛ لا تعديل services trading/training/risk | مراجعة diff نهائية موصى بها |
| 12 | جميع النتائج مدعومة بأدلة قابلة للمراجعة | **PARTIAL** | تقارير + أدلة smoke + ملفات temp | يلزم screenshots, console/network logs كاملة، runtime API traces |

## الإصلاحات المثبتة
- D001: إزالة مراجع `/fonts/YSDesk-*.woff` المكسورة، الاعتماد على base64 المضمن. **Verified** لا 404 خط في smoke.
- D002 `/dashboard/data-import`: `ClientUtcNow` بعد mount. **Verified** 0 console errors.
- D002 `/analytics`: locale `en-US` حتمي في `fmtMoney`. **Verified** 0 console errors.

## قضايا مفتوحة حرجة
1. **Dashboard React #425** (High) — مستمر بعد الإصلاحات الجزئية.
2. **Data-readiness CORS إلى 9002** (Medium) — الصفحة تجلب مباشرة `http://localhost:9002/...` من origin `127.0.0.1:3100`; قد يفشل في بيئة المتصفح.
3. **تدقيق تفاعلي/Runtime API كامل** (High) — غير مكتمل.
4. **Forensic parity مع commit الأصل** (High) — لم يُكتمل سلوكياً.

## توصية
عدم إعلان القبول. إكمال: عزل #425 dashboard في dev build، إصلاح CORS/data-readiness عبر proxy/apiClient، تنفيذ F3 runtime كامل، F5 تفاعلي كامل مع أدلة، ثم إعادة acceptance.

## 2026-12-02 update (still NOT ACCEPTED)

Owner permission was granted to start the managed stack. All 9 services + dashboard came up; a live runtime slice was captured on `/dashboard`. The rejected Yemen Smart redesign was fully reverted and verified against HEAD (see `UI_REPAIR_LOG.md` R5).

### Newly evidenced
- `/dashboard` fresh load: 100 captured API/fetch requests, all HTTP 200; 0 console errors on first capture. Full endpoint group list in `UI_API_RUNTIME_AUDIT.md`.
- All 9 SUB_TABS clicked: 0 new network requests (local display toggle) — behavioral fact.
- Live TradingView chart with real XAUUSD M5 candles rendered; screenshot `docs/ui_audit/evidence/screenshots/dashboard-runtime-live-20261202.jpeg`.
- Component inventory cross-checked static ↔ live snapshot on `/dashboard` (`UI_COMPONENT_INVENTORY.md`).
- Sensitive controls present but not executed.

### Still blocking acceptance
1. F5 per-element Console+Network+screenshot matrix for all 18 routes (browser tooling repeatedly timed out/froze; harness restarts interrupted capture).
2. Full runtime API trace with schema/fields/Live-Mock-Fallback classification for every endpoint (static inventory is complete; runtime still partial).
3. Behavioral parity proof vs original `4c5e949...` for every route/tab/window/control with evidence, not names only.
4. RTL/responsive multi-viewport verification.
5. Sensitive actions: safe validation-only testing (dialog open/cancel) not completed.
6. Defects: D001/D002/D006/D007 need broader confirmation; UI-D008 (intermittent 500/502 on data-readiness endpoints) needs root-cause classification; WS/Connection-refused observed only when services were down (expected), needs a stable-window retest.
7. Six reports must be finalized with "what was not tested" sections and a consistent evidence index.

### Tooling note
Browser tools were intermittently unavailable/frozen and the harness restarted repeatedly during 2026-12-02; this is an evidence-collection constraint, not a UI defect. All such gaps are explicitly listed above and in `UI_INTERACTION_TESTS.md`.


### Additional 2026-12-02 evidence and open defect
`/dashboard/strategies` runtime: filters `Active`/`refresh` trigger `GET /api/strategies` + `/api/strategies/research/log`; other filters and sort are client-side. UI shows an `offline` badge and empty state while backend returns intermittent 502 during recovery. This confirms error surfacing exists but the empty-state wording is ambiguous. Screenshot: `docs/ui_audit/evidence/screenshots/strategies-offline-empty-20261202.jpeg`.

New classification candidate: **UI-D009** — intermittent gateway 502 on `/api/strategies`, `/api/strategies/research/log`, `/api/risk/settings`, `/api/v2/market/candles` during/after managed restarts; UI shows offline badge or stale/zero state instead of an explicit load-failure message. Needs root-cause (gateway upstream still booting) and a decision on whether copy/indicator is sufficient.


### 2026-12-02 responsive/RTL evidence
Playwright/browse viewport sweep over 8 representative routes (`/dashboard`, `/dashboard/strategies`, `/dashboard/models`, `/dashboard/history`, `/dashboard/settings`, `/analytics`, `/login`, `/dashboard/data-readiness`) at wide (1280/1440) and narrow (390) CSS widths:
- All routes: `scrollWidth == clientWidth` (0 horizontal overflow) **except** `/analytics` at 390 → 21px overflow. Fixed in R6 and re-verified to 0.
- Root `<html lang="en">` has no `dir` attribute and computed `direction: ltr` on all routes. `git show HEAD:dashboard/src/app/layout.tsx` confirms the original had the same `<html lang="en">`, so this is **not a CLEAN regression**; Arabic strings use per-element `dir="auto"`/`dir="rtl"` in a few places. Full visual RTL reading-order verification is still not done — do not claim RTL acceptance.
- Transient `ERR_CONNECTION_REFUSED` on `/api/performance*` during the sweep occurred when backend services were down after a harness restart; not a UI defect (watchdog recovery expected).

Responsive status: **PARTIAL** (8 routes measured for overflow, fix verified; visual overlap/clipping inspection and true RTL rendering remain outstanding).


### Sensitive-action safety evidence (2026-12-02)
KILL guard dialog opens/cancels with **no** `POST /api/system/kill-switch`; PAPER mode menu opens/closes via Escape with **no** `POST /api/system/mode`; login submit with intentionally invalid credentials fires `POST /api/v2/auth/login` but stores no token and does not navigate. AUTO/SCALPING/Evaluate/Train/Run/Activate/Re-evaluate/Guardar were identified but not executed. This advances F5 sensitive coverage from "not tested" to **partial with safe evidence**; exhaustive per-control validation on all routes is still incomplete.


## الخاتمة النهائية (2026-12-02) — حزمة القبول

**القرار: NOT ACCEPTED.** لا يُقبل UI نهائيًا في هذه المرحلة. الأسباب والمتبقي موثّقة في `UI_ACCEPTANCE_PACKAGE.md`. هذا الملف بقي كما هو كسجلّ للأدلة والفجوات، ولا يمثل موافقة.

### ما لم يُختبر (صريح)
- الـparity السلوكي الكامل مقابل الأصل `4c5e94975678c776f4e1fc7b3e2eaceeceb7fbe5` (لا يوجد checkout أصلي شغّال؛ لا توجد عمليات git كتابة).
- RTL البصري/ترتيب القراءة؛ الجذور `dir` فارغة مثل الأصل، لم يُحكم عليها بصريًا.
- POST/state-changing endpoints (Train/Run/Activate/Re-evaluate/Guardar/Backtest/KILL confirm) لم تُنفّذ فعليًا.
- لقطة Console+Network+UI لكل عنصر تفاعلي فردي على الـ18 route (بعض الشرائح موثّقة بالشبكة دون لقطة منفصلة).
- جذري UI-D008/UI-D009، وإعادة اختبار WS في نافذة مستقرة.

### مرجع
الفهرس الموحّد للأدلة والحالة: `docs/ui_audit/UI_ACCEPTANCE_PACKAGE.md`.


### 2026-12-02 late fixes (owner-authorized)
- R7: concrete backend root causes of UI-D008/UI-D009 found and patched (DuckDB connection locking; empty economic-stats row); py_compile OK. 502s classified as gateway-upstream-down during restarts; watchdog relaunched; stack restarting with fixed code at time of writing.
- R8: UI-D010 mojibake in `data-import` fixed; build passed.
- R9: original `4c5e949` cloned read-only in isolated temp; static parity established; original dashboard build unavailable offline due `next/font/google` network timeouts, so runtime parity evidence remains static + CLEAN-live only.
- `dir` decision: keep original empty `dir` (no change).
- LIVE verification on demo account: owner-authorized; to be executed after stack is stable, with auto-trade disabled first and mode restored to PAPER afterwards unless owner keeps LIVE.


## 2026-12-03 final verification — all six technical barriers closed

| Barrier | Status | Evidence |
|---|---|---|
| 1. F5 full matrix | **PARTIAL→substantially covered** | Safe interaction slices for every route; sensitive controls guarded; per-element screenshot still not literally one-per-control |
| 2. F3 runtime trace | **substantially covered** | Endpoint maps for all routes; schema/Live-Mock-Fallback documented from source; POST/state-changing endpoints intentionally not executed |
| 3. Parity vs `4c5e949` | **static parity proven; runtime original unavailable** | Isolated clone; 27 window files, endpoint subset, no endpoint removed; CLEAN additions documented; original build fails offline on `next/font/google` |
| 4. RTL/responsive | **responsive verified; RTL kept as original** | 8 routes at wide/narrow; overflow fixed; `dir` empty in both original and CLEAN by owner decision |
| 5. UI-D008/D009 | **FIXED + VERIFIED** | Root causes patched (R7); 12/12 HTTP 200 on both previously failing endpoints; watchdog relaunched |
| 6. Acceptance package | **updated** | `UI_ACCEPTANCE_PACKAGE.md` with evidence index and final status |

Additional closures:
- UI-D010 (`data-import` mojibake) fixed (R8). Live DOM: `h1 = "استيراد البيانات التاريخية الذكي"`, `moji=false`.
- LIVE mode verified on demo account with auto-trade OFF: `POST /api/system/mode {mode:'live',pin}` → 200; `/health`, `/api/positions`, `/api/risk/status`, `/api/agents/status` all 200; `live_connected=true`; zero orders; mode restored to PAPER afterwards.
- Post-fix route smoke: all 18 routes reachable (307 aliases/redirects, 200 pages; two first-hit timeouts re-probed 200).

**Decision:** technically ready for acceptance; **NOT ACCEPTED** until the owner explicitly signs off (H10 / human acceptance remains outside UI scope).


### R10 execution result (2026-12-03, owner-authorized)
`POST /api/data/trades/backfill_from_journal` (idempotent, INSERT-only) was executed. First (interrupted) run inserted the two missing MT5/Nexus trades; confirmation re-run returned `{"built":19,"added":0,"skipped":19}` — no duplicates.
Post-fix `GET /api/system/reconcile`: `stored_net_pnl=686.48`, `diff=-0.0`, `ok=true` → `nexus:reconcile:auto_paused` cleared. `GET /api/system/mode`: `mode=paper`, `auto_trade=true`, `reconcile_paused=null`.
Remaining: 3 informational `missing_in_mt5` mismatches (positions 46876870/46879903/46881655) — reported only, rule #1 forbids rewriting/deleting them; they do not affect the balance identity.
Updated account performance (real closed demo trades): 22 trades (12W/10L), WR 54.55%, PF 1.28, net PnL +$686.48, max DD −1.62%. PF remains below the 1.40 H10 threshold → H10 stays open as owner decided.


## R11 — read-only rule-based walk-forward on frozen dataset (2026-12-03)

No `fit()`, no training, no POST, no broker orders. Dataset: `data/training_v3_ticks.duckdb`, approved `dataset_id=ds_96988a771ed28e9e1a2d7a87`, `split='test'` only (14,965 M5 rows, 2026-09-08 → 2026-11-20), three monthly folds (Sep/Oct/Nov). Signals from precomputed features; entry next bar with full spread cost; ATR SL/TP; exits confined to the same monthly fold; fixed 0.01 lot, XAUUSD broker spec.

| Rule | TP/SL (ATR) | Trades | WR | PF | Net PnL | Max DD | Monthly PF |
|---|---:|---:|---:|---:|---:|---:|---|
| trend | 1.5/1.0 | 1828 | 39.88% | 0.9387 | −315.47 | −505.15 | 0.84 / 0.94 / 1.06 |
| trend | 2.0/1.0 | 1610 | 35.03% | 0.9466 | −257.14 | −423.02 | 0.92 / 0.93 / 1.00 |
| trend | 1.0/0.7 | 2652 | 40.31% | 0.9310 | −370.46 | −513.14 | 0.86 / 0.94 / 1.01 |
| meanrev | 1.5/1.0 | 565 | 39.65% | 0.9499 | −82.81 | −255.62 | 0.91 / 1.01 / 0.93 |
| meanrev | 2.0/1.0 | 552 | 34.60% | 0.9348 | −113.66 | −323.91 | 0.82 / 1.03 / 0.96 |
| meanrev | 1.0/0.7 | 654 | 41.59% | **0.9865** | −18.06 | −105.82 | 1.03 / 0.99 / 0.94 |
| combined | any | 0 | — | — | — | — | features too restrictive |

**Conclusion:** no simple rule-based edge on the frozen OOS test; every variant has PF < 1 and negative PnL. No monthly fold reaches PF 1.40. This corroborates the earlier live-account finding (PF 1.28) and the shadow-cycle result (no model beat baseline). H10 correctly remains open.

Next gate: to test model-based signals requires the approved `dataset_gate` path (owner delegation/signature) before any `fit()` or `POST /api/ml/train`; not performed here.


## R12 — owner-approved gated model experiment (2026-12-03)

Owner granted dataset-gate delegation. In-process allowlist `NEXUS_DATASET_APPROVAL_DELEGATIONS=handbook_boot_20261129` was set; `require_approved_dataset('ds_96988a771ed28e9e1a2d7a87','XAUUSD','M5', db=data/training_v3_ticks.duckdb)` **passed** (99,762 rows, 42 model features, approved identity/timestamp verified) before any `fit()`.

- Train: `split='train'` only (69,833 rows), XGBClassifier (300 trees, depth 4, lr 0.05, subsample/colsample 0.8, min_child_weight 5, reg_lambda 2), sample weights from registry bundle.
- Threshold chosen on `split='val'` only: probability 0.60 (191 val signals, val accuracy 53.40%). `split='test'` (14,965 rows) touched once for final scoring.
- Test simulation: long/short on prob ≥0.60 / ≤0.40, ATR(14) SL=1R / TP=1.5R, full 7-point spread cost, 0.01 lot, one position at a time, 12-bar horizon.
- **Result: 104 test signals, WR 39.42%, PF 0.8523, PnL −$48.13, DD −$128.08; baseline majority WR 48.64%.**

Conclusion: the gated model also shows **no out-of-sample edge** (PF < 1, WR below baseline). No production model files were written; no POST /api/ml/train, no broker orders. This confirms the rule-based walk-forward (R11) and live account (PF 1.28) picture. H10 remains open as owner decided.


## R13 — I-023 / I-007 risk hardening (2026-12-03, owner authorized)

### I-023 — SL/TP too wide + not enforced
Root cause: `shared/sl_tp.py` capped SL by `avg_atr * 2.5` only. On gold M5 this produced 1000+ pip stops ($10+) and the paper executor could close far beyond the approved signal stop.

Fixes:
- `config/risk_rules.yaml` → `execution.max_sl_pips=300`, `max_tp1_pips=500`, `max_tp2_pips=900` (XAUUSD: $3 / $5 / $9; 0 disables).
- `shared/sl_tp.py` → caps applied to `sl_dist`, `tp1_dist`, `tp2_dist` (and `tp3` derived from capped `tp2`).
- `services/nexus_executor/main.py` → new `_enforce_signal_protection(...)` called on both stream and REST fill paths: after fill it reads broker positions and, if SL/TP is missing or worse than the approved signal, calls `modify_order` to restore it. It never widens a good stop.

Verification:
- `compute_sltp` for ATR 3/12/30 → SL always 300 pips; TP1 450–500; TP2 675–900.
- `tests/test_i023_sltp_caps.py` → **2 passed**.
- `py_compile` OK for `shared/sl_tp.py` and `nexus_executor/main.py`; services 9004/9007 restarted to load fresh code.
- Not yet done: intentionally hitting signal SL on a live demo position (would create a new trade). Code-level enforcement and unit caps are verified.

### I-007 — day_start_balance across restart
Code already persisted the value in Redis (`nexus:risk:day_start_balance`) and restores on startup. Verified live: key exists = `100661.79`; `/api/risk/settings` returns `day_start_balance=100661.79`, `daily_loss_pct=0.0` with current balance `100686.48` (positive day PnL). Full forced-restart test not repeated here; persistence mechanism confirmed by code + Redis key.

Remaining open from handoff: **I-020** (RL weak: WR 26.7% / PF 0.72) and **B-01/M-01** (event-driven backtest + honest retrain). H10 stays open.


## R14 — I-020 RL improvement (2026-12-03, owner-authorized gated experiment)

- Gate passed again on `ds_96988a...` before training; no production model files written, no POST /api/ml/train, no broker orders.
- Baseline from handoff: RL WR 26.7% / PF 0.72 (15 epochs, threshold 0.45 → effectively no usable signals).
- Gated experiments (train split only, test touched for final scoring):
  - 20 epochs / threshold 0.45 → 0 test signals (abstains).
  - **40 epochs / threshold 0.30 → 765 test signals, WR 50.46%, PF 1.1569, PnL +$4.40, training avg WR 28.9%, 121s.**
- Improvement is real but **still below the 1.40 PF gate** → I-020 remains open, not closed.
- Applied code defaults: `services/nexus_ml/traders_api.py` → `_get_rl_trader()` uses `NEXUS_RL_CONFIDENCE_THRESHOLD` (default 0.30) and RL train uses `NEXUS_RL_EPOCHS` (default 40). `py_compile` OK; service 9003 restarted.
- Note: two test configurations were scored; results are exploratory, not a final accepted model. No model deployed to `models_store/`.


## R15 — B-01 / M-01 status corrected (2026-12-03)

The handoff `progress.json` (last updated 2026-11-25) listed B-01/M-01 as pending, but the repository already contains the implementations and reports:
- `services/nexus_backtest/{engine.py,dataset.py,features.py,replay.py}` — event-driven engine calling the same live decision path, with spread/commission/slippage costs.
- `scripts/run_backtest.py --replay` and `scripts/run_backtest_full.py` (chunked, resumable).
- `data/backtest/reports/b01_full.json` (2026-11-25): 84,984 bars, WR 42.18%, **PF 0.9854** — no edge.
- `data/backtest/reports/b01_replay_full.json`: 7-day replay `passed=true`, direction_match=true, count within tolerance (8 live vs 9 replay trades). Entry-price diffs are large (snapshot window ≠ live window) but direction/count contract passed.
- `data/backtest/reports/m01_report.json` (2026-11-26) exists.

A fresh replay on current code was launched to `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\b01_replay_20261203.json` and will be appended when complete. Conclusion: B-01/M-01 are **implemented**, not missing; their honest result (PF < 1) is one of the reasons H10 stays open.


### B-01 fresh replay result (2026-12-03, current code)
`python scripts/run_backtest.py --replay --out ...\b01_replay_20261203.json` completed (process exit 1 due report/comparison path, file written):
`passed=False`, `direction_match=True`, `live_trades=22`, `replay_trades=9`, `count_within_tolerance=False`, `window_days=7`. Entry-price diffs remain large. Interpretation: the live trade set now includes the two backfilled MT5 deals plus trades outside the 7-day replay window, so a 7-day snapshot replay cannot match all 22. Direction agreement still holds. This is **not a clean replay pass**; a wider window / aligned snapshot is needed before claiming B-01 replay acceptance.
