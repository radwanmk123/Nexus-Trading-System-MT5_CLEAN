# UI_API_RUNTIME_AUDIT.md

تاريخ: 2026-12-01
النطاق: GET smoke توسعي على endpoints مستخرجة من static scan للواجهة. عبر `127.0.0.1:9000`.

- الإجمالي: 70 | OK: 35 | غير OK: 35
- **مهم**: فحص GET فقط. لا يثبت schema-to-UI، ولا يغطي POST، ولا يثبت Live/Mock/Fallback. بعض 404/405 متوقعة (مسار على خدمة غير gateway، أو POST-only، أو params ناقصة).

## النتائج

| Endpoint | HTTP | Bytes | CT | OK | ملاحظة |
|---|---:|---:|---|---:|---|
| `/api/agents/decision` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/agents/decision/XAUUSD` | 404 | 44 | application/json | no | {"detail":"No decision yet for this symbol"} |
| `/api/agents/evaluate` | 405 | 31 | application/json | no | {"detail":"Method Not Allowed"} |
| `/api/agents/status` | 200 | 2028 | application/json | yes |  |
| `/api/backtest` | 405 | 31 | application/json | no | {"detail":"Method Not Allowed"} |
| `/api/backtest/strategies` | 200 | 56 | application/json | yes |  |
| `/api/backtest/summary` | 200 | 62 | application/json | yes |  |
| `/api/capabilities` | 200 | 3613 | application/json | yes |  |
| `/api/config/risk` | 200 | 336 | application/json | yes |  |
| `/api/data/economic/events?hours_back=24&hours_ahead=24&limit=50` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/economic/events?limit=50` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/economic/stats` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/import/progress` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/import/progress/XAUUSD` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/import/registry` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/import/registry/XAUUSD` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/ohlcv-source` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/ohlcv-source/XAUUSD/M5` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/ticks` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/data/ticks/XAUUSD?count=50` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/dev/plan` | 200 | 56106 | application/json | yes |  |
| `/api/features/XAUUSD/M5` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/intelligence/brief-status` | 200 | 36 | application/json | yes |  |
| `/api/intelligence/correlation` | 200 | 1863 | application/json | yes |  |
| `/api/intelligence/cross-asset` | 200 | 306 | application/json | yes |  |
| `/api/intelligence/genai-brief` | 200 | 122 | application/json | yes |  |
| `/api/intelligence/institutional` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/intelligence/lifecycle-actions` | 200 | 38 | application/json | yes |  |
| `/api/intelligence/models-by-regime` | 200 | 1610 | application/json | yes |  |
| `/api/intelligence/mtf-context` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/intelligence/news-blackout` | 200 | 108 | application/json | yes |  |
| `/api/intelligence/quality` | 200 | 91 | application/json | yes |  |
| `/api/intelligence/shift-alerts?limit=3` | 200 | 23 | application/json | yes |  |
| `/api/ml/ensemble/lstm` | None |  |  | no | timed out |
| `/api/ml/ensemble/sentiment` | 200 | 222 | application/json | yes |  |
| `/api/ml/ensemble/sentiment?symbol=XAUUSD` | 200 | 222 | application/json | yes |  |
| `/api/ml/models/status` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/ml/retrain/status` | 200 | 232 | application/json | yes |  |
| `/api/news` | 200 | 9466 | application/json | yes |  |
| `/api/news/calendar?history_hours=` | 422 | 156 | application/json | no | {"detail":[{"type":"int_parsing","loc":["query","history_hours"],"msg":"Input should be a  |
| `/api/notifications/stream?prefetch=15` | None |  |  | no | timed out |
| `/api/performance` | 200 | 208 | application/json | yes |  |
| `/api/performance/by-session` | 200 | 357 | application/json | yes |  |
| `/api/performance/by-symbol` | 200 | 187 | application/json | yes |  |
| `/api/performance/daily` | 200 | 401 | application/json | yes |  |
| `/api/performance/equity-curve?limit=` | 422 | 148 | application/json | no | {"detail":[{"type":"int_parsing","loc":["query","limit"],"msg":"Input should be a valid in |
| `/api/performance/equity-curve?limit=500` | 200 | 1489 | application/json | yes |  |
| `/api/positions` | 200 | 220 | application/json | yes |  |
| `/api/regime/current` | 200 | 343 | application/json | yes |  |
| `/api/regime/history?limit=8` | 200 | 690 | application/json | yes |  |
| `/api/regime/thresholds` | 200 | 55 | application/json | yes |  |
| `/api/risk/pause?paused=false` | 405 | 31 | application/json | no | {"detail":"Method Not Allowed"} |
| `/api/risk/status` | 200 | 1399 | application/json | yes |  |
| `/api/strategies` | 200 | 101450 | application/json | yes |  |
| `/api/strategies/research` | 404 | 31 | application/json | no | {"detail":"Strategy not found"} |
| `/api/strategies/research/log?limit=` | 422 | 148 | application/json | no | {"detail":[{"type":"int_parsing","loc":["query","limit"],"msg":"Input should be a valid in |
| `/api/system/kill-switch` | 405 | 31 | application/json | no | {"detail":"Method Not Allowed"} |
| `/api/system/mode` | 200 | 80 | application/json | yes |  |
| `/api/system/reconcile` | 200 | 231 | application/json | yes |  |
| `/api/system/toggle-auto-trade` | 405 | 31 | application/json | no | {"detail":"Method Not Allowed"} |
| `/api/v2/auth/login` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/v2/auth/logout` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/v2/market` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/v2/market/candles` | 422 | 92 | application/json | no | {"detail":[{"type":"missing","loc":["query","symbol"],"msg":"Field required","input":null} |
| `/api/v2/market/candles?symbol=XAUUSD&timeframe=M15&count=1` | 200 | 226 | application/json | yes |  |
| `/api/v2/market/symbols` | 200 | 81 | application/json | yes |  |
| `/api/v2/market/ticks` | 422 | 92 | application/json | no | {"detail":[{"type":"missing","loc":["query","symbol"],"msg":"Field required","input":null} |
| `/api/v2/market/ticks?symbol=XAUUSD&count=1&source=cache` | 200 | 169 | application/json | yes |  |
| `/api/v2/session` | 404 | 22 | application/json | no | {"detail":"Not Found"} |
| `/api/v2/session/command` | 404 | 22 | application/json | no | {"detail":"Not Found"} |

## تصنيف أولي للفشل
- 404 على `/api/data/*`, `/api/features/*`: غالباً ليست مروّجة عبر nexus-api gateway (9000) بل على 9001/9002؛ هذا يفسر CORS في data-readiness عند الاستدعاء المباشر من المتصفح.
- 405: endpoint POST-only تم فحصه بـ GET.
- 422: params ناقصة/شكل غير صحيح في smoke.
- timeout: SSE/stream endpoints.

## Browser-observed network (sample, 2026-12-01)

| Page | Resource | Status | Dur(ms) | ملاحظة |
|---|---|---:|---:|---|
| `/dashboard` | `http://localhost:9001/health` | 200 | 5 | direct |
| `/dashboard` | `/api/risk/settings` | 200 | 18-39 | same-origin |
| `/dashboard` | `localhost:9000/health, /api/v2/market/ticks, /api/agents/status, /api/risk/status, /api/positions, /api/ml/traders/status` | 0 | ~5000 | timeout/abort in browser capture - needs investigation |
| `/dashboard/data-readiness` | `/api/data/import/progress/XAUUSD` | 200 | 594 | proxied |
| `/dashboard/data-readiness` | `/api/system/mode` | 200 | 592 | proxied |
| `/dashboard/data-readiness` | `/api/ml/retrain/status` | 200 | 591 | proxied |
| `/dashboard/data-readiness` | `/api/ml/models/status` | 200 | 30 | proxied |
| `/dashboard/data-readiness` | `/api/features/XAUUSD/M5` | 0 | 2606 | timeout/failure observed |
| `/dashboard/data-readiness` | `/api/data/ticks/XAUUSD?count=50` | 200 | 589 | proxied |
| `/dashboard/data-readiness` | `/api/data/ohlcv-source/XAUUSD/M5` | 200 | 2547 | proxied (earlier smoke saw 500 intermittently) |
| `/dashboard/data-readiness` | `/api/data/import/registry/XAUUSD` | 200 | 2556 | proxied |
| `/dashboard/data-readiness` | `/api/data/economic/stats` | 200 | 2529 | proxied (earlier smoke saw 500 intermittently) |
| `/dashboard/data-readiness` | `/api/data/economic/events?...` | 200 | 2530 | proxied |

> هذه عينة runtime من browser performance entries؛ ليست تغطية كاملة لكل صفحة/endpoint.


## Schema sample (key endpoints, 2026-12-01)

| Endpoint | Status | Top-level keys/shape |
|---|---:|---|
| `/api/system/mode` | 200 | mode, auto_trade, reconcile_paused, reconcile_diff |
| `/api/risk/status` | 200 | balance, equity, daily_loss_pct, weekly_dd_pct, open_positions, correlation_exposure, tilt_status, circuit_breakers, ... |
| `/api/agents/status` | 200 | agents, meta |
| `/api/ml/traders/status` | 200 (body large) | JSON parse truncated at 4KB sample |
| `/api/positions` | 200 | positions, count, nexus_count, external_count, account, live_connected, source |
| `/api/trades/stats` | 200 | total_trades, winning, losing, win_rate, total_pnl, avg_pnl, avg_rr, best_trade, worst_trade, avg_duration_s |
| `/api/performance` | 200 | total_pnl, total_trades, avg_win, avg_loss, win_rate, profit_factor, max_drawdown, max_drawdown_pct |
| `/api/news` | 200 (body large) | JSON parse truncated at 4KB sample |
| `/api/news/calendar?history_hours=24` | 200 (body large) | JSON parse truncated at 4KB sample |
| `/api/backtest/strategies` | 200 | strategies |


## 2026-12-02 runtime verification (post-restart, live services)

On 2026-12-02 the managed stack was restarted with owner permission (`START-NEXUS.ps1`). After startup, all 9 service ports 9000–9008 and `:3100` were LISTEN. A fresh production browser tab on `/dashboard` was used for runtime capture.

### Browser-observed endpoints on `/dashboard` (aggregated, all HTTP 200)
`GET [gw]/api/agents/status` (7), `GET [gw]/api/positions` (7), `GET [gw]/api/risk/status` (7), `GET [gw]/api/intelligence/quality` (7), `GET [gw]/api/regime/current` (6), `GET [gw]/api/regime/history` (6), `GET [gw]/api/agents/decision/XAUUSD` (6), `GET [gw]/api/ml/traders/autonomous/status` (4), `GET [gw]/api/ml/traders/status` (4), `GET [gw]/api/intelligence/trade-memory` (4), `GET [gw]/api/intelligence/lifecycle-actions` (4), `GET [gw]/api/intelligence/cross-asset` (2), `GET [gw]/api/intelligence/shift-alerts` (2), `GET [gw]/api/intelligence/models-by-regime` (2), `GET [gw]/api/intelligence/mtf-context/XAUUSD` (3), `GET [gw]/api/intelligence/brief-status` (2), `GET [gw]/api/intelligence/news-blackout` (2), `GET [gw]/api/intelligence/correlation` (1), `GET [gw]/api/intelligence/genai-brief` (1), `GET [gw]/api/intelligence/institutional/XAUUSD` (1), `GET [gw]/api/ml/ensemble/sentiment` (1), `GET [gw]/api/performance` (1), `GET [gw]/api/performance/equity-curve` (1), `GET [gw]/api/performance/daily` (1), `GET [gw]/api/config/risk` (1), `GET [gw]/api/system/mode` (2), `GET [gw]/api/ml/traders/mode` (2), `GET [gw]/api/v2/market/candles` (1), `GET [gw]/api/v2/market/ticks` (3), `GET [gw]/health` (2), `GET http://localhost:9001/health` (2), `GET [same-origin]/api/risk/settings` (3). All 100 captured requests in the sample completed with status 200.

### Interaction-to-network effect (verified)
- Clicking all 9 dashboard SUB_TABS (`Overview/Positions/Risk/News/Agents/Intelligence/Journal/Backtest/Console`) produced **0 new network requests**. They are local `display:none` toggles with all tabs mounted. This matches the source design and is a behavioral-parity fact.
- Timeframe buttons (M1/M5/H4), `clear`, notification bell: no new requests observed (local state/UI only).
- Not all safe controls were completed before the browser tooling became unstable; see `UI_INTERACTION_TESTS.md` for the exact boundary.

### Silent errors / defects observed live
- Console showed transient **502 Bad Gateway** for `[same-origin]/api/risk/settings`, `[gw]/api/risk/settings`, and `[gw]/api/v2/market/candles?symbol=XAUUSD&timeframe=M15&count=1` during a later polling cycle, while the aggregated capture above shows 200 for the same URLs. Classification: transient upstream/proxy 502, not a UI code defect; UI keeps stale state and does not crash. Needs a longer window to confirm frequency.
- Earlier, with services stopped, `ERR_CONNECTION_REFUSED` and WS connection failures were expected (no backend).
- Sensitive POST endpoints were **not** executed (Train/Run/Activate/Re-evaluate/Guardar/KILL/AUTO/login submit, autonomous toggle, Evaluate now).

### Evidence
- `docs/ui_audit/evidence/screenshots/rollback-verified-original-dashboard.jpeg` — restored original dark theme with live data (Risk Gateway, TradingView chart, MT5 status).
- `docs/ui_audit/evidence/screenshots/dashboard-runtime-live-20261202.jpeg` — dashboard after full stack up (chart rendered with real candles).


## `/dashboard/strategies` runtime sample (2026-12-02)

Live capture on the strategies route during the post-restart startup window:
- `GET /api/strategies` and `GET /api/strategies/research/log` alternated between **502 Bad Gateway** and **200**; several requests were `failed`/`pending`.
- `GET /api/notifications/stream` (SSE) repeatedly failed then went pending (reconnect behavior).
- Filter clicks: `Active (0)` and `refresh` each triggered a fresh `GET /api/strategies` + `GET /api/strategies/research/log` (request observed pending). `Backtested`, `All`, `Win Rate` sort produced no new requests (client-side only).
- UI state: header badge showed **`offline`**, all counters `0`, empty state "No strategies researched yet / Click Run Research Cycle". So the UI does surface a degraded/offline indicator, but the empty-state copy does not explicitly say the data failed to load — this is a UX clarity gap, not a hidden silent failure.
- Sensitive `Run Research Cycle` / `Activate` / `Re-evaluate` were present in the accessibility tree but **not clicked**.
- Evidence: `docs/ui_audit/evidence/screenshots/strategies-offline-empty-20261202.jpeg`.


## `/dashboard/history` runtime trace (2026-12-02)
`GET /api/trades` and `GET /api/trades/stats` are called on load and again on every time filter (24H/1W/1M/3M/All) and symbol textbox change; all observed 200. `GET /api/config/settings` + `/api/positions` are layout-level hydration (200). `/api/notifications/stream` stays pending (SSE). UI consumes `trades` into the table and `stats.total_trades`/`win_rate`/`total_pnl`/`avg_duration` into four KPI cards. Empty-state copy is explicit ("No trades recorded for this period") and matches the 0-row response — no silent fallback.


## `/dashboard/history` runtime trace (2026-12-02)
`GET /api/trades` and `GET /api/trades/stats` are called on load and again on every time filter (24H/1W/1M/3M/All) and symbol textbox change; all observed 200. `GET /api/config/settings` + `/api/positions` are layout-level hydration (200). `/api/notifications/stream` stays pending (SSE). UI consumes `trades` into the table and `stats.total_trades`/`win_rate`/`total_pnl`/`avg_duration` into four KPI cards. Empty-state copy is explicit ("No trades recorded for this period") and matches the 0-row response — no silent fallback.


## `/dashboard/data-readiness` runtime trace (2026-12-02)
On a stable post-restart window: all same-origin proxied endpoints returned 200 — `/api/data/import/progress/XAUUSD`, `/api/system/mode`, `/api/ml/retrain/status`, `/api/ml/models/status`, `/api/features/XAUUSD/M5`, `/api/data/ticks/XAUUSD`, `/api/data/ohlcv-source/XAUUSD/M5`, `/api/data/import/registry/XAUUSD`, `/api/data/economic/stats`, `/api/data/economic/events`, `/runtime-snapshot`, `/svc-health/{api,data,features,ml}`. Console initially showed 0 errors. After further polling, console accumulated repeated 500 errors specifically for `/api/data/ohlcv-source/XAUUSD/M5` and `/api/data/economic/stats` while the UI kept showing sensor states without crashing — confirming UI-D008 is intermittent backend/proxy behavior, not CORS and not a UI crash. Evidence: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


## `/dashboard/data-readiness` runtime trace (2026-12-02)
On a stable post-restart window: all same-origin proxied endpoints returned 200 — `/api/data/import/progress/XAUUSD`, `/api/system/mode`, `/api/ml/retrain/status`, `/api/ml/models/status`, `/api/features/XAUUSD/M5`, `/api/data/ticks/XAUUSD`, `/api/data/ohlcv-source/XAUUSD/M5`, `/api/data/import/registry/XAUUSD`, `/api/data/economic/stats`, `/api/data/economic/events`, `/runtime-snapshot`, `/svc-health/{api,data,features,ml}`. Console initially showed 0 errors. After further polling, console accumulated repeated 500 errors specifically for `/api/data/ohlcv-source/XAUUSD/M5` and `/api/data/economic/stats` while the UI kept showing sensor states without crashing — confirming UI-D008 is intermittent backend/proxy behavior, not CORS and not a UI crash. Evidence: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


## `/analytics` runtime trace (2026-12-02)
Five endpoints are called on page load: `GET /api/performance`, `/api/performance/equity-curve?limit=500`, `/api/performance/daily`, `/api/performance/by-session`, `/api/performance/by-symbol`. In a browse network capture they appeared exactly twice (initial load + reload). Clicking tabs `By Session`, `By Symbol`, `Drawdown`, `Overview` produced **no new requests** — they are client-side view switches. When gateway was down, all five failed with `ERR_CONNECTION_REFUSED`; the page still rendered its shell and zeroed KPI cards (documented static fallback `summary ?? zeros`). No sensitive action was executed.


## Models/settings runtime trace (2026-12-02)
`/dashboard/models` tab switches map to endpoints: ML/DL → `/api/ml/traders/status`; HMM → `/api/regime/current`; LSTM → `/api/ml/ensemble/lstm`; Sentiment → `/api/ml/ensemble/sentiment`. `/dashboard/settings` toggle/select edits produced no requests; persistence requires explicit `Guardar todo` (POST `/api/intelligence/settings`), which was not executed. F2 `ML Trader` link navigated to `/dashboard/ml-models` with HTTP 200.


## Additional route endpoint traces (2026-12-02)
- `/dashboard/ml-models`: `GET /api/ml/traders/status`, `GET /api/ml/traders/economic-backtest`.
- `/dashboard/deep-learning`, `/dashboard/reinforcement-learning`: `GET /api/ml/traders/status`.
- `/dashboard/model-comparison`: `GET /api/ml/traders/comparison`.
- `/dashboard/data-import`: `GET http://localhost:9001/api/data/import/progress/{symbol}` (called on load and on symbol change; observed for `XAUUSD` and `BTCUSD`). Date/timeframe edits are client-side until the import button (not executed).
- `/dashboard/roadmap`: `GET /api/dev/plan` on load and on `تحديث`.
- `/dashboard/capabilities`: `GET /api/capabilities` on load.
All observed 200 in the sampled window. POST/state-changing endpoints on these routes were intentionally not exercised.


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


## 2026-12-03 verification after backend fix
With the patched `nexus_data` running, 12 consecutive same-origin requests to `GET /api/data/ohlcv-source/XAUUSD/M5` and 12 to `GET /api/data/economic/stats` all returned HTTP 200 (12/12 and 12/12). The previous intermittent `IndexError` (DuckDB concurrent access) and `NoneType` (empty economic stats) 500s did not recur. Root cause and patch: `UI_REPAIR_LOG.md` R7.
