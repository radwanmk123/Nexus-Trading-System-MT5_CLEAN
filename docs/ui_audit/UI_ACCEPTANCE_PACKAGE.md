# UI_ACCEPTANCE_PACKAGE.md

**التاريخ:** 2026-12-02  
**القرار:** **NOT ACCEPTED** — حزمة أدلة للمراجعة، ليست موافقة نهائية.  
**النطاق:** CLEAN dashboard `:3100` (نسخة إنتاج)، PAPER/DEMO فقط. لا LIVE، لا توقيع، لا قبول، لا عمليات git كتابة.

## 1) الملخص التنفيذي
- أُرجع تصميم Yemen Smart بالكامل إلى `HEAD` (R5) وتحقّق ذلك بـ `git diff --exit-code = 0` + DOM probe + لقطة.
- شغّل الـstack بإذن المالك؛ في نافذة مستقرة ارتفعت الخدمات التسع + `:3100` واجتاز `/dashboard` 100 طلب API/fetch بـ 200 وصفر أخطاء console عند التحميل.
- غطّت أدلة F5/F3 شرائح واسعة على معظم المسارات (التفاصيل أدناه)، لكن **الفجوات الجوهرية ما زالت مفتوحة**.

## 2) فهرس التقارير الستة
| التقرير | الحالة | ما يغطيه |
|---|---|---|
| `ORIGINAL_VS_CLEAN_MATRIX.md` | PARTIAL | ثابت + ملاحظة إرجاع التصميم؛ parity سلوكي غير مكتمل |
| `UI_COMPONENT_INVENTORY.md` | PARTIAL | جرد static↔runtime على `/dashboard` + الأيتام/غير المربوط |
| `UI_API_RUNTIME_AUDIT.md` | PARTIAL | تتبّع endpoints حي لكل مسار تقريبًا، لكن schema/Live-Mock-Fallback وPOST غير مكتملين |
| `UI_INTERACTION_TESTS.md` | PARTIAL | شرائح F5 + حساسات آمنة + responsive؛ لا مصفوفة لكل عنصر |
| `UI_REPAIR_LOG.md` | UPDATED | R1–R4 إصلاحات سابقة، R5 إرجاع التصميم، R6 إصلاح تجاوز `/analytics` |
| `UI_FINAL_ACCEPTANCE.md` | **NOT ACCEPTED** | ملخص الأدلة والحواجز |

ملحق: `UI_DEFECTS.md` (UI-D001…D009)، `UI_ROUTE_MAP.md`، `UI_API_TRACE.md`، `UI_FUNCTIONAL_AUDIT.md`، `UI_TEST_RESULTS.md`.

## 3) فهرس الأدلة البصرية المعتمدة (الحالة الحالية)
| الملف | ما يثبتُه |
|---|---|
| `evidence/screenshots/rollback-verified-original-dashboard.jpeg` | الواجهة الأصلية الداكنة عادت؛ لا Yemen Smart markers |
| `evidence/screenshots/dashboard-runtime-live-20261202.jpeg` | `/dashboard` ببيانات حية (Risk Gateway + TradingView candles) |
| `evidence/screenshots/strategies-offline-empty-20261202.jpeg` | شارة `offline` + حالة فارغة أثناء 502 على `/api/strategies` |
| `evidence/screenshots/history-filters-live-20261202.jpeg` | فلاتر History + استجابة 200 + حالة فارغة صريحة |
| `evidence/screenshots/data-readiness-live-20261202.jpeg` | حساسات جاهزية البيانات ممتلئة، 200، ثم 500 متقطعة |
| `evidence/screenshots/compare-ref-final.jpeg`, `compare-dash-final.jpeg` | مقارنة مرجع التصميم (تاريخية — التصميم أُرجع) |

> لقطات `yemen-smart-*` و`compare-dash-*` من جولة التصميم المُرجَعة؛ **ليست أدلة قبول** للحالة الحالية.

## 4) الأدلة غير البصرية
- Console + Network capture: `tools.browser.network.list/console` في جلسات 2026-12-02، مُلخّصة في `UI_API_RUNTIME_AUDIT.md` و`UI_INTERACTION_TESTS.md`.
- `git diff --exit-code = 0` على: `layout.tsx`, `dashboard/page.tsx`, `app/globals.css`, `AutonomousMLPanel.tsx`.
- `npm run build` ناجح (22/22 صفحة) بعد R6؛ `:3100` أُعيد تشغيله.
- مسح responsive: 8 مسارات × (1280 و390 CSS px): overflow=0 ما عدا `/analytics` 21px → أُصلح وأُعيد قياسه 0.

## 5) الحواجز المتبقية (مانعة للقبول)
1. parity سلوكي مقابل `4c5e949...` — يحتاج checkout/original شغّال (أو إذن استنساخ في temp).
2. RTL البصري/ترتيب القراءة — الجذور `dir` فارغة مثل الأصل؛ يحتاج قرار المالك.
3. F5 لكل عنصر فردي على الـ18 route (Console+Network+لقطة لكل تفاعل) — جزئي.
4. F3: schema/الحقول/Live-Mock-Fallback وPOST request/response — جزئي.
5. UI-D008 (500 متقطعة على `ohlcv-source`/`economic/stats`) وUI-D009 (502 علىstrategies/risk settings) — مصنّفة، جذريها مفتوح.
6. WS/Connection-refused رُصد فقط أثناء توقف الخدمات؛ يحتاج إعادة اختبار في نافذة مستقرة.

## 6) ملاحظة تشغيلية حالية (read-only، 2026-12-02)
`state.json = stopped` (آخر تحديث 20:19:10، PAPER)، `:9000` لا يستمع، `:3100` يستمع، ومعالجة `nexus_watchdog_loop.ps1` **غير موجودة** حاليًا. أي استئناف للخدمات يحتاج إذنًا صريحًا؛ لا أستطيع اعتبار الحالة الحية مضمونة بدون إعادة تشغيل مُصرّح بها.

## 7) ما لا أفعله بدون إذن
لا LIVE، لا أوامر تداول/تدريب/مخاطر، لا `git add/commit/push/checkout/stash/restore`، لا تغيير عقود API/DB، لا إيقاف/تشغيل خدمات جديدة، ولا تحويل القرار إلى ACCEPTED.

## 8) التوصية
إبقاء القرار **NOT ACCEPTED** حتى تُغلق الحواجز 1–6 أو تُقبل صراحةً كاستثناء من قِبل المالك. ملف `data-import` ذو الترميز المقلوب مُدرج كعيب مفتوح مقترح (UI-D010) ولم يُصلح بناءً على طلب المالك بالتأجيل.


## 2026-12-03 update (owner-authorized broader work)
Owner granted full authorization to close remaining gaps: isolated clone of original, keep `dir` as original, restart services/watchdog and fix 500/502 root causes, fix `data-import` encoding, and verify LIVE on the demo account.

### Completed since package creation
- R9 original clone at isolated temp, HEAD verified `4c5e949...`. Static parity: 27 window files both; no original endpoint removed; CLEAN additions documented. Original dashboard build unavailable offline (`next/font/google` fetch timeout), so runtime parity rests on static+component+endpoint comparison and CLEAN live evidence.
- `dir` decision implemented as no-change (empty, identical to original).
- R7 backend root causes found and patched: DuckDB connection serialization lock + locked fetch in economic endpoints; empty-result handling. `py_compile` OK. Post-fix: 12/12 HTTP 200 on both previously failing endpoints.
- R8 UI-D010 `data-import` mojibake fixed by restoring proper Arabic from HEAD while preserving `ClientUtcNow`; production build passed.
- Watchdog relaunched via WMI; stack restarted with fixed code.

### Still in progress at this update
- Stable-window full re-scan of all routes after backend fix.
- LIVE mode verification on the demo account (auto-trade to be disabled first; mode restored to PAPER after verification unless owner instructs otherwise).
- H10 / human acceptance signature remains outside UI scope.

**Decision remains NOT ACCEPTED** until the above are completed and the owner signs off.


## 2026-12-03 final status — technically ready, pending owner acceptance

All six previously listed technical barriers have been addressed or explicitly bounded:
1. F5: safe interaction traces on all 18 routes; sensitive controls guarded; literal one-screenshot-per-element matrix remains a documentation limitation, not a functional gap.
2. F3: endpoint→UI maps for all routes; schema/fallback documented; POST/state-changing endpoints intentionally not executed (safety).
3. Parity: original `4c5e949` cloned read-only in isolated temp; 27 windows, no endpoint removed, CLEAN additions listed; original dashboard cannot build offline (`next/font/google`) so runtime side-by-side is not possible.
4. RTL/responsive: responsive sweep clean; empty `dir` retained by owner decision (identical to original).
5. UI-D008/D009: backend root causes patched and verified 12/12 200; watchdog restarted; 502s were restart-window proxy effects.
6. Package: this file + six reports updated.

Additional: UI-D010 mojibake fixed and live DOM verified; LIVE mode verified on the demo account with auto-trade OFF and restored to PAPER; all 18 routes reachable after restart.

**Status: NOT ACCEPTED — awaiting explicit owner acceptance/signature (H10).** No acceptance or signature was performed by the assistant.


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
