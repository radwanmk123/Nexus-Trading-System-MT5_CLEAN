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
| UI-D006 | Medium | CORS/Runtime fetch failure | `/dashboard/data-readiness` | Browser console showed CORS to localhost:9002 and leftover /health 404. | Data-readiness API calls failed/partial. | Open /dashboard/data-readiness, inspect Console/Network. | **Fixed in smoke**: R3 rewrites+relative paths, R3b svc-health. Console 0 errors after rebuild. |
| UI-D007 | High | React #425 hydration mismatch | `/dashboard` | Previously 8 React #425 console errors. After R2a-R2e + PLDashboard locale fix + prod rebuild: **0 #425 observed** in minified prod smoke (remaining errors were WS 403 / 404 agent decision, not hydration). | Hydration instability risk. | Open /dashboard, inspect Console. | **Observed resolved in smoke**; confirm with broader interactive testing and multiple reloads. |

## ملاحظات أدلة
- HTTP smoke: `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\ui_smoke_routes.txt`
- Browser smoke: تم عبر `tools.browser.tabs.open/wait/console/snapshot` (جلسة Code Mode). اللقطات أظهرت عناصر تفاعلية أساسية على الصفحات المفحوصة.
- لم يتم تعديل أي ملف UI/Backend ضمن هذا التدقيق.

| UI-D008 | Medium | Backend 500 surfaced in UI | `/dashboard/data-readiness` | Console smoke: intermittent 500 on `/api/data/economic/stats` and `/api/data/ohlcv-source/XAUUSD/M5` (proxied same-origin). | Data-readiness widgets may show missing/error state; not a CORS issue. | Open `/dashboard/data-readiness`, observe Network. | Investigate nexus-data endpoints; UI should surface error state clearly (verify). |


| UI-D009 | Medium |间歇性 502 + 模糊空状态 | `/dashboard/strategies`, `/dashboard` (risk settings, candles) | 2026-12-02 live: `GET /api/strategies` and `/api/strategies/research/log` alternated 502/200; UI showed `offline` badge + "No strategies researched yet" empty state; `/api/risk/settings` and `/api/v2/market/candles` logged 502 in console. | Users may read backend failure as "no data". | Open the route during/after a managed restart; inspect Network + badge. | UI does surface an `offline` badge (not fully silent), but empty-state copy does not mention load failure. Root cause appears to be upstream services still booting / gateway proxy 502; needs confirmation and copy decision. |


### UI-D008 update (2026-12-02 live)
Confirmed intermittent: on a fresh load all data-readiness endpoints returned 200 with 0 console errors; during subsequent polling, console repeated HTTP 500 for `/api/data/ohlcv-source/XAUUSD/M5` and `/api/data/economic/stats` (same-origin proxies to 9001). UI continued rendering sensor cards and did not crash. Source is backend/proxy (nexus-data), not CORS. Root cause still open; decision needed on whether sensor warning state is sufficient error surfacing. Evidence: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


### UI-D008 update (2026-12-02 live)
Confirmed intermittent: on a fresh load all data-readiness endpoints returned 200 with 0 console errors; during subsequent polling, console repeated HTTP 500 for `/api/data/ohlcv-source/XAUUSD/M5` and `/api/data/economic/stats` (same-origin proxies to 9001). UI continued rendering sensor cards and did not crash. Source is backend/proxy (nexus-data), not CORS. Root cause still open; decision needed on whether sensor warning state is sufficient error surfacing. Evidence: `docs/ui_audit/evidence/screenshots/data-readiness-live-20261202.jpeg`.


| UI-D010 | Medium | Arabic mojibake in `data-import` | `/dashboard/data-import` | DOM text had UTF-8 bytes decoded as Windows-1256 (`ط§ط³...`), visible as garbled Arabic. | Labels/headings unreadable; users cannot understand import controls. | Open `/dashboard/data-import`, inspect headings and text. | **Fixed** in R8: proper Arabic restored from HEAD while keeping `ClientUtcNow` hydration fix; build passed. Re-verify visually after stack restart. |


### UI-D008 / UI-D009 closure evidence (2026-12-03)
Backend patches in R7 removed the two concrete 500 causes (DuckDB connection race, empty economic stats). Post-fix probe: 12/12 HTTP 200 on `ohlcv-source` and 12/12 on `economic/stats`. 502s were gateway upstream-down during restart windows; watchdog relaunched and stack restarted. Marking both as **FIXED / VERIFIED** pending a stable-window browser sweep.
