# → حَكَم — ورقة تصميم سطح حالة التدريب

**الورقة الكاملة:** `reports/training_status_design.md` (تصميم فقط — لا تنفيذ).

## الحكم

**يظل تحسين قابلية رصد/تسجيل — لا يرقّى إلى إصلاح بوابة.** البوابة تفحص قبل الـ200 (`main.py:316-320`, `traders_api.py:513-519`) وترفض بـ422؛ ما يفشل بعد الـ200 هو ثابت تفويض داخلي fail-closed، والتغيير المقترح لا ينقل فحصًا ولا يمنح تفويضًا. لا ينقلب الحكم إلا إن ثبت تدريب على dataset غير معتمد أو fallback مفتوح — وكلاهما غائب عن الأدلة.

## القرارات التصميمية

- **`_training_status`** (`traders_api.py:152`) يتحول من قيم `bool` إلى سجلات: `running`, `state` (`running|succeeded|failed`), `task_id`, `dataset_id`, `started_at`, `finished_at`, `error`. قارئ `:521` يحتاج تكييفًا ميكانيكيًا؛ `consume_authorization()` في `:1921-1924` يبقى كما هو.
- **الحقول المطلوبة للعميل (حد أدنى):** حقل استجابة واحد جديد `training_last_error` في `AllTradersStatusResponse` (`traders_api.py:200-205`) مع إبقاء `training_in_progress` (`traders_api.py:362-366`) بالدلالة نفسها؛ ربط عبر `task_id` (إضافة اختيارية إلى `TrainResponse` في `:235-239`).
- **المسار الموصى به بـpath:line:** إثراء `GET /api/traders/status` في `services/nexus_ml/traders_api.py:338-367` (تحديدًا `:362-366`) + التخزين عند `:525-526`, `:1912-1920`؛ **لا route جديد** لأن `services/nexus_api/routers/ml.py:74-77` يعيد التوجيه بالفعل إلى `/api/ml/traders/status`. البديل المخصّص (`GET /api/traders/training/status`) سُجّل لكنه ليس الأدنى. المسار الموازي: `main.py:373-374` + `:453-482` مع بوابة `ml.py:152-155` موجودة أيضًا.
- **حفظ `DatasetIdentityError` بلا إفصاح حساس:** سجلّة `TrainingErrorRecord` `{code, field (قائمة سماحية), message ثابت, task_id, dataset_id من الطلب, ts}`؛ **يُستبعد** `expected`, `actual`, `str(exc)` الخام, traceback, `registry`, الهاشات, أرقام الصفوف/التقسيمات. الأصل الكامل (`exc_info=True`) يبقى في سجل الخادم عند `main.py:374` و`traders_api.py:1913/:1918` مرتبطًا بـ`task_id`. لا كتابة Redis ولا قاعدة حية.

## بوابة الموافقة

**لا تنفيذ قبل موافقة خطية منفصلة** تحدد: الخيار (5.1 أم 5.2)، نطاق path:line، قائمة السماح/الاستبعاد، قرار `task_id`، خطة تحقق ساكن/وحدات بلا خدمات ولا قاعدة حية، والمُعتمد والتاريخ. الورقة لا تُعدّ تفويضًا ضمنيًا.

## قيود التنفيذ

بلا services / API / TestClient، بلا قاعدة حية، بلا تعديل مصدر أو إعداد أو بيانات؛ تعديلات Working Tree السابقة تُرِكت كما هي. الملفان الوحيدان المكتوبان: `reports/training_status_design.md` و`notes/status_design_to_hakam.md`.
