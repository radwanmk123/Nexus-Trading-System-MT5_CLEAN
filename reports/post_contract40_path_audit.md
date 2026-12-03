# تدقيق ساكن بعد عقد 40 — مسارات التدريب الـ23

**الغرض:** إعادة التدقيق الساكن لمسارات التدريب بعد تطبيق رقعة عقد 40 على `services/nexus_ml/dataset_gate.py`، والتأكد أنها ما زالت مغلقة 23/23، وأن الرقعة لم تُدخل fallback أو مساراً جديداً يتجاوز `require_approved_dataset`.

**المنهج:** grep + `ast.parse` فقط (تحليل نصي/نحوي). لم يُشغَّل أي سكربت تدريب، ولا أي خدمة، ولا اتصال بقاعدة حية. لم تُعدل أي ملفات مصدر/إعداد؛ أُنشئ هذا التقرير وملف التسليم فقط.

**السجل المرجعي:** `reports/dalil_group_summary.md` **غير موجود** في مساحة العمل، لذا استُخدم السجل القانوني للمسارات الـ23 في `tests/test_ml/test_p0_dataset_gate.py:380-436` (`PATH_CHECKS`) هويةً للمسارات، مع `test_all_23_training_paths_are_gated_or_disabled` عند `:439-461`.

---

## 1) هوية البوابة بعد الرقعة

| الفحص | النتيجة |
|---|---|
| SHA-256 لـ `services/nexus_ml/dataset_gate.py` | `64DB571A1B004AE6D2E42C1AB6B026ED092E6911515579CF5ED18CD65FB426EB` — يطابق البادئة `64DB571A...` المطلوبة ✅ |
| حجم الملف | 507 سطراً |
| عقد 40 مفروض صراحةً | `MODEL_INPUT_FEATURE_NAMES_40` عند `:45-47`، `:52`، `:349`، `:403-409` (مساواة تامة `tuple(input_names) != MODEL_INPUT_FEATURE_NAMES_40` ⇒ رفض) ✅ |
| عقد البناء 43 مقبول فقط | `BUILD_FEATURE_NAMES_43` عند `:31-42`، `:349-355`، `:362-369` (الهاشان المعروفان فقط) ✅ |
| الاعتماد اليدوي/الحالة | `approved` فقط عند `:56`، `:311-328` (`approved_by` + `approved_at`) ✅ |
| إعادة حساب الهوية والمحتوى | `:340-345`، `:379-384`، `:386-456`، `:484-496` ✅ |
| التفويض مقيد ومستهلك | `ContextVar` عند `:100`، `authorize()` يفشل مغلقاً عند `:120-126`، `consume_authorization()` عند `:129-133` ✅ |

**فحص الـfallback داخل البوابة (grep):** لا `ORDER BY created_at DESC LIMIT 1`، لا `ORDER BY max(created_at) DESC LIMIT 1`، لا `lrange`، لا `NEXUS_TRAIN_FORCE_REDIS`، لا `NEXUS_ALLOW_SYNTHETIC_TRAINING`، لا `except Exception`. كل `try:` في الملف (`:90`، `:225`، `:286`) هي `try/finally` لتنظيف الاتصال/الاستيراد، وليست مسار سقوط. كلمة `Synthetic` تظهر مرة واحدة في سطر التوثيق `:7` كـ«لا fallback إلى Synthetic» فقط. ⇒ **الرقعة لم تُدخل fallback داخل البوابة.**

---

## 2) جدول المسارات الـ23

الحالة: **مغلق** = عبر البوابة أو مُعطَّل صراحةً قبل أي `fit()`/`train()`. العمود الأخير يبيّن الآلية.

| # | المسار | الحالة | path:line | عبر البوابة أم يفشل قبل النموذج |
|---|---|---|---|---|
| 1 | `main:/api/ml/train` | مغلق ✅ | `services/nexus_ml/main.py:71`, `:318`, `:867`, `:365` | **عبر البوابة**: `require_approved_dataset` متزامن قبل `add_task`، ثم `_fetch_training_data` يقرأ التفويض فقط (`:867-873`)، و`train_all_models` يحرس عند `services/nexus_ml/training.py:84`، ويُستهلك التفويض عند `:378` |
| 2 | `main:_auto_retrain_loop` | مغلق ✅ | `services/nexus_ml/main.py:887` (قبل `:954`) | **يفشل قبل النموذج**: `disabled_path("main._auto_retrain_loop")`؛ لا `asyncio.create_task(_auto_retrain_loop())` في الملف |
| 3 | `traders_api:/api/traders/train` | مغلق ✅ | `services/nexus_ml/traders_api.py:232`, `:517`, `:1868` | **عبر البوابة**: تحقق متزامن لكل (symbol, timeframe) قبل الجدولة، `_fetch_training_data` يفشل صراحةً إن غاب التفويض (`:1868-1875`) |
| 4 | `traders_api:_auto_retrain_callback` | مغلق ✅ | `services/nexus_ml/traders_api.py:1460` | **يفشل قبل النموذج**: `disabled_path("traders_api._auto_retrain_callback")` |
| 5 | `traders_api:startup_bootstrap` | مغلق ✅ | `services/nexus_ml/traders_api.py:2679` | **لا مسار تدريب أصلاً**: لا تدريب تلقائي عند الإقلاع؛ `startup_traders` لا يستدعي `_run_training(` ولا `_bootstrap_hmm_regime(` ولا `_retrain_lifecycle_if_enough_data(` |
| 6 | `traders_api:lifecycle_retrain` | مغلق ✅ | `services/nexus_ml/traders_api.py:2123` (قبل `:2133`) | **يفشل قبل النموذج**: `disabled_path("traders_api._retrain_lifecycle_if_enough_data")`؛ وحارس إضافي عند `traders/rl_lifecycle.py:397` |
| 7 | `traders_api:hmm_real_retrain` | مغلق ✅ | `services/nexus_ml/traders_api.py:2326` (قبل `:2356`) | **يفشل قبل النموذج**: `disabled_path("traders_api._retrain_hmm_on_real_data")`؛ وحارس HMM عند `models/hmm_regime.py:149` |
| 8 | `traders_api:hmm_synthetic_bootstrap` | مغلق ✅ | `services/nexus_ml/traders_api.py:2655`, `:2043` | **يفشل قبل النموذج**: `disabled_path("traders_api._bootstrap_hmm_regime")`؛ لا `_generate_synthetic_data()` (حُذف بالكامل، تعليق عند `:2043`) |
| 9 | `scripts:train_traders_clean:ML` | مغلق ✅ | `scripts/train_traders_clean.py:200`, `:208`, `:244` | **عبر البوابة**: `--dataset-id` إلزامي + `require_approved_dataset`؛ وبناء Dataset القديم معطَّل عند `:52` |
| 10 | `scripts:train_traders_clean:DL` | مغلق ✅ | `scripts/train_traders_clean.py:200`, `:208`, `:263` | **عبر البوابة**: نفس البوابة؛ `BaseModelTrader.__init_subclass__` يحرس `train` عند `traders/base_trader.py:220` |
| 11 | `scripts:train_traders_clean:RL` | مغلق ✅ | `scripts/train_traders_clean.py:200`, `:208`, `:283` | **عبر البوابة**: نفس البوابة؛ تحميل Dataset القديم معطَّل عند `:86` |
| 12 | `scripts:train_ensemble_from_dataset` | مغلق ✅ | `scripts/train_ensemble_from_dataset.py:31`, `:41`, `:55` | **عبر البوابة**: `--dataset-id` إلزامي + `require_approved_dataset`؛ لا `ORDER BY max(created_at) DESC LIMIT 1` |
| 13 | `scripts:train_lstm` | مغلق ✅ | `scripts/train_lstm.py:81` (قبل `:90`) | **يفشل قبل النموذج**: `disabled_path("scripts.train_lstm")` |
| 14 | `scripts:train_baseline` | مغلق ✅ | `scripts/train_baseline.py:194` (قبل `:199`؛ `fit` عند `:148`) | **يفشل قبل النموذج**: `disabled_path("scripts.train_baseline")` في بداية `main()` |
| 15 | `scripts:train_m01_honest` | مغلق ✅ | `scripts/train_m01_honest.py:111` (قبل `:151`) | **يفشل قبل النموذج**: `disabled_path("scripts.train_m01_honest")` |
| 16 | `scripts:retrain_hmm_real` | مغلق ✅ | `scripts/retrain_hmm_real.py:52` (قبل `:59`) | **يفشل قبل النموذج**: `disabled_path("scripts.retrain_hmm_real")` |
| 17 | `scripts:backtest_strategy` | مغلق ✅ | `scripts/backtest_strategy.py:257` (قبل `:258`؛ `fit` عند `:214`) | **يفشل قبل النموذج**: `disabled_path("scripts.backtest_strategy")`؛ يعيد تدريب XGB داخل `run()` لكن لا يُستدعى دون بوابة |
| 18 | `bootstrap_ensemble:http_trigger` | مغلق ✅ | `bootstrap_ensemble.py:89` | **يفشل قبل النموذج**: `disabled_path("bootstrap_ensemble")` |
| 19 | `_diag_tmp:retrain_all_models` | مغلق ✅ | `_diag_tmp/retrain_all_models.py:20` | **يفشل قبل النموذج**: `disabled_path("_diag_tmp.retrain_all_models")` |
| 20 | `_diag_tmp:retrain_rl` | مغلق ✅ | `_diag_tmp/retrain_rl.py:20` | **يفشل قبل النموذج**: `disabled_path("_diag_tmp.retrain_rl")` |
| 21 | `_diag_tmp:retrain_rl2` | مغلق ✅ | `_diag_tmp/retrain_rl2.py:20` | **يفشل قبل النموذج**: `disabled_path("_diag_tmp.retrain_rl2")` |
| 22 | `_diag_tmp:retrain_rl3` | مغلق ✅ | `_diag_tmp/retrain_rl3.py:19` | **يفشل قبل النموذج**: `disabled_path("_diag_tmp.retrain_rl3")` |
| 23 | `_diag_tmp:repro_small_train` | مغلق ✅ | `_diag_tmp/repro_small_train.py:23` | **يفشل قبل النموذج**: `disabled_path("_diag_tmp.repro_small_train")` |

### العدّ الصريح

- **المجموع: 23 / 23 مغلق. صفر مسار مفتوح، صفر مسار جديد، صفر fallback تدريبي.**
- **6 عبر البوابة** (عبر `require_approved_dataset`): #1، #3، #9، #10، #11، #12.
- **17 مُعطَّلة/غير موجودة قبل النموذج** (`disabled_path` أو لا استدعاء تدريب عند الإقلاع): #2، #4، #5، #6، #7، #8، #13، #14، #15، #16، #17، #18، #19، #20، #21، #22، #23.
- 6 + 17 = **23**. (22 استدعاءً مباشراً + 1 محفّز HTTP؛ ML/DL/RL في `train_traders_clean` تُعدّ ثلاثة مسارات مستقلة؛ النماذج الداخلية الخمسة مغطّاة بحارس `train_all_models`.)

### طبقات الحارس عند النموذج (تأكيد إضافي بالـAST)

- `services/nexus_ml/training.py:84` — `assert_training_authorized()` قبل أي `_train_*` (`:126-143`)؛ الاختبار عند `tests/test_ml/test_p0_dataset_gate.py:318-321` يثبت تقدّمه على `self._train_xgboost(`.
- `@guard` على `train` في `xgboost_direction.py:63`، `lightgbm_regime.py:84`، `lstm_sequence.py:99`، `isolation_anomaly.py:59`، `random_forest_features.py:48`؛ و`assert_training_authorized()` في `hmm_regime.py:149` و`rl_lifecycle.py:397`.
- `BaseModelTrader.__init_subclass__` يلتفّ حول `train` لكل من `MLTrader` و`DLTrader` و`RLTrader` عند `traders/base_trader.py:205-224` (`assert_training_authorized()` عند `:220`).
- الوكيل `services/nexus_api/routers/ml.py:42-47` يفرض `dataset_id` عند `:96` و`:162`، ويغلق force-retrain عند `:131`؛ ونظيره `traders_api.py:804`.
- مسح AST شمل كل ملفات `.py` في المشروع (باستثناء `.venv`/النسخ الاحتياطية/`__pycache__`): كل مواقع `.fit(`/`.train(`/`train_all_models(` إمّا داخل دالة محروسة، أو خلف `disabled_path` في بداية `main()`، أو مغطّاة بحارس الصنف/النموذج. الاستثناءات غير التدريبية: `Pelt(...).fit()` في `nexus_features/institutional_features.py:253` و`DBSCAN(...).fit()` في `nexus_features/key_levels.py:55` (معالجة إشارات لا تدريب نموذج تنبؤي)، وملفات `tests/` (كود اختبار).

---

## 3) الاستثناء: `scripts/shadow_evaluate.py`

**بيان الاستثناء:** هذا الملف هو الاستثناء الوحيد الذي يقرأ بيانات التدريب دون المرور بـ `require_approved_dataset`، وهو **خارج قائمة المسارات الـ23 عن قصد** لأنه **لا يُدرّب أي نموذج**:

- يقرأ test split بـ `duckdb.connect(read_only=True)` عند `:32`، ويحسب التنبؤات عبر `ml.load()` + `ml._dir_model.predict_proba(X)` (`:76-77`) و`dl.load()` + `dl._model(xb)` تحت `torch.no_grad()` (`:97-109`). **لا يوجد أي `.fit(` أو `.train(` أو `train_on_batch(` في الملف** (فحص AST/grep).
- grep للرموز: لا `require_approved_dataset`، لا `assert_training_authorized`، لا `disabled_path` في الملف ⇒ لا يتجاوز البوابة لأنه لا يطلب تدريباً أصلاً، ولا يُنتج نموذجاً محفوظاً؛ نتيجته `docs/SHADOW_CYCLE.json` وسجل `nexus:shadow_trades:resolved` فقط (`:155`, `:163-165`)، بلا أمر يصل إلى executor (`:8`).

**تحفّط يجب تسجيله لحاكَم:** دالة `load_test_split` عند `scripts/shadow_evaluate.py:31-47` تحتوي على **fallback لقراءة «أحدث Dataset»** حين يُستدعى الملف بلا وسيط: `SELECT dataset_id FROM training_dataset ORDER BY created_at DESC LIMIT 1` عند `:35-37`. هذا محظور داخل بوابة التدريب، لكنه هنا مسار **قراءة تقييمي** لا مسار تدريب، ولم يُدخلَه عقد 40 (الرقعة كانت على `dataset_gate.py` فقط، وهذا الملف لم يُعدَّل في هذه الجلسة). التوصية: إمّا فرض `dataset_id` صريح على هذا السكربت ومطابقته مع البوابة، أو إعلانه رسمياً «تقييم shadow للقراءة فقط» واستبعاده من نطاق حظر «أحدث Dataset» بقرار موثّق.

---

## 4) الخلاصة النهائية

- رقعة عقد 40 على `dataset_gate.py` (SHA `64DB571A...`) **لم تُدخل fallback ولا مساراً جديداً**، ولم تُضعف أيّاً من المسارات الـ23.
- **23 / 23 مغلق** (6 عبر البوابة + 17 يفشل قبل النموذج).
- الاستثناء الوحيد `scripts/shadow_evaluate.py` = تقييم/استدلال خارج العينة بلا تدريب؛ يُوثَّق أعلاه مع تحفّط «أحدث Dataset» للقراءة فقط.
- لم يُجرَّب أي تنفيذ: التدقيق ساكن بالكامل (grep + AST + تجزئة ملف)، بلا خدمات وبلا قاعدة حية.
