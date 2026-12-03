# UI_TEST_RESULTS.md

تاريخ: 2026-12-01  
بيئة: Windows، Dashboard `127.0.0.1:3100` UP، خدمات 9000-9008 UP (فحص منافذ).  
نوع الاختبار: Smoke HTTP + فحص Console/Snapshot عبر browser tools (Code Mode `tools.browser.*`). لم يُنفذ اختبار تفاعل كامل لكل زر/نموذج.

## 1) HTTP smoke للـ Routes

| Route | النتيجة | ملاحظة |
|---|---:|---|
| `/` | 307 | redirect متوقع |
| `/dashboard` | 200 | 168704 bytes |
| `/dashboard/strategies` | 200 | 28850 |
| `/dashboard/models` | 200 | 24920 |
| `/dashboard/model-comparison` | 200 | 27399 |
| `/dashboard/history` | 200 | 25313 |
| `/dashboard/data-import` | 200 | 29372 |
| `/dashboard/data-readiness` | 200 | 230325 |
| `/dashboard/roadmap` | 200 | 23089 |
| `/dashboard/settings` | 200 | 65910 |
| `/dashboard/capabilities` | 200 | 19004 |
| `/dashboard/ml-models` | 200 | 21092 |
| `/dashboard/deep-learning` | 200 | 21085 |
| `/dashboard/reinforcement-learning` | 200 | 21063 |
| `/analytics` | 200 | 14203 |
| `/login` | 200 | 8734 |
| `/history` | 307 | alias redirect متوقع |
| `/settings` | 307 | alias redirect متوقع |

الدليل الخام: `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\ui_smoke_routes.txt`.

## 2) Browser smoke (Console + Snapshot)

> ملاحظة: React #425 هو hydration mismatch (minified). شوهد في عدة صفحات؛ يحتاج تأكيد dev build/stack لتحديد المكوّن بدقة.

| Route | Console errors (أبرز) | Snapshot/تفاعل مبدئي | حكم smoke |
|---|---|---|---|
| `/dashboard` | 404 `YSDesk-Bold.woff`; React #425 مكرر | أزرار SUB_TABS + SCALPING/AUTO/KILL ظاهرة | **PASS مع عيوب** |
| `/dashboard/strategies` | 404 `YSDesk-Bold/Regular.woff` | أزرار refresh/run filter ظاهرة | **PASS مع عيب أصول** |
| `/dashboard/models` | 404 `YSDesk-Bold.woff` | تبويبات ML/DL/RL/HMM/LSTM/Sentiment + Train ظاهرة | **PASS مع عيب أصول** |
| `/dashboard/ml-models` | 404 `YSDesk-Bold.woff` | زر Train Model ظاهر | **PASS مع عيب أصول** |
| `/dashboard/deep-learning` | 404 `YSDesk-Bold.woff` | زر Train Model ظاهر | **PASS مع عيب أصول** |
| `/dashboard/reinforcement-learning` | 404 `YSDesk-Bold.woff` | زر Train Agent ظاهر | **PASS مع عيب أصول** |
| `/dashboard/model-comparison` | 404 `YSDesk-Bold.woff` | زر Train All Models ظاهر | **PASS مع عيب أصول** |
| `/dashboard/history` | 404 `YSDesk-Bold.woff` | Export CSV + فلاتر زمن + textbox symbol ظاهرة | **PASS مع عيب أصول** |
| `/dashboard/data-import` | 404 font؛ React #425 مكرر | زر تحديث/combobox symbol/date ظاهرة | **PASS مع عيوب** |
| `/dashboard/data-readiness` | 404 fonts؛ React #425 مكرر | أزرار تحديث/معاينة تنظيف وحساسات ظاهرة | **PASS مع عيوب** |
| `/dashboard/roadmap` | 404 fonts | زر تحديث + NAV ظاهرة | **PASS مع عيب أصول** |
| `/dashboard/settings` | 404 font | زر حفظ، toggles، comboboxes ظاهرة | **PASS مع عيب أصول** |
| `/dashboard/capabilities` | 404 font | NAV/عنوان/حالة ظاهرة | **PASS مع عيب أصول** |
| `/analytics` | 404 font؛ React #425 مكرر | أزرار Refresh/Overview/By Session/By Symbol/Drawdown ظاهرة | **PASS مع عيوب** |
| `/login` | 404 font | حقول Username/Password + زر ACCESS TERMINAL ظاهرة | **PASS مع عيب أصول** |

## 3) ما لم يُختبر بعد (مطلوب لإكمال F5)

- Console/network كامل لكل صفحة بعد تفاعل (نقر أزرار، فتح تبويبات، submit نماذج، تبديل modes).
- تحقق 404 للروابط داخل الصفحات/الأزرار التي تقود لمسارات.
- سلوك RTL/layout على أحجام شاشة متعددة.
- التحقق من أن البيانات المعروضة Live/Mock/Fallback فعلياً (وليس فقط أن الصفحة تحمل).
- اختبار أزرار التدريب/إعادة التقييم/التصدير في بيئة آمنة (PAPER) مع تأكيد الأثر.
- التقاط screenshots أدلة لكل صفحة بعد الإصلاحات.

## 4) خلاصة
- **التحميل الأساسي:** ناجح لجميع routes المفحوصة.
- **عيوب متكررة مثبتة بالـ smoke:** فقدان خط `YSDesk-*` (404)؛ وReact hydration #425 في `/dashboard`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/analytics`.
- **لم يثبت بعد:** اكتمال الوظائف التفاعلية و سلامة البيانات الطرف-إلى-طرف لكل مكوّن.