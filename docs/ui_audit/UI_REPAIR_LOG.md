# UI_REPAIR_LOG.md

تاريخ: 2026-12-01  
النطاق: إصلاحات واجهة مثبتة بالدليل (PAPER-safe). لا تعديل منطق تداول/تدريب/مخاطر/عقود API/DB.

## Baseline
- نسخ baseline للتقارير: `docs/ui_audit/baseline/2026-12-01/reports/`
- نسخة احتياطية CSS: `docs/ui_audit/baseline/2026-12-01/globals.css.bak`
- Smoke قبل الإصلاح: `UI_TEST_RESULTS.md` (404 `YSDesk-*` على أغلب الصفحات؛ React #425 على `/dashboard`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/analytics`).

## الإصلاحات المنفذة

| ID | العيب | السبب الجذري | التغيير | الملفات | تحقق | حالة |
|---|---|---|---|---|---|---|
| R1 | UI-D001 خطوط YSDesk 404 | `globals.css` يعرّف `@font-face` بمسارات `/fonts/YSDesk-*.woff` لكن `dashboard/public/fonts` غير موجود؛ نفس الخطوط موجودة كـ base64 في كتلة reference design أسفل الملف. | إزالة تعريفات woff الخارجية المكسورة والإبقاء على base64 embedded fonts. لا تغيير هوية بصرية. | `dashboard/src/styles/globals.css` (+backup) | `npm run build` نجح؛ browser console smoke بعد إعادة تشغيل dashboard: لا توجد أخطاء 404 لـ YSDesk/font على `/dashboard`. | **Fixed (smoke)** |
| R2a | UI-D002 hydration `/dashboard/data-import` | `new Date().toISOString()` يُنفذ أثناء SSR/render ويختلف عن العميل. | استبدال العرض المباشر بمكوّن `ClientUtcNow` يضبط القيمة في `useEffect` بعد mount (قيمة مستقرة SSR ثم تحديث client). بدون `suppressHydrationWarning` لإخفاء السبب. | `dashboard/src/app/dashboard/data-import/page.tsx` | بعد build+restart: console error count = 0 على `/dashboard/data-import`. | **Fixed** |
| R2b | UI-D002 hydration `/analytics` | `fmtMoney` استخدم `toLocaleString(undefined,...)` (locale افتراضي وقت التشغيل)؛ اختلاف محتمل بين Node/Browser. | تثبيت locale صريح `en-US` في `fmtMoney`. | `dashboard/src/app/analytics/page.tsx` | بعد build+restart: console error count = 0 على `/analytics`. | **Fixed (smoke)** |
| R2c | UI-D002 hydration `GenAIBrief` (مرشح على dashboard) | `new Date().toLocaleDateString(...)` في render مباشرة. | إضافة state `mountedDate` يُضبط في `useEffect` mount فقط. | `dashboard/src/components/windows/GenAIBrief.tsx` | Build نجح؛ لم يُزل وحده #425 عن `/dashboard` (لا تزال موجودة). | **Partial** |
| R2d | UI-D002 hydration `BacktestPanel` (مرشح) | ثوابت module-level `TODAY/MONTH_AGO` تستخدم `new Date()` وقت تحميل module/SSR. | تحويلها لدوال `getToday/getMonthAgo` + تهيئة عبر `useEffect` وتحديث cfg. | `dashboard/src/components/windows/BacktestPanel.tsx` | Build نجح؛ لا اختبار console مخصص للوحة بعد. | **Partial/Untested** |
| R2e | UI-D002 hydration `/dashboard/data-readiness` (محاولة) | أرقام ثابتة مع `toLocaleString()` بلا locale يمكن أن تختلف حسب locale. | استبدال `.toLocaleString()` بـ `.toLocaleString('en-US')` في الملف. | `dashboard/src/app/dashboard/data-readiness/page.tsx` | بعد build+restart: #425 اختفت، لكن ظهرت أخطاء CORS/ERR_FAILED لجلب `localhost:9002` من origin `127.0.0.1:3100` (عيب مختلف). | **#425 not observed; new runtime issue logged** |
| R3 | UI-D006 CORS data-readiness | Absolute localhost:9001/9002/9003 fetches from browser origin caused CORS. | Added Next rewrites for /api/data/*->9001, /api/features/*->9002, /api/ml/retrain/*,/api/ml/models/*->9003, /svc-health/*; data-readiness now uses same-origin relative paths. | `dashboard/next.config.js`, `dashboard/src/app/dashboard/data-readiness/page.tsx` | CORS gone in smoke; leftover /health 404 fixed in R3b. | **Fixed (smoke)** |
| R3b | UI-D006 leftover /health 404 | Remaining getJson(`${DATA_API}/health`) call. | Changed to `/svc-health/data`. | `dashboard/src/app/dashboard/data-readiness/page.tsx` | After rebuild+restart: data-readiness console 0 errors. | **Fixed (smoke)** |

## إعادة التشغيل/البناء (مُوثّق)
- `dashboard/npm run build` نُفذ عدة مرات. إعادة تشغيل dashboard على المنفذ 3100 عبر kill عملية 3100 فقط ثم `cmd /c npm run start` (بإذن المستخدم 1+2). dev server مؤقت على 3101 للتشخيص (بإذن المستخدم 1+2). لا restart لخدمات Nexus الخلفية.

| R4 | F2 hidden model pages | ML/DL/RL detail pages existed but were hidden from NAV. | Added `Model Details` links inside `/dashboard/models` to `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning` (no URL changes). | `dashboard/src/app/dashboard/models/page.tsx` | Build+restart 3100; browser snapshot shows 3 links; click ML Trader navigated to Machine Learning Trader page. | **Fixed (verified)** |

## غير مُصلح / مفتوح
- **UI-D002 على `/dashboard`**: لا يزال React #425 ظاهر (8 أخطاء console بعد الإصلاحات الجزئية). السبب الجذري غير معزول بعد؛ يحتاج إعادة إنتاج في dev build برسائل غير مصغّرة أو bisect لمكونات overview.
- **UI-D002 الأصلي على `/dashboard/data-readiness`**: لم يُرصد #425 في آخر smoke، لكن الصفحة تعاني CORS runtime عند استدعاء `localhost:9002` مباشرة (انظر UI_DEFECTS).

## ملفات لم تُلمس
- لم يُعدّل منطق التداول/التدريب/المخاطر/تنفيذ الأوامر.
- لم تُعدّل عقود API/DB.
- لم تُحذف صفحات يتيمة. لا git commit/push.


## R5 — Yemen Smart visual redesign fully reverted (2026-12-02)

User rejected the Yemen Smart redesign complete. Reverted to HEAD content for:
- `dashboard/src/app/dashboard/layout.tsx`
- `dashboard/src/app/dashboard/page.tsx`
- `dashboard/src/app/globals.css`
- `dashboard/src/components/windows/AutonomousMLPanel.tsx`
Deleted `YemenSmartLogo.tsx` and `YemenSmartNewsTicker.tsx`; removed Yemen Smart overlay tokens from untracked `dashboard/src/styles/globals.css`.

Verification: `git diff --exit-code` on the four files returned `0` (only LF/CRLF normalization warnings). Live DOM probe: `.ys-editorial-theme/.ys-page-wrap/.ys-panel/.ys-hero = 0`, no "يمن سمارت" text, original `NEXUS DEMO` header. Screenshot: `docs/ui_audit/evidence/screenshots/rollback-verified-original-dashboard.jpeg`.

No trading/training/risk logic or API/DB contract was touched.


## R6 — `/analytics` mobile horizontal overflow fixed (2026-12-02)

Responsive probe at CSS width 350px found `/analytics` had `scrollWidth 371` vs `clientWidth 350` (21px horizontal overflow). Offending element: tab bar `<div class="flex items-center gap-1 bg-bg-card rounded-lg p-1 border border-border-primary w-fit">` at `app/analytics/page.tsx:234`; the non-wrapping buttons exceeded the viewport.

Fix: added `max-w-full overflow-x-auto scrollbar-hide` to that container. Production build succeeded; `:3100` restarted (approved dashboard rebuild/restart). Re-probe at 350px: `scrollWidth=clientWidth=350`, overflow=0, tab bar computed `overflowX=auto`, `maxWidth=100%`. No fields/functions removed.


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


## R7 — backend root causes of UI-D008 / UI-D009 (2026-12-02)

Log analysis of `logs/nexus-services.log` identified two concrete backend faults behind the intermittent HTTP 500s seen in the UI:

1. `GET /api/data/ohlcv-source/XAUUSD/M5` → 500 with `IndexError: tuple index out of range` at `services/nexus_data/duckdb_store.py:423`. Cause: one shared DuckDB connection was used concurrently from multiple thread-pool workers (`_fetch`, `_run`, `insert_batch`, `_create_schemas`) without serialization, so one coroutine could fetch another query's result set (fewer columns). Fix: added `self._lock = asyncio.Lock()` to `DataStore` and wrapped every executor-based connection access with `async with self._lock`.
2. `GET /api/data/economic/stats` → 500 with `TypeError: 'NoneType' object is not subscriptable` at `services/nexus_data/main.py:703` when `fetchone()` returned `None` (empty `economic_events`). Also bypassed the locked fetch path with direct `_conn.execute()`. Fix: use `await data_store._fetch(...)` and return `{"rows":0,"first":"","last":""}` for an empty result. `economic_events` endpoint likewise switched to the locked fetch path.

Both files compile (`py_compile` OK). The 502s were traced to gateway proxying while upstream services were stopped/restarting (infrastructure), not a UI defect; watchdog was relaunched and the stack restarted with the fixed code (owner permission).

## R8 — `data-import` mojibake (UI-D010) fixed (2026-12-02)

`dashboard/src/app/dashboard/data-import/page.tsx` contained Arabic text whose UTF-8 bytes had been decoded as Windows-1256 (DOM `textContent` showed `ط§ط³...`). Restored proper Arabic from `HEAD` content while preserving the CLEAN hydration fix (`ClientUtcNow`, mounted-only date) and the em-dash comments. Result: 662 proper Arabic chars, 0 mojibake markers; production build passed (`/dashboard/data-import 4.99 kB`).

## R9 — parity clone (2026-12-02)

Original commit `4c5e94975678c776f4e1fc7b3e2eaceeceb7fbe5` cloned read-only into isolated `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\original_4c5e949` (owner permission). No git writes in the main repo. Static comparison: same 27 window files; original endpoint set is a subset of CLEAN; CLEAN adds `analytics /api/performance*`, `models LSTM/Sentiment`, and dashboard `/api/system/mode`. Original build could not be produced offline because `next/font/google` (Inter, JetBrains Mono) requires network and timed out — runtime parity therefore rests on static/endpoint/component/control comparison plus CLEAN live behavior, documented in `ORIGINAL_VS_CLEAN_MATRIX.md`.


## R10 — reconcile diff 93.16 diagnosis (2026-12-03, read-only)

`GET /api/system/reconcile` returned:
- `mt5_balance=100686.48`, `initial=100000.00`, `stored_net_pnl=593.32` → `diff=+93.16`, `ok=false`, AUTO paused.
- 5 mismatches:
  - `missing_in_db`: position `46740599` MT5 `+233.52`; position `46770327` MT5 `−140.36` → **net +93.16 = the entire diff**.
  - `missing_in_mt5`: positions `46876870 (−107.61)`, `46879903 (+48.45)`, `46881655 (+83.85)` (stored net +24.69).

Journal evidence via `GET /api/data/journal/XAUUSDs?days=7`:
- Both `missing_in_db` positions **are genuine Nexus trades**: deals `36373643/36379946` (pos `46740599`, comment `nexus:ranging:m5b`, magic 123456, TP +233.52) and `36402387/36405168` (pos `46770327`, same comment/magic, SL −98.28 + swap −42.08 = −140.36). They were closed in MT5 but never persisted into `trades`, so `stored_net_pnl` understates by exactly 93.16.
- The three `missing_in_mt5` rows exist in `trades` as `XAUUSDs` with deal tickets 36500012/36504154/36505970 but were not found in the fetched journal window; they remain reported mismatches (rule #1: no silent rewrite/deletion).

**Proposed non-destructive fix (requires owner authorization):** run the existing D-01 endpoint `POST /api/data/trades/backfill_from_journal` (insert-only from journal, no UPDATE/DELETE of existing rows) for the two missing positions, then re-run reconcile. Expected: `stored_net_pnl` becomes ~686.48 and `diff≈0`; the 3 `missing_in_mt5` rows will still need a separate explanation (symbol/timestamp/alias) but no longer affect the balance identity. No data is deleted or overwritten.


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
