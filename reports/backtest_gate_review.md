# A12 — مراجعة بوابة Dataset في مسارات الباك تست

**النوع:** مراجعة **ساكنة فقط** (قراءة مصدر) — لا تشغيل باك تست، لا خدمات/API، لا قاعدة حية.
**المرجع الحاكم:** `services/nexus_ml/dataset_gate.py` — القارئ الوحيد الممتثل هو `require_approved_dataset` عند `:269-507` (يمنح التفويض في `:506`).
**النطاق:** `scripts/backtest_strategy.py` + `services/nexus_backtest/` + نقاط الاستدعاء/التشغيل المرتبطة بها مباشرة (API، CLIs، قارئ `training_dataset` المنافس).

## تعريف الحكم

- **مغلق:** لا يمكن الوصول إلى البيانات/التدريب إلا بعد `require_approved_dataset` ناجح، أو أن `disabled_path` يرفع **قبل** أي `fit()`.
- **مفتوح:** نقطة قابلة للاستدعاء تستهلك بيانات من خارج الـDataset المعتمد دون استشارة البوابة. الحكم يخص **البوابة**؛ قد تكون النقطة نفسها بلا تدريب.
- «إعادة تدريب ضمنية» تعني وجود `fit()`/تدريب نموذج داخل مسار الباك تست نفسه، لا مجرد استدعاء `decide()` للاستدلال.

---

## 0) الحكم الإجمالي (إجابات مباشرة)

| السؤال | الجواب المختصر | الدليل |
|---|---|---|
| هل الباك تست يقرأ `training_dataset` مباشرة؟ | **لا** في الهدفين المراجَعين. `backtest_strategy.py` يقرأ شموعاً من API حي، و`nexus_backtest` يقرأ الـAPI ثم Parquet. **نعم** في قارئ تقييمي منفصل: `scripts/shadow_evaluate.py:31-47` يقرأ الجدول مباشرة ويختار «أحدث dataset». | `scripts/backtest_strategy.py:42,46-73` (حيث `DB_PATH` معرَّف في `:42` وغير مستخدم إطلاقاً) · `services/nexus_backtest/dataset.py:55-67,120-122,173-175` · `scripts/shadow_evaluate.py:28,32,34-42` |
| هل يتجاوز البوابة؟ | **نعم** — ليس بقراءة الجدول، بل باستخدام **مصدر بيانات موازٍ** (OHLCV API + لقطة Parquet) لا تمر عبر `dataset_gate`. الاستثناء: مسار التدريب/الباك تست الحي في `traders_api.py` يمر عبر البوابة. | `scripts/backtest_strategy.py:57-58` · `services/nexus_backtest/dataset.py:60-64` · `services/nexus_backtest/engine.py:169-180,224-239` · مقابل `services/nexus_ml/traders_api.py:1838-1849` |
| هل يعيد تدريباً ضمنياً؟ | **نعم** في `scripts/backtest_strategy.py:run()` — XGBoost يُدرَّب من الصفر لكل فولد شهري (`:181`, `:210-215`) على شموع/تسميات مُحسوبة حينها (`:184-188`). **لا** في `services/nexus_backtest/` (استدلال فقط + تثبيت stub). مسار M-01 يُدرّب لكنه مغلق صريحاً. | `scripts/backtest_strategy.py:181,204-215` · `services/nexus_backtest/engine.py:152-167,189,253-274` · `scripts/train_m01_honest.py:107-111,145-152` |

**الخلاصة:** مسار CLI/API للسكربت **مغلق** بالتعطيل، لكن **الدالة القابلة للاستدعاء `run()` مفتوحة وتُدرّب ضمنياً**. محرك B-01 ومكوناته **مفتوحة على بوابة Dataset** لكنها **لا تُدرّب**. أخطر تجاوز مباشر للجدول ليس في الهدفين بل في `scripts/shadow_evaluate.py` (مفتوح).

---

## 1) جدول نقاط الدخول (path:line + الحكم)

| # | نقطة الدخول | `path:line` | يقرأ `training_dataset` | يتجاوز البوابة | إعادة تدريب ضمنية | الحكم |
|---:|---|---|---|---|---|---|
| 1 | `backtest_strategy.main()` — CLI | `scripts/backtest_strategy.py:246-258` (البوابة `:255-257`) | لا | لا (مُعطَّل) | لا — الرافض قبل `run()` في `:258` | **مغلق (تعطيل صريح)** |
| 2 | `backtest_strategy.run()` — قابل للاستيراد | `scripts/backtest_strategy.py:180-243`؛ البيانات `:184` ← `:57-58`؛ `fit` عند `:214` | لا | **نعم** | **نعم** — `:181`, `:204-215` (XGB لكل فولد) | **مفتوح** |
| 3 | `backtest_strategy.load_candles()` | `scripts/backtest_strategy.py:46-73` (URL `:57`, `urlopen` `:58`, paging `:53-65`) | لا | **نعم** (API حي) | لا | **مفتوح** |
| 4 | `POST /api/traders/economic-backtest` | `services/nexus_ml/traders_api.py:2768-2808` (subprocess `:2782-2790`) + proxy `services/nexus_api/routers/ml.py:165-172` | لا | لا — يرث تعطيل CLI | لا فعلياً | **مغلق (بالوراثة)**؛ لكن الفشل يُبتلع في سجل `:2793-2804` بعد رد 200 `:2808` |
| 5 | `nexus_backtest.dataset.build_snapshot()` | `services/nexus_backtest/dataset.py:70-127` (fetch `:55-67`؛ كتابة Parquet `:120-122`) | لا | **نعم** (مصدر موازٍ) | لا | **مفتوح** |
| 6 | `nexus_backtest.dataset.load_snapshot()` | `services/nexus_backtest/dataset.py:173-175` (المسار `:32`) | لا (Parquet) | **نعم** | لا | **مفتوح** |
| 7 | `nexus_backtest.features.compute_features_at()` | `services/nexus_backtest/features.py:54-119` (إنتاج `:69-75`, `:105-117`) | لا | **نعم** (يقبل أي `df`) | لا | **مفتوح** |
| 8 | `BacktestEngine.run()` | `services/nexus_backtest/engine.py:169-314`؛ حقن ميزات `:179,224-239`؛ `decide()` `:265-274`؛ تثبيت stub `:152-167,189` | لا | **نعم** | لا (استدلال + `predict`، بلا `fit`) | **مفتوح** |
| 9 | `nexus_backtest.replay.fetch_live_trades()` | `services/nexus_backtest/replay.py:25,60-64` | لا (سجل صفقات حي) | **نعم** | لا | **مفتوح** |
| 10 | `scripts/run_backtest.py:main()` | `scripts/run_backtest.py:78-137` (snapshot `:89`, محرك `:50-52`, تثبيت `_REGIME_BOOSTER=None` `:47-48`) | لا | **نعم** | لا | **مفتوح** |
| 11 | `scripts/run_backtest_full.py:main()` | `scripts/run_backtest_full.py:55-96` (snapshot `:59`, محرك `:70`, حفظ حالة `:81-82`) | لا | **نعم** | لا | **مفتوح** |
| 12 | `scripts/train_m01_honest.py:main()` | `scripts/train_m01_honest.py:107-111` (رافض قبل القراءة `:115` و`fit` `:145-152`)؛ تقييم عبر المحرك `:177-195` | لا (Parquet `:43,115`) | لا (مُعطَّل) | نعم كودياً، لكن محجوب بالرافض | **مغلق (تعطيل صريح)** |
| 13 | `scripts/shadow_evaluate.load_test_split()` | `scripts/shadow_evaluate.py:31-47` — اتصال `:32`، «أحدث dataset» `:34-37`، الاستعلام `:39-42` | **نعم مباشرة** | **نعم** — بلا `require_approved_dataset` وبلا فحص حالة/اعتماد | لا (يحمّل نماذج جاهزة `:74-121`) | **مفتوح (أخطر نقطة)** |
| 14 | `scripts/verify_dataset.py` | `scripts/verify_dataset.py:5-12` (`training.duckdb` read_only، معرّف ثابت) | **نعم مباشرة** | **نعم** (تحقق فقط) | لا | **مفتوح** |
| 15 | `traders_api._load_dataset_training_data()` ← `/train` ← `_run_training` ← `_run_backtest_for_trader()` | `services/nexus_ml/traders_api.py:1838-1849`, `:505-519`, `:1880-1924`, `:1927-1974`, `:1977+` | نعم **عبر البوابة** | لا | التدريب مصرّح به؛ الباك تست نفسه بلا `fit` | **مغلق (المرجع الممتثل)** |
| 16 | `dataset_gate.require_approved_dataset()` | `services/nexus_ml/dataset_gate.py:269-507` (الحالة `:317-328`، الهوية `:340-369`، المحتوى `:379-384`، التقسيمات `:426-456`, التفويض `:506`) | نعم (القارئ الوحيد المسموح) | لا | لا | **مغلق (البوابة نفسها)** |

**وظائف محايدة (ليست نقاط دخول البيانات):** `simulate()` في `scripts/backtest_strategy.py:80-152`، `backtest_metrics()` `:155-177`، `validate_snapshot()` في `services/nexus_backtest/dataset.py:130-170`، `compare_trades()` في `replay.py:67-113`، `SimpleBacktester.backtest()` في `services/nexus_ml/backtester.py:84-171`، `SLTPBacktester.backtest()` في `services/nexus_ml/traders/sl_tp_backtester.py:105+`. كلها حساب/تحقق بلا قراءة dataset وبلا بوابة؛ الحكم عليها **مفتوح (بلا بوابة)** بالمعنى الشكلي فقط، ولا تُمثّل خطر تدريب.

---

## 2) لماذا بدا السكربت «مغلقاً» رغم أن `run()` مفتوح

- الحارس موجود **داخل `main()` فقط**: `scripts/backtest_strategy.py:255-257`؛ الاستيراد نفسه داخل الدالة (`:255`)، لذا مجرد `import scripts.backtest_strategy` لا يُفعّل أي حظر.
- `disabled_path()` يرفع **دائماً** عند كل استدعاء (`services/nexus_ml/dataset_gate.py:171-177`) — أي أن CLI يفشل قبل `:258`، لكن أي مستدعٍّ داخلي لـ`run()` يتخطّاه بالكامل.
- الاختبار الساكن `tests/test_ml/test_p0_dataset_gate.py:422-423` يفحص **وجود نص** `disabled_path("scripts.backtest_strategy")` فقط؛ لا يفحص أن `run()` محمي، ولا يفحص مسارات `services/nexus_backtest/` ولا `scripts/shadow_evaluate.py`. قائمة PATH_CHECKS في `:380-436` تغطي 23 مسار تدريب، ولا تشمل أياً من نقاط الدخول 2–14 أعلاه.
- النتيجة: الحماية الفعلية هي **حماية سطر الأوامر/الـAPI** لا حماية **الواجهة البرمجية**.

## 3) طبيعة التجاوز في `services/nexus_backtest/`

المحرك لا يقرأ الجدول المعتمد، بل يعيد بناء بياناته الخاصة:

1. `dataset.py:55-67` → صفحات OHLCV من `NEXUS_DATA_URL` (الافتراضي `:9001`)؛ `:120-122` يكتب `data/backtest/m5_xauusd.parquet` + meta.
2. `features.py:69-117` → يعيد حساب الميزات من وحدات الإنتاج على نافذة مغلقة؛ لا يعيد استخدام أعمدة `f_*` المخزّنة في `training_dataset`، وبالتالي لا يخضع لـ`feature_schema_hash`/`content_hash`/`split_bounds` (`dataset_gate.py:356-456`).
3. `engine.py:224-239` → يقبل `precomputed_features` من أي مصدر، و`:265-274` يمرّرها إلى `decide()` الحي.
4. `engine.py:152-167` + `:189` و`run_backtest.py:47-48` تعديل مباشر لـ`services.nexus_decision._REGIME_BOOSTER` (المعرَّف في `services/nexus_decision/__init__.py:38`) — تعديل حالة العملية داخل نفس السياق؛ ليس تدريباً لكنه أثر جانبي لا يمر بأي بوابة.

هذا يعني: الباك تست **لا يخالف شرط «عدم التدريب على dataset غير معتمد»** داخل المحرك، لكنه **ينتج أرقاماً من dataset غير معتمد** (لقطة Parquet موازية) — وهو ما يجعله **مفتوحاً أمام بوابة Dataset** من زاوية سلامة المصدر، حتى لو كان صادقاً من زاوية train/serve parity.

## 4) ما يلزم للإغلاق (تصميم فقط — **لم يُنفَّذ**)

| الإجراء المقترح | الموضع | الاحتياط |
|---|---|---|
| نقل الحارس إلى بداية `run()` قبل `import xgboost` | `scripts/backtest_strategy.py:180-181` | يُبقى حارس `main()` `:255-257` كما هو؛ لا يُمنح أي تفويض ضمني |
| تعطيل الدالة/السكربت قبل أي قراءة Parquet | `scripts/train_m01_honest.py:107-115` و`services/nexus_backtest/dataset.py:70-89` | إن أُعيد تصميم الباك تست لقراءة `training_dataset`، يشترط `dataset_id` صريح + `require_approved_dataset` قبل التحميل |
| إغلاق قارئ الظل ببوابة صريحة بدل «أحدث dataset» | `scripts/shadow_evaluate.py:31-47` (استبدال `:34-37`) | لا يجوز اختيار أحدث dataset؛ لا كتابة Redis `:138-158` قبل التفويض |
| منع حقن ميزات غير موثّقة داخل المحرك أو توثيقها كمصدر غير معتمد | `services/nexus_backtest/engine.py:179,224-239` | الحفاظ على `decide()` كما هو (قاعدة عدم تكرار منطق القرار) |
| توسيع الفحص الساكن ليشمل الدوال لا النصوص فقط | `tests/test_ml/test_p0_dataset_gate.py:380-436` | إضافة point-in-time checks لـ`run()`/`load_test_split()`/`BacktestEngine.run()` |
| سد فجوة الملاحظة في مشغّل الـAPI | `services/nexus_ml/traders_api.py:2782-2804` | رد 200 `:2808` يسبق الفشل؛ يُسجَّل في ملف فقط — نفس نمط فشل ما بعد 200 الموصوف في `reports/training_status_design.md` |

أي تطبيق لما سبق يحتاج **موافقة خطية منفصلة** تحدد path:line وخطة تحقق بلا خدمات ولا قاعدة حية. هذه الورقة ليست تفويضاً.

---

## 5) سجل تنفيذ هذه المراجعة

- تحليل ساكن فقط: **لم يُشغَّل أي باك تست**، ولا أي service/API/TestClient، **ولم تُفتح أي قاعدة حية** (بما فيها `data/nexus.duckdb` و`data/training.duckdb`)، ولم تُجرَّب البوابة تشغيلاً.
- **لم يُعدَّل أي ملف مصدر أو إعداد أو بيانات.** تعديلات Working Tree السابقة (`git status --porcelain`) تُرِكت كما هي — ومن ضمنها `scripts/backtest_strategy.py` و`services/nexus_ml/traders_api.py` و`services/nexus_api/routers/ml.py`.
- الملفان الوحيدان المكتوبان: `reports/backtest_gate_review.md` و`notes/backtest_to_hakam.md`.
- لم يتوفر في هذه المساحة نص `reports/hakam_verdict_round2.md`؛ الربط مُعدّ بموضوع بوابة Dataset المعتمدة كما ورد في المهمة.
