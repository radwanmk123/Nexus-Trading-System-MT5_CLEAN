# ورقة تصميم — أدنى سطح استعلام حالة لفشل التفويض بعد HTTP 200

**النوع:** تصميم فقط (Design Paper) — **لا تنفيذ، ولا كود داخل المشروع.**
**المصدر المرجعي:** `reports/r2_4_status_probe.md` (مسبار ساكن، 2026-11-28).
**الحكم المختصر:** تبقى المسألة **تحسين قابلية رصد/تسجيل**، ولا تترقّى إلى **إصلاح بوابة**. أي تنفيذ مشروط **بموافقة خطية منفصلة** (القسم 9).

---

## 0) القيود وسجل الكتابة

- تحليل **ساكن فقط**: قراءة ملفات المصدر؛ **لم يُشغَّل أي service / API / TestClient**، **ولم تُفتح أي قاعدة حية** (بما فيها `data/training.duckdb`)، ولم تُجرَّب بوابة `dataset_gate.py` تشغيلاً.
- **لم يُعدَّل أي ملف مصدر أو إعداد أو بيانات** داخل المشروع. تعديلات Working Tree الموجودة قبل هذه المهمة (`git status`) تُرِكت كما هي ولم يُمسّ أي منها.
- الملفان الوحيدان المكتوبان هما هذا المستند و`notes/status_design_to_hakam.md`. كل ما يلي من مقترحات **التزامات تصميمية لمرحلة لاحقة** وليست تغييرات مُطبَّقة.
- المادة المستندية المُحال إليها في المسبار (`reports/mushakkik_round2_challenges.md:31-35`) غير موجودة في هذه المساحة؛ التصميم مبني على المسبار + الكود الفعلي المُتحقَّق منه ساكنًا أدناه.

---

## 1) مشكلة التصميم

في مساري التدريب، يُرسَل `status="started"` مع HTTP 200 قبل تنفيذ المهمة الخلفية؛ ثم يفشل **ثابت التفويض الداخلي** أثناء المهمة ويُبتلع في السجل فقط. النتيجة المرئية للعميل: `started` ثم انتقال علم من `true` إلى `false` **بلا سبب**.

| المسار | إرسال 200 | ابتلاع الفشل بعد 200 | السطح الحالي |
|---|---|---|---|
| Ensemble | `services/nexus_ml/main.py:331-335` (قيمة `started` في `:332`) بعد `add_task` في `:329` | `main.py:373-374` + `finally` `:375-379` | `_training_in_progress` bool في `:120`؛ `/api/ml/retrain/status` في `:453-482` (bool في `:477`) |
| Traders (ML/DL/RL) | `services/nexus_ml/traders_api.py:530-534` (قيمة `started` في `:531`) بعد `add_task` في `:528` | `traders_api.py:1912-1915` لكل نموذج، `:1917-1920` للمسار الخارجي، `:1921-1924` لاستهلاك التفويض | `_training_status` معلَن كـ`dict[str, Any]` في `:152` لكن قيمه `bool` فقط (`:526`, `:1915`, `:1919-1920`)؛ `/api/traders/status` في `:338-367` (خريطة bool في `:362-366`) |

نقاط رفع `DatasetIdentityError` بعد 200 (داخلية، fail-closed): `main.py:858-873` (رفع في `:869-872`)، `dataset_gate.py:136-156` (`assert_training_authorized`)، `traders_api.py:1854-1875` (رفع في `:1870-1873`)، `traders/base_trader.py:218-220`، `traders/rl_lifecycle.py:395-397`، والدوال المحمية بـ`@guard` (`dataset_gate.py:159-168`).

الفحص المتزامن الصحيح قبل الـ200 يبقى كما هو: `main.py:316-320` و`traders_api.py:513-519` (أي رفض هوية يُعطي 422 قبل أي جدولة). **هذا التصميم لا يملكه ولا ينقله.**

---

## 2) الهدف وحدوده

**الهدف:** تمكين العميل من التمييز، بعد رد 200، بين «انتهى التدريب بنجاح» و«انتهى برفض تفويض داخلي»، مع ربط هذا الفشل بالرد عبر `task_id`.

**ضمن النطاق:** شكل الحالة الداخلية، حقل استجابة واحد جديد، قواعد تحويل `DatasetIdentityError` إلى سجلّة آمنة، ومواضع path:line المقترحة.

**خارج النطاق:** تغيير منطق البوابة، نقل الفحص إلى ما بعد `add_task`، السماح بأي fallback، تعديل 422 الحالي، تعديل واجهة اللوحة الآن، الكتابة إلى Redis، أو أي تنفيذ.

---

## 3) شكل `_training_status` المطلوب (التصميم الداخلي)

المقترح: يصبح `_training_status` في `services/nexus_ml/traders_api.py:152` خريطة `dict[str, TrainingTaskState]` بدل `dict[str, Any]` بقيم `bool`. كل مفتاح هو `model_type` (`ml`/`dl`/`rl`).

| الحقل | النوع | إلزامي | المصدر | الغرض | حكم الإفصاح للعميل |
|---|---|---|---|---|---|
| `running` | `bool` | نعم | مشتق من لحظة البدء/الانتهاء | يحفظ دلالة القيمة المنطقية الحالية | يُعرض في `training_in_progress` كما هو (مشتق، لا يُمرَّر الخام) |
| `state` | `"running" \| "succeeded" \| "failed"` | نعم | انتقالات المهمة | يميّز النهاية الناجحة من الفاشلة — وهو ما يعجز عنه العلم وحده | يُشتق منه حقل الاستجابة الجديد فقط |
| `task_id` | `str` | نعم | معرّف مولَّد عند القبول (نظير `main.py:326`) | ربط الرد 200 بالفشل اللاحق | مسموح (معرّف عشوائي غير حساس، وموجود أصلاً في `main.py:77/:334`) |
| `dataset_id` | `str \| None` | نعم | `req.dataset_id` (`traders_api.py:232`) | سياق الفشل دون فتح السجل | مسموح: العميل أرسله بنفسه؛ **لا** يُقرأ من الـregistry |
| `started_at` | `str` (UTC ISO-8601) | نعم | لحظة ضبط `True` عند `:526` | طابع زمني للبداية | اختياري للعرض؛ لا يُضاف إلى الاستجابة في النسخة الدنيا |
| `finished_at` | `str \| None` | نعم | `finally` في `:1915`/`:1919-1920` | طابع زمني للنهاية | اختياري للعرض؛ لا يُضاف في النسخة الدنيا |
| `error` | `TrainingErrorRecord \| None` | نعم ( `null` عند النجاح) | قسم 4 | يحفظ سبب الفشل بعد 200 | يُعرض **بشكل مُطهَّر فقط** عبر حقل واحد جديد (قسم 5) |

**قواعد انتقال مُلزمة للتصميم (لا تُنفَّذ الآن):**

1. عند القبول `traders_api.py:525-526`: إنشاء السجل بـ`running=True`, `state="running"`, `task_id`, `dataset_id`, `started_at`, `error=None`.
2. عند نجاح نموذج `traders_api.py:1910-1915`: `running=False`, `state="succeeded"`, `finished_at`، و`error` يبقى `null`.
3. عند فشل نموذج `traders_api.py:1912-1915`: `running=False`, `state="failed"`, `finished_at`, `error=<سجلّة مُطهَّرة>`.
4. عند فشل المسار الخارجي `traders_api.py:1917-1920` (يشمل `DatasetIdentityError` من `:1870-1873`): تعميم نفس `task_id` و`error` على كل `model_types` المطلوبة؛ لا يُترك أي نموذج على `running=True`.
5. **`consume_authorization()` في `:1921-1924` يبقى في `finally` وبنفس الترتيب**; لا يُستبدل التفويض بحالة الحالة، ولا يُعاد استخدامه.
6. قارئ داخلي حرج: `traders_api.py:521` يقرأ `_training_status.get(t, False)`؛ بعد تحويل القيم إلى سجلات يجب أن يصبح `.get(t, {}).get("running", False)` وإلا ظهرت كل النماذج «قيد التدريب» خطأً. هذا **تعديل ميكانيكي مطلوب** ضمن أي موافقة لاحقة.

**لماذا لا يكفي حقل `error` نصي خام؟** لأن `str(exc)` في `DatasetIdentityError` يتضمن `expected`/`actual` صراحةً (`dataset_gate.py:68-71`)، وقد يحمل قيمًا من سجل الـdataset (صفوف، هاشات، حدود تقسيم، معرّفات). النص الخام غير آمن للإفصاح.

---

## 4) تحويل `DatasetIdentityError` إلى سجلّة آمنة (`TrainingErrorRecord`)

### 4.1 الحقول المسموح بها في سجلّة العميل

| الحقل | النوع | القاعدة |
|---|---|---|
| `code` | `str` من تعداد ثابت | `AUTH_BUNDLE_MISSING` / `AUTH_DATASET_MISMATCH` / `AUTH_ROWS_MISMATCH` / `AUTH_INTERNAL_ONLY` / `DATASET_IDENTITY_REJECTED` (الأخير محجوز لرفض ما قبل 422 ولا يُخزَّن بعد 200) |
| `field` | `str` من **قائمة سماحية** فقط | `training_authorization`, `training_authorization.dataset_id`, `training_authorization.rows`, `authorization` — كلها ثوابت كود في `dataset_gate.py:123-125` و`:143-156`، لا قيم مستخدم |
| `message` | `str` ثابت لكل `code` | جملة تشغيلية عامة (مثال: `Training authorization was unavailable; no model was fitted.`) — **بدون** `expected`/`actual` |
| `task_id` | `str` | نفس معرّف الرد 200، للربط فقط |
| `dataset_id` | `str \| None` | نسخة من معرّف الطلب الذي أرسله العميل؛ لا تُقرأ من `reg` |
| `ts` | `str` (UTC ISO-8601) | وقت تسجيل الفشل |

**قاعدة ذهبية:** كل قيمة تُعرض للعميل إما ثابت كود، أو معرّف أرسله العميل أصلاً، أو طابع زمني. أي قيمة قادمة من سجل `dataset_registry` تُستبعد.

### 4.2 الخريطة المقترحة من `field` إلى `code` (داخل الخادم فقط)

| `DatasetIdentityError.field` | الموقع | `code` |
|---|---|---|
| `training_authorization` (`actual="none"`) | `dataset_gate.py:143-146`, `main.py:869-872`, `traders_api.py:1870-1873` | `AUTH_BUNDLE_MISSING` |
| `training_authorization.dataset_id` | `dataset_gate.py:148-151` | `AUTH_DATASET_MISMATCH` |
| `training_authorization.rows` | `dataset_gate.py:153-156` | `AUTH_ROWS_MISMATCH` |
| `authorization` (استدعاء عام) | `dataset_gate.py:120-126` | `AUTH_INTERNAL_ONLY` |
| أي حقل آخر من بوابة الهوية | `dataset_gate.py:269-507` | `DATASET_IDENTITY_REJECTED` — يصل أصلاً كـ422 قبل 200، ولا يُخزَّن في `_training_status`؛ يُسجَّل في الخادم فقط |

أي `field` خارج القائمة السماحية يُستبدل بـ`code="AUTH_UNSPECIFIED"` و`field="training_authorization"`؛ **لا يُمرَّر نص `field` غير المعروف أبدًا**.

### 4.3 ما يُحفظ ولا يُعرض (قائمة الاستبعاد)

| مُستبعد من استجابة الحالة | السبب | مرجع المصدر |
|---|---|---|
| `exc.expected` / `exc.actual` | قد يحملان هاشات، صفوفًا، حدود تقسيم، أسماء ميزات، أو معرّفات سجل | `dataset_gate.py:62-71`, `:317-456` |
| `str(exc)` الخام | يتضمن الاثنين أعلاه حرفيًا | `dataset_gate.py:68-71` |
| `exc_info` / traceback | مسارات ملفات وتفاصيل بيئة داخلية | `main.py:374`, `traders_api.py:1913`, `:1918` |
| `bundle.registry` / أي مفتاح من `dataset_registry` | كشف تفاصيل اعتماد/سجل لا يحتاجها العميل | `dataset_gate.py:78-92`, `:309`, `:503` |
| `content_hash`, `feature_schema_hash`, `label_config_hash` | بصمة بيانات داخلية | `dataset_gate.py:379-384`, `:356-377` |
| أرقام الصفوف والتقسيمات، `db_path` | تفاصيل بنية داخلية | `dataset_gate.py:253-262`, `:386-456` |
| `symbols` / `timeframes` من الطلب | ليسا لازمين للربط؛ `dataset_id` + `task_id` كافيان (مبدأ الأدنى) | `traders_api.py:228-230` |

### 4.4 أين يُحفظ الأصل (دون كشفه)

- **السجل الخادمي فقط:** في `main.py:373-374` و`traders_api.py:1912-1913` / `:1917-1918` يُبقى `exc_info=True` مع إضافة `task_id` و`dataset_id` و`code` كحقول structured؛ هذا هو مكان `str(exc)` الكامل.
- **حالة العملية:** سجلّة `TrainingErrorRecord` مُطهَّرة فقط داخل `_training_status` (`traders_api.py:152`).
- **الاستجابة/البوابة:** نفس السجلّة المُطهَّرة فقط. لا نسخة خام في memory ولا في Redis.
- **لا كتابة Redis في هذه النسخة:** مفتاح `nexus:ml:last_retrain_result` كاتبه الوحيد اليوم هو الحلقة المُعطَّلة `main.py:970-979`؛ إدخال كتابة جديدة عليه **يخرج من الأدنى** ويحتاج موافقة منفصلة (ملاحظة: `/api/ml/retrain/status` يعتمد على Redis في `:456-457`، وإذا أُضيف `last_task` فهنا options: إما نفس المفتاح المُطهَّر أو سجل في الذاكرة — يُحسم عند الموافقة).

---

## 5) مسار endpoint المقترح بـpath:line

### 5.1 الخيار الموصى به (أدنى سطح: صفر مسار جديد)

إثراء **`GET /api/traders/status`** الموجود أصلاً بحقل واحد، لأن البوابة تعيد توجيهه بالفعل:

| # | path:line | التغيير التصميمي (لم يُنفَّذ) |
|---|---|---|
| 1 | `services/nexus_ml/traders_api.py:152` | تحويل `_training_status` إلى `dict[str, TrainingTaskState]` (قسم 3) |
| 2 | `services/nexus_ml/traders_api.py:525-526` | إنشاء السجل عند القبول مع `task_id` |
| 3 | `services/nexus_ml/traders_api.py:521` | تكييف قراءة `.get(t, False)` إلى `.get(...,"running")` |
| 4 | `services/nexus_ml/traders_api.py:1912-1915` و`:1917-1920` | كتابة `state`/`finished_at`/`error` المُطهَّرة بدل `False` فقط |
| 5 | `services/nexus_ml/traders_api.py:1921-1924` | **إبقاء** `consume_authorization()` في `finally` دون تغيير |
| 6 | `services/nexus_ml/traders_api.py:200-205` | إضافة حقل استجابة واحد: `training_last_error: dict[str, TrainingErrorRecord \| None]` |
| 7 | `services/nexus_ml/traders_api.py:338-367` (تحديدًا `:362-366`) | اشتقاق `training_in_progress` من `record["running"]` (مفتاحه ودلالته لا يتغيران) وملء `training_last_error` من `record["error"]` |
| 8 | `services/nexus_api/routers/ml.py:74-77` | **لا تغيير**: `GET /api/ml/traders/status` يعيد التوجيه إلى `/api/traders/status` بالفعل |
| 9 | `services/nexus_ml/traders_api.py:235-239` + `:530-534` | اختياري موصى به للربط: إضافة `task_id` إلى `TrainResponse` (النظير `main.py:77/:334`) |
| 10 | `dashboard/src/components/windows/AutonomousMLPanel.tsx:220` و`dashboard/src/app/dashboard/models/page.tsx:62` | **لا تنفيذ الآن**؛ قراءة الحقل الجديد اختيارية لاحقًا، ومفتاح `training_in_progress` يبقى متوافقًا |

**لماذا هذا هو الأدنى:** لا يُضاف أي route جديد في الخدمة ولا في البوابة؛ العميل الذي يستعلم عبر `/api/ml/traders/status` يرى الفشل فورًا؛ بيانات الاستجابة لا تتوسع إلا بحقل واحد قابل للـ`null`.

### 5.2 بديل غير مختار (يُذكر فقط لتسجيل القرار)

مسار مخصّص `GET /api/traders/training/status` يُضاف بعد `traders_api.py:367` (قبل `:370`) مع proxy في `services/nexus_api/routers/ml.py` بعد `:77` → `/api/ml/traders/training/status`. ميزته تجنّب حزمة `/status` الثقيلة (`_fetch_real_trades` + `_live_payload` في `:344-361`)؛ عيبه أنه يضيف مسارين جديدين، أي أنه **ليس الأدنى**. لا يُعتمد إلا لو قرّر المُعتمد أن فصل حالة التدريب عن بيانات التداول المباشرة شرط إفصاحي.

### 5.3 المسار الموازي لتدريب Ensemble (نفس المبدأ، اختياري)

| path:line | التغيير التصميمي |
|---|---|
| `services/nexus_ml/main.py:120`, `:327`, `:379` | مصدر الحالة bool → سجل مهمة بنفس حقول قسم 3 (`task_id` موجود أصلاً في `:326`) |
| `services/nexus_ml/main.py:373-374` | التقاط `DatasetIdentityError` وتحويله إلى `TrainingErrorRecord`؛ **إبقاء `exc_info=True`** للسجل الخادمي |
| `services/nexus_ml/main.py:453-482` (تحديدًا `:472-482`) | إضافة `last_task` بنفس السجلّة المُطهَّرة (حقل واحد إضافي) |
| `services/nexus_api/routers/ml.py:152-155` | لا تغيير: `GET /api/ml/retrain/status` معاد توجيهه بالفعل |

---

## 6) دورة الحالة المرئية للعميل (السلوك المستهدف بعد الموافقة)

```
POST .../train  → 200 {status:"started", task_id:T}     [لا تغيير في 422 قبل 200]
        │  _training_status[m] = {state:"running", error:null}
        ▼
GET /api/ml/traders/status
   نجاح  → training_in_progress[m]=false, training_last_error[m]=null
   فشل   → training_in_progress[m]=false, training_last_error[m]={code, field, message,
                                                                task_id:T, dataset_id, ts}
        │  السجل الخادمي وحده يحتفظ بـ str(exc) + exc_info + task_id:T
        ▼
consume_authorization() في finally  → لا إعادة استخدام للتفويض
```

العميل لا يحتاج إلى معرفة `expected`/`actual` ليُقرّر إعادة المحاولة أو إبلاغ المستخدم؛ `code` + `message` + `task_id` تكفي، و`task_id` يسمح بربط سجل الخادم بالشكوى.

---

## 7) الحكم: هل يرقّي هذا تحسين التسجيل إلى إصلاح بوابة؟

**لا — الحكم يبقى: تحسين قابلية رصد/تسجيل، وليس إصلاح بوابة.**

| وجه الحكم | الدليل |
|---|---|
| البوابة تعمل في مسار الطلب المتزامن قبل الجدولة | `main.py:316-320`، `traders_api.py:513-519`؛ كل رفض هوية = 422 |
| ما يفشل بعد 200 هو ثابت تفويض داخلي لا تحقق هوية dataset | `dataset_gate.py:143-156`، `main.py:869-872`، `traders_api.py:1870-1873` |
| النظام يفشل مغلقًا (fail-closed) | لا `_authorize` إلا في `dataset_gate.py:506`؛ `consume_authorization()` في `main.py:378` و`traders_api.py:1924` |
| لا يوجد fallback أو مسار بيانات بديل | `main.py:861-873`، `traders_api.py:1858-1875`؛ المسارات المعطَّلة ترفع `DatasetDisabledError` |
| التغيير المقترح لا يمس أيًا مما سبق | يضيف حقل حالة + سجلّة مُطهَّرة فقط؛ لا ينقل فحصًا، لا يمنح تفويضًا، لا يغيّر 422 |

**الشرط الوحيد الذي يقلب الحكم:** إذا ثبت بدليل تشغيلي أن مسار ما بعد 200 درّب فعليًا على dataset غير معتمد، أو أن فحص الهوية نُقل بعد `add_task`، أو وُجد fallback مفتوح — حينها فقط يصبح إصلاح بوابة. **لا شيء من ذلك موجود في الأدلة الساكنة الحالية.**

لذلك: إظهار السبب للعميل هو **تغيير واجهة اختياري (إثراء حقل حالة)**، حتى لو اعتُبر متطلبًا تعاقديًا؛ لا يحوّل التصنيف إلى "إصلاح بوابة" ولا يبرّر تعديل بوابة الهوية.

---

## 8) ما لا يجوز ضمن هذا التصميم

- نقل/إلغاء الفحص المتزامن في `main.py:316-320` أو `traders_api.py:513-519`.
- جعل فشل التفويض نجاحًا، أو إعادة المحاولة تلقائيًا داخل المهمة الخلفية.
- إرسال `expected`/`actual` أو traceback أو مفاتيح `registry` إلى أي عميل أو سجل حالة عام.
- إضافة كتابة إلى `data/training.duckdb` أو أي قاعدة/Redis من أجل "الحالة".
- تغيير `training_in_progress` إلى بنية أخرى يقرأها العميل الحالي (`AutonomousMLPanel.tsx:220`, `models/page.tsx:62`).

---

## 9) بوابة الموافقة الخطية (إلزامية قبل أي تطبيق)

> **لا يُنفَّذ أي بند من الأقسام 3–6 دون موافقة خطية منفصلة صريحة.** هذه الورقة لا تُعدّ تفويضًا بالتنفيذ، ولا "موافقة ضمنية"، ولا إذنًا بتشغيل خدمات أو فتح قاعدة حية.

يجب أن تحدّد الموافقة الخطية، قبل التنفيذ، ما يلي على الأقل:

1. **النطاق المُعتمد:** الخيار 5.1 أو الخيار 5.2، وهل يُشمل المسار الموازي 5.3؛ مع تثبيت قائمة path:line النهائية.
2. **قائمة السماح للإفصاح:** اعتماد حقول `TrainingErrorRecord` (قسم 4.1) وقائمة الاستبعاد (قسم 4.3) كما هي، أو تعديلها كتابةً.
3. **الربط:** قرار إضافة `task_id` إلى `TrainResponse` في `traders_api.py:235-239`، ومصدر `last_task` في `main.py:453-482` (ذاكرة أم Redis مُطهَّر).
4. **خطة تحقق بلا مخاطر:** فحص ساكن + اختبارات وحدة بمعزلات/معطيات وهمية فقط؛ **لا TestClient ضد خدمة حية، لا قاعدة حية، لا إعادة تشغيل خدمات**.
5. **التوقيع والمالك:** اسم المُعتمد وتاريخ الموافقة، مع تسجيل رقم المراجعة/الـcommit الذي طُبّق عليه التصميم.

إلى حين صدور تلك الموافقة: **الحالة الراهنة تُبقى كما هي**، والفشل بعد 200 يظل مرئيًا في سجل الخادم فقط.

---

## 10) سجل تنفيذ هذه الورقة

- لم يُشغَّل أي service / API / TestClient.
- لم تُفتح أي قاعدة حية؛ `dataset_gate.py` وُثّق ساكنًا فقط.
- لم يُعدّل أي ملف مصدر/إعداد/بيانات؛ لم تُنفَّذ أي من المقترحات أعلاه.
- الملفات المكتوبة: `reports/training_status_design.md` و`notes/status_design_to_hakam.md`.
