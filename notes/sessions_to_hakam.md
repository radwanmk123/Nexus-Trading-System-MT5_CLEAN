# تعاريف الجلسات → حَكَم — خلاصة مختصرة

**الحكم: اعتماد `detect_session` canonical واحداً، و`21 UTC = OFF_HOURS` مقصود لا خطأ. لا تنفيذ.**

التقرير الكامل: `reports/session_definitions.md`.

## المشكلة في سطرين

- ثلاث خوارزميات في مصدرين تعطي ثلاث إجابات لنفس اللحظة: `tag_session` (أول تطابق) عند 00–05 = `SYDNEY` و12–15 = `LONDON`؛ `tag_dataframe` (آخر كتابة + تراكب) عند 07 = `OVERLAP`؛ `detect_session` (سلسلة أولوية) عندها = `TOKYO` / `OVERLAP` / `LONDON`.
- **`21 UTC` ليس الخلل**: `shared/sessions.py:48` يتطابق مع `config/sessions.yaml:57-59` و`prompts/session_governor.yaml:15` و`shared/constants.py:124` — هي الفجوة 21→22 بين إغلاق NY وفتح سيدني. الخلل الحقيقي في `session_governor.py:214` الذي يعطي 21 = `SYDNEY`، وفي انحراف Train/Serve أدناه.

## path:line الحاسمة

- `shared/sessions.py:33-48` — canonical المقترح؛ `:34` يذكر أولوية `OVERLAP` فقط، بينما `:38-48` تطبّق 6 مستويات. `:23-30` جدول `_SESSION_SCHEDULE` **غير مُنفَّذ** ويوحي بـ`SYDNEY 22–06` بينما `:44-45` تعطيها لـ`TOKYO`.
- `services/nexus_features/session_tagger.py:19-24`, `:51-57`, `:60-86`, `:89-108` — ثلاثة تعاريف في ملف واحد؛ ترويسة `:5-6` تدّعي المصدرية المشتركة لكن `:16` يستورد الاسم فقط و`:19-24` يعيد التعريف يدوياً. `:26-29` يضيف `TOKYO_LONDON 7-8` فيصير 07 = `OVERLAP` (يفتح `full_power 1.35` في `config/sessions.yaml:47-55`).
- **أخطر ما وُجد (Train/Serve skew):** `models_store/XAUUSD/feature_names.json:1` يُعلن `session_overlap` كمدخل (الفهرس 27)؛ الحي يحسبه في `services/nexus_features/main.py:498`، لكن مسار التدريب `services/nexus_backtest/features.py:86`, `:99-100` يقرأ عموداً لا تنتجه `tag_dataframe` (`session_tagger.py:60-86`) ⇒ `False` دائماً في التدريب و`True` عند 07/12–15 في الحي. `scripts/train_m01_honest.py:65`, `:67-69` يستبعد `session` لا `session_overlap`.
- بوابة المخاطر صلبة ومستقلة: `services/nexus_risk/main.py:147-155`, `:792-809` تستخدم ساعة الخادم؛ لكن `services/nexus_agents/agents/session_governor.py:59-62`, `:108` يُبقي 21 = `SYDNEY` في حالة الوكيل و`services/nexus_agents/graph.py:199-204` لا يوقفها — سجلّات/LLM خاطئة، والبوابة الصلبة تمنع الصفقة.
- زمن الوسيط: `services/nexus_data/execution_journal.py:134`, `:151` يوسم الجلسة بساعة MT5 الخام؛ `ops/agent/B01_AUDIT_REPORT.md:103` يثبت أنها UTC+2 مُسمّاة UTC. ⇒ تحليل `by_session` مزاح.
- انحرافات عرض فقط: `dashboard/src/components/windows/SessionClock.tsx:25-34` (طوكيو 0–9، تراكب سيدني–طوكيو 0–6)؛ `prompts/session_governor.yaml:23` (إغلاق الجمعة 20:00) مقابل `config/sessions.yaml:70` (23:30).

## جدول DST مختصر (للتحويل فقط — لا تُحرَّك الحدود)

| المنطقة | شتوي | صيفي | تحول 2026 |
|---|---|---|---|
| لندن | `UTC+0` | `UTC+1` | 03-29 01:00Z → 10-25 01:00Z |
| نيويورك | `UTC−5` | `UTC−4` | 03-08 07:00Z → 11-01 06:00Z |
| وسيط MT5 | `+2` مؤكَّد | `+3` **مُستنتَج غير موثَّق** | يتبع EU غالباً |

نوافذ عدم التزامن: 03-08 07:00Z→03-29 01:00Z و10-25 01:00Z→11-01 06:00Z — يُستخدم UTC فقط. الجداول: `00–05 TOKYO · 07–11 LONDON · 12–15 OVERLAP · 16–20 NEW_YORK · 21 OFF_HOURS · 22–23 SYDNEY` (06 = TOKYO). اليوم 2026-11-28: شتوي في الطرفين.

## ما يحتاج إعفاءً موقّعاً

- **E1** تغيير نافذة `OFF_HOURS` أو رفع `NEXUS_ALLOW_OFF_HOURS` / توسيع `NEXUS_ALLOWED_SESSIONS` (`.env.example:17`, `nexus_risk/main.py:147-155`) — تعرّض مخاطر.
- **E2** جعل `07–08` تراكباً كاملاً (`full_power`) — `session_tagger.py:26-29`.
- **E3** نقل 00–06 بين TOKYO وSYDNEY في السلسلة/الـYAML — يغيّر معاملات ML.
- **E4** إعادة وسم الشموع/الصفقات التاريخية بـ`−2/−3` وتثبيت الإزاحة الصيفية — يغيّر هوية dataset (`dataset_gate.py`).
- **E5** تغيير ميزة `session_overlap` — يستوجب إعادة تدريب واعتماد dataset جديد.
- **E6** جداول متحركة محلياً بدل UTC الثابت.
- **E7** جعل `state["session"]` من المُستدعي مرجعاً للبوابة بدل ساعة الخادم — يعيد فتح ثغرة 00:30.

لا إعفاء مطلوب لتوحيد docstring/الواجهة/النصوص أو إضافة اختبارات (بعد الموافقة على C).

## قرارات مطلوبة منك

- **A1** الموافقة على `detect_session` كمصدر وحيد ورفض «إصلاح» 21 UTC.
- **A2** هل يُعتمد 07 = `LONDON` (لا `OVERLAP`) نهائياً وإلغاء `TOKYO_LONDON` كتسمية جلسة؟
- **A3** هل يُفتح ملف E5 (Train/Serve) الآن كمسار منفصل بإعادة تدريب، أم يُسجَّل كدين تقني فقط؟
- **A4** هل تطلب إعفاء E4 للتحقق من إزاحة الصيف لدى الوسيط قبل أي استخدام لساعة اليوم في قرار حي؟

## ملاحظة مصدرية

تحقق ساكن فقط: لا خدمة/API/اختبار، لا قاعدة حية، لا تعديل أي ملف مصدر أو إعداد أو بيانات. الملفان الوحيدان المكتوبان هما `reports/session_definitions.md` وهذا الملف.
