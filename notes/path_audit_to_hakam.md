# تسليم إلى حاكَم — نتيجة التدقيق الساكن بعد عقد 40

**إلى:** حاكَم (hakam)
**من:** وكيل التدقيق الساكن
**المرجع الكامل:** `reports/post_contract40_path_audit.md`

## الحكم المختصر

**23 / 23 مسار تدريب ما زال مغلقاً.** لا مسار مفتوح، لا مسار جديد، لا fallback تدريبي أدخلته الرقعة.

- بصمة `services/nexus_ml/dataset_gate.py` بعد الرقعة: `64DB571A1B004AE6D2E42C1AB6B026ED092E6911515579CF5ED18CD65FB426EB` — تطابق `64DB571A...` المعلنة ✅
- **6 عبر البوابة**: `main:/api/ml/train`، `traders_api:/api/traders/train`، `train_traders_clean` (ML/DL/RL)، `train_ensemble_from_dataset`.
- **17 يفشل قبل النموذج**: `disabled_path` في بداية `main()`/الـcallback/HMM/bootstrap، أو لا استدعاء تدريب عند الإقلاع (`startup_traders`).
- عقد 40 مفروض عند `dataset_gate.py:45-47`، `:349-355`، `:403-409` (مساواة تامة مع `MODEL_INPUT_FEATURE_NAMES_40`)؛ عقد البناء 43 و الهاشان المعروفان عند `:31-42`، `:50-53`، `:362-369`. لا `ORDER BY ... DESC LIMIT 1`، لا `lrange`، لا synthetic، لا `except Exception` داخل البوابة.

## كيف تحققتُ (بلا تنفيذ)

grep + `ast.parse` فقط على كل `.py` (ما عدا `.venv`/النسخ الاحتياطية/`__pycache__`) + `Get-FileHash`. لم أشغّل خدمة ولا تدريباً ولا اتصالاً بقاعدة حية. لم أعدّل مصدراً أو إعداداً؛ أنشأتُ فقط التقرير أعلاه وهذه المذكرة.

السجل المعتمد للمسارات الـ23 كان `tests/test_ml/test_p0_dataset_gate.py:380-436` (`PATH_CHECKS`) لأن `reports/dalil_group_summary.md` **غير موجود** في مساحة العمل. كل المقاطع المطلوبة وُجدت، وكل المقاطع الممنوعة غائبة.

## طبقة الحارس عند النموذج (للتأكيد)

`training.py:84` (`assert_training_authorized`) قبل `_train_*`؛ `@guard` على النماذج الخمسة (`xgboost_direction.py:63`، `lightgbm_regime.py:84`، `lstm_sequence.py:99`، `isolation_anomaly.py:59`، `random_forest_features.py:48`)؛ `hmm_regime.py:149`؛ `rl_lifecycle.py:397`؛ و`base_trader.py:205-224` يلتفّ حول `train` لـ ML/DL/RL. التفويض يُستهلك في `main.py:378` و`traders_api.py:1924`. الوكيل `nexus_api/routers/ml.py:96,131,162` يفرض `dataset_id` ويغلق force-retrain.

## الاستثناء الذي يهمّك

`scripts/shadow_evaluate.py` **خارج الـ23 عن قصد**: استدلال/تقييم فقط (`load()` + `predict_proba` / forward تحت `no_grad`)، بلا أي `.fit(` أو `.train(`، بلا `require_approved_dataset`، بلا `disabled_path`، وبلا أمر تنفيذي (`:8`). كُتب في التقرير كاستثناء صريح.

⚠️ **تحفّط للقرار:** `load_test_split` عند `:31-47` فيه fallback لقراءة «أحدث Dataset»: `SELECT dataset_id FROM training_dataset ORDER BY created_at DESC LIMIT 1` (`:35-37`). هو مسار قراءة تقييمي لا تدريبي، ولم تمسّه رقعة عقد 40. إذا كان حظر «أحدث Dataset» مقصوداً لكل قراءة، يلزم قرار: فرض `dataset_id` صريح على السكربت، أو إعلانه رسمياً تقييم-shadow للقراءة فقط واستبعاده من النطاق. هذا هو البند الوحيد الذي أوصي بإحالته إليك.

## ما لم أفعله (تقييد النطاق)

لا كتابة داخل الشيفرة/الإعدادات، لا تشغيل خدمات، لا تشغيل تدريب، لا قاعدة حية، لا اختبارات pytest (اكتفيت بالفحص الساكن كما طُلب).
