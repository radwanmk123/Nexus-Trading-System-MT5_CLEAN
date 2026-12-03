# تقرير تماثل التدريب/الخدمة — Train / Serve Parity

**نوع الفحص:** ساكن (static) فقط — قراءة ملفات مصدر/JSON، بلا قاعدة بيانات حيّة، بلا استدعاء خدمات، بلا تشغيل نماذج، بلا تعديل أي ملف كود.
**المرجع:** `services/nexus_ml/dataset_gate.py:45-47` → `MODEL_INPUT_FEATURE_NAMES_40` (مشتقة من عقد البناء 43 بحذف `eco_*`).

---

## 1. قائمة الإدخال الـ40 (المرجع)

الترتيب أدناه هو الترتيب الذي تفرضه البوابة صراحةً عند بناء مصفوفة `X` (`dataset_gate.py:458-476`).

| # | الاسم | # | الاسم |
|---:|---|---:|---|
| 1 | ema_9 | 21 | ichi_conversion |
| 2 | ema_21 | 22 | ichi_base |
| 3 | ema_50 | 23 | ichi_span_a |
| 4 | ema_200 | 24 | ichi_span_b |
| 5 | rsi | 25 | trend_strength |
| 6 | macd | 26 | trend_score |
| 7 | macd_histogram | 27 | atr_normalized |
| 8 | macd_signal | 28 | close |
| 9 | bb_lower | 29 | atr_14 |
| 10 | bb_mid | 30 | tick_imbalance_20 |
| 11 | bb_upper | 31 | tick_imbalance_5 |
| 12 | bb_bandwidth | 32 | dxy_level |
| 13 | bb_pct_b | 33 | dxy_change_5d |
| 14 | stoch_k | 34 | dxy_rsi_14 |
| 15 | stoch_d | 35 | dxy_trend_score |
| 16 | vwap | 36 | us10y_level |
| 17 | atr | 37 | us10y_change_5d |
| 18 | adx | 38 | gold_dxy_divergence |
| 19 | di_plus | 39 | corr_gold_dxy_20 |
| 20 | di_minus | 40 | cross_asset_signal_pts |

عقد البناء 43 يضيف في النهاية: `eco_min_to_next_high`, `eco_surprise_last24h`, `eco_events_24h_back` (`dataset_gate.py:31-42`, `:41`).

---

## 2. الحكم الإجمالي

| الجانب | الحكم | تغطية الأسماء | ملخص |
|---|---|---|---|
| بوابة التدريب (المرجع) | **مرجع** | 40/40 | `dataset_gate.py:31-47`، `:347-355`، `:403-409` |
| الخدمة الحيّة — مستهلك Redis + `GET /api/features` | **منحرف** | 40/40 موجودة | 7 مفاتيح إضافية، و4 انحرافات في دلالة القيم، وترتيب حمولة مختلف |
| الخدمة الحيّة — `POST /api/features/calculate` | **منحرف** | 24/40 | 16 اسمًا غير موجودة في `features`؛ تظهر ضمن كائنات منفصلة اختيارية |
| باني التدريب — `models_store/XAUUSD/feature_names.json` (41) | **منحرف** | 40/41 | `session_overlap` إضافي، والباني لا يحسبه ⇒ فشل البناء |
| باني التدريب — عقد الـ43 القديم | **منحرف (متعمّد)** | 40/43 | `eco_*` مستبعدة من الإدخال تصميميًا، لكنها تُبنى وتُخزَّن |

---

## 3. جدول الانحرافات (مع `path:line`)

| # | النوع | العنصر | المرجع في البوابة | الجانب الآخر | `path:line` | الأثر |
|---:|---|---|---|---|---|---|
| 1 | اسم مفقود / إضافة | `session_overlap` | غير موجود في الـ40 (`dataset_gate.py:45-47`) | موجود في الخدمة الحيّة وفي قائمة الباني | `services/nexus_features/main.py:496-498`؛ `models_store/XAUUSD/feature_names.json:1` (الموضع 28) | **حرج**: النموذج/الباني ينتظر 41 عمودًا والبوابة تُخرج 40 |
| 2 | إضافة (مفتاح) | `trend_direction` | — | تُضيفه الخدمة قبل `trend_strength` | `services/nexus_features/main.py:486-489` | مفتاح حيّ إضافي؛ لا يؤثر على الـ40 إذا جرى المحاذاة بالاسم |
| 3 | إضافة (مفتاح) | `vol_regime` | — | تُضيفه الخدمة بعد `atr_normalized` | `services/nexus_features/main.py:491-494` | كما أعلاه |
| 4 | إضافة (مفتاح) | `session` | — | من `tag_dataframe` ثم يُعاد تعيينه | `services/nexus_features/main.py:482`, `:496-498`؛ `services/nexus_features/session_tagger.py:60-86` | قيمة نصية داخل الحمولة |
| 5 | إضافة (مفتاح) | `gold_yield_regime`, `cross_asset_source`, `cross_asset_updated` | — | تُضاف ضمن حزمة cross-asset بين `gold_dxy_divergence` و`corr_gold_dxy_20` | `services/nexus_features/cross_asset.py:293-310`؛ `services/nexus_features/main.py:512-516` | ترتيب الحمولة الكاملة يختلف عن ترتيب البوابة |
| 6 | ترتيب مختلف (الحمولة لا الأسماء المشتركة) | ترتيب مفاتيح 40 + إضافات | ترتيب ثابت صارم | ترتيب إدراج dict في الخدمة: `trend_direction` → `trend_strength` → `trend_score` → `atr_normalized` → `vol_regime` → `session` → `session_overlap` → `close` … | `dataset_gate.py:458-476` مقابل `services/nexus_features/main.py:484-524` | **الترتيب النسبي للأسماء الـ40 المشتركة مطابق**؛ الاختلاف حاصل بسبب المفاتيح المُدرجة بينها. الخدمة لا تفرض ترتيبًا، والمحاذاة تتم بالاسم: `services/nexus_ml/ensemble.py:120-127` |
| 7 | ميزة مشتقة — دلالة | `trend_strength`, `trend_score` | قيم حقيقية متوقعة (`dataset_gate.py:25-26` في الاسم فقط) | الحيّة: `detect_trend(df).strength` و`calculate_trend_score(df)`؛ التدريب: **صفر ثابت** | `services/nexus_features/main.py:486-489`؛ `services/nexus_features/trend_analyzer.py:27-29`, `:118-138` مقابل `scripts/build_training_dataset.py:123-130` | **عالي**: النموذج يتعلم إشارتين صامتتين ثم يستقبل قيمًا حقيقية |
| 8 | ميزة مشتقة — دلالة | 9 ميزات cross-asset: `dxy_level`, `dxy_change_5d`, `dxy_rsi_14`, `dxy_trend_score`, `us10y_level`, `us10y_change_5d`, `gold_dxy_divergence`, `corr_gold_dxy_20`, `cross_asset_signal_pts` | أسماء في الـ40 (`dataset_gate.py:32-40`) | الحيّة: yfinance/Redis أو proxy ديناميكي؛ التدريب: **صفر ثابت** | `services/nexus_features/main.py:509-518`؛ `services/nexus_features/cross_asset.py:202-326` مقابل `scripts/build_training_dataset.py:123-130` | **عالي**: نفس انحراف الاتجاه، وبصمة cross-asset حيّة لا تُقابل في التدريب |
| 9 | ميزة مشتقة — دلالة جزئية | `corr_gold_dxy_20` | الاسم يوحي بارتباط rolling فعلي | الحيّة تحسب `-dxy_trend` كبديل، لا ارتباط 20 شمعة فعلي | `services/nexus_features/cross_asset.py:247-255`, `:305` | **متوسط**: حتى الحيّة نفسها لا تطابق دلالة الاسم/التدريب (التدريب صفر) |
| 10 | ميزة مشتقة — دلالة جزئية | `tick_imbalance_20`, `tick_imbalance_5` | `dataset_gate.py:30` | الحيّة: نسبة حجم الشراء في `tail(window)` مع تقريب 4 خانات وبديل بعدّ الشموع؛ التدريب: `rolling(window)` مع `fillna(0.5)` | `services/nexus_features/main.py:503-507`, `:747-763` مقابل `scripts/build_training_dataset.py:117-122` | **متوسط**: نفس الفكرة، قيم مختلفة عند volume=0 وبسبب التقريب |
| 11 | ميزة مشتقة — دقة | `atr_normalized` | `dataset_gate.py:27` | كلاهما يستخدم `calculate_atr_normalized`، لكن الحيّة تُقرّب إلى 6 خانات عبر `_safe_float` | `services/nexus_features/main.py:491-493`, `:766-773`؛ `services/nexus_features/volatility.py:28-33` مقابل `scripts/build_training_dataset.py:114-116` | **منخفض**: فرق رقمي صغير |
| 12 | إضافة اختيارية في الباني | `spread_real` | غير موجود في الـ40 ولا في الـ43 | يُضاف عند `--with-spread` في الباني | `scripts/build_training_dataset.py:155-177`, `:371-375` | **منخفض/مشروط**: يغيّر بصمة المخطط عند تفعيله؛ الخدمة لا تُصدره في `main.py` |
| 13 | إضافة متعمّدة (استبعاد) | `eco_min_to_next_high`, `eco_surprise_last24h`, `eco_events_24h_back` | مستبعدة من إدخال الـ40 بـ`not n.startswith("eco_")` | الباني يبنيها مع `--with-economic`، والخدمة تُصدرها دائمًا | `dataset_gate.py:11`, `:44-47`, `:41`؛ `scripts/build_training_dataset.py:179-184`, `:189-256`؛ `services/nexus_features/main.py:520-525` | **تصميمي**: مقبول فقط إذا كان الاستبعاد مقصودًا؛ لكنه يعني أن الحيّة تحمل 3 قيم لا يراها النموذج |
| 14 | انحراف في تغذية التقويم | ثلاثية `eco_*` | — | التدريب يفلتر `high` **و**`moderate`؛ الحيّة تستخدم `high` فقط بدعوى أن المتجر يخزّن `medium` | `scripts/build_training_dataset.py:198-200` مقابل `services/nexus_features/main.py:324-327`, `:343-372` | **متوسط**: حتى عند تفعيل eco في التدريب، مجموعة الأحداث مختلفة |
| 15 | فشل بنيوي (عقد غير معروف) | مخطط الـ41 | البوابة تقبل 40 أو 43 فقط، وتتحقق من الهاش المعروف | هاش ملف الـ41 = `7d8b7ddcd7165a71` غير مسجّل | `dataset_gate.py:49-53`, `:347-369`؛ `models_store/XAUUSD/feature_names.json:1` | **حرج**: أي dataset مبني بالقائمة الحالية يُرفض قبل التدريب |
| 16 | مسار خدمة ناقص | 16 اسمًا من الـ40 في `POST /api/features/calculate` | كل الـ40 مطلوبة | النقطة تُصدر `features` = الـ24 الأساسية + `session` فقط؛ الترند/التقلب يذهبان إلى كائنات منفصلة | `services/nexus_features/main.py:194-205`, `:218-260`, `:731-744` | **عالي** لهذا المسار: 24/40 فقط. المسار المعتمد للتغذية هو مستهلك Redis: `main.py:527-547` و`services/nexus_ml/traders_api.py:1825-1832` |

---

## 4. ميزات مشتقة — مقارنة دلالة (ملخّص)

| الميزة | البوابة | الخدمة الحيّة | الباني | التماثل |
|---|---|---|---|---|
| 24 مؤشرًا أساسيًا (ema/rsi/macd/bb/stoch/vwap/atr/adx/di/ichi) | بالاسم فقط | `calculate_all` | `calculate_all` — نفس الدالة | **مطابق** (`indicators.py:134-151`؛ `main.py:481`؛ `build_training_dataset.py:108`) |
| `close`, `atr_14` | بالاسم فقط | آخر close / `atr` | `feats["close"]` / `feats["atr"]` | **مطابق** (`main.py:500-501`؛ `build_training_dataset.py:115`, `:327-330`) |
| `atr_normalized` | بالاسم فقط | نفس الدالة + تقريب 6 | نفس الدالة | **مطابق تقريبًا** (انحراف 11) |
| `trend_strength`, `trend_score` | بالاسم فقط | قيم محسوبة | 0.0 | **منحرف** (انحراف 7) |
| `tick_imbalance_20/5` | بالاسم فقط | حجم مرجّح + تقريب 4 + بديل بعدّ الشموع | rolling + `fillna(0.5)` | **منحرف جزئيًا** (انحراف 10) |
| 9 × cross-asset | بالاسم فقط | قيم حيّة/Proxy | 0.0 | **منحرف** (انحراف 8، 9) |
| `eco_*` (خارج الـ40) | مستبعدة صراحةً | محسوبة دائمًا | اختيارية `--with-economic` | **منحرف تصميميًا** (انحراف 13، 14) |
| `session_overlap` (خارج الـ40، داخل ملف الـ41) | غير موجود | من وقت الجدار الحالي | غير محسوب إطلاقًا | **منحرف حرج** (انحراف 1، 15) |
| `spread_real` | غير موجود | غير مُصدر في `main.py` | اختياري | **منحرف مشروط** (انحراف 12) |

---

## 5. الحكم النهائي

- **الخدمة الحيّة (مسار مستهلك Redis / GET):** **منحرف** — الأسماء الـ40 كلها موجودة وترتيبها النسبي سليم، لكن الحمولة تحمل 7 مفاتيح إضافية، و4 مجموعات ميزات مشتقة تختلف دلالتها بين التدريب والخدمة.
- **الخدمة الحيّة (POST /calculate):** **منحرف** — 24/40 فقط في `features`؛ هذا المسار ليس مصدر التدريب المعتمد لكنه منفذ عام.
- **باني التدريب:** **منحرف** — القائمة الرسمية لديه 41 اسمًا (`session_overlap` زائد)، والباني لا يحسب هذا العمود فيفشل عند فحص الأعمدة الناقصة؛ والبوابة لا تقبل مخطط الـ41 أصلًا.

**الاستنتاج:** لا توجد مطابقة كاملة بين العقدين في الحالة الراهنة. أخطر نقطتين: (أ) انعدام `session_overlap` في البوابة مقابل وجوده في نموذج/باني الـ41، و(ب) ميزات `trend_*` وcross-asset تُدرَّب كأصفار وتُخدَم كقيم حقيقية.

**توصيات غير تعديلية للمراجع (Hakam):** توحيد المخطط على 40 أو 41 صراحةً، وإضافة `session_overlap` للبوابة أو إزالته من `feature_names.json` والباني، وحساب `trend_*`/cross-asset تاريخيًا بدل الأصفار أو إسقاطها من كلا الجانبين، وتوثيق مسار `POST /calculate` كمسار تشخيصي غير صالح للتغذية.

---

*أُعدّ هذا التقرير دون أي اتصال بقاعدة بيانات أو خدمة، ودون تعديل أي ملف مصدر. الملف الوحيد المكتوب هو هذا التقرير.*
