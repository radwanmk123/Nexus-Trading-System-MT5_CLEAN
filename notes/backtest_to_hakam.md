# → حَكَم — مراجعة بوابة Dataset في الباك تست (A12)

**الورقة الكاملة:** `reports/backtest_gate_review.md` (مراجعة ساكنة فقط — لا تنفيذ).

## الحكم في سطرين

- **CLI/API الخاص بـ`scripts/backtest_strategy.py` مغلق** (`disabled_path` في `:255-257` قبل `run()` في `:258`)؛ لكن **الدالة `run()` نفسها مفتوحة** (`:180-243`) وتُعيد تدريب XGBoost لكل فولد (`:181`, `:210-215`) من شموع API حي (`:57-58`) — لا تقرأ `training_dataset` ولا تستشير البوابة.
- **`services/nexus_backtest/` مفتوح على البوابة** لكنه **لا يُدرّب**: يبني لقطة Parquet خاصة به من نفس الـAPI (`dataset.py:70-127,173-175`) ويستدعي `decide()` (`engine.py:265-274`) بميزات مُعاد حسابها (`features.py:54-119`).

## إجابات مطلوبة

| السؤال | الجواب | path:line |
|---|---|---|
| قراءة `training_dataset` مباشرة؟ | **لا** في الهدفين؛ **نعم** في قارئ تقييمي منفصل | `scripts/backtest_strategy.py:42` (`DB_PATH` معرَّف وغير مستخدم) · `services/nexus_backtest/dataset.py:60-64,173-175` · **`scripts/shadow_evaluate.py:28,32,34-42`** |
| تجاوز البوابة؟ | **نعم** — عبر مصدر موازٍ (OHLCV API + Parquet) لا يمر على `dataset_gate` | `scripts/backtest_strategy.py:57-58` · `services/nexus_backtest/dataset.py:55-67,120-122` · `services/nexus_backtest/engine.py:179,224-239` |
| إعادة تدريب ضمنية؟ | **نعم** في `run()` (XGB لكل فولد)؛ لا في `nexus_backtest`؛ M-01 مُعطَّل | `scripts/backtest_strategy.py:181,204-215` · `services/nexus_backtest/engine.py:152-167,189` · `scripts/train_m01_honest.py:107-111,145-152` |

## أخطر نقطة مفتوحة

`scripts/shadow_evaluate.py:31-47` — يفتح `data/nexus.duckdb` بـ`read_only` (`:28,32`)، يختار «أحدث dataset» بلا معرّف صريح (`:34-37`)، ويستعلم الجدول مباشرة (`:39-42`) **بلا** `require_approved_dataset` ولا فحص حالة/اعتماد. لا يُدرّب (يحمّل نماذج `:74-121`) لكنه يتجاوز البوابة في القراءة ويكتب Redis في `:138-158`. وهي **خارج** قائمة PATH_CHECKS في `tests/test_ml/test_p0_dataset_gate.py:380-436`.

## نقاط مغلقة (للإنصاف)

- `traders_api.py:505-519` → فحص متزامن قبل جدولة التدريب (422)؛ `:1838-1849` يقرأ عبر البوابة؛ `:1880-1924` يستهلك التفويض في `finally` (`:1921-1924`)؛ الباك تست اللاحق `:1977+` يستخدم `bundle` نفسه بلا قراءة مباشرة.
- `POST /api/traders/economic-backtest` (`traders_api.py:2768-2808`, proxy في `nexus_api/routers/ml.py:165-172`) يرث تعطيل CLI، لكنه يعيد 200 `:2808` ثم يبتلع فشل السكربت في ملف السجل `:2793-2804` — **فجوة ملاحظة** لا فجوة بوابة (نمط `reports/training_status_design.md`).

## المطلوب من حَكَم (قرار فقط)

1. هل يُوسَّع مفهوم «مسار مغلق» ليشمل **الواجهة البرمجية** (`run()` و`BacktestEngine.run()`) لا سطر الأوامر فقط؟ الموضع: `scripts/backtest_strategy.py:180-181` و`services/nexus_backtest/engine.py:169,179`.
2. هل يُغلَق `scripts/shadow_evaluate.py:31-47` بمعرّف dataset صريح عبر `require_approved_dataset`؟ (إلغاء «الأحدث» في `:34-37`).
3. هل تُعتبر لقطة `data/backtest/m5_xauusd.parquet` (`dataset.py:32,120-122`) مصدراً غير معتمد يجب إخضاعه للبوابة، أم تُصنَّف «محاكاة صادقة غير مستخدمة للتدريب»؟ هذا هو القرار الذي يحدد حكم `services/nexus_backtest/` بالكامل.

**لا تنفيذ قبل موافقة خطية منفصلة** تحدد path:line وخطة تحقق بلا خدمات ولا قاعدة حية.

## قيود التنفيذ

بلا تشغيل باك تست، بلا services/API، بلا قاعدة حية، بلا تعديل مصدر/إعداد/بيانات. تعديلات Working Tree السابقة تُرِكت كما هي. الملفان المكتوبان فقط: `reports/backtest_gate_review.md` و`notes/backtest_to_hakam.md`.
