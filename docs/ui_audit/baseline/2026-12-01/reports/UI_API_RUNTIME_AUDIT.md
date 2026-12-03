# UI_API_RUNTIME_AUDIT.md

تاريخ: 2026-12-01
النطاق: GET-only smoke على endpoints مستخدمة بالواجهة (عبر `127.0.0.1:9000` gateway). لا POST تدريب/تبديل/تنفيذ.

## النتائج
- **35/35** نجح (HTTP 200).

| Endpoint | HTTP | Bytes | Content-Type | نتيجة |
|---|---:|---:|---|---|
| `/health` | 200 | 83 | application/json | OK |
| `/api/capabilities` | 200 | 3613 | application/json | OK |
| `/api/system/mode` | 200 | 80 | application/json | OK |
| `/api/agents/status` | 200 | 2028 | application/json | OK |
| `/api/risk/status` | 200 | 1399 | application/json | OK |
| `/api/ml/traders/status` | 200 | 20262 | application/json | OK |
| `/api/ml/traders/mode` | 200 | 896 | application/json | OK |
| `/api/ml/traders/comparison` | 200 | 1116 | application/json | OK |
| `/api/ml/traders/autonomous/status` | 200 | 632 | application/json | OK |
| `/api/ml/ensemble/lstm?symbol=XAUUSD` | 200 | 467 | application/json | OK |
| `/api/ml/ensemble/sentiment?symbol=XAUUSD` | 200 | 222 | application/json | OK |
| `/api/regime/current` | 200 | 342 | application/json | OK |
| `/api/intelligence/settings` | 200 | 466 | application/json | OK |
| `/api/intelligence/genai-brief` | 200 | 122 | application/json | OK |
| `/api/intelligence/brief-status` | 200 | 36 | application/json | OK |
| `/api/intelligence/news-blackout` | 200 | 108 | application/json | OK |
| `/api/intelligence/correlation` | 200 | 459 | application/json | OK |
| `/api/intelligence/cross-asset` | 200 | 302 | application/json | OK |
| `/api/intelligence/shift-alerts?limit=3` | 200 | 23 | application/json | OK |
| `/api/intelligence/models-by-regime` | 200 | 1610 | application/json | OK |
| `/api/intelligence/quality` | 200 | 91 | application/json | OK |
| `/api/intelligence/lifecycle-actions` | 200 | 38 | application/json | OK |
| `/api/intelligence/trade-memory` | 200 | 6908 | application/json | OK |
| `/api/intelligence/mtf-context/XAUUSD` | 200 | 864 | application/json | OK |
| `/api/intelligence/institutional/XAUUSD` | 200 | 54 | application/json | OK |
| `/api/positions` | 200 | 220 | application/json | OK |
| `/api/trades/stats` | 200 | 174 | application/json | OK |
| `/api/performance` | 200 | 208 | application/json | OK |
| `/api/performance/equity-curve?limit=5` | 200 | 455 | application/json | OK |
| `/api/performance/daily` | 200 | 401 | application/json | OK |
| `/api/backtest/strategies` | 200 | 56 | application/json | OK |
| `/api/backtest/summary` | 200 | 62 | application/json | OK |
| `/api/news` | 200 | 8837 | application/json | OK |
| `/api/news/calendar?history_hours=24` | 200 | 20573 | application/json | OK |
| `/api/dev/plan` | 200 | 56106 | application/json | OK |

## قيود
- هذا فحص GET فقط؛ لا يثبت صحة schema/حقول UI/منطق الأعمال. يلزم تتبع Page→Component→Response→UI لكل شاشة.
- لم تُختبر endpoints الـ POST الحساسة (train/toggle/reset/trigger) تجنباً لتغيير الحالة.