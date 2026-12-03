# R2-4 → حَكَم — خلاصة مختصرة

**الحكم: تحسين تسجيل فقط (لا إصلاح بوابة).**

التقرير الكامل: `reports/r2_4_status_probe.md`.

## نقاط path:line الحاسمة

- إرسال `started` قبل التدريب:
  - `services/nexus_ml/main.py:332` (`TrainResponse` في `:331-335`) بعد `add_task` في `:329`؛ جسم المهمة يبدأ في `:338/345`.
  - `services/nexus_ml/traders_api.py:531` (`TrainResponse` في `:530-534`) بعد `add_task` في `:528`؛ جسم المهمة يبدأ في `:1880/1886`.
- الفحص المتزامن الصحيح قبل 200: `main.py:316-320` و`traders_api.py:513-519` → أي `DatasetIdentityError` يعطي 422 ولا يُرسَل `started`.
- الفشل بعد 200 (داخلي فقط): `main.py:354` → `:869-872` و`training.py:82-84`؛ `traders_api.py:1888` → `:1870-1873` و`base_trader.py:218-220` / `rl_lifecycle.py:395-397`.
- الابتلاع في السجل: `main.py:373-374` + `:375-379`؛ `traders_api.py:1912-1913`, `:1917-1920` + `:1921-1924`.
- غياب سطح الاستعلام: `/api/ml/retrain/status` في `main.py:453-482` (bool في `:477`؛ مفتاح Redis كُتب فقط في الحلقة المعطَّلة `:970-979`)؛ `/api/traders/status` في `traders_api.py:338-367` (بقى `_training_status` منطقياً فقط في `:362-366`)؛ اللوحة تقرأ bool فقط (`AutonomousMLPanel.tsx:220`, `models/page.tsx:62`).

## لماذا ليس إصلاح بوابة

البوابة تفحص هوية الـDataset بالكامل قبل الجدولة وترفض بـ422؛ وما يحدث بعد الـ200 هو فشل ثابت تفويض داخلي يفشل مغلقاً (fail-closed) ولا يسمح بتدريب dataset غير معتمد. القصور الوحيد هو أن العميل يرى `started` ثم علم `false` دون سبب، والاستثناء موجود في سجل الخادم فقط.

## مقترح بلا تنفيذ

`main.py:373-374` + `main.py:453-482` (سجلّة خطأ مرتبطة بـ`task_id` + حقل `last_task`)؛ `traders_api.py:1912-1920` + `:200-205`/`:362-366` (حقل `training_last_error`)؛ اختياري `traders_api.py:235-239` لـ`task_id`. إبقاء `main.py:316-320` و`traders_api.py:513-519` كما هما.

## ملاحظة مصدرية

`reports/mushakkik_round2_challenges.md:31-35` غير موجود في هذه المساحة؛ الحكم مبني على وصف المهمة والكود. لم يُشغَّل أي service/API/TestClient، ولا قاعدة حية، ولم يُعدَّل أي ملف مصدر.
