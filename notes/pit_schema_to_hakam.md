# PIT schema → حَكَم — خلاصة مختصرة

**الحكم: ورقة تخطيط فقط — لا تنفيذ بلا موافقة منفصلة.**

الورقة الكاملة: `reports/pit_schema_design.md`.

## المشكلة في سطرين

- قارئ CSV يرى **صفوف رصد** (`services/nexus_economic/__init__.py:111-127`)، بينما DuckDB يرى **صفاً واحداً محدَّثاً** (`services/nexus_data/economic_store.py:183-205`) بزمن `fetched_at_utc` هو **آخر** جلب لا أول ظهور للـ`actual` (`mql5/economic_calendar_export.mq5:126-155`, `:198`, `:208`, `:256`).
- `revised_previous` موجود في CSV والقارئ (`nexus_economic/__init__.py:31`, `:82`, `:124`) لكنه **غير مخزّن** في `economic_store.py:21-42` أو `:144-162`، مع قاعدة صريحة بمنع استخدامه تاريخياً (`:15-16`).

## المقترح (منطقي فقط)

- `actual_first_seen_at_utc`: أول رصد لـ`actual` غير فارغ — first-wins، لا يُكتب فوقه.
- `revised_previous_first_seen_at_utc`: أول رصد لتعديل فعلي `revised_previous != previous` — first-wins.
- سجل إصدارات **append-only** لكل change: المفتاح، التسلسل، الحقل، القديمة/الجديدة، `observed_at_utc`، `change_id`، المصدر.
- القاعدة: `visible(field, T) ⇔ available_at(field) ≤ T` و`time_utc ≤ T`؛ آخر إصدار بـ`available_at ≤ T` هو القيمة، وإلا `NULL` لا صفر. `fetched_at_utc` يُخفَّض إلى ضبط فقط، ولا يبقى `available_at` لأي حقل.

## path:line الحاسمة للأثر

- `shared/models.py:240-248` — `CalendarEvent` بلا `event_id`، و`timestamp` بـ`default_factory=_utcnow` في `:247`. **التوصية: إبقاؤه كما هو**؛ هو DTO عرض يُدمج من مصادر متعددة بمفتاح `(event_name, currency, timestamp)` في `services/nexus_news/main.py:242-260` (`:247`, `:259`) بلا `event_id`، ومستهلكه `NewsFeed.tsx:99` يقرأ الوقت فقط. حتى الواجهة تستخدم أسماء مختلفة (`dashboard/src/types/trading.ts:197-207`).
- `economic_store.py:21-42` تعريف 17 عموداً؛ `:144-162` tuple التحميل؛ `:180` عدد العناصر النائبة؛ `:197-205` الكتابة فوق القيم. أربعة مواضع يجب أن تتزامن في أي تنفيذ. `:178` يواكب تلقائياً، `:178-190` dedup يُسقط التاريخ فيجب بناء السجل **قبل**ه. `:104-117` إسقاط تلقائي قائم — لا يُوسَّع.
- `ops/agent/ECONOMIC_CALENDAR_STATUS.md:24-25` — 5 صفوف من 920 بانزياح أعمدة؛ `fetched_at_utc` قد يحمل `change_id` → أي backfill من CSV يحتاج حجراً صحياً.
- `tests/test_data/test_nexus_economic.py:48-65` و`services/nexus_backtest/features.py:109-115` — نقاط تعديل القارئ/الميزات بعد الموافقة فقط.

## قرارات مطلوبة منك

- **A1** الموافقة على الحقلين + السجل من حيث المبدأ.
- **A2** الموافقة على تحويل الإدخال إلى first-wins وإلحاق إصدارات (تغيير سلوكي).
- **A3** هل يُخزَّن `revised_previous` كقيمة حالية أم في السجل فقط؟
- **A4** هل يوجد backfill من CSV القديم؟ (مع الحجر الصحي، وإلا يُبدأ من تاريخ النشر فقط).
- **A5** الإبقاء على `CalendarEvent` دون تغيير (الموصى به) أم حقول اختيارية للتدقيق فقط.

## ملاحظة مصدرية

ورقة ساكنة فقط: لا DDL، لا هجرة، لا backfill، لا خدمة/API/اختبار، لا قاعدة حية، ولا تعديل أي ملف مصدر أو إعداد أو بيانات. الملفان الوحيدان المكتوبان هما هذا الملف و`reports/pit_schema_design.md`.
