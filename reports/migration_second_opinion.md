# رأي ثانٍ مستقل — مراجعة `patches/qalam_migration.patch`

- التاريخ: 2026-11-28
- النطاق: مراجعة وظيفية (لا أمنية فقط) للبATCH مقابل `migrations/p0_registry_migration.py` الحالي.
- مصدر البATCH المراجَع: `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\patches\qalam_migration.patch` (يُشار إليه أدناه باسم `patches/qalam_migration.patch` كما طُلب).
- القيود المتبعة: **لا تنفيذ SQL، لا فتح أي قاعدة حية، لا تعديل أي كود أو بيانات داخل المشروع**. الوسائل المستخدمة: قراءة ثابتة للملفات، إعادة حساب الهاشات بلغة Python خالصة (بدون DuckDB)، وفحص `ast.parse` للملف المقترح.
- المرجع المُقارَن: `patches/qalam_migration_proposed.py` (الصورة الناتجة عن تطبيق البATCH).

## الحكم التقني

**APPROVE** — البATCH يصلح خطأ `SELECT symbol, timeframe` فعلاً، و`_verify_sql` صحيح، وإعادة حساب `dataset_id` متوافقة تماماً مع `dataset_gate.dataset_id_for`. توجد ملاحظتان غير مانعتين على `_validate_shape` (تحت التحقق من عقد الأعمدة، ومعالجة أخطاء للقيم NULL) موثّقتان أدناه؛ لا تمنعان اعتماد البATCH، لكن يُنصح بإرفاقهما كعناصر متابعة.

---

## 1) هل يصلح خطأ `SELECT symbol, timeframe`؟ — نعم، إصلاحاً كاملاً

| البند | الدليل (path:line) |
|---|---|
| الخطأ الأصلي: الاستعلام عن عمودين غير موجودين | `migrations/p0_registry_migration.py:86` → `SELECT symbol, timeframe FROM training_dataset ...` |
| الجدول فعلياً بلا هذين العمودين | `scripts/build_training_dataset.py:268-283` (قائمة الأعمدة: `dataset_id, schema_version, feature_schema_hash, data_source, created_at, split, timestamp, y, sample_weight, horizon_bars, o_*` ثم `f_*` تُضاف في `:288-291`) |
| البATCH يحذف الاستعلام | `patches/qalam_migration.patch:135-138` (حذف كتلة `meta = ...`) |
| البATCH يستبدله بقيم صريحة | `patches/qalam_migration.patch:17-20` (`SYMBOL="XAUUSD"`, `TIMEFRAME="M5"`), `:26-29` (توسيع `KNOWN_IDS`), `:140`, `:145`, `:154-156` |
| لا أثر متبقٍ للمتغير `meta` | فحص `patches/qalam_migration_proposed.py:146-222`؛ `ast.parse` نجح (1477 عقدة)، لا أخطاء صياغة |

**التحقق من صحة القيم الثابتة (دون SQL):** أعدتُ حساب `feature_schema_hash` و`dataset_id_for` باستيراد دوال `dataset_gate` فقط (بدون أي اتصال بقاعدة بيانات) باستخدام `SYMBOL=XAUUSD`, `TIMEFRAME=M5`, `N=99762`, `T0=2025-06-29 22:00:00`, `T1=2026-11-20 23:45:00` (من `docs/DATASET_T6.json:2,16-19`):

```
43 features / CFG43 : fhash=5787defa98ed99e0  label_hash=2187dbbda6d25a91  id=ds_2873c9c9c4f6c5bdc68ca862  ✅
40 features / CFG40 : fhash=c4784a8db339f1d8  label_hash=5a7f43f076834a97  id=ds_d6e2b85575af7f37a90bf22e  ✅
```

أي خطأ في `symbol`/`timeframe` يغيّر الهاش والهوية معاً ويُسقط البATCH عند `patches/qalam_migration.patch:172-176`. تتطابق القيم أيضاً مع `KNOWN_FEATURE_HASHES` في `services/nexus_ml/dataset_gate.py:50-53` ومع طريقة البناء في `scripts/build_training_dataset.py:379,390`.

> ملاحظة غير مانعة: الزوج `XAUUSD/M5` ثابت في الكود وليس مقروءاً من البيانات (لأن العمودين غير موجودين). هذا مقبول هنا لأن الهوية تُعاد إنتاجها، لكن أي Dataset مستقبلي برمز/فريم آخر يحتاج توسيع `KNOWN_IDS` يدوياً.

## 2) هل `_validate_shape` صحيح؟ — صحيح في معظمه، مع فجوة تحقق واحدة مهمة

**الأجزاء السليمة:**

| الفحص | الموضع | التوافق |
|---|---|---|
| تغطية `train/val/test` ورفض تقسيمات إضافية | `patches/qalam_migration.patch:78-87` | يطابق `dataset_gate.py:426-444` |
| ترتيب الأزمنة الصارم بين التقسيمات | `:88-90` | يطابق `migrations/p0_dataset_registry.sql:65-73` (`ck_time_order`) و`dataset_gate.py:416-424` |
| مجموع الصفوف = عدد التقسيمات | `:91-92` | يطابق `dataset_gate.py:452-456` |
| ثبات `feature_schema_hash`/`schema_version`/`data_source` داخل Dataset واحد | `:93-109` | البناء يخزّنها لكل صف (`scripts/build_training_dataset.py:262-267,379`)؛ منطق `DISTINCT` + `COUNT(DISTINCT)=1` سليم (لا حالة مخادعة عند ثبات كل عمود) |

**F1 (متوسط، غير مانع): فحص أعمدة الميزات أضعف من عقد البوابة.**
`patches/qalam_migration.patch:110-113` يكتفي بـ `len(fcols) >= 40`، بينما البوابة تشترط **تطابقاً تاماً** بين مجموعة الأعمدة الفعلية و`build_names`: `services/nexus_ml/dataset_gate.py:395-401` (`f_physical != set(build_names)`). بما أن الجدول الفيزيائي واحد، فإن وجود Dataset الـ43 يضيف أعمدة `f_eco_*`، فتصبح المجموعة الفيزيائية 43 لصف الـ40 أيضاً؛ أي أن الصف `ds_d6e2b85575af7f37a90bf22e` الذي سيُصدره البATCH **سيُرفض لاحقاً عند الاعتماد** بمجال `feature_columns`. البATCH لا يفسد الأرشيف ولا يُنفّذ INSERT على قاعدة حية، لكنه يُصدر صفاً غير قابل للاستخدام في البوابة. التوصية: استبدال شرط الطول بمقارنة مجموعة دقيقة لكل Dataset (أو توثيق ارتباطه بإصلاح `feature_columns` في البوابة/فصل الجداول).

**F2 (منخفض، غير مانع): القيم NULL في الزمن.**
`:88-90` يقارن `datetime` directly؛ إذا كانت كل زمنيات Dataset أو أحد تقسيماتها NULL فإن `row` يحوي `None` ويحدث `TypeError` بدل `SystemExit`. النتيجة تظل fail-closed (لا إخراج SQL)، لكن رسالة الفشل غير مهنية. يُنصح بفحص `any(v is None for v in row)` قبل المقارنة.

**F3 (منخفض، متسق مع البوابة): لا يتحقق من نسب 70/15/15 فعلياً؛ البوابة نفسها لا تتحقق منها (`dataset_gate.py` لا يفحص النسب، فقط المجموع). لا خلاف وظيفي هنا.**

## 3) هل `_verify_sql` صحيح؟ — نعم

| البند | الدليل (path:line) |
|---|---|
| تنفيذ داخل الذاكرة فقط، بلا لمس قاعدة حية | `patches/qalam_migration.patch:121`, `:129` (`duckdb.connect(":memory:")` + `close()`) |
| قراءة DDL المعياري من المشروع | `:120` → `migrations/p0_dataset_registry.sql:6-90` |
| تنفيذ كل الـINSERTs دفعة واحدة | `:124`؛ DuckDB ≥ 1.1 (`requirements.txt`) ينفّذ عبارات متعددة ويدعم `CHECK` و`PRIMARY KEY`، لذا تُختبر القيود فعلياً: `p0_dataset_registry.sql:49-89`, `:8` |
| فحص النتيجة | `:125-127` يتوقع عدد الصفوف = `len(KNOWN_IDS)`=2؛ يكشف أي فشل صامت أو تكرار(dataset_id) أو خرق `NOT NULL`/`CHECK` |
| DDL نفسه آمن | `p0_dataset_registry.sql:6,92-97` = `CREATE TABLE/INDEX IF NOT EXISTS` فقط؛ لا `CREATE/ALTER/DROP/UPDATE/DELETE` على `training_dataset` (`:114`) |
| الكتابة الذرية بعد النجاح فقط | `patches/qalam_migration.patch:240-244` (`.tmp` ثم `replace`)؛ أي فشل في `_verify_sql` يمنع كتابة الملف أصلاً (`:220-222`) |

**حدود مقبولة:** `_verify_sql` يتحقق من صحة SQL/القيود فقط، لا من مطابقة `content_hash` مع صفوف Dataset ولا من توافق البوابة؛ وهذا ضمن غرضه المعلن (`:117`). ملاحظة هامشية: تمرير `datetime` واعي بالمنطقة الزمنية مباشرة إلى `emit_inserts` عبر API قد يُنتج نصاً بـ `+00:00`؛ مسار CLI يطبعّه إلى UTC-naive في `:236-238`، فلا أثر على الاستخدام المعتاد.

## 4) هل إعادة حساب `dataset_id` متوافقة مع `dataset_gate.dataset_id_for`؟ — نعم، تطابق تام

- البATCH يستدعي الدالة نفسها المستوردة من البوابة (`patches/qalam_migration.patch:22-29`, `:162-171`) بكل المفاتيح العشرة التي تقرأها `services/nexus_ml/dataset_gate.py:203-217`:
  `schema_version, symbol, timeframe, feature_schema_hash, dataset_row_count, dataset_min_ts, dataset_max_ts, data_source, split_ratios_json, label_config_json`.
- `json.dumps(SPLIT_RATIOS)` تُنتج `[0.7, 0.15, 0.15]` والبوابة تعيد `json.loads` ثم `json.dumps(sort_keys=True)`؛ التحويل ذهاباً وعودةً مستقر. نفسه ينطبق على `label_config_json` (`:185` مقابل `:215` في البوابة).
- `feature_schema_hash` في `:160` مبني على نفس `symbol` المستخدم في `:164`، ومقارَن بالقيمة المخزّنة في `:100-109` — حلقة تحقق مغلقة ضد انزياح الرمز.
- التحقق المستقل المذكور في القسم 1 أعاد المعرّفين الحقيقيين حرفياً، باستخدام كائنات `datetime` (لا سلاسل) أيضاً: `str(datetime(...))` = `2025-06-29 22:00:00`، وهو ما تستخدمه البوابة في `:211-212`.
- الفرق بين توقيع البناء القديم (`scripts/build_training_dataset.py:48-57`: `n_rows/ts_min/ts_max`) وتوقيع البوابة (`dataset_row_count/dataset_min_ts/dataset_max_ts`) هو فرق أسماء فقط؛ البATCH يستخدم توقيع البوابة مباشرة، فلا انحراف.

## 5) فحوص إضافية موجزة

| الفحص | الحكم | الموضع |
|---|---|---|
| قفل المسار (حي + `data/` + `samefile`) | سليم، ولا يمنع النسخ المعزولة خارج `data/` | `patches/qalam_migration.patch:62-73` |
| `created_at` حتمي عبر `--created-at` | سليم | `:231-238`, `:201` |
| الحالة `valid` بلا اعتماد | سليم ومتسق مع `p0_dataset_registry.sql:52-58` | `:202-204` |
| `model_input_feature_names_json` = 40 دائماً | متسق مع البوابة `dataset_gate.py:403-409` | `:196-198` |

## الخلاصة التنفيذية

يُعتمد البATCH تقنياً (**APPROVE**)؛ الإصلاح الأساسي حقيقي ومُثبت، والهويات قابلة لإعادة الإنتاج بنسبة 2/2، والتحقق من SQL يعمل في الذاكرة فقط. يُرفق به عنصرا متابعة غير مانعين: (F1) تقوية فحص مجموعة أعمدة الميزات في `_validate_shape` لتطابق `dataset_gate.py:395-401`، و(F2) معالجة صريحة لحالات `timestamp = NULL` قبل مقارنة الأزمنة.
