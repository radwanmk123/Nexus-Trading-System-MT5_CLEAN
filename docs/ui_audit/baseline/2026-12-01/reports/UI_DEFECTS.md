# UI_DEFECTS.md

تاريخ: 2026-12-01  
النطاق: فحص قراءة فقط + HTTP smoke + Browser console/snapshot smoke على `127.0.0.1:3100`.  
الحالة: **أولية** — ليست إغلاقاً نهائياً للجودة.

## ملخص تنفيذي
- لا توجد صفحة أصلية مفقودة من الجرد المثبّت.
- كل routes المفحوصة تُحمّل (200/307 متوقع).
- عيوب متكررة مثبتة: فقدان أصول خط `YSDesk-*` (404)؛ أخطاء React minified #425 (hydration mismatch) على صفحات محددة.

## العيوب

| ID | الخطورة | النوع | الصفحة/النطاق | الدليل | الأثر | إعادة الإنتاج | ملاحظة إصلاحية (بعد الموافقة) |
|---|---|---|---|---|---|---|---|
| UI-D001 | Medium | أصل مفقود (404) | معظم صفحات dashboard/login/analytics | Browser console smoke: `Failed to load resource ... 404 ... /fonts/YSDesk-Bold.woff` (وRegular في بعض الصفحات) | تدهور typography/اتساق بصري، احتمال FOUT/اختلاف عرض. | افتح أي صفحة مثل `/dashboard` وافحص Console. | تحقق من وجود الخط تحت `dashboard/public/fonts` أو مسار CSS؛ أصلح المسار/الملف دون تغيير تصميم. |
| UI-D002 | Medium | React hydration mismatch (#425) | `/dashboard`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/analytics` (مثبت بالsmoke) | Console error: `Minified React error #425...` من chunks Next. | احتمال اختلاف DOM بين server/client، سلوك غير مستقر، مشاكل تفاعل/أداء. | افتح الصفحات المذكورة مع DevTools Console. | إعادة إنتاج في dev build لتحديد المكوّن؛ إصلاح مصدر عدم التطابق (وقت/تاريخ/عشوائية/حالة client-only) بدون تغيير منطق التداول. |
| UI-D003 | Low | تغطية اختبار غير مكتملة | كل الصفحات | F5 اكتمل كـ smoke فقط (تحميل + snapshot + console أولي) | لا يوجد إثبات أن كل زر/تفاعل/حالة خطأ يعمل. | — | تنفيذ اختبار تفاعلي كامل لكل صفحة ومكوّن، تسجيل network/console/screenshots. |
| UI-D004 | Info | صفحات مخفية عن NAV | `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning` | NAV في `layout.tsx` لا يتضمنها؛ الصفحات موجودة وتعيد 200. | اكتشاف منخفض للمستخدم؛ تطابق مع الأصل لكنه يحتاج قرار ربط UX. | افتح sidebar ثم حاول الوصول بدون URL مباشر. | تطبيق خيار الربط A/B بعد الموافقة (انظر `UI_ROUTE_MAP.md`). |
| UI-D005 | Info | CLEAN-only pages | `/dashboard/capabilities`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/dashboard/roadmap` | موجودة في CLEAN وليست في جرد الأصل. | ليست عيباً بذاتها؛ يجب عدم نسبتها للأصل أو حذفها عشوائياً. | — | إبقاؤها، وتوثيق ملكيتها كإضافة CLEAN. |

## ملاحظات أدلة
- HTTP smoke: `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\ui_smoke_routes.txt`
- Browser smoke: تم عبر `tools.browser.tabs.open/wait/console/snapshot` (جلسة Code Mode). اللقطات أظهرت عناصر تفاعلية أساسية على الصفحات المفحوصة.
- لم يتم تعديل أي ملف UI/Backend ضمن هذا التدقيق.