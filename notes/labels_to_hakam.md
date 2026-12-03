# إلى حاكَم — تسليم فحص التسميات (A7/A12)

**المرفوع:** `reports/label_config_consistency.md`
**المنهج:** ساكن بالكامل — قراءة ملفات فقط. لا تدريب، لا قاعدة حية، لا استدعاء خدمات، لا تعديل كود/إعداد. لم يُنشأ سوى التقرير وهذه المذكرة.

## الحكم

**منحرف** (البنية والقيم الرقمية متطابقة، لكن الدلالة والتشغيل الافتراضي والعمود المادي منحرفة).

## أهم الانحرافات الخمسة (path:line)

1. **`cost=0.30` معلَن وغير مُطبَّق.** الساكن: `migrations/p0_registry_migration.py:35`. المسار المُفعّل `future1` في `scripts/build_training_dataset.py:144-150` يستخدم `future_label` من `shared/label_contract.py:36-38` بلا تكلفة؛ الحيّ كذلك: `services/nexus_ml/main.py:606-608`. الافتراض المباشر مختلف أيضاً: `scripts/build_training_dataset.py:84` و`services/nexus_ml/labels.py:30` = 0.0 مقابل CLI `:359` = 0.30.
2. **`with_economic` في CFG43 = True** (`migrations/p0_registry_migration.py:37`) بينما افتراض CLI = False (`scripts/build_training_dataset.py:361`)؛ `ds_2873…` لا تتحقق إلا بـ`--with-economic`. تسجيل بناء افتراضي باسم CFG43 يفشل عند `migrations/p0_registry_migration.py:100-104`.
3. **عمود `horizon_bars` مُثبَّت على 1** في `scripts/build_training_dataset.py:322` بغض النظر عن `--horizon` (`:355-356`, `:363`)؛ البوابة تفحص السجل لا العمود (`services/nexus_ml/dataset_gate.py:410-414`). خطر كامن عند أي أفق مغاير.
4. **دلالة التكلفة في `triple_barrier` غير متماسكة:** توثيق ذهاب-إياب في `services/nexus_ml/labels.py:16` مقابل دخول من جانب واحد `:60` وعتبة `:88-89`.
5. **خلط إعلاني بين `future1` وعقد P6:** معاملات `tp_atr/sl_atr` تُذكر مع `horizon=1` في `migrations/p0_registry_migration.py:31-35`، بينما آفاق الحواجز الموثّقة 5/15/60 في `services/nexus_ml/labels.py:15` و`shared/label_contract.py:20-22`.

## ما تطابق فعلاً

المفاتيح السبعة (`migrations/p0_registry_migration.py:30-39` مقابل `scripts/build_training_dataset.py:364-367`)، `mode=future1`، `horizon=1`، `tp_atr=1.5`، `sl_atr=1.0` رقمياً، `with_spread=False`، استبعاد آخر h صفوف (`shared/label_contract.py:100-106` مقابل `scripts/build_training_dataset.py:147-153`)، وفحص الفئات (`:385-386`). نفس القيمة الساكنة في اختبار البوابة: `tests/test_ml/test_p0_dataset_gate.py:37-40`.

## الأثر على عقد 40/43

- **لا أثر على أسماء الميزات/الهاش:** `services/nexus_ml/dataset_gate.py:31-53`, `:347-369`, `:403-409` لا تقرأ `label_config`. مشكلة الـ41/`session_overlap` في `reports/train_serve_parity.md:46,55,69` تبقى مستقلة.
- **أثر على باب القبول:** إعادة إنتاج الهوية تتضمن `label_config` (`dataset_gate.py:215`, `:340-345`)، والتحقق من الهاش (`:371-377`)، ومطابقة `horizon_bars` (`:410-414`). أي تعديل في القيم يغيّر `dataset_id` ويُرفض قبل التدريب.
- كلا المعرفين 40 و43 يتعلمان اتجاه الإغلاق التالي لا هدفاً بعد التكلفة؛ الانحراف مشترك بينهما، ولا يمكن تكميم أثره ساكناً (يمنع فتح قاعدة بيانات/تدريب).

## قرارات مطلوبة منك

1. إزالة `tp_atr`/`sl_atr`/`cost` من `label_config` في وضع `future1` (إبقاء الهوية الحالية)، **أو** التحويل الصريح إلى `triple_barrier` بآفاق 5/15/60 مع إعادة بناء Dataset وهويات جديدة.
2. توثيق أن الافتراضي يُنتج `ds_d6e2…` (40) وأن `--with-economic` إلزامي لـ`ds_2873…` (43).
3. منع `--horizon ≠ 1` أو تحديث عمود `horizon_bars` الفعلي تبعاً له، مع فحص إضافي في البوابة.
4. توحيد افتراض `cost` بين `scripts/build_training_dataset.py:84` و`services/nexus_ml/labels.py:30` والقيمة المعلنة 0.30، أو إعلان الصفر صراحةً في المسار الحيّ.
