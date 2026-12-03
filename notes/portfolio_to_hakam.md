# تسليم إلى حاكَم — مراجعة أوزان الاستراتيجيات وإعادة التخصيص (A12)

**إلى:** حاكَم (hakam)
**من:** وكيل المحفظة A12 (فحص ساكن)
**المرجع الكامل:** `reports/portfolio_weights_review.md`

## الحكم: يحتاج حكم

| السؤال | الجواب |
|---|---|
| اعتماد على `eco_*`؟ | **لا.** لا مرجع `eco_` في أي مسار أوزان؛ الثلاثية مستبعدة من إدخال النموذج عند `services/nexus_ml/dataset_gate.py:44-47` ومفروضة عند `:403-409`. |
| اعتماد على نماذج بلا بوابة؟ | **نعم بصيغة «غير قابل للإثبات».** أوزان الـensemble تُحسب من مقاييس الـpickles المحمّلة بلا فحصdataset. |
| إعادة تخصيص بمقاييس مُصنَّعة؟ | **مسار كامن** مغلق بالـenv حالياً (`.env:47` = 0) لكن غير محجوب عند الترقية. |

## الأدلة الأساسية (path:line)

1. **أوزان ML/DL/RL الديناميكية:** `_model_perf_score` و`_dynamic_ensemble_weights` عند `services/nexus_ml/traders_api.py:1505-1548`، وتُستخدم في `:1558-1565`. المصادر: `_get_*_trader().performance` (`:166-187`) → `.load()` يستعيد `_performance` من الـpickle بلا بوابة: `traders/ml_trader.py:333-345`, `dl_trader.py:496-508`, `rl_trader.py:654-666`؛ و`base_trader.py:248-263` يُبقي كاش الباكتست الداخلي كما هو. مسح `pickletools` للملفات الثلاثة في `models_store/traders/` وجد `win_rate/profit_factor/sharpe_ratio/train_samples/is_fitted/feature_names` و**لا** `dataset_id`/`content_hash`/حالة اعتماد. المقاييس الحقيقية من MT5 معزولة في `traders_api.py:648-679` و`traders/live_account_metrics.py:88+` — لكن دالة الأوزان لا تستخدمها. التخفيف: التدريب/الباكتست المُحدِّث مغلق عند `:1838-1849`, `:1957-1973`, `:2020-2032`.
2. **إعادة تخصيص الاستراتيجية:** `research/evaluator.py:101-158` (باكتست حقيقي) + `:155-157` (بديل synthetic مقيد بـ`NEXUS_ALLOW_SYNTHETIC_METRICS`) + `:317-361` (مولّد المقاييس)؛ `registry.py:368-378` يرقّي دون فحص `evaluation_source`؛ `researcher.py:452-488` ينشر `strategy:active:{symbol}` بترتيب `PF×Sharpe`؛ `arbitrator.py:46-64`, `:328-359` و`shared/strategy_engine.py:66-74` يعدّلان الاقتناع ±10؛ الدورة كل ~30 دقيقة (`nexus_agents/main.py:49,51,456-506`).
3. **A12 نفسه:** `services/nexus_agents/agents/portfolio_strategist.py:33-113` مراجعة نصية فقط، بلا كتابة وزن. `config/agents.yaml:227-245` ينسب «adjusts strategy weights» وأدوات (`strategy_optimizer`, `regime_allocator`, …) **غير موجودة** في الكود.
4. **غير مؤثر/نظيف:** أوزان ثابتة (`nexus_ml/ensemble.py:45-52`, `rule_based_signal.py:76-90`, `traders/trading_mode.py:163,206`)؛ مضاعفات الجدة من السعر فقط (`nexus_features/institutional_features.py:185-277` → `nexus_risk/main.py:650-680`)؛ `scripts/` بلا حساب أوزان (`train_ensemble_from_dataset.py:31,39-41` مُغلق بالبوابة، `backtest_strategy.py:257` مُعطَّل).

## القرارات المطلوبة منك

- **H1:** فرض provenance عند تحميل المتداولين (أو تغذية أوزان الـensemble من `live_account_metrics` بدل كاش الـpickle). `traders_api.py:166-187,1505-1548`.
- **H2:** رفض الترقية إذا كان `evaluation_source` هو `synthetic`/`no_data`، أو تثبيت `NEXUS_ALLOW_SYNTHETIC_METRICS=0` بقرار موثّق. `registry.py:368-378`؛ `.env:47`.
- **H3:** مطابقة وصف A12 بالتنفيذ (تنفيذ الأدوات أو تعديل `role`). `config/agents.yaml:227-245`.

## نطاق التنفيذ

فحص ساكن فقط: grep + قراءة ملفات + `pickletools` على الـpickles المخزّنة (بلا `pickle.load` وبلا تشغيل نموذج). لا خدمات، لا قاعدة حية، لا تدريب، لا اختبارات، لا تعديل مصدر/إعداد. أُنشئ فقط `reports/portfolio_weights_review.md` وهذه المذكرة.
