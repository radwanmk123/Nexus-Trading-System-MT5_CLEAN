# تسليم إلى حاكَم — مراجعة مسارات تحميل/استدعاء النماذج

**إلى:** حاكَم (hakam)
**من:** وكيل النماذج (مرتبط بدور A1/A7 في `config/agents.yaml`)
**المرجع الكامل:** `reports/model_paths_review.md`
**النطاق:** `services/nexus_ml/traders/` + `services/nexus_ml/models/` + `bootstrap_ensemble.py`

## الحكم المختصر

**35 مساراً:** **10 مغلق عبر البوابة** + **2 يفشل قبل النموذج** + **23 مفتوح للتحميل/الاستدلال**. **صفر مسار تدريب مفتوح.**

| التصنيف | العدد | المعرّفات |
|---|---:|---|
| مغلق عبر البوابة | 10 | `MLTrader/DLTrader/RLTrader.train`، `RLLifecycleAgent.train`، خمسة `@guard` (`xgb`, `lgbm`, `lstm`, `anomaly`, `rf`)، `HMMRegimeDetector.fit` |
| مغلق لفشله قبل النموذج | 2 | `bootstrap_ensemble.py:89`، `traders/auto_retrain.py:96`→`traders_api.py:1460` |
| مفتوح (load/predict/decide/detect/score) | 23 | 8 في `traders/` + 15 في `models/` |

## نقطة جوهرية

**لا يوجد استدعاء حرفي لـ `require_approved_dataset` داخل النطاق (صفر).** الإغلاق العشرة يتم عبر أدوات البوابة ذاتها: `dataset_gate.py:159-168` (`@guard`)، `dataset_gate.py:136-157` (`assert_training_authorized`)، و`traders/base_trader.py:205-224` يلتفّ حول `train` لـ ML/DL/RL (`assert_training_authorized` عند `:220`). البوابة نفسها تُستدعى أعلى التيار (`main.py:318`، `traders_api.py:517`، `scripts/train_traders_clean.py:208`، `scripts/train_ensemble_from_dataset.py:41`).

## المسارات المغلقة (مواقع الحسم)

- `traders/base_trader.py:212-224` → `:220` يغطي `ml_trader.py:94`، `dl_trader.py:155`، `rl_trader.py:314`.
- `traders/rl_lifecycle.py:395-397` قبل أي بناء نموذج عند `:407`.
- `@guard`: `xgboost_direction.py:63`، `lightgbm_regime.py:84`، `lstm_sequence.py:99`، `isolation_anomaly.py:59`، `random_forest_features.py:48`.
- `hmm_regime.py:147-149` قبل `fit` عند `:171`.
- `bootstrap_ensemble.py:87,89` `disabled_path("bootstrap_ensemble")` قبل Redis (`:90,:94`) وقبل `POST /api/ml/train` (`:164-171`).
- `traders/auto_retrain.py:119` → الحارس الخارجي `traders_api.py:1460` قبل `:1461-1476`.

## ما تحتاج إخطاراً أو قراراً منك

1. **FinBERT** — `models/finbert_sentiment.py:42` يحمّل `ProsusAI/finbert` (`:16`) من Hugging Face عند أول استدعاء، بلا بوابة وبلا قائمة سماح للإصدار؛ أوسع مصدر أوزان في النطاق.
2. **MLflow** — `models/xgboost_direction.py:205` و`models/lightgbm_regime.py:243` يقبلان `model_uri` تعسفياً بلا تحقق هوية.
3. **اعتماد خارجي** — `traders/auto_retrain.py` بلا حارس ذاتي؛ إغلاقه كامل على `traders_api.py:1460`، وأي callback جديد يفتحه.
4. **خطر كامن** — حمولة `bootstrap_ensemble.py:166-171` بلا `dataset_id`؛ الحارس المحلي `:89` هو السد الحالي، والبوابة الأعلى `main.py:318` هي السد الاحتياطي.
5. **تسمية العدد 23** — كلها استدلال/تحميل لا تدريب؛ بوابة Dataset مخصصة للتدريب (`dataset_gate.py:3-4,:140`). أوصي بتوثيق التمييز رسمياً كي لا يُقرأ الرقم كخرق تدريبي. `_is_fitted` و`exists()` و`try/except` حماية محلية وليست بوابة.

## ما لم أفعله

قراءة ساكنة فقط: grep + قراءة ملفات. لا تشغيل خدمة، لا تدريب، لا قاعدة حية، لا اختبارات، لا تعديل شيفرة/إعداد. أُنشئ فقط `reports/model_paths_review.md` وهذه المذكرة؛ تقييد «لا كتابة داخل المشروع» فُهم كمنع لتعديل المصدر/الإعدادات لا منع لتسليم المخرجات المطلوبة.
