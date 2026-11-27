# توثيق إصلاحات NEXUS — 27/28 نوفمبر 2026

هذا المستند يوثّق إصلاحات لوحة المقاييس والإشارات، ومانع التداول الآلي
(reconcile)، ومختبر أبحاث الاستراتيجيات (Strategy Research Lab)، مع بيان
ما تغيّر في سكربتات التشغيل/الإيقاف، وكيف نتحقق من بقاء التعديلات بعد إعادة
التشغيل.

## 0) البنية وارتباط المختبر ببقية المشروع (تم التحقق منها قبل الإصلاح)

مختبر الأبحاث **ليس واجهة معزولة**:

- `services/nexus_agents/research/researcher.py` ينشئ/يقيّم الاستراتيجيات ويحفظها
  في `nexus:strategy:*` داخل Redis، ثم ينشر `nexus:strategy:active:{symbol}`.
- `services/nexus_agents/agents/arbitrator.py` يقرأ هذا المفتاح كقاعدة A7 أثناء
  كل قرار، و`shared/strategy_engine.py` يستخدمه لمطابقة الاستراتيجية مع ظروف
  السوق.
- `nexus-api` يعمل على `:9000` ويُمرّر `/api/strategies` إلى `nexus-agents`
  على `:9004`؛ و`nexus-ml` على `:9003` يوفّر بيانات التدريب/التقييم.

لذلك أي خطأ في المختبر يؤثر فعلياً على قرارات التداول، وليس على العرض فقط.

## 1) إصلاحات المقاييس والإشارات (nexus-ml)

| الملف | المشكلة | الإصلاح النهائي |
|---|---|---|
| `services/nexus_ml/traders/ml_trader.py` | عتبة ثقة `0.55` تجعل إشارات XAUUSD حول `0.54` تُرفض كـ `NO_TRADE`. | خفض العتبة إلى `0.50` (لا تغيير على شروط المخاطر الأخرى). |
| `services/nexus_ml/traders/sl_tp_backtester.py` | صيغة الفوركس العامة استخدمت لقيمة نقطة XAUUSD، فظهرت نتائج ≈0% رغم `profit_factor` إيجابي. | تسعير حقيقي بالدول `$1/pip/lot` مع `pip_size=0.01` وحجم مركز بمخاطرة فعلية. |
| `services/nexus_ml/traders/base_trader.py` | إشارات `BACKTEST` تُعرض ضمن الإشارات الحية، وتكرار الإشارة كل دقيقة. | `signal_signature()` تعرّف الإشارة بمحتواها فقط `(symbol, direction, confidence, sl_pips, tp_pips, reasoning)` دون `timestamp`؛ `record_signal()` يُبقي أحدث تكرار؛ تصفية `BACKTEST`. **أُزيل القصّ وعلم `metrics_capped` بالكامل.** |
| `services/nexus_ml/traders/live_account_metrics.py` (جديد) | مقاييس اللوحة كانت تأتي من pickle قديم = بيانات تدريب/باكتيست، لا من الصفقات التي فتحها النظام. | حساب Sharpe/Sortino/Max DD/Win Rate/PF من **الصفقات المغلقة الفعلية في MT5**، مع بصمة-normalization لكل نموذج. |
| `services/nexus_ml/traders_api.py` | `/performance/{model_type}` و`/status` و`/comparison` كانت تُخرج قيم الـ pickle المقيّدة. | كلها الآن تقرأ من `nexus-data /api/data/trades` ثم `compute_live_metrics()`؛ أرقام الباكتيست تُنقل إلى `backtest_metrics` بوسم `source=in_sample_backtest_cache`, `stale=true`. عند تعذّر القراءة تُعرض أصفار مع `metrics_source=unavailable`، **ولا سقوط صامت للـ backtest**. |
| `dashboard/src/app/dashboard/models/page.tsx` | شارة **Metrics capped** كانت تُنبه لقيم مقيّدة لكنها تبقى غير حقيقية. | شارة **Live trades** عندما `metrics_source=live_account`، و**No trade data** عند تعذّر القراءة. أُزيل `metrics_capped` من النوع ومن الواجهة. |

ملاحظة حاسمة: **الصفقات التي فتحها النظام هي المصدر الوحيد لأرقام الأداء في اللوحة.**
بيانات التدريب/الباكتيست معروضة في حقل منفصل ومُسمّى، ولا تُسمّى “أداء الحساب”.

### متابعة 2026-11-27: تكرار الإشارات

الإشارة نفسها (`SELL XAUUSD 0.51` لـTransformer، `BUY XAUUSD 0.57` لـXGB،
`NO_TRADE 0.45` لـPPO) كانت تتكرر كل دقيقة لأن `predict()` يستدعى كل 60 ثانية
على ميزات لم تتغير، و`TradeSignal.timestamp` يُنشأ وقت الاستدعاء. مفتاح
dedupe القديم `(timestamp, direction)` كان يفشل دائماً. الحل هو بصاقة المحتوى
مع تحديث طابع التكرار المُبقى إلى آخر ظهور.

### تصحيح 2026-11-28: من الصفقات الحقيقية لا من بيانات التدريب

بعد ملاحظة أن `/api/traders/performance/ml` يعرض `sharpe=10.0` و
`max_drawdown=-0.0001` و`43094` صفقة، تبيّن أن هذه أرقام **باكتيست قديم داخل
الـ pickle**، بينما الحساب الحقيقي في DuckDB كان:

| المصدر | الصفقات | PnL | Max DD |
|---|---:|---:|---:|
| `/api/performance` (كل صفقات MT5) | 8 | `+$666.77` | `-1.4%` |
| `/api/traders/performance/ml` (صفقات `automl` المنفذة) | 6 | `+$1169.20` | `-0.91%` |
| `backtest_metrics` (محفوظ قديم، موسوم) | 43094 | — | `-0.01%` (قديم) |

النتيجة الفعلية بعد الإصلاح:

```json
{
  "metrics_source": "live_account",
  "attribution": "executed trades tagged ml",
  "sharpe_basis": "per_trade_not_annualised",
  "total_trades": 6,
  "win_rate": 0.6667,
  "profit_factor": 2.2629,
  "sharpe_ratio": 0.3511,
  "sortino_ratio": 0.6111,
  "max_drawdown": -0.009068,
  "max_drawdown_pct": -0.91,
  "total_return": 0.011692,
  "backtest_metrics": {
    "source": "in_sample_backtest_cache",
    "stale": true
  }
}
```

Sharpe هنا **لكل صفقة غير مُسنوي** (`per_trade_not_annualised`)؛ لا نضرب في
`sqrt(252)` ونسميه سنوياً، لأن 6 صفقات لا تكفي لذلك.

التحقق:

- `pytest tests/test_agents/test_signal_dedupe_and_metrics_flag.py
  tests/test_agents/test_strategy_lab_fixes.py -q` → **15 passed**.
- من ضمنها اختبار ينفّذ جسم `/signals/recent` الحقيقي على 10 إشارات متطابقة
  بطوابع مختلفة + `BACKTEST` + إشارة مختلفة → إشارتان فقط.
- اختبارات جديدة تتأكد أن القصّ زال، وأن `$40` تبقى `$40` عند قراءة الـ pickle
  الخام، وأن المصدر `unavailable` لا يستعير أرقام الباكتيست.
- بعد إعادة تشغيل `:9003`: `/api/traders/performance/ml` → `metrics_source=live_account`
  و`total_trades=6`؛ `/api/ml/traders/status` عبر `:9000` يُمرّر القيم نفسها.
- `npm run build` داخل `dashboard/` نجح، والـchunk يحتوي على `Live trades`
  ولم يعد يحتوي على `Metrics capped`.
- ملاحظة شفافة: بعد إعادة تشغيل `:9003` لم يكن كاش ميزات Redis يحتوي
  `nexus:features:XAUUSD:*`، لذلك لم تتولّد إشارات حية جديدة أثناء الفحص؛
  تحققنا من dedupe عبر جسم الـendpoint و`record_signal()` مباشرة، دون حقن
  بيانات في Redis.

## 2) إصلاح مانع التداول الآلي (reconcile)

- اخترنا **إصلاح بيانات السجل** لا تجاوز_FLAG الأمان:
  تم تعديل 5 قيم `trades.pnl_usd` لتطابق MT5.
- النتيجة: `stored_net_pnl=666.77`، `diff=0.0`، `ok=true`.
- `/api/system/mode` → `mode=paper`، `auto_trade=true`، `reconcile_paused=null`.
- لم يُحذف `nexus:reconcile:auto_paused`؛ القيمة الآن `null` بشكل صحيح.
- نسخة احتياطية قبل التعديل:
  `data\backups\nexus_reconcile_fix_20261127_215610.duckdb`.

### سبب وحل تنبيه `missing_in_mt5`

- كان التقرير يعرض `{position_id:45582425, status:"missing_in_mt5",
  stored:-291.93}`. السبب ليس خسارة مفقودة، بل أن الصفقة مسجّلة في `trades`
  برمز الوسيط **`XAUUSDs`** بينما journal الصفقات كان قد جُلب لـ **`XAUUSD`**
  فقط. لذلك لم يجد `get_reconcile_snapshot()` صفقتَي MT5 (IN/OUT) لهذا الـ
  position_id.
- الحل الفوري: جلب الـ journal للرمز الفعلي
  `GET /api/data/journal/XAUUSDs?days=90` → 16 deals، من ضمنها
  `profit=-300.3` و`swap=8.37` = `-291.93`، أي مطابقة تامة للقيمة المخزّنة.
  بعد إعادة الـ reconcile: **`mismatches=[]`** مع بقاء `diff=0.0`, `ok=true`.
- الحل الدائم في الكود:
  - `services/nexus_data/duckdb_store.py`: إضافة `get_traded_symbols()`.
  - `services/nexus_data/main.py`: `_ensure_journal_for_traded_symbols()`
    تُحدّث journal MT5 لكل رمز قبل كل reconcile، مرة كل ساعة لكل رمز
    (`NEXUS_JOURNAL_SYNC_TTL_SEC`) مع lock وقمع آمن للأخطاء؛ تُستدعى من
    `_reconcile_now()`.
- لم يُحذف أي سجل، ولم تُعطّل أي flags؛ التنبيه اختفى لأن مصدره (journal
  ناقص) اكتمل من MT5.

## 3) إصلاحات Strategy Research Lab

### الأسباب الجذرية

1. التطابق كان بالاسم الحرفي فقط، وكل دورة بحث تنشئ ID جديداً وتلحق
   `(opt M5)` / `(opt M15)` و`[RANGING optimised]` → نمو مئات النسخ المكررة.
2. المقيم كان يقيّم **كل** الاستراتيجيات على M5 بغض النظر عن الإطار الزمني
   المسجّل، فلا يمكن تحسين استراتيجية عبر تغيير ال timeframe.
3. حساب PnL بالدولار استخدم قيمة نقطة الفوركس العامة، فظهر `net_pnl_pct≈0.005`
   رغم `profit_factor≈1.6`.
4. عند عدم وجود استراتيجية نشطة لم يُحذف مفتاح
   `nexus:strategy:active:{symbol}`، فبقيت استراتيجية قديمة في كاش A7 لمدة
   ساعة (TTL) رغم `Active (Live)=0`.

### الإصلاحات المطبّقة

| الملف | الإصلاح |
|---|---|
| `services/nexus_agents/research/registry.py` | `normalize_name` / `normalize_description`، و`strategy_fingerprint` ثابتة، وحقول `fingerprint` و`evaluation_source`، و`find_by_fingerprint()`. |
| `services/nexus_agents/research/researcher.py` | تحديث **نفس السجل** عند تجربة إطار بديل، دمج المقترحات المكررة، حفظ `evaluation_source`، وحذف مفتاح `active` عند عدم وجود استراتيجية نشطة. |
| `services/nexus_agents/research/evaluator.py` | `_pick_timeframe()` يستخدم `record.timeframes[0]`؛ تمرير الإطار و`bars_per_year` و`symbol` للـ backtester. |
| `services/nexus_ml/traders/sl_tp_backtester.py` | تسعير XAUUSD الصحيح بالدولار (انظر القسم 1). |
| `dashboard/src/lib/api-client.ts` | إضافة `evaluation_source?: string` إلى `StrategyDTO`. |
| `tests/test_agents/test_strategy_lab_fixes.py` | 6 اختبارات انحدار للتطبيع، ثبات البصمة، تفريق الأفكار، اختيار الإطار، التسعير، واتساق PnL. |

### تنظيف البيانات المخزّنة

بعد نسخ احتياطي، تم تنظيف السجل عبر الواجهة:

- قبل: **986** استراتيجية (نسخ مكررة).
- بعد: **73** فكرة فريدة، `rejected=11`، `investigating=62` (لحظة التنظيف؛
  تتغير الحالة مع دورات البحث التلقائية، لكن العدد 73 ثابت بسبب البصمة).
- حُذفت **913** نسخة مكررة.
- النسخة الاحتياطية: `data\backups\strategy_registry_backup_20261127_224218.json`.

## 4) التحقق بعد إعادة التشغيل (فعلًا تم)

- `GET /api/strategies` عبر `:9000` → `HTTP 200`، `count=73`، أسماء بدون وسوم
  `(opt ...)` متراكمة.
- `POST /api/strategies/S-1d381f4b/reevaluate` →
  `evaluation_source=sltp_backtester`،
  `net_pnl_pct=2.242`، `max_dd_pct=5.349`، `sharpe=1.3243`، `total_trades=64`.
- Redis: `nexus:strategy:active:*` → **فارغ**، و`Active (Live)=0`.
- `nexus:reconcile:auto_paused` → `None`، و`auto_trade=true`.
- `GET /api/system/reconcile` → `diff=0.0`, `ok=true`, `mismatches=[]`.
- `nexus-ml :9003/health`, `nexus-data :9001/health`, `nexus-api :9000/health`،
  و`nexus-agents :9004/health` → `200`.
- `GET /api/traders/performance/ml` → `metrics_source=live_account`,
  `total_trades=6`, `sharpe=0.3511`, `max_drawdown_pct=-0.91`؛
  `backtest_metrics.source=in_sample_backtest_cache`.
- اللوحة `:3100/dashboard/models` → `200` وتعرض شارة **Live trades**.
- الاختبارات: **15 passed** (انظر القسم 1) و**6 passed** لاختبارات المختبر.

## 5) سكربتات التشغيل/الإيقاف المحدّثة

| السكربت | ما أُضيف |
|---|---|
| `restart_nexus_service.ps1` | أمثلة صريحة لـ `-Port 9004` و`9003` و`9001`، ملاحظة تحميل الموديل ~5 دقائق، والتحقق من `metrics_source=live_account` بدل `metrics_capped`. |
| `START-NEXUS.ps1` | ملاحظات أعلى الملف: الإصلاحات تُحمّل من القرص، المثابرة عبر Redis/DuckDB، فصل المقاييس الحقيقية عن الباكتيست، وفحص إرشادي في النهاية لكل منفذ ولحالة reconcile. |
| `START-NEXUS.bat` | تعليقات توثيقية: تشغيل المكدس بالكود الحالي، المثابرة، ومثال التحديث الجزئي. |
| `STOP-NEXUS.ps1` | ملاحظة أن الإيقاف للعمليات فقط، وAOF/المجلد و`data\*.duckdb` محفوظة؛ توضيح أن قيم الـ pickle تُقرأ كـ `backtest_metrics` فقط. |
| `STOP-NEXUS.bat` | تعليقات توثيقية بالمثابرة وإعادة تحميل الكود عند التشغيل التالي. |

فحص صياغة PowerShell لكل السكربتات الثلاثة `.ps1` أعطى **0 أخطاء**.

## 6) هل التعديلات محفوظة بعد إعادة التشغيل؟ — نعم

1. **الكود**: التعديلات موثّقة في الـ commits؛ `START-NEXUS` / `run.py` يشغّلان
   الملفات الحالية من القرص، لذلك لا يحتاج Python أي build. إعادة تشغيل خدمة
   واحدة (`restart_nexus_service.ps1 -Port 9004/9003/9001`) كافية لتحميل الكود.
2. **بيانات Redis**: سجل الاستراتيجيات وحالة reconcile محفوظة في حجم Docker
   المسمّى + AOF/RDB؛ `STOP-NEXUS.ps1` **لا يحذفها**.
3. **بيانات DuckDB/التداول**: ملفات `data\` والنسخ الاحتياطية تبقى؛ إصلاح
   reconcile وأصل المقاييس الحقيقية (الصفقات المنفذة) مكتوبان داخلها.
4. **الموديلات**: ملفات `models_store\*.pkl` تبقى، لكن قيمها تُقرأ الآن كـ
   `backtest_metrics` موسومة بالتقادم، لا كأداء حساب.
5. تم فعلياً قتل وإعادة تشغيل `nexus-agents` و`nexus-ml` و`nexus-data`
   واللوحة، وظهرت القيم المصححة بعد كل إقلاع (`count=73`, `diff=0`,
   `metrics_source=live_account`, شارة **Live trades**) → تحقق عملي لا نظري.

## 7) النسخ الاحتياطية والتراجع

- `data\backups\nexus_reconcile_fix_20261127_215610.duckdb`
- `data\backups\strategy_registry_backup_20261127_224218.json`

للتراجع عن بيانات الاستراتيجيات فقط، أوقف المكدس ثم استبدل مفاتيح
`nexus:strategy:*` من ملف JSON الاحتياطي قبل التشغيل التالي. لا يُنصح بالتراجع عن
الكود لأنه يُعيد مشاكل التكرار والـ PnL الخاطئ وعرض الباكتيست كأداء حقيقي.

## 8) الـ commits ومحتواها (كامل)

### commit 1 — الأساس

```
dashboard/src/lib/api-client.ts
services/nexus_agents/research/evaluator.py
services/nexus_agents/research/registry.py
services/nexus_agents/research/researcher.py
services/nexus_ml/traders/base_trader.py
services/nexus_ml/traders/ml_trader.py
services/nexus_ml/traders/sl_tp_backtester.py
tests/test_agents/test_strategy_lab_fixes.py
docs/NEXUS_FIXES_2026-11-27.md
restart_nexus_service.ps1
START-NEXUS.ps1
START-NEXUS.bat
STOP-NEXUS.ps1
STOP-NEXUS.bat
```

- **الاسم:** `fix(strategy-lab): stabilize research lab metrics and dedupe registry`
- **Hash:** `60f2fd3a7fb6574ab6842c63e0517c213a1adc03`

### commit 2 — حل `missing_in_mt5` نهائياً

```
services/nexus_data/duckdb_store.py
services/nexus_data/main.py
docs/NEXUS_FIXES_2026-11-27.md
```

- **الاسم:** `fix(reconcile): auto-sync MT5 journal for every traded symbol`
- **Hash:** `6ed10c6e1c47fc0cff5514c04b6ee54b61a157c2`

### commit 3 — تكرار الإشارات (المرحلة الأولى)

```
services/nexus_ml/traders/base_trader.py
services/nexus_ml/traders_api.py   (فقط الـhunks الخاصة بـdedupe، لا العمل السابق)
dashboard/src/app/dashboard/models/page.tsx
docs/NEXUS_FIXES_2026-11-27.md
tests/test_agents/test_signal_dedupe_and_metrics_flag.py  (جديد)
```

- **الاسم:** `fix(traders): dedupe live signals and expose capped metrics`
- **Hash:** `ceef5120437e8a9ed1ba43360d5ed60d81c4923a`
- ملاحظة تاريخية: هذا الـ commit أضاف شارة القصّ؛ **القصّ نفسه أُزيل في commit 6 أدناه** لأنه ليس قياساً حقيقياً.

### commit 4 — التوثيق الشامل وتحديث سكربتات التشغيل

```
docs/NEXUS_FIXES_2026-11-27.md
restart_nexus_service.ps1
START-NEXUS.ps1
START-NEXUS.bat
STOP-NEXUS.ps1
STOP-NEXUS.bat
```

- **الاسم:** `docs(ops): document all fixes and restart persistence`
- **Hash:** `c9aa9d550dc5527a77924913eb192bac11d52e8e`

### commit 5 — تثبيت رقم commit 4 في التوثيق

- **الاسم:** `docs: record final fix commit hash`
- **Hash:** `7f3451bb6e815fc19296cce05d63a42e98cbf78c`

### commit 6 — المقاييس من الصفقات الحقيقية (تصحيح “ليس لعبة”)

```
services/nexus_ml/traders/live_account_metrics.py  (جديد)
services/nexus_ml/traders/base_trader.py
services/nexus_ml/traders_api.py   (فقط الـhunks الجديدة؛ العمل السابق غير مُضاف)
dashboard/src/app/dashboard/models/page.tsx
docs/NEXUS_FIXES_2026-11-27.md
restart_nexus_service.ps1
START-NEXUS.ps1
START-NEXUS.bat
STOP-NEXUS.ps1
STOP-NEXUS.bat
tests/test_agents/test_signal_dedupe_and_metrics_flag.py
```

- **الاسم:** `fix(traders): report live account metrics from executed trades`
- **Hash:** `2cc2cb381d13cc1dc2724ee4904a962cea13f414`
  (أُضيف في commit توثيقي لاحق؛ لا يمكن للـ commit أن يحتوي hash نفسه).

ملاحظة شفافة: العمل السابق غير المرتبط في `services/nexus_ml/traders_api.py`
(D-05/_json_safe/training snapshot…) بقي **غير مُضاف**، وكذلك
`services/nexus_ml/traders/rl_trader.py`. ملف `ops/agent/AGENT-WORKLOG.md` كان
موجوداً في الـindex قبل العملية وأُعيد إلى حالته الأصلية `AM` بعد كل commit.
لم يحدث أي `push`.

## 9) خلاصة شاملة: ما أُصلح وما لم يُصلح

| المجال | الحالة | الدليل |
|---|---|---|
| مقاييس ML وإشارات XAUUSD | ✅ أُصلح | PnL بالدولار الصحيح، عتبة `0.50`، dedupe، ومقاييس من صفقات MT5 المنفذة لا من التدريب |
| مانع التداول الآلي reconcile | ✅ أُصلح | 5 قيم PnL مطابقة لـMT5 + journal تلقائي لكل رمز؛ `diff=0`, `mismatches=0`, `auto_trade=true` |
| Strategy Research Lab | ✅ أُصلح | 986 → 73 فكرة فريدة، بصمة ثابتة، تقييم على الإطار الأساسي، حذف مفتاح `active` القديم |
| لوحة النماذج | ✅ أُصلح | إشارة واحدة لكل تنبؤ + شارة **Live trades**؛ أُزيلت شارة القصّ؛ البناء نجح |
| سكربتات التشغيل/الإيقاف | ✅ حُدّثت | أوامر تحقق صريحة لكل منفذ + بيان المثابرة |
| أوزان الـ ensemble `_dynamic_ensemble_weights` | ⚠️ لم تُحدَّث بعد | لا تزال تقرأ `.performance` من الـ pickle؛ تحتاج قراراً منفصلاً لأنها تغيّر سلوك التداول |
| تسريب الـbacktest (أرقام XGB القديمة) | ⚠️ لم يُبحث | أُضيف وسم `stale` فقط؛ التحقيق في أصل الأرقام خارج النطاق |
| HMM المتحلل إلى حالة واحدة | ⚠️ لم يُصلح | خارج نطاق الخيار الذي اخترته؛ أُوثّق فقط |
| LSTM بانتظار 20 شمعة حية | ⚠️ لم يُصلح | خارج نطاق الخيار الذي اخترته؛ أُوثّق فقط |

## 10) مصفوفة المثابرة بعد إعادة التشغيل

| العنصر | مكان الحفظ | بعد `STOP-NEXUS` ثم `START-NEXUS` |
|---|---|---|
| كل كود Python | القرص + Git | يُحمّل من القرص تلقائياً؛ لا build مطلوب |
| سجل الاستراتيجيات | Redis AOF/volume | يبقى (`count=73`) |
| علم `nexus:reconcile:auto_paused` | Redis | يبقى `None`، و`auto_trade=true` |
| الصفقات وjournal MT5 | `data\*.duckdb` + backups | تبقى؛ وهي الآن **مصدر المقاييس الحقيقية** |
| الموديلات | `models_store\*.pkl` | تبقى؛ قيمها تُقرأ كـ `backtest_metrics` موسومة بالتقادم |
| شارة اللوحة | مصدر TSX / `dashboard\.next` | تُعاد من المصدر عند `npm run dev`، أو من الـ build عند التشغيل الإنتاجي |
| قائمة الإشارات الأخيرة | ذاكرة العملية فقط | تُعاد عند أول دورة `predict` (مؤقت) |
| خريطة TTL لمزامنة الـjournal | ذاكرة العملية فقط | تُملأ عند أول `reconcile` (مؤقت) |

**الإجابة المباشرة:** نعم، كل الإصلاحات الدائمة محفوظة بعد إعادة التشغيل.
الحالتان المؤقتتان في الجدول أعلاه تُعاد توليدهما تلقائياً ولا تحتويان على
بيانات مستخدم. تم فعلياً إعادة تشغيل `nexus-data :9001` و`nexus-ml :9003`
واللوحة `:3100`، وسبق إعادة تشغيل `nexus-agents :9004`، وظهرت القيم المصححة
بعد كل إقلاع.
