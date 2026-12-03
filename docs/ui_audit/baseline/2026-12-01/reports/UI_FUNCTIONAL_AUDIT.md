# UI_FUNCTIONAL_AUDIT.md

تاريخ: 2026-12-01  
نوع: تدقيق قراءة فقط + HTTP smoke + Browser snapshot/console smoke.  
القيود المطبقة: لا إنشاء صفحات بديلة، لا حذف صفحات يتيمة، لا تعديل منطق تداول/تدريب/مخاطر.

## 1) النطاق

### صفحات الجرد الأصلي (14)
`/`, `/dashboard`, `/dashboard/strategies`, `/dashboard/models`, `/dashboard/model-comparison`, `/dashboard/history`, `/dashboard/settings`, `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning`, `/analytics`, `/login`, `/history`, `/settings`.

### صفحات CLEAN الإضافية (4)
`/dashboard/capabilities`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/dashboard/roadmap`.

## 2) ملخص حالة الصفحات

| Route | موجود | NAV | HTTP | Console smoke | تفاعل مبدئي (snapshot) | تصنيف |
|---|---:|---:|---:|---|---|---|
| `/` | نعم | لا | 307 | — | redirect | Alias/Root |
| `/dashboard` | نعم | نعم | 200 | 404 font, React #425 | SUB_TABS + SCALPING/AUTO/KILL ظاهرة | يعمل مع عيوب |
| `/dashboard/strategies` | نعم | نعم | 200 | 404 font | Refresh/Run/Filters ظاهرة | يعمل مع عيب أصول |
| `/dashboard/models` | نعم | نعم | 200 | 404 font | تبويبات ML/DL/RL/HMM/LSTM/Sentiment + Train | يعمل مع عيب أصول |
| `/dashboard/model-comparison` | نعم | نعم | 200 | 404 font | Train All Models | يعمل مع عيب أصول |
| `/dashboard/history` | نعم | نعم | 200 | 404 font | Export CSV/فلاتر/بحث رمز | يعمل مع عيب أصول |
| `/dashboard/settings` | نعم | نعم | 200 | 404 font | حفظ/تبديلات/comboboxes ظاهرة | يعمل مع عيب أصول |
| `/dashboard/ml-models` | نعم | لا | 200 | 404 font | Train Model | موجود/مخفي NAV |
| `/dashboard/deep-learning` | نعم | لا | 200 | 404 font | Train Model | موجود/مخفي NAV |
| `/dashboard/reinforcement-learning` | نعم | لا | 200 | 404 font | Train Agent | موجود/مخفي NAV |
| `/analytics` | نعم | لا | 200 | 404 font, React #425 | Refresh/Overview/By Session/By Symbol/Drawdown | يعمل مع عيوب؛ تطور عن placeholder الأصلي |
| `/login` | نعم | خارج dashboard | 200 | 404 font | Username/Password/ACCESS TERMINAL | يعمل مع عيب أصول |
| `/history` | نعم | لا | 307 | — | alias redirect | Alias |
| `/settings` | نعم | لا | 307 | — | alias redirect | Alias |
| `/dashboard/capabilities` | نعم | نعم | 200 | 404 font | صفحة تحميل/محتوى | CLEAN addition |
| `/dashboard/data-import` | نعم | نعم | 200 | 404 font, React #425 | تحديث/اختيار رمز/تاريخ | CLEAN addition مع عيوب |
| `/dashboard/data-readiness` | نعم | نعم | 200 | 404 font, React #425 | تحديث/معاينة تنظيف/حساسات | CLEAN addition مع عيوب |
| `/dashboard/roadmap` | نعم | نعم | 200 | 404 font | تحديث | CLEAN addition |

## 3) F1 — تدقيق المسارات/الصفحات (مستوى smoke)

- **التحميل:** جميع الصفحات المستهدفة أعادت HTML 200/307. لا 404 على routes المفحوصة.
- **Console:** تكرر 404 لخط `YSDesk-*`; تكرر React #425 على `/dashboard`, `/dashboard/data-import`, `/dashboard/data-readiness`, `/analytics`.
- **التفاعلات:** تم إثبات وجود عناصر تفاعلية رئيسية فقط (أزرار/حقول/تبويبات) عبر snapshot؛ لم يُنفذ نقر شامل لكل زر.
- **البيانات:** لم يُتحقق endpoint-by-endpoint لكل شاشة في هذا pass؛ راجع `UI_API_TRACE.md`.

## 4) F2 — الصفحات المخفية (ربط مقترح، بدون تنفيذ)

المسارات الموجودة: `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning`.

**التوصية:** خيار A من `UI_ROUTE_MAP.md` — إبقاء `/dashboard/models` مدخلًا موحدًا، وإضافة روابط ثانوية واضحة إلى الصفحات الثلاث داخل مجموعة Models/sidebar الفرعي، مع الحفاظ على URLs القديمة وعدم إنشاء صفحات بديلة. **لا تنفيذ قبل الموافقة.**

## 5) F3 — تتبع البيانات/API (ملخص)

- تم إنشاء تتبع كود ثابت في `UI_API_TRACE.md` (مسح `dashboard/src`).
- نمط ملاحظ: خليط بين `apiClient.*` و`fetch` مباشر إلى `NEXT_PUBLIC_API_URL` وأحياناً `9001`.
- يلزم pass تشغيل للتحقق من: حالة الاستجابة، schema، Live/Mock/Fallback، وأخطاء صامتة.

## 6) F4 — جرد المكونات

### Windows (27 ملف، مطابق لأسماء الأصل)
المجلد: `dashboard/src/components/windows/` يحتوي 27 ملفاً: ActivePositions, AgentConsole, AgentFlowchart, AutonomousMLPanel, BacktestPanel, CorrelationMatrix, CrossAsset, ErgodicIntelligencePanel, GatewayDiagnostic, GenAIBrief, LiveChart, LiveDecisionPanel, ModelsByRegime, MTFConfluence, NewsFeed, PLDashboard, RegimeIndicator, RegimeLive, RiskMonitor, RLLifecycle, SessionClock, SignalQualityGate, SystemConsole, SystemDiagnostic, SystemHealth, TradeJournal, TradeMemoryPanel.

**حالة التدقيق:** إثبات وجود + استخدام مبدئي معروف من صفحة dashboard/tabs؛ لم يُكتمل بعد جدول “مستخدم فعلياً/بيانات حقيقية/أزرار” لكل مكوّن. هذا بند مطلوب في pass التالي.

### Trade controls / shared
- `TradeSettingsPanel` موجود في `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` (ليس في windows) — اختلاف موقع، لا نقل.
- مكونات trade-controls/shared الأخرى تحتاج جرد call-sites فعلي (خاصة أي مكوّن مُصدّر وغير مركّب).

## 7) F5 — اختبار Chrome/Browser

- تم smoke عبر browser tools: فتح routes، انتظار، console error، snapshot تفاعلي.
- لم يتم: نقر شامل، سيناريوهات إدخال، التقاط screenshots لكل صفحة، قياس RTL/responsive.
- النتيجة: **Smoke PASS مع عيوب**، وليس قبول وظيفي كامل.

## 8) خطة إصلاح مقترحة (بعد الموافقة)

1. **P1**: إصلاح UI-D001 (أصول خط YSDesk) — تحقق مسار/ملف، اختبار بصري.
2. **P1**: تشخيص UI-D002 React #425 في dev build وتحديد المكونات المسببة (dashboard/data-import/data-readiness/analytics) ثم إصلاح hydration.
3. **P2**: إكمال F4 جدول المكونات (27 windows + trade-controls/shared) مع call-site، API، حالة بيانات.
4. **P2**: إكمال F3 runtime API trace (status/schema/live-mock-fallback) لكل صفحة.
5. **P2**: تنفيذ F5 تفاعلي كامل مع screenshots وconsole/network logs.
6. **P3**: تنفيذ ربط F2 للصفحات المخفية بعد اختيار A/B.