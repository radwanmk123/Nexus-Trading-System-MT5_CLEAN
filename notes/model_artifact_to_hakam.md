# تسليم إلى حاكَم — سلامة أرشيف النماذج مقابل بوابة Dataset

**إلى:** حاكَم (hakam)
**من:** وكيل مراجعة الأرشيف (مرتبط بـA11/A8)
**المرجع الكامل:** `reports/model_artifact_integrity.md`
**النطاق:** `models_store/` + `services/nexus_ml/` + `scripts/` (+ سجل الاعتماد في `migrations/`)

## الحكم المختصر

**26 مسار حفظ:** 10 دوال `save` بلا بوابة ذاتية + 8 مواقع قابلة للوصول ببوابة أعلى التيار + 8 مواقع مُعطَّلة في P0.

| السؤال | الجواب |
|---|---|
| هل يُسجَّل dataset معتمد قبل الحفظ؟ | **في السجل نعم، على القطعة الأثرية لا.** البوابة تتحقق من `approved` + `approved_by/approved_at` + `content_hash` (`dataset_gate.py:311-328`, `:379-384`) قبل التدريب في المسارات القابلة للوصول (`main.py:318`, `traders_api.py:517`, `train_traders_clean.py:208`). لكن 25 من 26 مساراً لا تكتب `dataset_id`، وصفر يكتب `content_hash` أو إثبات اعتماد. |
| هل يمكن الاستبدال دون بوابة؟ | **نعم.** دوال الحفظ عامة وغير محروسة، والميتاداتا تُكتب منفصلة وبعد الأوزان، والمحمّلات لا تتحقق من أي سند. |

## مواقع الحسم

- دوال الحفظ العشر بلا أي فحص هوية: `models/xgboost_direction.py:168`، `lightgbm_regime.py:209`، `lstm_sequence.py:259`، `isolation_anomaly.py:128`، `random_forest_features.py:121`، `hmm_regime.py:313`، `traders/ml_trader.py:320`، `dl_trader.py:481`، `rl_trader.py:639`، `rl_lifecycle.py:489`. حارس `@guard` / `BaseModelTrader` يغطّي `train` فقط (`dataset_gate.py:159-168`، `base_trader.py:205-224`) لا `save`.
- الميتاداتا الوحيدة التي تحمل `dataset_id`: `scripts/train_traders_clean.py:301` → `models_store/XAUUSD/traders_metadata.json:8`؛ بلا `content_hash`، وتُكتب بعد الأوزان (`:254/:273/:287` ثم `:308`).
- بقية الميتاداتا بلا سند: `training.py:158`، `retrain_hmm_real.py:79`، `train_m01_honest.py:166`، `build_training_dataset.py:421`.
- لا اعتماد آلي في الكود: أداة الترحيل تُصدر `valid` و`approved_by=None` (`migrations/p0_registry_migration.py:130-131`)، والاعتماد خطوة يدوية (`p0_dataset_registry.sql:113`)؛ القيد `:52-58` يمنع صفاً معتمداً بلا دليل.
- المسارات المُعطَّلة محمية بسطر `disabled_path` واحد في بداية `main()` لكل سكربت (`retrain_hmm_real.py:52`، `train_lstm.py:81`، `train_baseline.py:194`، `train_m01_honest.py:111`).

## ما يحتاج قراراً منك

1. **ربط السند بالقطعة الأثرية:** إلزام كل حفظ بكتابة `dataset_id` + `content_hash` + `approved_by/approved_at` في الملف أو manifest عرّفي مكتوب ذرياً مع الأوزان، بدل الميتاداتا الحالية المنفصلة.
2. **تأمين دالة الحفظ نفسها:** نقل `assert_training_authorized()` إلى دوال `save` العشر أو توحيدها في كاتب واحد محروس، حتى لا يكفي فحص أعلى التيار.
3. **تحقق عند التحميل:** رفض أي أرشيف بلا بصمة مطابقة؛ حالياً `pickle.load`/`joblib.load`/`torch.load` تقبل الاستبدال المباشر دون اكتشاف.
4. **انحراف عقد الميزات:** `models_store/XAUUSD/feature_names.json:1` فيه 41 اسماً منها `session_overlap`، مقابل 43 في `dataset_gate.py:31-42` وادعاء 43 مع eco في `traders_metadata.json:59-64` — الميتاداتا ليست مصدر الحقيقة.
5. **تعديل بيانات تحت معرّف معتمد:** `build_training_dataset.py:408-413` يحذف ويعيد إدراج نفس `dataset_id`؛ البوابة ترفضه عند التدريب التالي (`:379-384`) لكن صف السجل يظل `approved` حتى ذلك الحين.
6. **فشل حفظ صامت:** `training.py:264-265` يبلع الاستثناءات و`:158` يكتب الميتاداتا على أي حال — أرشيف جزئي محتمل.

## ما لم أفعله

قراءة ساكنة فقط: grep + قراءة ملفات. لا تشغيل خدمة أو سكربت أو تدريب، لا قاعدة حية، لا اختبارات، لا توقيع، لا تعديل شيفرة/إعداد/أرشيف. أُنشئ فقط `reports/model_artifact_integrity.md` وهذه المذكرة؛ تقييد «لا كتابة داخل المشروع» فُهم كمنع لتعديل المصدر/الإعدادات لا منع لتسليم المخرجات المطلوبة.
