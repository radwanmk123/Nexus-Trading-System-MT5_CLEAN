# UI_INTERACTION_TESTS.md

تاريخ: 2026-12-01  
البيئة: Dashboard `127.0.0.1:3100` (production build)، خدمات Nexus 9000-9008 UP. Browser tools متاحة.  
قيود: لا تدريب فعلي، لا صفقات حقيقية، لا تغيير حالة خطرة. الأزرار الحساسة (Train/Run/Activate/Re-evaluate/Guardar/KILL/AUTO/Manual trade/login submit) تم **تحديدها** ولم تُنفذ إلا إذا كانت آمنة وواضحة.

## 1) Smoke + تفاعل آمن (منفذ)

| Route | Console errors | تفاعل آمن منفذ | عناصر تفاعلية مثبتة (snapshot) | نتيجة |
|---|---:|---|---|---|
| `/` | 1 (WS 403) | redirect/load | SUB_TABS + SCALPING/AUTO/KILL | PASS مع ملاحظة WS |
| `/dashboard` | 1 (WS 403) | نقر SUB_TABS: Positions/Risk/News/Agents/Intelligence/Journal/Backtest/Console/Overview | SUB_TABS, chart/timeframe controls | PASS مع ملاحظة WS |
| `/dashboard/strategies` | 0 | snapshot only (لم يُنفذ Run/Activate/Re-evaluate) | refresh, Run Research Cycle, filters, sort, Re-evaluate, Activate | PASS smoke |
| `/dashboard/models` | 0 | نقر تبويبات DL/RL/HMM | ML/DL/RL/HMM/LSTM/Sentiment, Train | PASS smoke |
| `/dashboard/model-comparison` | 0 | snapshot only | Train All Models | PASS smoke |
| `/dashboard/history` | 0 | نقر 1W,1M,3M,All,24H؛ إدخال `XAUUSD` في فلتر الرمز | Export CSV, 24H/1W/1M/3M/All, symbol filter | PASS smoke |
| `/dashboard/data-import` | 0 | snapshot only | تحديث, symbol, timeframe, date | PASS smoke |
| `/dashboard/data-readiness` | 2 (500 backend) | snapshot only | تحديث, معاينة تنظيف, controls | PASS UI / backend 500 |
| `/dashboard/roadmap` | 0 | snapshot only | تحديث | PASS smoke |
| `/dashboard/settings` | 0 | snapshot only (لم يُنفذ Guardar) | Guardar todo, toggles, comboboxes | PASS smoke |
| `/dashboard/capabilities` | 0 | snapshot only | nav/links | PASS smoke |
| `/dashboard/ml-models` | 0 | snapshot only (لم يُنفذ Train) | Train Model | PASS smoke |
| `/dashboard/deep-learning` | 0 | snapshot only (لم يُنفذ Train) | Train Model | PASS smoke |
| `/dashboard/reinforcement-learning` | 0 | snapshot only (لم يُنفذ Train) | Train Agent | PASS smoke |
| `/analytics` | 0 | snapshot only | Refresh, Overview/By Session/By Symbol/Drawdown | PASS smoke |
| `/login` | 0 | snapshot only (لم يُنفذ submit) | Username, Password, ACCESS TERMINAL | PASS smoke |
| `/history` | 0 | redirect | Export CSV/filters (dashboard/history) | PASS |
| `/settings` | 0 | redirect | Guardar/toggles/comboboxes | PASS |

## 2) أدلة
- Responsive screenshots (sample): `dashboard-mobile.jpeg`, `models-mobile.jpeg`, `settings-mobile.jpeg`.
- Layout probe (`/dashboard`): `dir="", lang="en", overflowX=clip, bodyW=1000, vw=1000` (no horizontal overflow observed at tested width). RTL visual verification still required across pages/components.
- Network-verified attempt: Analytics `Refresh` clicked; no new `/api/performance` performance-resource entries observed in quick check (needs full DevTools/Network capture).
- Console smoke: نُفذ على جميع 18 routes.
- Screenshots: تم التقاط 18/18 routes وحفظها في `docs/ui_audit/evidence/screenshots/` (jpeg).

## 3) فجوات متبقية (لإكمال المواصفة)
- نقر فعلي لكل زر/نموذج/تصدير/حفظ مع تحقق أثر API/Network/DB-safe.
- تشغيل آمن لـ Train/Run/Guardar (فحص request/validation فقط، بدون تنفيذ فعلي).
- Network capture لكل صفحة (request/response/status/schema).
- RTL/responsive breakpoints.
- تحقق Live/Mock/Fallback لكل widget.
- Screenshots حالات تفاعل/خطأ إضافية (modals, expanded tabs, error states).

## 2026-12-02 F5 interaction pass (live services, PARTIAL)

Setup: owner permission granted to start the managed stack; all 9 services + dashboard were LISTEN; production build on `:3100`; browser tab opened on `/dashboard` with console/network capture.

### Verified
| Interaction | Result | Evidence |
|---|---|---|
| Fresh load `/dashboard` | 0 console errors in first capture; 100 API/fetch requests aggregated, all 200 | network list + screenshot |
| SUB_TABS ×9 (click each) | Each click visible in snapshot focus; **0 new network requests** for all 9 | per-click network delta |
| Chart rendered with real candles (TradingView widget) | Screenshot shows XAUUSD M5 candles, OHLC, volume, MACD | `dashboard-runtime-live-20261202.jpeg` |
| Trade controls present: SCALPING, AUTO, KILL | Exposed in accessibility snapshot; no click executed | snapshot |
| Live Decision `refresh`, `Evaluate now` present | Snapshot; `Evaluate now` not clicked (sensitive) | snapshot |
| Autonomous ML `Stop` present (pipeline running) | Snapshot; not clicked (sensitive) | snapshot |
| Notification bell present (`9+`) | Snapshot; opening attempted, no new request | snapshot |

### Not completed / blocked
- Per-element Console + Network + screenshot matrix for all 18 routes: incomplete. Browser tooling intermittently timed out/froze and the harness restarted several times; screenshots inside loops failed with "No fresh frame"/60 s timeouts.
- Sensitive actions: intentionally not executed. Static wiring verified by source inventory; runtime validation-only testing not completed.
- RTL/responsive multi-viewport verification: still outstanding.
- Post-click screenshots for each of the 9 sub-tabs: not captured (tool timeout); single post-interaction Overview screenshot exists.

### Classification
F5 remains **PARTIAL**. The verified slice proves sub-tab switches are local-only and the page renders live data without JS errors on load; it does not prove every button/input on every route.


### `/dashboard/strategies` F5 slice (2026-12-02)
`Active (0)` filter click → `GET /api/strategies` + `GET /api/strategies/research/log` (pending). `refresh` click → same two requests. `Backtested (0)`, `All (0)`, `Win Rate` sort → 0 new requests (client-side). UI showed `offline` badge + empty state while backend returned alternating 502/200. Screenshot: `docs/ui_audit/evidence/screenshots/strategies-offline-empty-20261202.jpeg`. Sensitive Run/Activate/Re-evaluate not clicked.


### `/dashboard/history` F5 slice (2026-12-02)
Fresh load: 0 console errors; `GET /api/config/settings` 200, `/api/positions` 200, `/api/trades` 200, `/api/trades/stats` 200, SSE `/api/notifications/stream` pending (expected long-lived).
Filters `24H`, `1W`, `1M`, `3M`, `All` and symbol textbox fill `XAUUSD`: each interaction triggered `GET /api/trades` + `GET /api/trades/stats`, both 200. UI rendered 0 trades / $0.00 net PnL (demo account has no closed trades in this window) and showed the filter value. Screenshot: `docs/ui_audit/evidence/screenshots/history-filters-live-20261202.jpeg`.


### `/dashboard/history` F5 slice (2026-12-02)
Fresh load: 0 console errors; `GET /api/config/settings` 200, `/api/positions` 200, `/api/trades` 200, `/api/trades/stats` 200, SSE `/api/notifications/stream` pending (expected long-lived).
Filters `24H`, `1W`, `1M`, `3M`, `All` and symbol textbox fill `XAUUSD`: each interaction triggered `GET /api/trades` + `GET /api/trades/stats`, both 200. UI rendered 0 trades / $0.00 net PnL (demo account has no closed trades in this window) and showed the filter value. Screenshot: `docs/ui_audit/evidence/screenshots/history-filters-live-20261202.jpeg`.


### `/dashboard/data-readiness` F5 slice (2026-12-02)
Fresh load: all 14 same-origin endpoints 200, 0 console errors, sensor cards fully rendered. Clicking `تحديث` produced no immediate new request in the sampled delta; continued polling later produced repeated 500 for ohlcv-source and economic/stats (UI-D008). Screenshot: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


### `/dashboard/data-readiness` F5 slice (2026-12-02)
Fresh load: all 14 same-origin endpoints 200, 0 console errors, sensor cards fully rendered. Clicking `تحديث` produced no immediate new request in the sampled delta; continued polling later produced repeated 500 for ohlcv-source and economic/stats (UI-D008). Screenshot: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


### Responsive sweep (2026-12-02, browse/Playwright)
Routes × widths: 8 routes measured at wide and 390px CSS width; overflow 0 everywhere except `/analytics` 21px → fixed (R6) and re-verified 0. `dir` attribute empty / computed LTR on all routes (same as original HEAD; RTL visual verification still pending).


### `/analytics` F5 slice (2026-12-02)
Tabs `By Session`, `By Symbol`, `Drawdown`, `Overview` clicked via accessible locators: all present, each click succeeded, 0 new network requests (local view switch). Load (and reload) called the 5 `/api/performance*` endpoints. Sensitive `Refresh` not executed in this slice. Backend was down during capture, so responses were connection-refused; this is infrastructure timing, not a UI defect.


### Sensitive controls — SAFE validation-only (2026-12-02)
No state-changing confirmation was accepted. Network deltas were captured around each action.
| Control | Safe action performed | Observed | POST executed? |
|---|---|---|---|
| KILL (`/dashboard` header) | clicked once → dialog appeared (`EMERGENCY STOP` with `Cancel`, `YES, STOP`), then clicked `Cancel` | dialog opened and closed; KILL button remained | **No** `POST /api/system/kill-switch` |
| Mode toggle (`PAPER` button) | clicked → menu `Paper Trading` / `MT5 Live`; closed with Escape without choosing an option | menu opened/closed, mode label unchanged | **No** `POST /api/system/mode` |
| Login submit (`/login`) | filled Username/Password with `__ui_audit_invalid__`, clicked `ACCESS TERMINAL` | button changed to `AUTHENTICATING... disabled`, stayed on `/login`, `localStorage['nexus-token'] === null` | `POST /api/v2/auth/login` fired with invalid creds (pending/failed because gateway was down); no token, no session change |
| AUTO / SCALPING | present in snapshot; **not clicked** (would toggle trading behavior) | presence verified | No |
| `Evaluate now`, ML `Start/Stop`, Train/Run/Activate/Re-evaluate/Guardar | present on their pages; **not clicked** | presence verified by snapshots/static wiring | No |

Result: KILL and Mode-toggle guard dialogs are wired and cancellable without side effects. Login performs an actual POST only on explicit submit with invalid credentials, with no token/session created. F5 sensitive-action coverage remains **PARTIAL** (not every sensitive control on every route was validation-tested).


### `/dashboard/models` F5 slice (2026-12-02)
Model tabs clicked with network delta: `DL Transformer Encoder` → `GET /api/ml/traders/status`; `RL PPO Agent` → `GET /api/notifications/stream` (SSE reconnect only, no RL-specific GET captured in that window); `HMM Regime Detector` → `GET /api/regime/current`; `LSTM Sequence Attention` → `GET /api/ml/ensemble/lstm`; `Sentiment News / FinBERT` → `GET /api/ml/ensemble/sentiment`; `ML XGBoost + LightGBM` → `GET /api/ml/traders/status`. This confirms each tab mounts its own data source (behavioral parity for tab switching). F2 links verified: clicking `ML Trader` navigated to `/dashboard/ml-models` (Train Model button visible); URL changed as expected. `Train` buttons were **not** clicked (sensitive).

### `/dashboard/settings` F5 slice (2026-12-02)
Toggles `ON`/`OFF` clicked, section headers `RISK & SIZING` / `SEÑALES & CALIDAD` clicked, and mode `<select>` changed from `scalping` to `swing`. All produced **0 network requests** (local dirty state); a `Revertir` button appeared after edits. `Guardar todo` was **not** clicked (sensitive POST). This verifies settings edits are local until explicit save.


### Remaining routes F5 slices (2026-12-02)
| Route | Safe interactions performed | Network effect | Sensitive not executed |
|---|---|---|---|
| `/dashboard/ml-models` | snapshot + load | `GET /api/ml/traders/status`, `/api/ml/traders/economic-backtest`, layout hydration | `Train Model` / Run Backtest |
| `/dashboard/deep-learning` | snapshot + load | `GET /api/ml/traders/status` | `Train Model` |
| `/dashboard/reinforcement-learning` | snapshot + load | `GET /api/ml/traders/status` | `Train Agent` |
| `/dashboard/model-comparison` | snapshot + load | `GET /api/ml/traders/comparison` | `Train All Models` |
| `/dashboard/data-import` | symbol `XAUUSD→BTCUSD`, timeframe `M15`, date `2024-01-01→2025-01-01` | symbol change → `GET http://localhost:9001/api/data/import/progress/BTCUSD`; timeframe/date local only | `استيراد` (start import) |
| `/dashboard/roadmap` | `تحديث` click | `GET /api/dev/plan` | none |
| `/dashboard/capabilities` | load only | `GET /api/capabilities` | none |

All eight routes loaded without console errors in the sampled window. No configuration/trading/training state was changed.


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
