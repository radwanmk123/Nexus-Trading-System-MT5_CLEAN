# مراجعة مسارات تحميل/استدعاء النماذج — `traders` + `models` + `bootstrap_ensemble`

**النطاق المقروء:** `services/nexus_ml/traders/**/*.py`، `services/nexus_ml/models/**/*.py`، `bootstrap_ensemble.py`.
**المنهج:** قراءة ساكنة فقط (grep + قراءة ملفات). لم يُشغَّل أي سكربت/خدمة/تدريب، ولا اتصال بقاعدة حية، ولا تعديل لأي شيفرة أو إعداد. الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/model_paths_to_hakam.md`.
**تقييد الكتابة:** فُهم «لا كتابة داخل المشروع» كمنع لتعديل المصدر/الإعدادات؛ أُنشئت فقط مخرجات التسليم المطلوبة صراحةً.

## تعريف الحكم

- **مغلق**: المسار إمّا يمرّ بتفويض بوابة Dataset (عبوراً غير مباشر عبر `guard` / `assert_training_authorized` / التفاف `BaseModelTrader`)، وإمّا يفشل صراحةً قبل بلوغ النموذج (`disabled_path`).
- **مفتوح**: يصل فعلياً إلى تحميل أوزان/استدعاء نموذج دون أي فحص لـ `require_approved_dataset` داخل النطاق. فحوص مثل `_is_fitted` أو وجود الملف أو `try/except` هي حماية محلية وليست بوابة Dataset، فلا تغيّر الحكم.

**هوية البوابة داخل النطاق:** **صفر** استدعاء حرفي لـ `require_approved_dataset` في الملفات الثلاثة أعلاه. البوابة تُستدعى أعلى التيار (`services/nexus_ml/main.py:318`، `services/nexus_ml/traders_api.py:517`، `scripts/train_traders_clean.py:208`، `scripts/train_ensemble_from_dataset.py:41`) ويُستهلَك تفويضها محلياً عبر `dataset_gate.py:136-157` (`assert_training_authorized`) و`:159-168` (`guard`) و`traders/base_trader.py:205-224`.

---

## 1) جدول المسارات — 35 مساراً

### أ) `services/nexus_ml/traders/` — 13 مساراً

| # | المسار (`path:line`) | العملية | الحكم | الحاسم (`path:line`) |
|---|---|---|---|---|
| 1 | `traders/ml_trader.py:333` `MLTrader.load` | تحميل pickle | **مفتوح** | `pickle.load` `:339`؛ فشل محلي فقط عند غياب الملف `:335-336` أو استثناء `:348-350` |
| 2 | `traders/ml_trader.py:236` `MLTrader.predict` | استدلال | **مفتوح** | `predict_proba` `:262`، SL/TP `:295` و`:300`؛ `_is_fitted` `:241` و`NotFittedError` `:263-268` ليستا بوابة |
| 3 | `traders/ml_trader.py:94` `MLTrader.train` | تدريب `fit` `:138,:140,:169,:175` | **مغلق — عبر البوابة** | التفاف `BaseModelTrader.__init_subclass__` `traders/base_trader.py:212-224` → `assert_training_authorized()` `:220` |
| 4 | `traders/dl_trader.py:496` `DLTrader.load` | تحميل pickle + بناء شبكة | **مفتوح** | `pickle.load` `:502`، `_build_transformer` `:511`، `load_state_dict` `:512`؛ فشل محلي `:498-499,:518-520` |
| 5 | `traders/dl_trader.py:394` `DLTrader.predict` | استدلال forward | **مفتوح** | forward `:441`؛ `_is_fitted` `:399` وفحص الميزات `:424-434` محليان |
| 6 | `traders/dl_trader.py:155` `DLTrader.train` | تدريب/بناء نموذج `:266,:278,:283,:306` | **مغلق — عبر البوابة** | نفس التفاف الصنف `traders/base_trader.py:212-224` → `:220` |
| 7 | `traders/rl_trader.py:654` `RLTrader.load` | تحميل pickle + بناء PPO | **مفتوح** | `pickle.load` `:660`، `_build_ppo_net` `:669`، `load_state_dict` `:670`؛ `:656-657,:676-678` |
| 8 | `traders/rl_trader.py:532` `RLTrader.predict` | استدلال forward | **مفتوح** | forward `:595`؛ `_is_fitted` `:537` وفحص الميزات `:571-584` محليان |
| 9 | `traders/rl_trader.py:314` `RLTrader.train` | تدريب/بناء PPO `:384,:408,:479` | **مغلق — عبر البوابة** | نفس التفاف الصنف `traders/base_trader.py:212-224` → `:220` |
| 10 | `traders/rl_lifecycle.py:501` `RLLifecycleAgent.load` | تحميل pickle + بناء PPO | **مفتوح** | `pickle.load` `:508`، `_build_lifecycle_net` `:510`، `load_state_dict` `:511`؛ `:503-505,:519-521` |
| 11 | `traders/rl_lifecycle.py:325` `decide` + `:341` `decide_from_dict` | استدلال forward | **مفتوح** | forward `:334`، تفويض `:366`؛ `_is_fitted` `:327-328` محلي |
| 12 | `traders/rl_lifecycle.py:373` `RLLifecycleAgent.train` | تدريب `:407,:421,:459` | **مغلق — عبر البوابة** | `from ... import assert_training_authorized` `:395` واستدعاؤه `:397` صراحةً قبل `:407` |
| 13 | `traders/auto_retrain.py:96` `_loop` → `:119` callback (start `:73`، force `:91-94`) | محفّز إعادة تدريب | **مغلق — يفشل قبل النموذج** | لا حارس داخل الملف؛ الحارس خارج النطاق: `traders_api.py:1460` `disabled_path("traders_api._auto_retrain_callback")` قبل أي Redis/تدريب `:1461-1476`؛ المجدول يُبدأ عند `traders_api.py:2705` |

### ب) `services/nexus_ml/models/` — 21 مساراً

| # | المسار (`path:line`) | العملية | الحكم | الحاسم (`path:line`) |
|---|---|---|---|---|
| 14 | `models/xgboost_direction.py:63` `train` | تدريب `fit` `:91,:116` | **مغلق — عبر البوابة** | `@guard` `:63` → `dataset_gate.py:159-168` |
| 15 | `models/xgboost_direction.py:128` `predict` + `:145` `predict_batch` | استدلال | **مفتوح** | `predict_proba` `:140,:148`؛ `_is_fitted` `:134-135,:146-147` محلي |
| 16 | `models/xgboost_direction.py:193` `load` | تحميل نموذج من ملف | **مفتوح** | `load_model` `:197` (غياب الملف `:195-196`) |
| 17 | `models/xgboost_direction.py:201` `load_from_mlflow` | تحميل من MLflow | **مفتوح** | `mlflow.xgboost.load_model(model_uri)` `:205` بلا بوابة/قائمة سماح |
| 18 | `models/lightgbm_regime.py:84` `train` | تدريب `:116,:118,:136` | **مغلق — عبر البوابة** | `@guard` `:84` → `dataset_gate.py:159-168` |
| 19 | `models/lightgbm_regime.py:145` `predict` + `:170` `predict_regime_name` + `:174` `predict_batch` | استدلال | **مفتوح** | `_booster.predict` `:157,:178`، `predict_proba` `:162,:183`، تفويض `:171`؛ `_is_fitted` `:147-148,:175-176` |
| 20 | `models/lightgbm_regime.py:230` `load` | تحميل Booster | **مفتوح** | `lgb.Booster(model_file=...)` `:234` |
| 21 | `models/lightgbm_regime.py:239` `load_from_mlflow` | تحميل من MLflow | **مفتوح** | `mlflow.lightgbm.load_model(model_uri)` `:243` بلا بوابة |
| 22 | `models/lstm_sequence.py:99` `train` (+ `_evaluate` `:200-217`) | تدريب/forward `:153,:158,:213` | **مغلق — عبر البوابة** | `@guard` `:99` → `dataset_gate.py:159-168` |
| 23 | `models/lstm_sequence.py:221` `predict` + `:241` `predict_batch` | استدلال forward | **مفتوح** | forward `:235,:248`؛ `_is_fitted` `:226-227,:242-243` محلي |
| 24 | `models/lstm_sequence.py:283` `load` | تحميل checkpoint | **مفتوح** | `torch.load(..., weights_only=False)` `:287`، `load_state_dict` `:300` |
| 25 | `models/isolation_anomaly.py:59` `train` | تدريب `:69` | **مغلق — عبر البوابة** | `@guard` `:59` → `dataset_gate.py:159-168` |
| 26 | `models/isolation_anomaly.py:85` `detect` + `:96` `is_anomaly` + `:99` `detect_batch` + `:104` `flag_anomalies` | كشف/استدلال | **مفتوح** | `decision_function` `:94,:102`، تفويض `:97,:106`؛ `_is_fitted` `:90-91,:100-101` |
| 27 | `models/isolation_anomaly.py:152` `load` | تحميل joblib | **مفتوح** | `joblib.load` `:158` |
| 28 | `models/random_forest_features.py:48` `train` | تدريب `:64,:67` | **مغلق — عبر البوابة** | `@guard` `:48` → `dataset_gate.py:159-168` |
| 29 | `models/random_forest_features.py:163` `predict` | استدلال | **مفتوح** | `predict_proba` `:169`؛ `_is_fitted` `:165-166` محلي |
| 30 | `models/random_forest_features.py:146` `load` | تحميل joblib | **مفتوح** | `joblib.load` `:152` |
| 31 | `models/hmm_regime.py:137` `fit` | تدريب HMM `:171` | **مغلق — عبر البوابة** | `assert_training_authorized()` `:147-149` قبل `:164,:171` |
| 32 | `models/hmm_regime.py:229` `predict_regime` + `:259` `predict_regime_info` | استدلال HMM | **مفتوح** | `predict_proba` `:242`، `predict` `:244`، تفويض `:261`؛ `_is_fitted` `:237-238` محلي |
| 33 | `models/hmm_regime.py:329` `load` | تحميل pickle | **مفتوح** | `pickle.load` `:335` (غياب الملف `:332-333`) |
| 34 | `models/finbert_sentiment.py:37` `_ensure_pipeline` + `:58` `score_text` + `:77` `score_batch` | تحميل نموذج خارجي + استدلال | **مفتوح** | `pipeline(...)` `:42` (`ProsusAI/finbert` `:16`)، استدعاء `:69-70` و`:93-94`؛ بلا بوابة وبلا أرشيف محلي |

### ج) `bootstrap_ensemble.py` — 1 مسار

| # | المسار (`path:line`) | العملية | الحكم | الحاسم (`path:line`) |
|---|---|---|---|---|
| 35 | `bootstrap_ensemble.py:85` `main` | محفّز تدريب عبر HTTP `POST /api/ml/train` `:164-171` | **مغلق — يفشل قبل النموذج** | `from ... import disabled_path` `:87` ثم `disabled_path("bootstrap_ensemble")` `:89` قبل Redis `:90,:94` وقبل الطلب `:164`؛ الحمولة `:166-171` بلا `dataset_id` |

---

## 2) العدّ الصريح

| التصنيف | العدد | المعرّفات |
|---|---:|---|
| **المجموع** | **35** | 13 traders + 21 models + 1 bootstrap |
| **مغلق — عبر البوابة (تفويض)** | **10** | #3، #6، #9، #12 (التفاف/تأكيد الصنف) + #14، #18، #22، #25، #28 (`@guard`) + #31 (`assert_training_authorized`) |
| **مغلق — يفشل قبل النموذج** | **2** | #13 (`traders_api.py:1460` خارج النطاق) + #35 (`bootstrap_ensemble.py:89`) |
| **مفتوح — تحميل/استدلال بلا بوابة** | **23** | #1، #2، #4، #5، #7، #8، #10، #11 + #15، #16، #17، #19، #20، #21، #23، #24، #26، #27، #29، #30، #32، #33، #34 |

**10 + 2 + 23 = 35.** لا مسار تدريب مفتوح داخل النطاق؛ كل المسارات المفتوحة هي تحميل/استدلال (انظر الاستثناء E2).

---

## 3) الاستثناءات والتحفّظات المسجَّلة

- **E1 — صفر بوابة حرفية في النطاق:** لا يوجد `require_approved_dataset` في أي من الملفات الثلاثة؛ الإغلاق العشرة كلها عبر أدوات التفويض التابعة للبوابة (`dataset_gate.py:136-168`) أو عبر التفاف الصنف (`traders/base_trader.py:205-224`). من يقرأ الملفات بمفردها لن يجد اسم البوابة.
- **E2 — طبيعة المسارات المفتوحة:** الـ23 مساراً المفتوحة هي `load`/`predict`/`decide`/`detect`/`score` فقط، ولا تتضمن `fit`/`train`. بوابة `dataset_gate.py` مُعرَّفة صراحةً لمسارات التدريب (`:3-4`، `:140`)، لذا فهي «مفتوحة» بمعيار هذا التقرير لا خرقاً لتدريب غير معتمد. يُنصح بتوثيق هذا التمييز رسمياً حتى لا يُقرأ العدد 23 كخطر تدريب.
- **E3 — FinBERT:** `models/finbert_sentiment.py:42` يحمّل `ProsusAI/finbert` (`:16`) من Hugging Face عند أول استدعاء، دون بوابة، دون ملف محلي، ودون قائمة سماح للنموذج/الإصدار. هذا أوسع مسار تحميل من حيث مصدر الأوزان.
- **E4 — محمّلات MLflow:** `models/xgboost_direction.py:205` و`models/lightgbm_regime.py:243` يقبلان `model_uri` تعسفياً بلا تحقق هوية أو اعتماد.
- **E5 — حارس الجدولة خارج النطاق:** `traders/auto_retrain.py` بلا أي حارس؛ إغلاقه معتمد بالكامل على `traders_api.py:1460`، وهو ملف خارج النطاق المطلوب. أي مستدعٍ جديد يمرّر callback آخر سيفتح المسار #13.
- **E6 — خطر كامن في bootstrap:** رغم أن `disabled_path` يمنع التنفيذ عند `:89`، فإن حمولة الطلب `:166-171` تفتقر إلى `dataset_id`. لو أُزيل الحارس، سيعتمد الإغلاق على بوابة الخدمة الأعلى (`services/nexus_ml/main.py:318`) لا على هذا السكربت.
- **E7 — تنبؤات داخل التدريب لم تُعدّ مسارات مستقلة:** `traders/ml_trader.py:142,:170,:176`، `traders/dl_trader.py:283,:306`، `traders/rl_trader.py:408,:479`، `traders/rl_lifecycle.py:421,:459`، `models/xgboost_direction.py:98-99`، `models/lightgbm_regime.py:124`، `models/lstm_sequence.py:213` تقع داخل دوال تدريب محروسة (#3، #6، #9، #12، #14، #18، #22) فلا تُحصى مرتين.
- **E8 — مستبعدات:** `traders/sl_tp_backtester.py`، `traders/trade_memory.py`، `traders/trading_mode.py`، `traders/live_account_metrics.py` لا تحتوي تحميلاً ولا استدعاء نموذج؛ `models/__init__.py:23-28` يستورد أصنافاً فقط (لا أوزاناً)؛ `traders/rl_trader.py:517-530` يقرأ `feature_names.json` (مخطط لا نموذج)؛ `__pycache__` وملفات `*.backup-*` مستبعدة.
- **E9 — خارج النطاق لكنه ذو صلة:** `scripts/shadow_evaluate.py` يحمّل ويستدعي نماذج بلا بوابة وهو موثّق كاستثناء في `notes/path_audit_to_hakam.md:28`؛ لم يُضف إلى العدد 35 لأنه خارج النطاق المطلوب.
- **E10 — الفحوص المحلية ليست بوابة:** `_is_fitted`، `p.exists()`، و`try/except` في المسارات المفتوحة تمنع الاستدلال عند غياب النموذج لكنها لا تتحقق من أي `dataset_id` / اعتماد؛ لذلك لا تُحوِّل أي مسار إلى «مغلق».

---

## 4) الخلاصة

35 مساراً في النطاق: **10 مغلق عبر البوابة، 2 يفشل قبل النموذج، 23 مفتوح للتحميل/الاستدلال**. صفر مسار تدريب مفتوح. الاستثناءات التي تستحق قرار حاكَم: FinBERT (:42)، محمّلات MLflow (:205/:243)، اعتماد جدولة auto-retrain على حارس خارجي (`traders_api.py:1460`)، وغياب `dataset_id` من حمولة `bootstrap_ensemble.py:166-171`.

لم يُجرَّب أي تنفيذ: التدقيق ساكن بالكامل، بلا خدمات وبلا قاعدة حية وبلا تعديل مصدر أو إعداد.
