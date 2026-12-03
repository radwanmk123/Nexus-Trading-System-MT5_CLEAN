# تعاريف جلسات التداول — تحقّق ساكن، حكم، وتعريف canonical واحد

**النطاق:** `shared/sessions.py:33-48` (حالة `21 UTC = OFF_HOURS`) مقابل التعاريف الثلاثة المتنافسة:
`session_tagger` (الدالة `tag_session` / `get_current_session`) و`tag_dataframe` (نفس الملف، خوارزمية مختلفة) و`detect_session`.
**المنهج:** قراءة مصدر ساكنة + اشتقاق ساعة-بساعة لمنطق الدوال الثلاث كما هو مكتوب. لا تشغيل خدمة/API/اختبار، لا قاعدة حية، لا تعديل أي ملف مصدر أو إعداد أو بيانات. الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/sessions_to_hakam.md`.

---

## الحكم في سطرين

**اعتماد `shared/sessions.py:33-48` (`detect_session`) كتعريف canonical وحيد، مع إبقاء `21:00–22:00 UTC = OFF_HOURS` كما هو** (هو فجوة مقصودة بين إغلاق نيويورك 21 وفتح سيدني 22، متطابقة مع `config/sessions.yaml:57-65` و`services/nexus_agents/prompts/session_governor.yaml:15` و`shared/constants.py:124`). التعاريف الأخرى تُخفَّض إلى **مشتقّات عرض/ميزات** تُفوِّض إلى المصدر الوحيد، ولا يُعدَّل أي منها بلا إعفاء موقّع (القسم 6).

> تنبيه: `21 UTC = OFF_HOURS` ليس الخطأ. الخطأ هو أن `tag_session` لا يُرجع `OVERLAP` إطلاقاً، وأن `tag_dataframe` يُرجع `OVERLAP` عند الساعة 07، وأن سجلّ التدريب لا يحسب `session_overlap` أصلاً بينما الحساب الحي يحسبه.

---

## 1) مصفوفة التعاريف الثلاثة (`path:line`)

| # | التعريف | الحجة/المدخل | قاعدة الاختيار | path:line | النتيجة العملية |
|---|---|---|---|---|---|
| A | `session_tagger.tag_session` / `get_current_session` | `datetime` يُقرأ `.hour` مباشرة | **أول تطابق** في ترتيب القاموس؛ `OVERLAP` ليس اسماً بل علم منفصل | `services/nexus_features/session_tagger.py:19-24`، `:43-46`، `:51-57`، `:89-108`، `:111-114` | 00–05 → `SYDNEY`، 07 → `TOKYO`، 12–15 → `LONDON` + `is_overlap=True` |
| B | `tag_dataframe` | عمود `timestamp` يُحوَّل `utc=True`، أو `DatetimeIndex.hour` | **آخر كتابة** في حلقة الجدول، ثم إعادة كتابة قاطعة للـ`OVERLAP` (بما فيها `TOKYO_LONDON` 07–08) | `services/nexus_features/session_tagger.py:60-86` (الحلقة `:73-78`، التراكب `:80-83`) | 00–06 → `TOKYO`، 07 → `OVERLAP`، 12–15 → `OVERLAP` |
| C | `shared.sessions.detect_session` | `int` ساعة UTC (أو ساعة الآن UTC) | **سلسلة أولوية صريحة**: OVERLAP → LONDON → NEW_YORK → TOKYO → SYDNEY → OFF_HOURS | `shared/sessions.py:33-48` (`:38`، `:40`، `:42`، `:44`، `:46`، `:48`) | تقسيم كامل بلا فجوات: 00–06 `TOKYO`، 07–11 `LONDON`، 12–15 `OVERLAP`، 16–20 `NEW_YORK`، 21 `OFF_HOURS`، 22–23 `SYDNEY` |

**ملاحظة مصدرية حاسمة:** ترويسة `session_tagger.py:5-6` تدّعي أن جداولها «مأخوذة من الثوابت المشتركة مع قيم افتراضية مطابقة لـ`sessions.yaml`»، لكن الملف يستورد `SessionName` فقط (`session_tagger.py:16`) ويُعيد تعريف قاموسه يدوياً في `:19-24` — أي أن الادّعاء غير صحيح ساكنياً. كذلك `_SESSION_SCHEDULE` في `shared/sessions.py:23-30` **غير مستخدم** في `detect_session`؛ هو جدول وثائقي ميت يوحي بأن سيدني 22–06 بينما السلسلة `:44-45` تعطي 00–06 إلى طوكيو.

---

## 2) الجدول ساعة-بساعة (اشتقاق من الكود كما هو، لا من النية)

| UTC | A `tag_session` | B `tag_dataframe` | C `detect_session` | سبب الاختلاف |
|---:|---|---|---|---|
| 00–05 | `SYDNEY` | `TOKYO` | `TOKYO` | A يأخذ أول تطابق؛ `SYDNEY` أول القاموس `:20` و `_in_range` يغطي `h<6` (`:43-46`) |
| 06 | `TOKYO` | `TOKYO` | `TOKYO` | `end=6` حصري ⇒ خرجت سيدني |
| 07 | `TOKYO` | `OVERLAP` | `LONDON` | B يطبّق `TOKYO_LONDON 7-8` (`session_tagger.py:27`)؛ C لا يعترف بهذا التراكب |
| 08–11 | `LONDON` | `LONDON` | `LONDON` | متطابق |
| 12–15 | `LONDON` | `OVERLAP` | `OVERLAP` | A لا يُرجع `OVERLAP` أبداً (قاموسه لا يحتويه؛ `:54-57`) |
| 16–20 | `NEW_YORK` | `NEW_YORK` | `NEW_YORK` | متطابق |
| 21 | `OFF_HOURS` | `OFF_HOURS` | `OFF_HOURS` | الفجوة الوحيدة؛ متطابق مع `config/sessions.yaml:57-59` |
| 22–23 | `SYDNEY` | `SYDNEY` | `SYDNEY` | متطابق |

**عدد الساعات المختلفة:** A مقابل C يختلف في **11 ساعة** (00–05 و07 و12–15)؛ B مقابل C يختلف في **ساعة واحدة** (07)؛ A مقابل B يختلف في **11 ساعة**.

---

## 3) سجل التعارضات مع الحكم (`path:line`)

| # | التعارض | `path:line` | الأثر | الحكم |
|---|---|---|---|---|
| C1 | `tag_session` (حيّ) يعطي `SYDNEY` عند 00–05 و`LONDON` عند 12–15، بينما بوابة المخاطر تعطي `TOKYO`/`OVERLAP` | `services/nexus_features/session_tagger.py:51-57`, `:89-108` ↔ `shared/sessions.py:38-45`; المستهلك الحي `services/nexus_features/main.py:496-498`, `:665-671` | **جوهري**: مضاعِف الجلسة الحي (`0.5` و`1.0`) يختلف عن مضاعِف البوابة (`0.75` و`1.25`) في 11 ساعة | C هو canonical؛ A يصبح غلافاً تفويضياً |
| C2 | `tag_dataframe` يسمّي الساعة 07 `OVERLAP` عبر `TOKYO_LONDON`، و`detect_session` يسمّيها `LONDON` | `services/nexus_features/session_tagger.py:26-29`, `:80-83` ↔ `shared/sessions.py:40-41` | **جوهري كامن**: `OVERLAP` تُترجم إلى `london_ny_overlap` (`shared/sessions.py:59`) أي `full_power` بـ`size_multiplier 1.35` (`config/sessions.yaml:47-55`) — لو وصلت هذه التسمية لبحث الإعداد لكانت ترقية غير مبررة للمخاطر | إلغاء `TOKYO_LONDON` كتسمية جلسة؛ إبقاؤه كلافت عرض فقط |
| C3 | `session_overlap` **ميزة نموذج مُعلَنة** لكن مسار التدريب لا يولّدها | `models_store/XAUUSD/feature_names.json:1` (الاسم في الفهرس 27) ← `services/nexus_backtest/features.py:86`, `:99-100` (`ind.get("session_overlap", pd.Series(False))`)؛ بينما الحي `services/nexus_features/main.py:498` يحسبها من `is_overlap` (`session_tagger.py:111-114`) | **أخطر انحراف**: Train=False دائماً / Serve=True عند 07 و12–15 ⇒ train–serve skew في مدخل نموذج. `scripts/train_m01_honest.py:65`, `:67-69` يستبعد `session` لا `session_overlap`، لكن `tag_dataframe` لا يضيف العمود أصلاً (`session_tagger.py:60-86`) | لا يُصلَح بإضافة عمود تلقائياً؛ أي تغيير يتطلب إعادة تدريب + إعادة اعتماد dataset (إعفاء E5) |
| C4 | `21 UTC` تحليل متناقض في وكيل الجلسة: الدالة الخام تُرجع `SYDNEY`، والتوفيق مع canonical لا يفعل شيئاً لأن canonical `OFF_HOURS` | `services/nexus_agents/agents/session_governor.py:214` (`hour >= 21`), `:59-62` (شرط `canonical != "OFF_HOURS"`), `:108`; `services/nexus_agents/graph.py:199-204` | حالة الوكيل عند 21 = `SYDNEY` ⇒ بوابة الرسم البيان لا توقف، لكن البوابة الصلبة المستقلة توقف (`services/nexus_risk/main.py:792-809`). دفاع طبقي يعمل، لكن السجلّات والـLLM يريان جلسة خاطئة | توحيد الحكم: `active_session` يأخذ C دائماً عند أي خلاف؛ C4 لا يُصلَح خارج إعفاء E1/E7 |
| C5 | جدول `sessions.yaml` يعلن `SYDNEY 22–06` بينما `detect_session` يعطي 00–06 لـ`TOKYO` | `config/sessions.yaml:7-9`, `:17-19` ↔ `shared/sessions.py:44-47` (`:23-30` جدول ميت) | اختلاف في التقارير ومضاعِفات ML (`shared/sessions.py:67-75`)، لا في البوابة (`ALLOWED_SESSIONS` تستبعد الاثنين افتراضياً: `services/nexus_risk/main.py:151-155`) | توثيق الأولوية صراحةً في C؛ تعديل ترتيب YAML أو السلسلة يحتاج E3 |
| C6 | تحويل التوقيت غير متسق داخل `tag_dataframe` نفسها | `services/nexus_features/session_tagger.py:63-70` (عمود صريح → `utc=True`؛ `DatetimeIndex` → `.hour` خام) و`:51-53` (`tag_session` يقرأ `.hour` بلا تحويل) | تسمية خاطئة لأي طابع زمني محلي/وسيطي | canonical يأخذ لحظة UTC صحيحة؛ التحويل عند الحدود فقط (القسم 5) |
| C7 | سجلّ الصفقات يوسم الجلسة بساعة زمن الوسيط الخام | `services/nexus_data/execution_journal.py:134`, `:137-138`, `:151` ↔ `ops/agent/B01_AUDIT_REPORT.md:103` (الشموع/أزمنة MT5 = UTC+2 ويُسمّى UTC داخلياً) | تحليل `by_session` (`services/nexus_ml/traders/trade_memory.py:230`) مزاح بساعة شتاءً وبساعتين صيفاً | لا إعادة وسم بأثر رجعي بلا E4 |
| C8 | انحرافات عرض/نصوص ثانوية | `dashboard/src/components/windows/SessionClock.tsx:25-34` (`TOKYO 0–9`، تراكب `SYDNEY–TOKYO 0–6`)؛ `services/nexus_agents/prompts/session_governor.yaml:23` (إغلاق الجمعة 20:00) ↔ `config/sessions.yaml:70` (23:30)؛ `shared/constants.py:117-125` (جدول «مهجور» ما زال مُصدَّراً في `shared/__init__.py:33`, `:115`) | واجهة/ prompting فقط | تُواءَم مع C دون إعفاء (تغيير وصفة لا سلوك بوابة) |
| C9 | `NEXUS_ALLOW_OFF_HOURS` / `NEXUS_ALLOWED_SESSIONS` تجعل `OFF_HOURS` قابلاً للتعطيل على مستوى العملية | `.env.example:17`؛ `services/nexus_risk/main.py:147-155`, `:793-809` | تغيير فعلي في التعرّض للمخاطر عند 21 UTC | أي رفع لهذه القيم يحتاج E1 |

**ما ليس تعارضاً:** `services/nexus_ml/traders/trading_mode.py:37-42` و`services/nexus_ml/traders/trade_memory.py:46-47` و`services/nexus_agents/agents/session_governor.py:21` تفوّض إلى `shared.sessions` بالفعل؛ هذا هو النمط المطلوب تعميمه.

---

## 4) التعريف canonical المقترح (لا تنفيذ هنا)

1. **المصدر الوحيد:** `shared.sessions.detect_session` (`shared/sessions.py:33-48`). كل مستهلك يستدعي `detect_session(utc_hour)` أو `detect_session_now()` (`:51-52`)، بنمط `trading_mode.py:37-42` الحالي. لا قاموس جلسات محلي في أي خدمة.
2. **المدخل:** لحظة UTC حقيقية، `timezone-aware`. أي طابع زمني محلي/وسيطي يُحوَّل إلى UTC **قبل** استخراج `.hour`. لا يُمرَّر `closed_at.hour` ولا `DatetimeIndex.hour` خاماً (`execution_journal.py:151`, `session_tagger.py:65`).
3. **التقسيم (حصري/ثابت):** `TOKYO 00–06` · `LONDON 07–11` · `OVERLAP 12–15` · `NEW_YORK 16–20` · `OFF_HOURS 21` · `SYDNEY 22–23`. ساعة واحدة بالضبط لكل لحظة، بلا ثغرات وبلا ازدواج.
4. **الأولوية المعلَنة:** `OVERLAP > LONDON > NEW_YORK > TOKYO > SYDNEY > OFF_HOURS` كما تُطبِّقها السلسلة `:38-48`. يُضاف هذا صراحةً إلى docstring `:34` (الذي يذكر اليوم `OVERLAP` فقط)، ويُعلَّم `_SESSION_SCHEDULE` `:23-30` كوثيقة غير مُنفِّذة لا كمصدر.
5. **`OFF_HOURS`:** تبقى `21:00–22:00 UTC` فقط (`config/sessions.yaml:57-59`، `services/nexus_agents/prompts/session_governor.yaml:15`، `shared/constants.py:124`). هي الفجوة بين إغلاق نيويورك وفتح سيدني، وليست «كل ما عدا الجلسات الأربع» — لأن الجداول الأصلية متداخلة أصلاً.
6. **`OVERLAP`:** `12:00–16:00 UTC` فقط. تراكب `07:00–08:00` (`TOKYO_LONDON`) يبقى **علم عرض** لا قيمة `session`، لأنه لا مفتاح له في `config/sessions.yaml` ولا معامل حجم في `shared/sessions.py:67-75` ولا في `session_to_key` `:55-63`.
7. **العلم المنفصل:** إن لزم `session_overlap` كخاصية، يُشتقّ من نفس الدالة كـ`(canonical == OVERLAP)` في التدريب والحي معاً — لا من `_OVERLAP_RANGES` ولا من `is_overlap` الحالي.
8. **DST:** لا تُحرَّك الحدود مع التوقيت الصيفي أبداً؛ الجداول UTC ثابتة طوال السنة. جدول التحويل أدناه للقراءة البشرية ولتحويل زمن الوسيط عند الاستيعاب فقط.

---

## 5) جدول تحويل DST (شتوي/صيفي)

### 5.1 تواريخ التحول لسنة 2026 (للتحويل فقط — لا للجداول)

| المنطقة | الشتوي | الصيفي | بداية الصيفي (UTC) | العودة للشتوي (UTC) | مصدر/حالة |
|---|---|---|---|---|---|
| لندن (EU) | `UTC+00` GMT | `UTC+01` BST | **2026-03-29 01:00 UTC** | **2026-10-25 01:00 UTC** | قاعدة آخر أحد من مارس/أكتوبر |
| نيويورك (US) | `UTC−05` EST | `UTC−04` EDT | **2026-03-08 07:00 UTC** | **2026-11-01 06:00 UTC** | قاعدة أحد مارس الثاني / أحد نوفمبر الأول |
| وسيط MT5 (OneRoyal) | `UTC+02` (مؤكَّد) | `UTC+03` (مُستنتَج، غير موثَّق) | يتبع EU غالباً | كما في لندن | `ops/agent/B01_AUDIT_REPORT.md:103` يثبت +2 شتاءً؛ `docs/progress.json:878-880` يثبت «إزاحة شتوية +2» ويترك تدقيق الصيف مفتوحاً |

**نوافذ عدم التزامن 2026:** `2026-03-08 07:00 → 2026-03-29 01:00 UTC` (أمريكا صيفي وأوروبا شتوي) و`2026-10-25 01:00 → 2026-11-01 06:00 UTC` (العكس). في هاتين النافذتين لا يجوز استخدام «الوقت المحلي» لتحديد الجلسة إطلاقاً؛ يُستخدم UTC فقط. عند لحظة التحول نفسها يُحوَّل اللحظة لا رقم الساعة (`01:00/02:00` محلياً غير موجود أو تتكرر).

### 5.2 نظير كل نافذة canonical بالتوقيت المحلي

العمودان بعد اسم الجلسة: **شتوي / صيفي**. «يوم سابق» و«يوم تالٍ»، «+1ي» تعني اليوم التالي.

| UTC (canonical) | الجلسة canonical | لندن شتوي / صيفي | نيويورك شتوي / صيفي | وسيط MT5 شتوي / صيفي |
|---|---|---|---|---|
| `00–05` | `TOKYO` | `00–05` / `01–06` | `19–00 (يوم سابق)` / `20–01 (يوم سابق)` | `02–07` / `03–08` |
| `06` | `TOKYO` | `06` / `07` | `01` / `02` | `08` / `09` |
| `07–11` | `LONDON` | `07–11` / `08–12` | `02–06` / `03–07` | `09–13` / `10–14` |
| `12–15` | `OVERLAP` | `12–15` / `13–16` | `07–10` / `08–11` | `14–17` / `15–18` |
| `16–20` | `NEW_YORK` | `16–20` / `17–21` | `11–15` / `12–16` | `18–22` / `19–23` |
| `21` | `OFF_HOURS` | `21` / `22` | `16` / `17` | `23` / `00 (+1ي)` |
| `22–23` | `SYDNEY` | `22–23` / `23–00` | `17–18` / `18–19` | `00–01 (+1ي)` / `01–02 (+1ي)` |

**قاعدة الاستيعاب:** لتحويل شمعة/صفقة إلى UTC: `UTC = broker_time − 2h` شتاءً، `− 3h` صيفاً (المعامل الصيفي **غير موثَّق** في هذه المساحة → E4). بعد التحويل يُطبَّق الجدول أعلاه. مثال: شمعة وسيط `23:50` يوم الجمعة شتاءً = `21:50 UTC` ⇒ `OFF_HOURS` (لا `SYDNEY`) — بينما `session_governor.py:214` يعطي 21 UTC = `SYDNEY` خطأً في الأيام العادية (يوم الجمعة `:189` يعطي `OFF_HOURS` بشكل صحيح).

> التاريخ اليوم 2026-11-28 يقع بعد عودة أمريكا (2026-11-01) وأوروبا (2026-10-25): كلا المنطقتين على التوقيت الشتوي الآن.

---

## 6) ما الذي يحتاج إعفاءً موقّعاً

**قاعدة الحكم:** كل تغيير يمسّ (أ) قرار المخاطر/السماح بالتداول، أو (ب) ميزة/هوية dataset مُعتمدة، أو (ج) الاصطلاح الزمني للبيانات التاريخية — لا يُنفَّذ بإجراء هندسي عابر؛ يحتاج إعفاءً موقّعاً من حَكَم (ومعامل مخاطر/بيانات حيث يلزم). البقية توثيق/عرض فقط.

| # | البند الذي يحتاج إعفاءً موقّعاً | `path:line` | لماذا |
|---|---|---|---|
| **E1** | تغيير نافذة `OFF_HOURS` (21–22 UTC) أو رفع `NEXUS_ALLOW_OFF_HOURS` / توسيع `NEXUS_ALLOWED_SESSIONS` | `.env.example:17`؛ `shared/sessions.py:48`؛ `config/sessions.yaml:57-65`؛ `services/nexus_risk/main.py:147-155`, `:793-809` | يغيّر التعرّض للمخاطر مباشرة؛ البوابة بُنيت خصيصاً لمنع صفقة 00:30 (`main.py:147-149`) |
| **E2** | اعتبار `07–08 TOKYO_LONDON` جلسة `OVERLAP` كاملة أو إضافة مفتاح/config/multiplier جديد | `services/nexus_features/session_tagger.py:26-29`, `:80-83`؛ `config/sessions.yaml:47-55`؛ `shared/sessions.py:59`, `:72-73` | يمنح الساعة 07 معامل `full_power 1.35` بدل `london 1.0` |
| **E3** | نقل ملكية `00–06` من `TOKYO` إلى `SYDNEY` (أو العكس) في سلسلة الأولوية أو في `sessions.yaml` | `shared/sessions.py:44-47`؛ `shared/sessions.py:23-30`؛ `config/sessions.yaml:7-19`؛ `services/nexus_agents/prompts/session_governor.yaml:10-11` | يغيّر مُعاملات ML (`:67-75`) ونتائج التحليل حسب الجلسة؛ متناقض أصلاً بين الكود والـYAML |
| **E4** | إعادة وسم/تحويل الشموع والصفقات التاريخية من زمن الوسيط إلى UTC حقيقي (−2/−3)، وتثبيت الإزاحة الصيفية | `ops/agent/B01_AUDIT_REPORT.md:103`؛ `docs/progress.json:878-880`؛ `services/nexus_data/execution_journal.py:134`, `:151`؛ `services/nexus_ml/dataset_gate.py` (هوية/تجزئة الـdataset) | تغيير عقد بيانات وهوية dataset المعتمدة وتجزئتها؛ يبطل المقارنات التاريخية ويحتاج إعادة تسجيل dataset. الإزاحة الصيفية +3 **غير مؤكدة** ساكنياً |
| **E5** | تغيير دلالة/مصدر ميزة `session_overlap` أو `session` في مسار التدريب | `services/nexus_backtest/features.py:86`, `:99-100`؛ `services/nexus_features/main.py:496-498`؛ `models_store/XAUUSD/feature_names.json:1` (الفهرس 27)؛ `scripts/train_m01_honest.py:65`, `:67-69` | يغيّر توزيع مدخل النموذج بين Train وServe؛ يستوجب إعادة تدريب + بوابة dataset من جديد (حتى والوضع الحالي shadow-only: `docs/ACCEPTANCE_Q21.md:27-31`) |
| **E6** | اعتماد جلسات متحركة بالتوقيت المحلي/الصيفي بدل جداول UTC الثابتة | `config/sessions.yaml:3`؛ `shared/sessions.py:5`؛ `dashboard/src/components/windows/SessionClock.tsx:25-34` | يكسر قابلية المقارنة عبر السنة ويتطلب إعادة تعريف كل `path:line` أعلاه |
| **E7** | السماح بـ`state["session"]` من المُستدعي كمرجع للبوابة بدل ساعة الخادم المستقلة | `services/nexus_agents/agents/session_governor.py:59-62`, `:108`؛ `services/nexus_agents/graph.py:199-204`؛ `services/nexus_risk/main.py:792-795` | يعيد فتح ثغرة تجاوز الجلسة التي أُغلقت عمداً (`main.py:147-149`) |

**لا يحتاج إعفاءً (توحيد توثيقي/عرض فقط بعد موافقة على C):** تعديل نص `docstring` في `shared/sessions.py:34` و`:5`؛ حذف/تعليم `_SESSION_SCHEDULE` `:23-30` و`SESSION_HOURS_UTC` `shared/constants.py:117-125` كمراجع غير مُنفِّذة؛ جعل `session_tagger.py:19-29` يستورد من `shared.sessions`؛ توحيد `SessionClock.tsx:25-34` و`session_governor.yaml:23` مع `config/sessions.yaml:70`؛ إضافة اختبارات وحدة للجدول ساعة-بساعة ولتطابق Train/Serve. هذه لا تغيّر بوابة ولا dataset.

---

## 7) ما ينقص لإثبات الحكم (مقترح بلا تنفيذ)

1. اختبار وحدة يُثبت أن `detect_session(h)` يعطي نفس الجدول في القسم 2 لكل `h ∈ 0..23`، وأن `tag_dataframe`/`tag_session` يفوّضان إليه (حالياً لا يوجد أي اختبار للجلسة: `tests/test_shared/test_constants.py:43-52` يفحص العدد والمدى فقط).
2. اختبار train/serve يتحقق أن `session_overlap` في مسار `services/nexus_backtest/features.py:99-100` يساوي نظيره في `services/nexus_features/main.py:498` لنفس اللحظة — سيفشل اليوم عند 07 و12–15.
3. اختبار تحويل DST على لحظات `2026-03-08T07:00Z`، `2026-03-29T01:00Z`، `2026-10-25T01:00Z`، `2026-11-01T06:00Z` وعلى شمعة وسيط `23:50` شتاءً/صيفاً، بلا قاعدة حية وبلا خدمة.

## سجل التنفيذ

- تحليل ساكن بحت: لا خدمة/API/TestClient، لا قاعدة بيانات حية، لا تشغيل اختبارات.
- لم يُعدَّل أي ملف مصدر أو إعداد أو بيانات. الملفان الوحيدان المكتوبان: `reports/session_definitions.md` و`notes/sessions_to_hakam.md`.
- الإزاحة الصيفية `UTC+3` للوسيط **استنتاج لا دليل ساكن**؛ وردت في الجدول موسومة كذلك بانتظار E4.
