# CSV shift → حَكَم — خلاصة مختصرة

**الحكم المؤقت: لا تُقبل الـ23,876 كـ«صفوف صالحة» بحالتها الراهنة؛ تُقبل مشروطاً بعد إصلاح القارئ.**

التقرير الكامل: `reports/csv_shift_root_cause.md`.

## السبب الجذري (path:line)

- `mql5/economic_calendar_export.mq5:201-202` — `FILE_CSV | FILE_ANSI` مع الفاصلة فاصلاً.
- `mql5/economic_calendar_export.mq5:211-217` — ترويسة **19** عموداً، والإلحاق في `:208` يكرّر اللقطات.
- `mql5/economic_calendar_export.mq5:242-258` — `FileWrite` بـ19 وسيطاً؛ **`event.name` في :244 يُكتب خاماً بلا اقتباس**، ولا توجد أي دالة هروب في الملف. النتيجة: صفر علامات تنصيص في كامل CSV، و5 أسماء تحتوي فاصلة → 150 سطراً بـ20 حقلاً.
- الأنماط الخمسة: `124060002`, `36010035`, `554030002`, `826010001`, `826010002` (35/16/9/45/45 سطراً).

## السخط لا يُكتشف تلقائياً

- `services/nexus_data/economic_store.py:140` (`DictReader`) + `:141-143` يفحص فقط `time_utc`؛ بعد الانزياح يصير `time_utc` = وقت الوسيط (صالح) فيمرّ السطر.
- الأثر من `services/nexus_data/economic_store.py:144-161`: `importance` → `low` (45 سطراً MODERATE تُخفَّض)، `time_utc` +7200s، `actual/forecast/previous` ×10⁶، `fetched_at_utc=None`، `source` = رقم `change_id`.
- نقاط قراءة أخرى متأثرة: `services/nexus_economic/__init__.py:109-126` (بوابة point-in-time عند `:145-146`) و`services/nexus_news/mt5_calendar.py:70-85` و`scripts/diag_economic.py:55`.
- مثال موسوم: `data/economic/nexus_economic_events.csv:31852` (`Budget Balance, Fiscal Year`)؛ نظيره السليم `:31851`.

## أرقام التصحيح

31,853 سطر بيانات = 31,703 سليمة + 150 منزاحة. مفاتيح `(event_id,time_utc)` المميزة = 23,963؛ منها 87 للأنماط الخمسة، و**23,876 للباقي** (رقمك صحيح، لكنه مفاتيح بعد dedup لا أسطر خام). الـ87 مفتاحاً الخاطئة لا تتصادم مع الـ23,876 (تقاطع = 0): ضرر صامت ومعزل لا كتابة فوق بيانات سليمة.

## الإصلاح الأدنى (مقترح، غير مُنفَّذ)

دالة `economic_rows(f)` ≈8 أسطر: `csv.reader` + إن زاد عدد الحقول عن الترويسة يُلحم الفائض في `event_name` ثم `dict(zip(header,row))` — يستعيد الـ150 سطراً بلا إعادة كتابة بيانات. تُستبدل `csv.DictReader` في: `economic_store.py:140`، `nexus_economic/__init__.py:110`، `mt5_calendar.py:71`، `diag_economic.py:55`. اختبار: أضف السطر `:31852` إلى `tests/test_data/test_nexus_economic.py:15-20` وتحقق في `:30-37`. تصلب المصدر `:244` لاحقاً فقط (لا يُصلح الملف الحالي).

## شروط قبول الـ23,876

(أ) تثبيت إصلاح القارئ في المواضع الأربعة؛ (ب) dedup على `(event_id,time_utc)` حسب `economic_store.py:183-190`؛ (ج) احترام `fetched_at_utc`؛ (د) فك ترميز cp1252 في `nexus_economic/__init__.py:109` (9 أسطر تحمل `0x96`/U+2013). بعدها يصير الرصيد 23,963 مفتاحاً صالحاً للتحليل تحت قيد point-in-time.

## ملاحظة مصدرية

لا قاعدة حية، لا استيراد، لا تشغيل خدمة/EA، ولا تعديل على CSV أو `.mq5` أو أي ملف مصدر. الملفان المكتوبان فقط: هذا الملف و`reports/csv_shift_root_cause.md`.
