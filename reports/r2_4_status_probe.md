# R2-4 — مسبار حالة التدريب بعد HTTP 200

## نطاق التحقق والقيود

- تحليل **ساكن فقط**: قراءة ملفات المصدر، بلا تشغيل أي خدمة أو API أو `TestClient`، بلا اتصال بقاعدة حية، وبلا أي تعديل على ملفات المصدر/الإعدادات/البيانات.
- الملف المُحال إليه `reports/mushakkik_round2_challenges.md:31-35` **غير موجود** في هذه المساحة (لا يوجد مجلد `reports` قبل إنشاء هذا التقرير، ولا أي ملف يحمل `mushakkik` في الاسم). الحكم أدناه مبني على وصف المهمة + الكود الفعلي الموجود في `services/nexus_ml/`.
- الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/r2_4_to_hakam.md`.

---

## 1) لحظة إرسال `status="started"` قبل بدء مهمة التدريب

| المسار | جدولة المهمة | لحظة إرسال `started` | بدء تنفيذ المهمة فعلياً |
|---|---|---|---|
| `services/nexus_ml/main.py:306-335` (`POST /api/ml/train`) | `background_tasks.add_task(_run_training, req, task_id)` — `main.py:329` (سبقه تعيين `_training_in_progress = True` في `main.py:327` وتوليد `task_id` في `main.py:325-326`) | `TrainResponse(status="started", ...)` — **`main.py:331-335`، قيمة `started` في `main.py:332`** | جسم `_run_training` في `main.py:338`، أول سطر تنفيذي `main.py:345-346`. مهام BackgroundTasks في Starlette تُنفَّذ بعد إرسال الرد، لذلك HTTP 200 يسبق التدريب. |
| `services/nexus_ml/traders_api.py:505-534` (`POST /api/traders/train`) | `background_tasks.add_task(_run_training, active, req.symbols, req.timeframes)` — `traders_api.py:528` (سبقه `_training_status[model_type] = True` في `traders_api.py:525-526`) | `TrainResponse(status="started", ...)` — **`traders_api.py:530-534`، قيمة `started` في `traders_api.py:531`** | جسم `_run_training` في `traders_api.py:1880-1884`، أول سطر تنفيذي `traders_api.py:1886-1888`. نفس دلالة الرد قبل التنفيذ. |

النتيجة: في كلا المسارين تُرسَل حالة `started` مع HTTP 200 قبل أن تبدأ مهمة التدريب، وهذا سلوك متعمّد لنمط BackgroundTasks، وليس خطأً في ذاته.

---

## 2) متى يظهر `DatasetIdentityError`، وهل يمكن أن يظهر بعد الـ200؟

### أ) قبل الـ200 (مرئي للعميل)

- `services/nexus_ml/main.py:310-320`: حلقة `require_approved_dataset(...)` لكل رمز، وأي `DatasetIdentityError` يُحوَّل إلى `HTTPException(422, detail=str(exc))` في `main.py:319-320`. لا تُجدول أي مهمة ولا يُرسَل `started` عند الفشل.
- `services/nexus_ml/traders_api.py:508-519`: نفس الفحص المتزامن لكل (symbol, timeframe)، مع 422 في `traders_api.py:518-519`.
- بوابة التحقق نفسها في `services/nexus_ml/dataset_gate.py:269-507` تفحص الهوية بالكامل (status/approval/symbol/timeframe/hashes/rows/splits/content) قبل منح التفويض `_authorize(bundle)` في `dataset_gate.py:499-506`.

إذن كل أسباب رفض هوية الـDataset تُرى كـ422 قبل الـ200، وليست موضع الاعتراض.

### ب) بعد الـ200 (غير مرئي للعميل)

المسار الوحيد المتبقي هو فشل **ثابت التفويض الداخلي** أثناء المهمة الخلفية:

- `main.py:354` → `_fetch_training_data` في `main.py:858-873`: `get_authorized_bundle()` في `main.py:867`، ورفع `DatasetIdentityError` عند غياب الحزمة في `main.py:869-872`. كذلك نقطة العنق الثانية `services/nexus_ml/training.py:82-84` (`assert_training_authorized()`) والدوال المحمية بـ`@guard`: `models/xgboost_direction.py:63`, `models/lightgbm_regime.py:84`, `models/isolation_anomaly.py:59`, `models/random_forest_features.py:48`, `models/lstm_sequence.py:99`, `models/hmm_regime.py:147-149`.
- `traders_api.py:1888` → `_fetch_training_data` في `traders_api.py:1854-1875`: رفع عند غياب التفويض في `traders_api.py:1868-1873`. كذلك `traders/base_trader.py:216-224` (`assert_training_authorized()` في `218-220`) و`traders/rl_lifecycle.py:395-397` والدوال المحمية أعلاه.
- المسارات البديلة المُعطَّلة (لا تصل إلى التدريب): `main.py:876-887` (إيقاف في `887`)، `traders_api.py:1450-1476` (إيقاف في `1460`)، `traders_api.py:2121-2123`، `2324-2326`، `2653-2655`.

هذا الفشل **يُبتلع** بالكامل في السجل:

- `main.py:373-374`: `except Exception: logger.error("[%s] Training failed", task_id, exc_info=True)`، ثم `finally` في `main.py:375-379` يستهلك التفويض ويعيد `_training_in_progress = False`.
- `traders_api.py:1912-1913` لكل نموذج، و`traders_api.py:1917-1918` للمسار الخارجي، مع إعادة الضغط إلى `False` في `traders_api.py:1915` و`1919-1920`، واستهلاك التفويض في `traders_api.py:1921-1924`.

---

## 3) أسطح الاستعلام عن الحالة / تحديث `_training_status`

### `services/nexus_ml/main.py`

- الحالة `_training_in_progress` (:120) مجرد `bool`: يُضبط في `:327`، ويُعاد في `:379`؛ يُقرأ في `:322` و`:476-477`.
- `/api/ml/retrain/status` في `main.py:453-482` يعرض `training_in_progress` (:477) و`last_retrain_result` (:466-467, :479) من مفتاح Redis `nexus:ml:last_retrain_result`. الكاتب الوحيد لهذا المفتاح هو `main.py:970-979` داخل `_auto_retrain_loop` **المُعطَّل** في `main.py:887` — أي أن المفتاح لا يُحدَّث عند فشل تدريب عبر `/api/ml/train`.
- `task_id` يظهر في الرد (:334) وفي السجل فقط (:346, :366, :371, :374)؛ لا يوجد endpoint للاستعلام به.
- `/api/ml/models/status` (`main.py:385-402`) و`/api/ml/ensemble/lstm` (:405-436) و`/api/ml/ensemble/sentiment` (:439-450) تعرض حالة النماذج لا حالة المهمة.

### `services/nexus_ml/traders_api.py`

- `_training_status` مُعلَن في `:152` كـ`dict[str, Any]` لكن قيمه `bool` فقط: `True` في `:526`، و`False` في `:1915` و`:1919-1920`. لا يُخزَّن أي `error` أو `dataset_id` أو `task_id` أو طابع زمني.
- `/api/traders/status` في `:338-367` يعرض `training_in_progress` كخريطة قيم منطقية في `:362-366` عبر المخطط `AllTradersStatusResponse` (:200-205). لا حقل خطأ.
- `TrainResponse` في `:235-239` لا يحمل `task_id` أصلاً.
- الواجهة تقرأ القيمة المنطقية فقط: `dashboard/src/components/windows/AutonomousMLPanel.tsx:220` و`dashboard/src/app/dashboard/models/page.tsx:62`.

**الخلاصة:** لا يوجد أي سطح استعلام أو تحديث لـ`_training_status` يجعل `DatasetIdentityError` بعد الـ200 مرئياً للعميل. العميل يرى `started` ثم انتقال العلم من `true` إلى `false` دون سبب. الاستثناء الباطني موجود في سجل الخادم فقط (`exc_info=True`)، وليس في الاستجابة ولا في Redis ولا في أي حقل حالة.

---

## 4) الحكم

**تحسين تسجيل فقط — لا إصلاح بوابة مطلوب.**

التبرير:

1. بوابة الهوية تعمل في **مسار الطلب المتزامن** قبل الجدولة (`main.py:316-320`, `traders_api.py:513-519`)؛ كل رفض هوية dataset يصل للعميل كـ422 مع `detail`. لا يوجد تجاوز تفويض أو تدريب على dataset غير معتمد.
2. الفشل بعد الـ200 ليس فشل تحقق من هوية الـDataset، بل فشل **ثابت تفويض داخلي** (ContextVar مفقود/عدم تطابق) تُطبّقه نقاط العنق في `training.py:82-84` و`base_trader.py:218-220` — أي أن النظام يفشل مغلقاً (fail-closed).
3. ما ينقص هو **القابلية للرصد**: رسالة `started` تليها حالة `false` بلا تفسير، والاستثناء يُسجَّل فقط. هذا تحسين تسجيل/حالة (observability)، وليس خللاً في بوابة Dataset.
4. إن اعتُبر إظهار سبب الفشل للعميل متطلباً تعاقدياً، فهو تغيير واجهة اختياري (إثراء حقل الحالة) وليس إصلاحاً أمنياً أو بوابياً.

---

## 5) مقترح path:line بلا تنفيذ

1. `services/nexus_ml/main.py:373-374` — في `except Exception`، سجّل سجلّة خطأ منظّمة مرتبطة بـ`task_id` (النوع، `str(exc)`، `exc.field` إن وُجد، `dataset_id` إن وُجد) بدلاً من الاعتماد على النص الحر وحده، مع إبقاء `exc_info=True`.
2. `services/nexus_ml/main.py:453-482` — أضف حقل `last_task` إلى استجابة `/api/ml/retrain/status` ليقرأ السجلّة أعلاه؛ بهذا يصبح فشل ما بعد الـ200 مرئياً دون تغيير الـ422 الحالي.
3. `services/nexus_ml/main.py:466-479` — اختياري: اكتب `nexus:ml:last_retrain_result` بحالة `failed` من مسار الـtrain اليدوي أيضاً (الكاتب الحالي الوحيد في `:970-979` داخل حلقة مُعطَّلة).
4. `services/nexus_ml/traders_api.py:1912-1915` و`services/nexus_ml/traders_api.py:1917-1920` — خزّن سجلّة خطأ منظّمة لكل `model_type` في متغير حالة جديد بدل الاكتفاء بـ`_training_status[mt] = False`.
5. `services/nexus_ml/traders_api.py:200-205` و`services/nexus_ml/traders_api.py:362-366` — أضف حقل `training_last_error` إلى `AllTradersStatusResponse` وإلى `/api/traders/status` لعرض السجلّة؛ واجهة اللوحة في `AutonomousMLPanel.tsx:220` و`models/page.tsx:62` تحتاج قراءة الحقل الجديد فقط (لا تنفيذ هنا).
6. `services/nexus_ml/traders_api.py:235-239` — اختياري: أضف `task_id` إلى `TrainResponse` لربط الرد بالسجلّ؛ النظير موجود في `main.py:77` و`:334`.
7. **عدم التغيير**: موضع الفحص المتزامن في `main.py:316-320` و`traders_api.py:513-519` صحيح ويجب إبقاؤه قبل `add_task`/`started`.

---

## 6) سجل التنفيذ

- لم يُشغَّل أي service / API / TestClient.
- لم تُفتح أي قاعدة بيانات حية؛ التحقق من `dataset_gate.py` ساكن بحت.
- لم تُنفَّذ أي من المقترحات في القسم 5؛ لم يُعدّل أي ملف مصدر.
