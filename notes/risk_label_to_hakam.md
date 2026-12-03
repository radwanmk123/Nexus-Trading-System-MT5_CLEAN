# تسليم إلى حاكَم — اتساق المخاطر (A8) مع `tp_atr/sl_atr/cost`

**إلى:** حاكَم (hakam)
**من:** وكيل المخاطر A8
**المرجع الكامل:** `reports/risk_label_consistency.md` (مع `path:line` لكل بند)
**النطاق:** فحص ساكن فقط؛ لا قاعدة حية، لا خدمات، لا تدريب/تقييم، لا تعديل كود أو إعداد.

## الحكم المختصر

**لا تنفيذ قبل حكم منفصل.** بعد R-01 (`config/risk_rules.yaml:8`,`:12-13`) توجد تعارضات جوهرية بين حدود المخاطر وعقد التسمية، تمسّ التدريب/التقييم ومنع التسريب. لم أُنفّذ أياً من التوصيات.

## أهم خمسة بنود (تفاصيلها في التقرير)

1. **الميزانية:** التقييم عند 1% مقابل سقف حي 0.5% — `services/nexus_decision/__init__.py:31` → `services/nexus_backtest/engine.py:349-356`، `scripts/backtest_strategy.py:82`,`:236`، `docs/PROGRESS_LOG.md:363`. قواطع 2%/6% غير مطبّقة في المحرك. ⇒ نتائج OOS الحالية ليست دليل قبول.
2. **SL:** تسمية `sl_atr=1.0` (`migrations/p0_registry_migration.py:34`، `services/nexus_ml/labels.py:29`) مقابل أرضية تنفيذ ≥1.5×ATR (`services/nexus_agents/agents/risk_manager.py:143-145`، `shared/sl_tp.py:85-92`) مع قياس الجلسة/التقلب (`config/risk_rules.yaml:79-100`). انحراف Train↔Serve.
3. **TP/R:R:** `tp_atr=1.5` مع `sl_atr=1.0` = 1.5 بالضبط (`services/nexus_ml/labels.py:28-29`)؛ بوابة R-02 ترفض أي R:R<1.5 (`services/nexus_executor/main.py:1007-1019`)؛ `shared/sl_tp.py:101-108` يفرض TP1 ≥ SL×1.5 (أي ≥2.25×ATR مع الأرضية). لا تعريف موحّد للهدف.
4. **التكلفة:** 0.30 / 0.25 / 0.0 / نصف سبريد في أربعة مسارات (`migrations/p0_registry_migration.py:35`، `scripts/train_m01_honest.py:52`، `services/nexus_ml/labels.py:30`، `scripts/backtest_strategy.py:187`) مقابل سقوف السبريد/الانزلاق (`config/risk_rules.yaml:33-34`) ومواصفات رمزية (`config/broker_specs.json:16` XAU = 0.07 ذهاب-إياب؛ `:31` BTC = 20.13). BTC مُتفائل بنحو 67×.
5. **التسريب/الهوية:** البوابة تتحقق من الهاش لا من دلالة `y` (`services/nexus_ml/dataset_gate.py:371-377`,`:410-414`)؛ `horizon_bars` مُثبّت على 1 (`scripts/build_training_dataset.py:322`) مقابل أفق 12 شمعة في M-01 (`scripts/train_m01_honest.py:50`)؛ التسمية تُحسب قبل التقسيم (`:137-153` مقابل `:262-264`) بلا فاصل `h` على الحدود (`dataset_gate.py:416-424`).

## ما أطلبه منك (قرارات لا تعديلات مني)

- حسم هندسة الهدف (وقف/TP مع الأرضية والجلسة والتقلب) بما يرضي R-02.
- حسم نموذج تكلفة واحد لكل رمز وموضع خصمه في `labels.py`.
- حسم بقاء `tp_atr/sl_atr/cost` في `future1` أو الانتقال إلى `triple_barrier` بأفق معلن، مع فرض فاصل embargo ومطابقة `horizon_bars` الفعلي.
- إعادة حساب كل OOS عند 0.5% وبقواطع R-01 قبل أي ادعاء بالنشر.

أحلتُ إلى `reports/label_config_consistency.md` لتفاصيل انحرافات `label_config` العامة حتى لا أكررها. الملفان الوحيدان المكتوبان: هذا الملف والتقرير المذكور.
