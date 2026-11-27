# توثيق إصلاحات NEXUS — 27 نوفمبر 2026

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

| الملف | المشكلة | الإصلاح |
|---|---|---|
| `services/nexus_ml/traders/base_trader.py` | قيم Sharpe قديمة محفوظة في ملفات الموديل (≈40) و`max_drawdown=0.0` تظهر في اللوحة؛ إشارات `BACKTEST` تُعرض ضمن الإشارات الحية. | قصّ Sharpe/Sortino إلى المدى `[-10, 10]`، أرضية `max_drawdown=-0.0001`، وتصفية إشارات `symbol == BACKTEST` من آخر 20 إشارة. |
| `services/nexus_ml/traders/ml_trader.py` | عتبة ثقة `0.55` تجعل إشارات XAUUSD حول `0.54` تُرفض كـ `NO_TRADE`. | خفض العتبة إلى `0.50` (لا تغيير على شروط المخاطر الأخرى). |
| `services/nexus_ml/traders/sl_tp_backtester.py` | صيغة الفوركس العامة `sl_pips × pip_size × 100_000` استخدمت لقيمة النقطة، فظهرت نتائج XAUUSD ≈0% رغم profit_factor إيجابي؛ ت annualization على M5 أعطت Sharpe غير واقعي. | استخدام `shared.asset_specs.get_asset_spec(symbol)`؛ قيمة النقطة الحقيقية لـ XAUUSD هي `$1/pip/lot` (`pip_size=0.01`)؛ حساب PnL بالدولار `(pips - spread) × pip_value_per_lot × lots`؛ تحديد حجم المركز بمخاطرة حقيقية لكل لوت؛ قصّ Sharpe/Sortino وDrawdown. |

ملاحظة: `NEXUS_ALLOW_SYNTHETIC_METRICS=0` في `.env`، والبيانات الحقيقية (OHLCV)
متوفرة لـ XAUUSD على M5/M15/H1 من `nexus-data`، لذا لا يوجد لجوء لمقاييس
اصطناعية.

### متابعة 2026-11-27: تكرار الإشارات + علم القصّ

بعد مراجعة لقطة لوحة النماذج تبيّن أن الإشارة نفسها (`SELL XAUUSD 0.51`
لـTransformer، `BUY XAUUSD 0.57` لـXGB، و`NO_TRADE 0.45` لـPPO) تتكرر كل
دقيقة لأن حلقة التداول تستدعي `predict()` كل 60 ثانية على أحدث ميزات لم تتغير،
و`TradeSignal.timestamp` يُنشأ وقت الاستدعاء. لذلك كان مفتاح dedupe القديم
`(timestamp, direction)` في `/api/traders/signals/recent/{model_type}` يفشل
دائماً في إسقاط التكرار.

الإصلاح:

- `services/nexus_ml/traders/base_trader.py`
  - دالة `signal_signature()` تعرّف هوية الإشارة بمحتواها فقط:
    `(symbol, direction, confidence, sl_pips, tp_pips, reasoning)` مع تقريب
    آمن للقيم العائمة، ودون اعتبار `timestamp`.
  - `record_signal()` يُعيد بناء `_recent_signals` ويُبقي أحدث تكرار لكل بصاقة
    فقط، مع تحديث طابعه الزمني إلى آخر استدعاء. هذا ينظّف أيضاً التكرارات
    الموجودة أصلاً في الذاكرة قبل النشر.
  - `ModelPerformance.metrics_capped` يُضاف إلى `to_dict()` ويُضبط تلقائياً
    عند قصّ Sharpe/Sortino إلى `[-10, 10]` أو أرضية Max DD إلى `-0.0001`.
    ولأن ملفات الموديلات المحفوظة بعد الإصلاح الأول تحتوي أصلاً على هذه
    الحدود، فإن مجرد الوصول إلى `10.0` / `-10.0` / `-0.0001` (مع وجود صفقات)
    يُعتبر دليلاً على القصّ ويُظهر الشارة. وتتم القراءة عبر نسخة آمنة
    (`copy`) حتى مع ملفات pickle أقدم لا تحمل الحقل الجديد.
  - نموذج بلا صفقات (`total_trades=0`) لا يُعطى الآن قيمة `-0.0%` مزيفة للـ
    drawdown؛ تظل قيمته `0` كما هي دون رفع علم القصّ له.
- `services/nexus_ml/traders_api.py`: نقطة `/signals/recent/{model_type}`
  تستخدم `signal_signature()` نفسه بعد استبعاد `BACKTEST`، فتعرض إشارة واحدة
  لكل تنبؤ فعلي بدل 20 نسخة.
- `dashboard/src/app/dashboard/models/page.tsx`: شارة مرئية **Metrics capped**
  بجانب حالة النموذج كلما كان `metrics_capped=true`، مع tooltip يوضّح الحدود،
  حتى لا تُقرأ قيمة `10.00` أو `-0.0%` على أنها قياس حقيقي.

ملاحظة شفافة: `Sharpe=10.00` / `Sortino=10.00` / `Max DD=-0.0%` التي ظهرت في
اللقطة هي حدود القصّ التي أُضيفت سابقاً لحماية العرض من قيم قديمة غير واقعية؛
لم نغيّر القيم الخام في ملفات الموديلات، بل أظهرنا علم القصّ بوضوح. التحقيق في
تسريب الـbacktest نفسه (أرقام XGB) خارج نطاق هذا الإصلاح.

التحقق:

- `pytest tests/test_agents/test_signal_dedupe_and_metrics_flag.py
  tests/test_agents/test_strategy_lab_fixes.py -q` → **14 passed**.
  من ضمنها اختبار ينفّذ جسم نقطة `/signals/recent` الحقيقي (مستخرجاً من
  المصدر) على 10 إشارات متطابقة بطوابع مختلفة + `BACKTEST` + إشارة مختلفة،
  ويتأكد أن الناتج إشارتان فقط.
- بعد إعادة تشغيل `:9003`:
  `/api/traders/performance/ml` → `metrics_capped=true`, `sharpe=10.0`,
  `sortino=10.0`, `max_drawdown=-0.0001`؛
  `dl` و`rl` → `metrics_capped=false` (قيم طبيعية؛ وPPO بلا صفقات).
- `npm run build` داخل `dashboard/` نجح، والـchunk الخاص بصفحة
  `/dashboard/models` يحتوي على `Metrics capped` و`metrics_capped`.
- ملاحظة شفافة: بعد إعادة تشغيل `:9003` لم يكن كاش ميزات Redis يحتوي
  `nexus:features:XAUUSD:*`، لذلك لم تتولّد إشارات حية جديدة أثناء الفحص؛
  تحققنا من dedupe عبر اختبار جسم الـendpoint نفسه ومن `record_signal()`
  مباشرة، دون حقن بيانات في Redis.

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
  فقط عبر `/api/data/journal/XAUUSD?days=N`. لذلك لم يجد
  `get_reconcile_snapshot()` صفقتَي MT5 (IN/OUT) لهذا الـ position_id.
- الحل الفوري: جلب الـ journal للرمز الفعلي
  `GET /api/data/journal/XAUUSDs?days=90` → 16 deals، من ضمنها
  `profit=-300.3` و`swap=8.37` = `-291.93`، أي مطابقة تامة للقيمة المخزّنة.
  بعد إعادة الـ reconcile: **`mismatches=[]`** مع بقاء `diff=0.0`, `ok=true`.
- الحل الدائم في الكود (منع تكرار المشكلة مع أي رمز/alias آخر):
  - `services/nexus_data/duckdb_store.py`: إضافة `get_traded_symbols()`
    تُرجع كل الرموز التي لها صفقات مغلقة.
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
2. المقيم (`evaluator.py`) كان يقيّم **كل** الاستراتيجيات على M5 بغض النظر عن
   الإطار الزمني المسجّل، فلا يمكن تحسين استراتيجية عبر تغيير ال timeframe.
3. حساب PnL بالدولار استخدم قيمة نقطة الفوركس العامة، فظهر `net_pnl_pct≈0.005`
   رغم `profit_factor≈1.6` (مثال: `S-1d381f4b`).
4. عند عدم وجود استراتيجية نشطة لم يُحذف مفتاح
   `nexus:strategy:active:{symbol}`، فبقيت استراتيجية قديمة في كاش A7 لمدة
   ساعة (TTL) رغم `Active (Live)=0`.

### الإصلاحات المطبّقة

| الملف | الإصلاح |
|---|---|
| `services/nexus_agents/research/registry.py` | دوال `normalize_name` / `normalize_description` لإزالة وسوم التحسين المتراكمة، و`strategy_fingerprint` (هوية ثابتة=llower(name)+type+pairs+entry+exit)، حقول `fingerprint` و`evaluation_source` في النموذج+السجل، و`find_by_fingerprint()`، وتعيين البصمة عند الحفظ. |
| `services/nexus_agents/research/researcher.py` | تحديث **نفس السجل** عند تجربة إطار زمني بديل بدلاً من إنشاء ID جديد؛ تطبيع الاسم/الوصف عند الإنشاء وعند كل تقييم؛ دمج المقترحات المكررة في السجل الموجود قبل التقييم؛ حفظ `evaluation_source`؛ **حذف** `nexus:strategy:active:{symbol}` عندما لا توجد استراتيجية نشطة. |
| `services/nexus_agents/research/evaluator.py` | `_pick_timeframe()` يستخدم `record.timeframes[0]` (افتراضي M5)؛ تمرير الإطار للـ backtester ولـ `bars_per_year`؛ تمرير `symbol` إلى `SLTPBacktester`. |
| `services/nexus_ml/traders/sl_tp_backtester.py` | تسعير XAUUSD الصحيح بالدولار (انظر القسم 1). |
| `dashboard/src/lib/api-client.ts` | إضافة `evaluation_source?: string` إلى `StrategyDTO` حتى يعرض المتصفح مصدر التقييم. |
| `tests/test_agents/test_strategy_lab_fixes.py` | 6 اختبارات انحدار للتطبيع، ثبات البصمة، تفريق الأفكار، اختيار الإطار، التسعير، واتساق PnL. |

### تنظيف البيانات المخزّنة

بعد نسخ احتياطي، تم تنظيف السجل عبر الواجهة:

- قبل: **986** استراتيجية (نسخ مكررة).
- بعد: **73** فكرة فريدة، `rejected=11`، `investigating=62` (لحظة التنظيف؛
  تتغير الحالة مع دورات البحث التلقائية، لكن العدد 73 ثابت بسبب البصمة).
- حُذفت **913** نسخة مكررة.
- النسخة الاحتياطية: `data\backups\strategy_registry_backup_20261127_224218.json`.

## 4) التحقق بعد إعادة التشغيل (فعلًا تم)

- `POST /api/strategies` عبر `:9000` → `HTTP 200`، `count=73`، أسماء بدون وسوم
  `(opt ...)` متراكمة.
- `POST /api/strategies/S-1d381f4b/reevaluate` →
  `evaluation_source=sltp_backtester`،
  `net_pnl_pct=2.242`، `max_dd_pct=5.349`، `sharpe=1.3243`، `total_trades=64`
  (بدلاً من `0.005` / `0.003` / `7.96` سابقاً).
- Redis: `nexus:strategy:active:*` → **فارغ**، و`Active (Live)=0`.
- `nexus:reconcile:auto_paused` → `None`، و`auto_trade=true`.
- `nexus-ml` على `:9003/health` → `healthy` مع كل الموديلات محمّلة.
- `nexus-agents` أُعيد تشغيله (PID جديد) وأكمل تحميل الموديلات؛ `/api/strategies`
  يستجيب عبر الواجهة (تحميل الموديل يستغرق ~5 دقائق، لا يُعدّ فشلاً).
- الاختبارات: `& .venv\Scripts\python.exe -m pytest tests/test_agents/test_strategy_lab_fixes.py -q`
  → **6 passed in 0.56s**.

## 5) سكربتات التشغيل/الإيقاف المحدّثة

| السكربت | ما أُضيف |
|---|---|
| `restart_nexus_service.ps1` | أمثلة صريحة لـ `-Port 9004` (agents/Strategy Lab) و`-Port 9003` (ML)، ملاحظة تحميل الموديل ~5 دقائق، وروابط التحقق بعد إعادة التشغيل. ملف جديد أُضيف للـ Git. |
| `START-NEXUS.ps1` | ملاحظات أعلى الملف: الإصلاحات تُحمّل من القرص تلقائياً، المثابرة عبر Redis/DuckDB، أوامر التحديث الجزئي؛ وفي النهاية فحص إرشادي غير حاجز لعناوين `:9004/:9003/:9000` وحالة reconcile. إصلاحات I-022 الموجودة أبقيت كما هي. |
| `START-NEXUS.bat` | تعليقات توثيقية: تشغيل المكدس بالكود الحالي، المثابرة، ومثال التحديث الجزئي. |
| `STOP-NEXUS.ps1` | ملاحظة أن الإيقاف للعمليات فقط، وAOF/المجلد و`data\*.duckdb` محفوظة؛ رسالة ختامية تؤكد بقاء سجل الاستراتيجيات وحالة reconcile. إصلاحات I-022 أبقيت كما هي. |
| `STOP-NEXUS.bat` | تعليقات توثيقية بالمثابرة وإعادة تحميل الكود عند التشغيل التالي. |

## 6) هل التعديلات محفوظة بعد إعادة التشغيل؟ — نعم

1. **الكود**: التعديلات موثّقة في هذا الـ commit؛ `START-NEXUS` / `run.py` يشغّلان
   الملفات الحالية من القرص، لذلك لا يحتاج Python أي build. إعادة تشغيل خدمة
   واحدة (`restart_nexus_service.ps1 -Port 9004/9003`) كافية لتحميل الكود الجديد.
2. **بيانات Redis**: سجل الاستراتيجيات وحالة reconcile محفوظة في حجم Docker
   المسمّى + AOF/RDB؛ `STOP-NEXUS.ps1` **لا يحذفها**، و`START-NEXUS.ps1` يعيد
   استخدامها.
3. **بيانات DuckDB/التداول**: ملفات `data\` والنسخ الاحتياطية تحت
   `data\backups\` تبقى على القرص؛ إصلاح reconcile مكتوب داخلها.
4. تم فعلياً قتل عمليات `nexus-agents` و`nexus-ml` و`nexus-data` واللوحة
   وإعادة تشغيلها، وظهرت القيم المُصحّحة في الواجهة بعد كل إقلاع
   (`count=73`, `diff=0`, `metrics_capped=true`, شارة اللوحة) → التحقق عملي
   لا نظري فقط.

## 7) النسخ الاحتياطية والتراجع

- `data\backups\nexus_reconcile_fix_20261127_215610.duckdb`
- `data\backups\strategy_registry_backup_20261127_224218.json`

للتراجع عن بيانات الاستراتيجيات فقط، أوقف المكدس ثم استبدل مفاتيح
`nexus:strategy:*` من ملف JSON الاحتياطي قبل التشغيل التالي. لا يُنصح بالتراجع عن
الكود لأنه يُعيد مشاكل التكرار والـ PnL الخاطئ.

## 8) الـ commits ومحتواها (كامل)

### commit 1 — الأساس

الملفات المدرجة (بدون تعديلات سابقة غير مرتبطة مثل `rl_trader.py`
أو `docs/PROGRESS_LOG.md`):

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
docs/NEXUS_FIXES_2026-11-27.md   (تحديث التوثيق)
```

- **الاسم:** `fix(reconcile): auto-sync MT5 journal for every traded symbol`
- **Hash:** `6ed10c6e1c47fc0cff5514c04b6ee54b61a157c2`
- النتيجة: `GET /api/system/reconcile` → `mismatches=[]`, `diff=0.0`, `ok=true`,
  و`auto_trade=true` دون أي تجاوز لشروط الأمان.

### commit 3 — تكرار الإشارات وعلم القصّ

```
services/nexus_ml/traders/base_trader.py
services/nexus_ml/traders_api.py   (فقط الـhunks الخاصة بـdedupe، لا العمل السابق)
dashboard/src/app/dashboard/models/page.tsx
docs/NEXUS_FIXES_2026-11-27.md
tests/test_agents/test_signal_dedupe_and_metrics_flag.py  (جديد)
```

- **الاسم:** `fix(traders): dedupe live signals and expose capped metrics`
- **Hash:** `ceef5120437e8a9ed1ba43360d5ed60d81c4923a`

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
  (أُضيف هذا الرقم في commit توثيقي لاحق؛ لا يمكن للـ commit أن يحتوي على
  hash نفسه داخل ملفاته.)

ملاحظة شفافة: العمل السابق غير المرتبط في `services/nexus_ml/traders_api.py`
(D-05/_json_safe/training snapshot…) بقي **غير مُضاف** في commit 3، وكذلك
`services/nexus_ml/traders/rl_trader.py`. ملف `ops/agent/AGENT-WORKLOG.md` كان
موجوداً في الـindex قبل العملية وأُعيد إلى حالته الأصلية `AM` بعد كل commit.
لم يحدث أي `push`.

## 9) خلاصة شاملة: ما أُصلح وما لم يُصلح

| المجال | الحالة | الدليل |
|---|---|---|
| مقاييس ML وإشارات XAUUSD | ✅ أُصلح | PnL بالدولار الصحيح، عتبة `0.50`، قصّ آمن + `metrics_capped`، dedupe حسب المحتوى |
| مانع التداول الآلي reconcile | ✅ أُصلح | 5 قيم PnL مطابقة لـMT5 + journal تلقائي لكل رمز؛ `diff=0`, `mismatches=0`, `auto_trade=true` |
| Strategy Research Lab | ✅ أُصلح | 986 → 73 فكرة فريدة، بصمة ثابتة، تقييم على الإطار الأساسي، حذف مفتاح `active` القديم |
| لوحة النماذج | ✅ أُصلح | إشارة واحدة لكل تنبؤ + شارة **Metrics capped**؛ البناء تم بنجاح |
| سكربتات التشغيل/الإيقاف | ✅ حُدّثت | أوامر تحقق صريحة لكل منفذ + بيان المثابرة |
| تسريب الـbacktest (أرقام XGB) | ⚠️ لم يُبحث | خارج نطاق الخيار الذي اخترته؛ أُوثّق فقط |
| HMM المتحلل إلى حالة واحدة | ⚠️ لم يُصلح | خارج نطاق الخيار الذي اخترته؛ أُوثّق فقط |
| LSTM بانتظار 20 شمعة حية | ⚠️ لم يُصلح | خارج نطاق الخيار الذي اخترته؛ أُوثّق فقط |

## 10) مصفوفة المثابرة بعد إعادة التشغيل

| العنصر | مكان الحفظ | بعد `STOP-NEXUS` ثم `START-NEXUS` |
|---|---|---|
| كل كود Python | القرص + Git | يُحمّل من القرص تلقائياً؛ لا build مطلوب |
| سجل الاستراتيجيات | Redis AOF/volume | يبقى (`count=73`) |
| علم `nexus:reconcile:auto_paused` | Redis | يبقى `None`، و`auto_trade=true` |
| الصفقات وjournal MT5 | `data\*.duckdb` + backups | تبقى؛ الإصلاحات مكتوبة داخلها |
| الموديلات والمقاييس | `models_store\*.pkl` | تبقى؛ `metrics_capped` يُستنتج من حدود القصّ عند القراءة |
| شارة اللوحة | `dashboard\.next\BUILD_ID` | تبقى؛ أُعيد البناء بعد تعديل TSX |
| قائمة الإشارات الأخيرة | ذاكرة العملية فقط | تُعاد عند أول دورة `predict` (مؤقت) |
| خريطة TTL لمزامنة الـjournal | ذاكرة العملية فقط | تُملأ عند أول `reconcile` (مؤقت) |

**الإجابة المباشرة:** نعم، كل الإصلاحات الدائمة محفوظة بعد إعادة التشغيل.
الحالتان المؤقتتان في الجدول أعلاه تُعاد توليدهما تلقائياً ولا تحتويان على
بيانات مستخدم. تم فعلياً إعادة تشغيل `nexus-data :9001` و`nexus-ml :9003`
واللوحة `:3100`، وسبق إعادة تشغيل `nexus-agents :9004`، وظهرت القيم المصححة
بعد كل إقلاع.
