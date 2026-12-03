# تقرير اتساق `label_config` — الساكن مقابل التنفيذ الفعلي (A7/A12)

**النطاق:** فحص ساكن فقط (قراءة ملفات مصدر/JSON/تقارير سابقة). **لا تدريب، لا قاعدة حية، لا استدعاء خدمات، لا تعديل أي ملف كود أو إعداد.** الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/labels_to_hakam.md`.
**السؤال:** هل `label_config` المسجّل ساكناً في `migrations/p0_registry_migration.py` (`future1`, horizon=1, tp_atr=1.5, sl_atr=1.0, cost=0.30) مطابق لما ينتجه ويستخدمه `scripts/build_training_dataset.py` وأي كود تسمية في `services/nexus_ml/`؟

---

## 1) المرجع الساكن

| المعرّف | `mode` | `horizon` | `tp_atr` | `sl_atr` | `cost` | `with_spread` | `with_economic` | `path:line` |
|---|---|---:|---:|---:|---:|---|---|---|
| `CFG43` (عقد البناء 43) | `future1` | 1 | 1.5 | 1.0 | 0.30 | False | **True** | `migrations/p0_registry_migration.py:30-38` |
| `CFG40` (عقد الإدخال 40) | `future1` | 1 | 1.5 | 1.0 | 0.30 | False | **False** | `migrations/p0_registry_migration.py:39` |

- الربط بالمعرفات: `ds_2873c9c9c4f6c5bdc68ca862` ← `BUILD_FEATURE_NAMES_43` + `CFG43` (`migrations/p0_registry_migration.py:46`)؛ `ds_d6e2b85575af7f37a90bf22e` ← `MODEL_INPUT_FEATURE_NAMES_40` + `CFG40` (`:47`). المعرّف الأول موثّق أيضاً في `docs/DATASET_T6.json:2` مع هاش `5787defa98ed99e0` (`docs/DATASET_T6.json:16`) = الهاش المعروف للـ43 في `services/nexus_ml/dataset_gate.py:51`.
- الكتابة إلى السجل: `label_config_json` (`:98` لإعادة إنتاج الهوية، `:113` للإدراج)، `label_config_hash` (`:114`)، `horizon_bars` من `label_cfg["horizon"]` (`:127`)، وأسماء إدخال الـ40 بحذف `eco_*` (`:124-126`).
- إيقاف صارم عند عدم إعادة إنتاج الهوية: `migrations/p0_registry_migration.py:100-104`.
- نفس القيمة الساكنة مستخدمة في اختبار البوابة: `tests/test_ml/test_p0_dataset_gate.py:37-40`.

---

## 2) التنفيذ الفعلي

### 2.1 `scripts/build_training_dataset.py`

| العنصر | القيمة/السلوك | `path:line` |
|---|---|---|
| قيم CLI الافتراضية | `future1`، tp=1.5، sl=1.0، cost=0.30، spread=False، **economic=False** | `:354-361` |
| الأفق | `--horizon` أو `LABEL_HORIZONS_BARS["live_history"]` = 1 | `:355-356`, `:363`؛ `shared/label_contract.py:19` |
| قاموس `label_config` | نفس المفاتيح السبعة بالترتيب/القيم المُمرَّرة من CLI | `:364-367` |
| بصمة الهوية | `"label_config": lc` داخل حمولة `dataset_id_for` | `:48-61` (المفتاح عند `:59`)؛ الاستدعاء `:390-391` |
| مسار `future1` (المُفعّل) | `future_label(close[i], close[i+h])` = 1 إذا `close[t+h] > close[t]`؛ **لا ATR، لا تكلفة** | `:144-150`؛ `shared/label_contract.py:36-38` |
| مسار `triple_barrier` (غير مُفعّل للتسجيلين) | `triple_barrier_labels(..., ambiguous="sl")` | `:137-143` |
| الافتراض داخل الدالة | `cost: float = 0.0` في توقيع `build_dataset` | `:84` |
| عمود `horizon_bars` المخزّن | **مُثبّت** على `LABEL_HORIZONS_BARS["live_history"]` (=1)، لا على `horizon` المحسوب | `:322` |
| `sample_weight` | افتراض 1.0 إذا غاب العمود | `:300-301` |
| فحص الفئات | `label_distribution` + `assert_class_minimum` | `:385-386`؛ `shared/label_contract.py:71-97` |
| استبعاد آخر h صفوف | تحويلها إلى `-1` ثم حذفها؛ مكافئ لـ`drop_last_horizon` | `:147-153`؛ `shared/label_contract.py:100-106` |

### 2.2 `services/nexus_ml/`

| العنصر | القيمة/السلوك | `path:line` |
|---|---|---|
| `triple_barrier_labels` | tp=1.5، sl=1.0، **cost=0.0**، `ambiguous="sl"` | `services/nexus_ml/labels.py:24-33` |
| دلالة `cost` الموثّقة | «round-trip spread+commission»، آفاق 5/15/60 دقيقة | `services/nexus_ml/labels.py:6-16`؛ `shared/label_contract.py:20-22` |
| تطبيق `cost` فعلياً | `entry = close[t] + cost` (اتجاه واحد) ثم `move > cost` (عتبة ذهاب-إياب) | `services/nexus_ml/labels.py:60`, `:88-89` |
| التسمية الحيّة | `1 if close > pending["close"] else 0`، `horizon_bars = 1`، بلا تكلفة/حواجز | `services/nexus_ml/main.py:606-608` |
| بوابة Dataset | `label_config_hash` = sha256(JSON sorted)[:16]؛ تحقق `:371-377`؛ إعادة إنتاج الهوية `:340-345` (قراءة `label_config` من `:215`)؛ `horizon_bars` السجل مقابل config عند `:410-414` | `services/nexus_ml/dataset_gate.py:199-200`, `:203-217`, `:340-345`, `:371-377`, `:410-414` |
| عقد 40/43 | 43 بناءً / 40 إدخالاً؛ الهاشان المعروفان؛ فحص صارم بالاسم والهاش | `services/nexus_ml/dataset_gate.py:31-53`, `:347-369`, `:403-409` |
| `y` المستهلك | ثنائي 1=UP / 0=DOWN، يُقرأ من `training_dataset.y` | `services/nexus_ml/training.py:75`؛ `dataset_gate.py:466-481` |

> مسارات تسمية أخرى (`scripts/train_baseline.py:112`, `scripts/train_lstm.py:45`, `scripts/backtest_strategy.py:188`, `_diag_tmp/retrain_all_models.py:55` بـ`horizon=12, cost=0.25`) كلها **معطّلة في P0** قبل أي `fit()` (`reports/post_contract40_path_audit.md:46-51`)، فلا تؤثر على عقد 40/43. مضاعفات `sl/tp` في `services/nexus_ml/traders/trading_mode.py:153-154`, `:196-197` و`shared/asset_profile.py:34-35` هي معاملات تنفيذ، **ليست** معاملات تسمية.

---

## 3) جدول الحكم — متطابق / منحرف

| # | العنصر | الساكن (`path:line`) | التنفيذ (`path:line`) | الحكم | ملاحظة |
|---:|---|---|---|---|---|
| 1 | بنية `label_config` (7 مفاتيح) | `p0_registry_migration.py:30-39` | `build_training_dataset.py:364-367` | **متطابق** | نفس المفاتيح؛ لا مفتاح ناقص ولا زائد |
| 2 | `mode = future1` | `:31` | `:354`, `:144-150`؛ `shared/label_contract.py:36-38` | **متطابق (قيمة)** | لكن معاملات الحواجز المرافقة معطّلة — انظر 5 |
| 3 | `horizon = 1` | `:32` | `:355-356`, `:363`؛ `shared/label_contract.py:19` | **متطابق (قيمة)** | القيمة فقط؛ العمود الفعلي منحرف — انظر 8 |
| 4 | `tp_atr = 1.5`, `sl_atr = 1.0` | `:33-34` | `:357-358`؛ `services/nexus_ml/labels.py:28-29` | **متطابق رقمياً فقط** | لا يُستخدمان في المسار `future1` المُفعّل (`:144-150`) |
| 5 | `cost = 0.30` | `:35` | CLI `:359` = 0.30؛ لكن `:84` = 0.0 و`labels.py:30` = 0.0؛ المسار المُفعّل `:144-150` لا يطبّقه إطلاقاً؛ الحيّ `main.py:606` بلا تكلفة | **منحرف** | انحراف دلالي (التكلفة معلنة في الهوية لا في الهدف) + انحراف افتراض عند الاستدعاء المباشر |
| 6 | `with_spread = False` | `:36` | `:360` (`store_true`) | **متطابق** | — |
| 7 | `with_economic` | `CFG43=True` (`:37`) / `CFG40=False` (`:39`) | `:361` (`store_true`, الافتراض False) | **منحرف (CFG43 فقط)** | التشغيل الافتراضي يُنتج `CFG40` لا `CFG43`؛ يلزم `--with-economic` لتحقيق `ds_2873…` |
| 8 | `horizon_bars` الفعلي في الصفوف | `:127` (من `label_config`) | `:322` (تثبيت على 1، بغض النظر عن `--horizon`) | **منحرف** | مع `--horizon ≠ 1` يصبح الهدف بأفق h والعمود 1 صامتاً؛ البوابة تفحص السجل لا العمود (`:410-414`) |
| 9 | دلالة `cost` في `triple_barrier` | `:35` (0.30 كتكلفة صفقة) | `labels.py:16` (ذهاب-إياب) مقابل `:60` (دخول من جانب واحد) و`:88-89` (عتبة ذهاب-إياب) | **منحرف** | حتى لو حُوِّل الوضع إلى `triple_barrier`، الحمل الفعلي للتكلفة لا يساوي المعلَن |
| 10 | آفاق حواجز ATR الموثّقة | `:32` + `:33-34` (horizon=1 مع معاملات ATR) | `labels.py:15`, `shared/label_contract.py:20-22` (5/15/60) | **منحرف تصنيفياً** | خلط إعلاني بين `future1` وعقد P6؛ المعاملات تبدو وكأنها نشطة وهي ليست كذلك |
| 11 | استبعاد آخر h صفوف | `shared/label_contract.py:100-106` | `build_training_dataset.py:147-153` | **متطابق (الأثر)** | طريقتان مختلفتان، نتيجة واحدة عند h=1 |
| 12 | توزيع/حد أدنى الفئات | `shared/label_contract.py:71-97` | `build_training_dataset.py:385-386` | **متطابق** | مستخدم كما هو |
| 13 | `sample_weight` | غير موجود في `label_config` | `:300-301` (1.0)، `dataset_gate.py:481` | **لا انحراف مباشر** | التكلفة لا تُطبَّق عبر الأوزان أيضاً؛ يبقى تحت تأكيد الانحراف 5 |

**الحكم الإجمالي: منحرف.** البنية والقيم الرقمية متطابقة، لكن الدلالة والتشغيل الافتراضي والعمود المادي منحرفة. الانحرافات المؤثرة: **5، 7، 8، 9، 10**؛ الانحراف 4 مشروط بتفعيل المسار الآخر.

---

## 4) أثر الانحراف على عقد الـ40/43

1. **على أسماء الميزات نفسها: لا أثر.** عقد 43 (`services/nexus_ml/dataset_gate.py:31-42`) وعقد 40 (`:44-47`) والفحص الصارم (`:347-369`, `:403-409`) لا يقرأ `label_config`. إذن لا يُضاف انحراف جديد إلى قائمة انحرافات الميزات الموثّقة في `reports/train_serve_parity.md:41-70` (مشكلة الـ41/`session_overlap` هناك مستقلة عن هذا التقرير).
2. **على باب قبول Dataset: أثر مباشر.**
   - إعادة إنتاج الهوية تشمل `label_config` (`dataset_gate.py:215`, `:203-217`؛ المقارنة `:340-345`) — أي تعديل في `cost`/`horizon`/`with_economic` يغيّر `dataset_id` ويُرفض قبل التدريب، وكذلك يفشل الترحيل عند `migrations/p0_registry_migration.py:100-104`.
   - `label_config_hash` يُتحقق منه صراحةً (`dataset_gate.py:371-377`) مقابل `migrations/p0_registry_migration.py:114`.
   - `horizon_bars` في السجل يُقارن بـ`label_cfg["horizon"]` (`dataset_gate.py:410-414`) مقابل `migrations/p0_registry_migration.py:127`.
3. **انحراف 7 (with_economic):** التشغيل الافتراضي لـ`scripts/build_training_dataset.py` ينتج `CFG40` (بصمة `c4784a8db339f1d8`) لا `CFG43` (بصمة `5787defa98ed99e0`)؛ `ds_2873…` لا تظهر إلا بـ`--with-economic`. تسجيل بناء افتراضي باسم `CFG43` = فشل حتمي عند `:100-104` من الترحيل و`:340-345` من البوابة. هذا يفرق عملياً بين المعرفين، لكنه **ليس** انحرافاً في محتوى التسمية ذاتها.
4. **انحراف 5 (cost):** كلا المعرفين (40 و43) يحملان `cost=0.30` في الهوية بينما `y` هو اتجاه الشمعة التالية فقط (`build_training_dataset.py:144-150`, `shared/label_contract.py:36-38`, `main.py:606`). الأثر متطابق على العقدين؛ أي تقييم يفترض أهدافاً «بعد التكلفة» غير مدعوم بالبيانات المسجّلة. لا يمكن تكميم الخسارة هنا لأنه محظور فتح قاعدة بيانات/تدريب في هذا الفحص.
5. **انحراف 8 (horizon_bars):** القيم الحالية (1) تتطابق مع السجل، فلا فشل حالي عند `:410-414`؛ لكنه خطر كامن: أي `--horizon` مغاير يُنتج تسميات بأفق آخر بينما يبقى العمود الفعلي 1، والبوابة لا تقارن العمود الفعلي بالسجل (تقارن السجل بـ`label_config` فقط؛ العمود داخل `content_hash` عند `:227-228`).
6. **انحراف 9/10:** لا يغيّران البصمة (لأن القيم نفسها مخزّنة)، بل يغيّران **تفسير** الهدف؛ من يقرأ `label_config` يستنتج خطأً أن التدريب على حواجز ATR/barrier بتكلفة 0.30، بينما النموذجان 40 و43 يتعلمان `up/down` من إغلاق الشمعة التالية.
7. **الخلاصة للعقد:** عقد 40/43 سليم من ناحية أسماء الميزات/hash، لكن سلامة الهوية مشروطة بـ`--with-economic` للـ43 وبعدم تعديل `--horizon`؛ والمطابقة الدلالية بين `label_config` والهدف **غير محققة** في كلا المعرفين.

---

## 5) توصيات غير تعديلية لحاكَم

- قرار مطلوب: إمّا إزالة `tp_atr`/`sl_atr`/`cost` من `label_config` في الوضع `future1` (مع إبقاء الهاش/المعرّف الحاليين كما هما)، أو التحويل الصريح إلى `triple_barrier` مع آفاق 5/15/60 وإعادة بناءDataset وترحيل هويات جديدة.
- توثيق أن `ds_2873…` (43) تتطلب `--with-economic`، وأن الافتراضي يُنتج `ds_d6e2…` (40) — حتى لا يُسجَّل بناء افتراضي باسم CFG43.
- إضافة فحص في البوابة لمطابقة `horizon_bars` **الفعلي** مع `label_config["horizon"]`، ومنع `--horizon ≠ 1` ما لم يُحدَّث العمود.
- توحيد افتراض `cost` في `build_dataset` (`scripts/build_training_dataset.py:84`) و`triple_barrier_labels` (`services/nexus_ml/labels.py:30`) مع القيمة المعلنة 0.30، أو تركها صفراً صريحاً في التسمية الحيّة (`main.py:606`).

---

*أُعدّ هذا التقرير ساكناً بالكامل: قراءة ملفات فقط، بدون أي اتصال بقاعدة بيانات أو خدمة، وبدون أي تعديل على الكود/الإعداد. لم يُنشأ سوى هذا الملف و`notes/labels_to_hakam.md`.*
