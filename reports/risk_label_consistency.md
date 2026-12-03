# تقرير اتساق المخاطر ↔ التسمية (A8)

**النوع:** فحص ساكن (static) فقط — قراءة ملفات مصدر/JSON/تقارير. **لا قاعدة حية، لا تشغيل خدمات، لا تشغيل تدريب/تقييم، لا تعديل أي كود أو إعداد.** الملفان الوحيدان المكتوبان هما هذا التقرير و`notes/risk_label_to_hakam.md`.
**السؤال المطروح:** بعد تعديل R-01 على `config/risk_rules.yaml`، هل قيم `tp_atr` / `sl_atr` / `cost` المستخدمة في عقد التسمية متسقة مع حدود المخاطر التنفيذية؟ وهل أي تناقض يؤثر على تدريب/تقييم النماذج أو على منع التسريب؟
**مكمّل لا بديل:** هذا التقرير يركّز على زاوية المخاطر (A8). التدقيق العام لانحرافات `label_config` موثّق أصلاً في `reports/label_config_consistency.md:56-89`؛ أُحيل إليه ولا أكرّر جدوله.

---

## 1) المرجع: ما الذي تغيّر في `config/risk_rules.yaml` (R-01)

| الحقل | القيمة بعد R-01 | السابقة | `path:line` |
|---|---:|---:|---|
| `max_risk_per_trade_pct` | **0.5** | 2.0 | `config/risk_rules.yaml:8` |
| `max_daily_loss_pct` | **2.0** | 20.0 | `config/risk_rules.yaml:12` |
| `max_weekly_drawdown_pct` | **6.0** | 25.0 | `config/risk_rules.yaml:13` |

تأكيد التعديل في طبقة التشغيل: `shared/runtime_settings.py:42-44`، `services/nexus_risk/rules_engine.py:26`,`:39`,`:58`، واختبار `tests/test_r01_risk_caps.py:24`,`:49`.

**ما لم يمسّه R-01 (وهو مادة التعارض):** `max_spread_multiplier: 4.0` (`config/risk_rules.yaml:33`)، `max_slippage_pips: 4.0` (`:34`)، `min_stop_loss_pips: 5` (`:35`)، `min_risk_reward: 1.5` (`:36`)، `sl_atr_multiplier: 0.75` (`:67`)، `tp_structure` (`:69-78`)، `session_scaling` (`:79-86`)، `vol_scaling` (`:88-100`)، `trailing_stop` (`:102-104`)، `time_exit` (`:106-109`). أي أن تعديل المخاطر غيّر «الميزانية» فقط، وترك «هندسة الهدف» كما كانت.

---

## 2) مرجع: قيم `tp_atr` / `sl_atr` / `cost` في عقد التسمية

| المصدر | `tp_atr` | `sl_atr` | `cost` | الأفق | `path:line` |
|---|---:|---:|---:|---:|---|
| سجل Dataset (`CFG43`/`CFG40`) | 1.5 | 1.0 | **0.30** | 1 (`future1`) | `migrations/p0_registry_migration.py:30-39` |
| باني Dataset (افتراضات CLI) | 1.5 | 1.0 | **0.30** | 1 | `scripts/build_training_dataset.py:354-367` (الافتراضات `:357-359`) |
| دالة الإنتاج نفسها | 1.5 | 1.0 | **0.0** | 5/15/60 موثّقة | `services/nexus_ml/labels.py:24-33`؛ `shared/label_contract.py:18-23` |
| تسمية M-01 (تجريبية) | 1.5 | 1.0 | **0.25** | 12 شمعة M5 = 60 دقيقة | `scripts/train_m01_honest.py:50-52`,`:84-85`؛ `ops/agent/M01_TRAINING_REPORT.md:11` |
| باك تست `h60/h15` | 1.5 | 1.0 | **نصف السبريد = 0.035 لـ XAUUSD** | 60/15 | `scripts/backtest_strategy.py:186-188`,`:225`,`:230`؛ `config/broker_specs.json:6`,`:16` |
| التسمية الحيّة (ق19.7) | — | — | **0.0** | 1 | `services/nexus_ml/main.py:606-608` |

> `cost` موثّق في `services/nexus_ml/labels.py:15-16` كـ«ذهاب-إياب spread+commission»، لكن يُطبَّق كـ`entry = close[t] + cost` مرة واحدة عند الدخول (`:60`)، ثم في Timeout يُشترط `close[t+h] - entry > cost` (`:88-89`) — أي خصم مزدوج في Timeout وخصم مفرد عند الحواجز. هذا الانحراف الدلالي موثّق أيضاً في `reports/label_config_consistency.md:68`,`:86`.

---

## 3) جدول التناقضات المؤثّرة (مع `path:line`)

| # | التناقض | الطرف الأوّل (المخاطر) | الطرف الثاني (التسمية/التقييم) | الأثر | الحِدّة |
|---:|---|---|---|---|---|
| **R1** | ميزانية المخاطر في التقييم = ضِعف المسموح بعد R-01 | `config/risk_rules.yaml:8` (0.5%)، `:12` (يومي 2%)، `:13` (أسبوعي 6%)؛ `shared/runtime_settings.py:42-44` | `services/nexus_decision/__init__.py:31` (`RISK_PCT=0.01`) → `services/nexus_backtest/engine.py:349-356`؛ `scripts/backtest_strategy.py:82`,`:236`؛ `docs/BACKTEST_XAUUSD_h60_gated.md:3`؛ `docs/PROGRESS_LOG.md:363` (DD 45.2% عند 1% × SL=1×ATR)؛ `ops/agent/M01_TRAINING_REPORT.md:70` يوصي بتوحيد 0.5% | كل أرقام OOS (PF/Sharpe/DD) محسوبة عند **1%** أي 2× الحد الحي؛ ومحرك الباك تست لا يطبّق قواطع 2%/6% يوماً/أسبوعاً. لا يجوز استخدام هذه النتائج كدليل قبول/نشر قبل إعادة حسابها عند 0.5% وبالقواطع. | **عالية** |
| **R2** | حاجز SL في التسمية أضيق من الوقف الحي الفعّال | `config/risk_rules.yaml:67` (`0.75`) لكن الأرضية التنفيذية `atr × 1.5`: `services/nexus_agents/agents/risk_manager.py:143-145`، `shared/sl_tp.py:85-92`؛ مع قياس الجلسة/التقلب `config/risk_rules.yaml:79-100`, `shared/sl_tp.py:81-92` | `sl_atr = 1.0`: `migrations/p0_registry_migration.py:34`، `scripts/build_training_dataset.py:358`، `services/nexus_ml/labels.py:29`، `scripts/train_m01_honest.py:51` | النموذج يتعلّم نتيجة صفقة عند وقف 1.0×ATR بينما التنفيذ يضع الوقف عند ≥1.5×ATR (ويتغيّر جلسةً/نظاماً). انحراف Train↔Serve يجعل OOS غير واصف للواقع حتى لو كانت التسمية نفسها نظيفة. | **عالية** |
| **R3** | حاجز TP ونسبة R:R غير موحّدين | `config/risk_rules.yaml:36` (`min_risk_reward: 1.5`) + بوابة R-02 `services/nexus_executor/main.py:1007-1019` + `services/nexus_risk/rules_engine.py:410-434`؛ `shared/sl_tp.py:101-108` يفرض `tp1 ≥ SL×1.5` و`tp2 ≥ SL×2.25` | `tp_atr = 1.5` مع `sl_atr = 1.0` → نسبة 1.5 بالضبط: `migrations/p0_registry_migration.py:33-34`، `services/nexus_ml/labels.py:28-29`، `scripts/backtest_strategy.py:225`,`:230`. ومع أرضية SL الحيّة يلزم TP1 ≥ 2.25×ATR. مصادر أخرى: `shared/asset_profile.py:34-35` (1.5/3.0)، `services/nexus_ml/traders/trading_mode.py:153-154` (1.5/4.0) و`:196-197` (1.5/2.5) | التسمية تتوقع جنياً عند 1.5×ATR؛ نفس الطلب بوقف حيّ ≤1.5×ATR يُرفض بوابة R-02 أو يُعاد حسابه. لا يوجد تعريف واحد لـTP بين التسمية/المخاطر/التنفيذ/المحفظة. | **عالية** |
| **R4** | نموذج التكلفة ثابت/غير رمزي ومتعارض مع حدود السبريد والانزلاق | `config/risk_rules.yaml:33-34` (سبريد حتى 4× المتوسط، انزلاق حتى 4 نقاط)؛ `config/broker_specs.json:16` XAU: 7 نقاط ⇒ ذهاب-إياب 0.07؛ `:31` BTC: 2013 نقطة ⇒ 20.13 | `cost = 0.30` (`migrations/p0_registry_migration.py:35`، `scripts/build_training_dataset.py:359`) / `0.25` (`scripts/train_m01_honest.py:52`) / `0.0` (`services/nexus_ml/labels.py:30`) / نصف سبريد 0.035 (`scripts/backtest_strategy.py:187`)؛ تطبيق غير متماثل `services/nexus_ml/labels.py:60`,`:88-89` | XAU: 0.25–0.30 = 3.6–4.3× السبريد الفعلي، و0.035 = نصف القيمة الموثّقة كذهاب-إياب. BTC: 0.30 أقل بنحو 67× من الذهاب-إياب الفعلي ⇒ أهداف متفائلة جداً. التكلفة ليست مشتقّة من سقوف المخاطر ولا من رمز الأداة. | **عالية** |
| **R5** | الهوية تعلن معاملات لا تُطبَّق، والبوابة لا تتحقق من دلالة `y` | `services/nexus_ml/dataset_gate.py:371-377` يتحقق من `label_config_hash` فقط، `:410-414` يقارن `horizon_bars` بالسجل فقط؛ `:299-321` الاعتماد اليدوي | `mode = future1` (`migrations/p0_registry_migration.py:31`) ⇒ المسار `scripts/build_training_dataset.py:144-150` يتجاهل tp/sl/cost تماماً؛ انظر `reports/label_config_consistency.md:61-69`,`:86-89` | وجود `tp_atr/sl_atr/cost` في البصمة لا يعني أن الهدف مبني على حواجز أو صافي تكلفة. أي تقييم يصف نفسه «بعد التكلفة» غير مدعوم بالبيانات المسجّلة؛ لا يوجد فحص يعيد اشتقاق `y` من المعاملات المعلنة. | **متوسطة-عالية** |
| **R6** | تعارض الأفق + غياب فاصل عزل (embargo) على حدود التقسيم — باب التسريب | `shared/label_contract.py:18-23` (`live_history=1`، triple barrier 5/15/60)؛ `config/risk_rules.yaml:106-109` (عقد 5–60 دقيقة)؛ `services/nexus_ml/dataset_gate.py:416-424` يفحص تزايد حدود التقسيم فقط بلا فاصل `h` | `scripts/train_m01_honest.py:50` يستخدم 12 شمعة M5 = 60 دقيقة؛ `scripts/build_training_dataset.py:322` يُثبّت `horizon_bars=1` بغض النظر عن `--horizon` (`:363`) بينما السجل يأخذ القيمة من `label_cfg` (`migrations/p0_registry_migration.py:127`)؛ التسمية تُحسب على كامل التاريخ قبل التقسيم (`scripts/build_training_dataset.py:137-153` مقابل `:262-264`) | (أ) أي أفق ≠ 1 يتعارض مع عمود `horizon_bars` ويُرفض عند `:410-414`، أو يمرّ ببيانات ميتاداتا كاذبة؛ (ب) آخر `h` صفوف من Train/Val تُسمَّى بشموع من القسم التالي، والبوابة لا تمنع ذلك. هذا هو البند الذي يمسّ **منع التسريب** مباشرة ويحتاج حكماً مستقلاً. | **عالية (تسريب)** |
| **R7** | الخروج الزمني/المتحرك غير ممثّل في الحاجز الثلاثي | `config/risk_rules.yaml:102-109` (trailing بعد TP1 بـ0.4×ATR، min hold 5 د، max 60 د) | أول لمس للحاجز ينهي الصفقة `services/nexus_ml/labels.py:64-89`؛ الغامض = SL (`:12`,`:72-79`)؛ لا `min_hold` في التسمية | تسمية بعض الصفقات كـTP داخل أقل من 5 دقائق بينما التنفيذ يمنع الخروج قبلها؛ تحسين متفائل للهدف. | **متوسطة** |
| **R8** | `with_spread=True` معلَن لكنه خارج عقد البوابة | `services/nexus_ml/dataset_gate.py:348-355` يقبل 43/40 فقط | `migrations/p0_registry_migration.py:36` (`True`) ⇒ `scripts/build_training_dataset.py:373-375` يُلحق `spread_real` فيصبح المخطط 44 عموداً | المعرّف `ds_2873…` المعلَن غير قابل للتدريب عبر البوابة كما هو؛ أثره على التكلفة/التقييم غير محسوم. | **متوسطة** |

---

## 4) ما يمسّ منع التسريب تحديداً

1. **لا تحقق من مطابقة `y` للمعاملات المعلنة**: `dataset_gate.py:371-377`،`:410-414` يفحصان الهاش/التزايد فقط؛ لا توجد إعادة اشتقاق للهدف من `mode/tp_atr/sl_atr/cost` قبل منح التفويض (`:269-471`).
2. **عمود الأفق المخزّن مثبّت على 1** (`scripts/build_training_dataset.py:322`) مقابل أهداف 12 شمعة في M-01 (`scripts/train_m01_honest.py:50`) و5/15/60 في العقد (`shared/label_contract.py:20-22`) — إما رفض أو وصف مضلّل للأفق.
3. **لا embargo بين Train/Val/Test**: التسمية تُحسب على السلسلة كاملة (`scripts/build_training_dataset.py:137-153`) ثم تُقسَّم بالصفوف (`:262-264`)، والبوابة تتحقق من الترتيب الزمني الصارم دون فاصل (`dataset_gate.py:416-424`). تسريب `h` شمعة من القسم التالي إلى تسمية القسم السابق.
4. **عقود تسمية متعددة بلا حَكم**: `future1` (`scripts/build_training_dataset.py:144-150`)، `triple_barrier` (`services/nexus_ml/labels.py:24-91`)، والتسمية الحيّة (`services/nexus_ml/main.py:606-608`)؛ عقد تحقق ق19.7 (`shared/label_contract.py:41-68`) مستخدم في الاختبارات فقط (`tests/test_ml/test_label_contract.py:54-66`) وليس موصولاً بالبوابة.

> لم أفتح قاعدة بيانات، ولم أعد حساب أي بصمة أو هاش، ولم أشغّل تدريباً/باك تست؛ لذلك كلمة «أثر» أعلاه تحليل ساكن وليس قياساً تجريبياً.

---

## 5) الحكم والتوصية

### **لا تنفيذ قبل حكم منفصل.**

لا تُعتمد أي إعادة تدريب، ولا أي إعادة تقييم تُستخدم كدليل نشر، ولا أي تعديل على `risk_rules.yaml` أو `label_config` أو البوابة، قبل صدور حكم منفصل (hakam) يبتّ في البنود التالية:

1. **هندسة الهدف:** هل المعيار هو الوقف الحي الفعّال (≥1.5×ATR مع قياس الجلسة/التقلب، `shared/sl_tp.py:81-92`) أم `sl_atr=1.0` الحالي؟ وبناءً عليه ما قيمة `tp_atr` التي تُرضي `min_risk_reward` (`config/risk_rules.yaml:36`) وبوابة R-02 (`services/nexus_executor/main.py:1007-1019`) دون تعارض مع `tp_structure` (`:69-78`)؟
2. **نموذج التكلفة الموحّد:** قيمة واحدة مشتقّة من `config/broker_specs.json` وسقوف `config/risk_rules.yaml:33-34`، لكل رمز على حدة، مع تحديد موضع الخصم في `services/nexus_ml/labels.py:60` و`:88-89`، وحسم الفرق بين 0.25 / 0.30 / 0.0 / نصف السبريد.
3. **دلالة `label_config`:** إما إزالة `tp_atr/sl_atr/cost` من وضع `future1`، أو الانتقال الصريح إلى `triple_barrier` بأفق معلن، مع إلزام البوابة بمطابقة `horizon_bars` الفعلي (لا السجل فقط) وإعادة اشتقاق `y` من المعاملات قبل التفويض.
4. **منع التسريب:** فرض فاصل `h` شمعة بين Train/Val وVal/Test، وتحديد ما إذا كان عقد ق19.7 (`shared/label_contract.py:41-68`) إلزامياً لكل المسارات أو مستثنى صراحةً من `triple_barrier`.
5. **إعادة الحساب قبل أي ادعاء:** كل نتائج OOS الحالية (`docs/BACKTEST_XAUUSD_h60_gated.md:3`، `docs/PROGRESS_LOG.md:363`، `ops/agent/M01_TRAINING_REPORT.md:27-44`) أُنتجت عند 1% ودون قواطع R-01؛ لا تُستخدم كدليل قبول قبل إعادة تشغيلها عند 0.5% وبحدّي 2%/6%.

**تقييد التنفيذ الذاتي:** لم أعدّل أي ملف مصدر أو إعداد، لم أنشئ قاعدة أو اتصل بحية، لم أشغّل خدمة أو نموذجاً، ولم أنفّذ أياً من التوصيات أعلاه. أنشأتُ فقط هذا التقرير ومذكّرة `notes/risk_label_to_hakam.md`.
