# مراجعة سلامة أرشيف النماذج — مسارات الحفظ والميتاداتا مقابل بوابة Dataset

**النطاق المقروء:** `models_store/**`، `services/nexus_ml/**/*.py`، `scripts/**/*.py`، مع الرجوع إلى `migrations/p0_registry_migration.py` و`migrations/p0_dataset_registry.sql` بوصفهما مصدر قواعد السجل/الاعتماد.
**المنهج:** قراءة ساكنة فقط (grep + قراءة ملفات). لم يُشغَّل أي سكربت/خدمة/تدريب، ولا اتصال بقاعدة حية، ولا اختبارات، ولا توقيع، ولا تعديل لأي شيفرة أو إعداد أو ملف نموذج. الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/model_artifact_to_hakam.md`.
**تقييد الكتابة:** فُهم «لا كتابة داخل المشروع» كمنع لتعديل المصدر/الإعدادات/`models_store`؛ أُنشئت فقط مخرجات التسليم المطلوبة صراحةً، تماشياً مع السابقة في `reports/model_paths_review.md:4-5`.
**مستبعدات:** `__pycache__`، `*.pyc`، `*.backup-*`، سجلات `logs/`، تقارير `reports/`، مخرجات `docs/*.md`.

## تعريف الحكم

- **بوابة عند الحفظ**: فحص `require_approved_dataset` / `assert_training_authorized` يقع على نفس مسار التنفيذ قبل عملية الكتابة. أُفرِّق بين **بوابة ذاتية** (داخل دالة الحفظ نفسها) و**بوابة أعلى التيار** (في المستدعي فقط).
- **سند الأرشيف**: أن يحمل الملف/القطعة الأثرية نفسها `dataset_id` + `content_hash` + إثبات الاعتماد (`approved_by` / `approved_at`).
- **قابل للاستبدال دون بوابة**: إمكانية كتابة/تعديلWeights أو الميتاداتا دون أي فحص هوية، مع غياب تحقق عند التحميل.

---

## 1) جدول مسارات حفظ النموذج/الميتاداتا — 26 مساراً

### أ) دوال الحفظ نفسها في `services/nexus_ml/` — 10 مسارات، كلها بلا بوابة ذاتية

| # | المسار (`path:line`) | الكتابة الفعلية | البوابة على نفس المسار | السند المكتوب |
|---|---|---|---|---|
| 1 | `models/xgboost_direction.py:168` `save` | `save_model` `:172`؛ MLflow `:180` | **لا شيء** (`train` وحده محروس `:63`) | لا `dataset_id` ولا `content_hash` |
| 2 | `models/lightgbm_regime.py:209` `save` | `booster.save_model` `:214`؛ MLflow `:222` | **لا شيء** (`train` محروس `:84`) | لا شيء |
| 3 | `models/lstm_sequence.py:259` `save` | `torch.save` `:270`؛ MLflow `:276` | **لا شيء** (`train` محروس `:99`) | مفاتيح checkpoint `:264-269` = state/hparams/input_size/metrics فقط |
| 4 | `models/isolation_anomaly.py:128` `save` | `joblib.dump` `:139`؛ MLflow `:145` | **لا شيء** (`train` محروس `:59`) | حمولة `:133-138` بلا سند |
| 5 | `models/random_forest_features.py:121` `save` | `joblib.dump` `:133`؛ MLflow `:139` | **لا شيء** (`train` محروس `:48`) | حمولة `:126-132` بلا سند |
| 6 | `models/hmm_regime.py:313` `save` | `pickle.dump` `:325-326` | **لا شيء** (`fit` يؤكد التفويض `:147-149`، لكن `save` مستقل) | حالة `:317-324` بلا سند |
| 7 | `traders/ml_trader.py:320` `save` | `pickle.dump` `:329-330` | **لا شيء** (`train` يُلتفّ في `base_trader.py:205-224` → `:220`) | حالة `:322-328` بلا سند |
| 8 | `traders/dl_trader.py:481` `save` | `pickle.dump` `:492-493` | **لا شيء** (نفس التفاف الصنف) | حالة `:483-491` بلا سند |
| 9 | `traders/rl_trader.py:639` `save` | `pickle.dump` `:650-651` | **لا شيء** (نفس التفاف الصنف) | حالة `:641-649` بلا سند |
| 10 | `traders/rl_lifecycle.py:489` `save` | `pickle.dump` `:497-498` | **لا شيء** (`train` يؤكد `:395-397`) | حالة `:492-496` بلا سند |

### ب) مواقع الحفظ في الخدمة — 4 مسارات، بوابة أعلى التيار فقط

| # | المسار (`path:line`) | الكتابة الفعلية | البوابة على المسار | السند المكتوب |
|---|---|---|---|---|
| 11 | `training.py:151` `_save_all()` | `model.save(...)` `:263` لخمسة ملفات `:252-258` | أعلى التيار: `training.py:84` (`assert_training_authorized`) ← `main.py:318` / `:867` | لا شيء؛ و`:264-265` يبلع الاستثناء → أرشيف جزئي ممكن |
| 12 | `training.py:158` `feature_names.json` | `write_text` لقائمة أسماء فقط | أعلى التيار نفسه `:84`؛ لا فحص مستقل عند `:158` | لا `dataset_id` ولا `content_hash` |
| 13 | `traders_api.py:1968` `trader.save()` قبل الباكتيست | إحدى دوال #7-#9 | أعلى التيار: `traders_api.py:517` ← `:1888` ← `:1868` ← `base_trader.py:220` | لا شيء |
| 14 | `traders_api.py:1973` `trader.save()` بعد الباكتيست | إعادة كتابة نفس الملف | نفس البوابة؛ لا إعادة تحقق عند `:1973` (يُلغى التفويض في `:1923-1924`) | لا شيء |

### ج) مواقع الحفظ في `scripts/` — 12 مساراً (4 قابلة للوصول، 8 مُعطَّلة في P0)

| # | المسار (`path:line`) | الكتابة الفعلية | البوابة على المسار | السند المكتوب |
|---|---|---|---|---|
| 15 | `scripts/train_traders_clean.py:254` `ml.save()` | pickle عبر #7 | أعلى التيار: `require_approved_dataset` `:208` | لا شيء داخل الـpickle |
| 16 | `scripts/train_traders_clean.py:273` `dl.save()` | pickle عبر #8 | نفس البوابة `:208` | لا شيء |
| 17 | `scripts/train_traders_clean.py:287` `rl.save()` | pickle عبر #9 | نفس البوابة `:208` | لا شيء |
| 18 | `scripts/train_traders_clean.py:308` `traders_metadata.json` | `write_text` `:308-323` | أعلى التيار `:208` فقط | **`dataset_id` `:301`**؛ **لا `content_hash`** ولا `approved_by/approved_at` |
| 19 | `scripts/retrain_hmm_real.py:65` `det.save` | pickle عبر #6 | مُعطَّل: `disabled_path` `:52` قبل `:59` | لا شيء |
| 20 | `scripts/retrain_hmm_real.py:79` `hmm_metadata.json` | `write_text` `:79-81` | مُعطَّل `:52` | حمولة `:68-78`: `data_source`/`is_synthetic` فقط؛ بلا `dataset_id`/`content_hash` |
| 21 | `scripts/train_lstm.py:94` `model.save` | `torch.save` عبر #3 | مُعطَّل: `disabled_path` `:81` قبل `:90` | لا شيء |
| 22 | `scripts/train_baseline.py:179` `save_model` | `xgb_final.json` | مُعطَّل: `disabled_path` `:194` في `main` قبل استدعاء `run()` `:199` | لا شيء |
| 23 | `scripts/train_baseline.py:219` `report.json` (و`:218` md) | `write_text` | مُعطَّل `:194` | لا شيء |
| 24 | `scripts/train_m01_honest.py:165` `save_model` | نماذج fold | مُعطَّل: `disabled_path` `:111` قبل `:151` | لا شيء |
| 25 | `scripts/train_m01_honest.py:166` `feature_names.json` | `write_text` | مُعطَّل `:111` | لا شيء |
| 26 | `scripts/train_m01_honest.py:280` `REPORT` | `write_text` | مُعطَّل `:111` | لا شيء |

### د) كتابات هوية/سجل الـDataset — 4 مسارات، بلا بوابة وبدون اعتماد آلي

| # | المسار (`path:line`) | الكتابة | الاعتماد/السند |
|---|---|---|---|
| D1 | `scripts/build_training_dataset.py:337-338` | إدراج صفوف `training_dataset` (DDL `:268-285`) | `dataset_id` محسوب `:390`؛ لا كتابة في `dataset_registry`، لا `content_hash` على الأرشيف |
| D2 | `scripts/build_training_dataset.py:408-413` | `DELETE` ثم إعادة إدراج لنفس `dataset_id` عند `--rebuild` | لا بوابة؛ يغيّر محتوى قد يكون معتمداً في السجل (الباب يرفضه لاحقاً عبر `dataset_gate.py:379-384`) |
| D3 | `scripts/build_training_dataset.py:420-421` | `docs/DATASET_T6.json` | `dataset_id` + `feature_schema_hash` فقط؛ بلا `content_hash` |
| D4 | `migrations/p0_registry_migration.py:146`، كتابة الملف `:160` | يُصدر INSERT للسجل فقط (لا ينفّذه `:1-8`) | `content_hash` `:128`؛ لكن `dataset_status="valid"` و`approved_by=None` و`approved_at=None` `:130-131` |

قاعدة الاعتماد نفسها: `migrations/p0_dataset_registry.sql:49-58` يشترط `approved_by` و`approved_at` غير فارغين لأي صف `approved`، ويُبقي `:113` (M11) الاعتماد خطوة يدوية منفصلة. لا يوجد أي مسار كودي في `services/` أو `scripts/` يضبط `dataset_status='approved'` — البحث عن `UPDATE dataset_registry` / `approved_by` يعود فقط إلى الاختبارات `tests/test_ml/test_p0_dataset_gate.py:227-228`.

---

## 2) العدّ الصريح

| التصنيف | العدد | المعرّفات |
|---|---:|---|
| **مجموع مسارات حفظ النموذج/الميتاداتا** | **26** | 10 دوال save + 4 مواقع خدمة + 12 موقع سكربت |
| دوال `save` بلا بوابة ذاتية | 10 | #1-#10 |
| مواقع قابلة للوصول ببوابة **أعلى التيار** | 8 | #11-#14 + #15-#18 |
| مواقع مُعطَّلة (`disabled_path` قبل الحفظ) | 8 | #19-#26 |
| **مسارات كُتب فيها `dataset_id` فعلاً** | **1 من 26** | #18 فقط (`train_traders_clean.py:301`) |
| مسارات كُتب فيها `content_hash` | **0 من 26** | — |
| مسارات كُتب فيها إثبات اعتماد أو توقيع | **0 من 26** | — |
| كتابات هوية Dataset بلا بوابة/اعتماد | 4 | D1-D4 |

**10 + 8 + 8 = 26.** صفر دالة `save` تتحقق من بوابة Dataset، وصفر قطعة أثرية تحمل `content_hash`.

---

## 3) الإجابة عن السؤالين المطلوبين

### س1 — هل يُسجَّل dataset معتمد فعلياً قبل الحفظ؟

**نعم في السجل/الذاكرة، لا على القطعة الأثرية.**

- البوابة ترفض قبل أي `fit`/حفظ إن لم يكن الصف `approved` ومعه `approved_by` و`approved_at` (`dataset_gate.py:311-328`)، وتُطابق `content_hash` المحسوب من الصفوف `:379-384`، وتعيد بناء الهوية `:340-345`. كل مسارات الحفظ القابلة للوصول تمرّ بهذه البوابة أعلى التيار: `main.py:318` ثم `:867`، `traders_api.py:517` ثم `:1868`، `scripts/train_traders_clean.py:208`.
- schema يمنع اعتماداً بلا دليل (`p0_dataset_registry.sql:52-58`)، وأداة الترحيل تُصدر صفوفاً `valid` بلا اعتماد (`migrations/p0_registry_migration.py:130-131`) والخطوة `:113` يدوية. أي لا يوجد اعتماد آلي صامت.
- **لكن** عند لحظة الكتابة لا يُسجَّل شيء من ذلك: 25 من أصل 26 مساراً لا تكتب `dataset_id` إطلاقاً، وصفر يكتب `content_hash` أو `approved_by/approved_at`. الميتاداتا الوحيدة التي تحمل `dataset_id` هي `models_store/XAUUSD/traders_metadata.json:8`، وتُكتب **بعد** حفظ الأوزان (:254/:273/:287 ثم :308 في `train_traders_clean.py`)؛ لا رابط ذري بينهما ولا بصمة تربطهما.

الخلاصة: الاعتماد مُثبَت في قاعدة السجل قبل التدريب، لكنه **غير مُثبَّت على النموذج/الميتاداتا**، ولا تتحقق منه دوال الحفظ نفسها.

### س2 — هل يمكن استبدال النموذج/الميتاداتا دون بوابة؟

**نعم، على ثلاث مستويات:**

1. **دوال الحفظ مفتوحة**: #1-#10 عامة وتكتب مباشرة (`open(...,'wb')` / `save_model` / `joblib.dump` / `torch.save`) دون الرجوع إلى `ContextVar` التفويض في `dataset_gate.py:100-133`. أي مستدعي جديد أو سكربت أو REPL يستطيع استبدال وزن وقت تشغيل بلا `dataset_id`.
2. **الميتاداتا منفصلة وغير مقيدة**: `training.py:158`، `train_traders_clean.py:308`، `retrain_hmm_real.py:79`، `train_m01_honest.py:166`، `build_training_dataset.py:421` تكتب ملفات JSON بأسماء ثابتة، بلا تحقق وبلا استبدال ذري (`atomic replace`)؛ الكتابة تلي الأوزان زمنياً، فانقطاع أو فشل (`training.py:264-265`) قد يترك بعض الأوزان بلا تحديث مع ميتاداتا مكتوبة.
3. **التحميل لا يتحقق من أي سند**: محمّلات `models/*` و`traders/*` تفحص وجود الملف/`_is_fitted` فقط (موثّق في `reports/model_paths_review.md:22-60`)، ولا يوجد `content_hash` خارج `dataset_gate.py` و`migrations/` و`tests/`. الاستبدال المباشر على القرص مقبول دون اكتشاف.

لا يوجد إصدار، ولا `os.replace` ذري، ولا توقيع، ولا manifest في `models_store/` (فحص الدليل: `XAUUSD/` و`traders/` و`hmm_*`).

---

## 4) الاستثناءات والملاحظات المسجَّلة

- **E1 — أثر واحد فقط يحمل معرّفاً:** `models_store/XAUUSD/traders_metadata.json:8` فيه `ds_2873c9c9c4f6c5bdc68ca862`، بينما النسخة القديمة `traders_metadata.json.backup-20261123-025443:8` تحمل `ds_bf6bab9b0711b664349e3da8`. تغيّر السند بلا بصمة محتوى يؤكد الملاحظة #2.
- **E2 — انحراف عقد الميزات:** `models_store/XAUUSD/feature_names.json:1` يحمل 41 اسماً منها `session_overlap` ولا يحمل `eco_*`، بينما عقد البناء 43 في `dataset_gate.py:31-42` وعقد الإدخال 40 في `:45-47`، وميتاداتا الأرشيف تقول 43 مع eco (`traders_metadata.json:59-64`). ليس تجاوزاً للبوابة لكنه دليل على أن الميتاداتا ليست مصدر الحقيقة.
- **E3 — فشل حفظ مبتلع:** `training.py:264-265` يسجّل خطأً ويكمل؛ قد يُكتب `feature_names.json` `:158` بينما بعض الأوزان لم تُحدَّث.
- **E4 — حفظ مزدوج:** `traders_api.py:1968` و`:1973` يكتبان نفس الملف قبل/بعد الباكتيست؛ لا إصدار ولا سند في أي منهما.
- **E5 — تعديل بيانات تحت معرّف معتمد:** `build_training_dataset.py:408-413` يحذف ويعيد إدراج صفوف لنفس `dataset_id`. البوابة تكتشفه عند التدريب التالي (`dataset_gate.py:379-384`) لكن صف السجل يبقى `approved` حتى ذلك الحين.
- **E6 — اعتماد المسارات المُعطَّلة على سطر واحد:** #19-#26 محمية بـ`disabled_path` في بداية `main()` فقط (`retrain_hmm_real.py:52`، `train_lstm.py:81`، `train_baseline.py:194`، `train_m01_honest.py:111`). إزالة أي سطر تعيد فتح مسار حفظ بلا بوابة.
- **E7 — MLflow أيضاً بلا سند:** `xgboost_direction.py:180-186`، `lightgbm_regime.py:222-223`، `lstm_sequence.py:276-277` تسجّل مقاييس/أوزان بلا `dataset_id`/`content_hash`، وكلها داخل `try/except` صامت.
- **E8 — مستبعدة من العدّ:** كتابات Redis الحالة (`traders/trade_memory.py:472,497,498,702`)، سجل الباكتيست (`traders_api.py:2796`)، مخرجات `scripts/shadow_evaluate.py:164`، وكل تقارير `reports/`؛ لا تحفظ نموذجاً ولا ميتاداتا نموذج.

---

## 5) الخلاصة

26 مسار حفظ في النطاق: **10 دوال `save` بلا بوابة، 8 مواقع قابلة للوصول ببوابة أعلى التيار، 8 مواقع مُعطَّلة**. من بين الـ26 كُتب `dataset_id` في واحد فقط، و`content_hash` في صفر، وإثبات اعتماد/توقيع في صفر. الاعتماد يُفحص في السجل قبل التدريب، لكنه لا يُثبَّت على القطعة الأثرية، والتحميل لا يتحقق من أي شيء — لذلك استبدال النموذج أو الميتاداتا ممكن دون بوابة.

لم يُجرَّب أي تنفيذ: التدقيق ساكن بالكامل، بلا خدمات، بلا قاعدة حية، بلا توقيع، وبلا تعديل مصدر أو إعداد أو أرشيف.
