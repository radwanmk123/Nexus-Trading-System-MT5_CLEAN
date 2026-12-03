# UI_ROUTE_MAP.md

تاريخ: 2026-12-01  
النطاق: تدقيق قراءة فقط + smoke في المتصفح (dashboard يعمل على `127.0.0.1:3100`). لا تعديل سلوكي/لا حذف/لا إنشاء صفحات بديلة.

## 1) مرجع المقارنة
- الأصل: `MirandaCR/Nexus-Trading-System-MT5@4c5e94975678c776f4e1fc7b3e2eaceeceb7fbe5` (من `NEXUS_ORIGINAL_GITHUB_UI_AUDIT.md`).
- CLEAN: `D:\Nexus-Trading-System-MT5_CLEAN`.

## 2) مصفوفة Routes (الأصل 14 ملف صفحة)

| # | Route أصلي | ملف CLEAN | حالة | في NAV CLEAN | ملاحظة |
|---:|---|---|---|---:|---|
| 1 | `/dashboard` | `dashboard/src/app/dashboard/page.tsx` | موجود | نعم (Trading) | يحتوي 9 SUB_TABS داخلية. |
| 2 | `/dashboard/strategies` | `dashboard/src/app/dashboard/strategies/page.tsx` | موجود | نعم | Strategy Research Lab. |
| 3 | `/dashboard/models` | `dashboard/src/app/dashboard/models/page.tsx` | موجود | نعم | Models موحد (ML/DL/RL/HMM/LSTM/Sentiment). |
| 4 | `/dashboard/model-comparison` | `dashboard/src/app/dashboard/model-comparison/page.tsx` | موجود | نعم | Compare/Leaderboard. |
| 5 | `/dashboard/history` | `dashboard/src/app/dashboard/history/page.tsx` | موجود | نعم | Trade History. |
| 6 | `/dashboard/settings` | `dashboard/src/app/dashboard/settings/page.tsx` | موجود | نعم | Settings. |
| 7 | `/dashboard/ml-models` | `dashboard/src/app/dashboard/ml-models/page.tsx` | موجود | **لا** | صفحة تفصيل ML مستقلة؛ مخفية عن NAV (مطابق للأصل). |
| 8 | `/dashboard/deep-learning` | `dashboard/src/app/dashboard/deep-learning/page.tsx` | موجود | **لا** | صفحة تفصيل DL مستقلة؛ مخفية عن NAV. |
| 9 | `/dashboard/reinforcement-learning` | `dashboard/src/app/dashboard/reinforcement-learning/page.tsx` | موجود | **لا** | صفحة تفصيل RL مستقلة؛ مخفية عن NAV. |
| 10 | `/analytics` | `dashboard/src/app/analytics/page.tsx` | موجود (محتوى مختلف) | لا | في الأصل Placeholder؛ في CLEAN يستدعي `/api/performance*` (تطور CLEAN، لا يُنسب للأصل كصفحة تشغيلية أصلية بلا قيد). |
| 11 | `/login` | `dashboard/src/app/login/page.tsx` | موجود | خارج NAV dashboard | Login. |
| 12 | `/` | `dashboard/src/app/page.tsx` | موجود | لا | جذر/redirect. |
| 13 | `/history` | `dashboard/src/app/history/page.tsx` | موجود | لا | alias redirect. |
| 14 | `/settings` | `dashboard/src/app/settings/page.tsx` | موجود | لا | alias redirect. |

## 3) صفحات CLEAN الإضافية (غير مثبتة في جرد الأصل)

| Route | ملف | في NAV | تصنيف |
|---|---|---:|---|
| `/dashboard/capabilities` | `dashboard/src/app/dashboard/capabilities/page.tsx` | نعم | إضافة CLEAN — لا حذف. |
| `/dashboard/data-import` | `dashboard/src/app/dashboard/data-import/page.tsx` | نعم | إضافة CLEAN — لا حذف. |
| `/dashboard/data-readiness` | `dashboard/src/app/dashboard/data-readiness/page.tsx` | نعم | إضافة CLEAN — لا حذف. |
| `/dashboard/roadmap` | `dashboard/src/app/dashboard/roadmap/page.tsx` | نعم | إضافة CLEAN — لا حذف. |

## 4) NAV الحالي (CLEAN)
المصدر: `dashboard/src/app/dashboard/layout.tsx` (`NAV_ITEMS`).

1. `/dashboard` — Trading
2. `/dashboard/strategies` — Strategies
3. `/dashboard/models` — Models
4. `/dashboard/model-comparison` — Compare
5. `/dashboard/history` — History
6. `/dashboard/data-import` — Data Import
7. `/dashboard/data-readiness` — Readiness
8. `/dashboard/roadmap` — Roadmap
9. `/dashboard/settings` — Settings
10. `/dashboard/capabilities` — Capabilities

## 5) SUB_TABS داخل `/dashboard`
المصدر: `dashboard/src/app/dashboard/page.tsx` (`SUB_TABS`). مطابقة للأصل 9/9:
`overview, positions, risk, news, agents, intelligence, journal, backtest, console`. لا تحويل إلى Routes.

## 6) F2 — خريطة ربط مقترحة للصفحات المخفية (بدون تنفيذ)

الصفحات المخفية الموجودة: `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning`.

**خيار مقترح A (الأقل إزعاجاً، يوصى به):** إضافة مجموعة فرعية “Model Details” داخل صفحة `/dashboard/models` أو تحت بند Models في sidebar كروابط ثانوية قابلة للطي، مع الحفاظ على المسارات الحالية كما هي.
- الحفاظ على: `/dashboard/models` كمدخل موحد.
- إضافة روابط تنقل: `ML Trader` → `/dashboard/ml-models`, `DL Trader` → `/dashboard/deep-learning`, `RL Trader` → `/dashboard/reinforcement-learning`.
- عدم تغيير URLs، عدم حذف الصفحات، عدم إنشاء صفحات جديدة.

**خيار بديل B:** إضافة 3 عناصر فرعية مباشرة تحت Models في `NAV_ITEMS` (indented children) عند تفعيل مجموعة Models. يتطلب تعديل layout فقط بعد الموافقة.

**قرار المستخدم:** الخيار A — **داخل صفحة Models فقط**. **تم التنفيذ**: أضيفت روابط `Model Details` داخل `/dashboard/models` إلى `/dashboard/ml-models`, `/dashboard/deep-learning`, `/dashboard/reinforcement-learning` (بدون تغيير URLs/بدون صفحات بديلة).

## 7) HTTP smoke (دليل سريع)
جميع routes المستهدفة أعادت 200 (أو 307 redirect متوقع للجذر/aliases) على `127.0.0.1:3100`. الدليل: `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\ui_smoke_routes.txt`.
