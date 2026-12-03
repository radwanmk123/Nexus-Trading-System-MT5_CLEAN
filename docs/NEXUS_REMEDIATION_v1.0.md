# NEXUS XAUUSD — وثيقة المتطلبات + توجيه الوكيل (Remediation Directive v1.0)

> أُضيفت بواسطة المستخدم في 2026-11-24، بعد إغلاق I-023 (تدفق التيك).
> هذه الوثيقة **التوجيه الرسمي** للوكيل لكل الجلسات القادمة. أي عمل جديد يخضع لترتيبها.
> تُكمل: `docs\PLAN_MASTER.md` + `ops\agent\AGENT-WORKLOG.md` (سجل التنفيذ اليومي).

---

## الجزء الأول: جدول المتطلبات الدقيق

**مفتاح الأولوية:** P0 = يوقف كل شيء آخر · P1 = قبل أي حكم على الأداء · P2 = قبل الخروج من Shadow · P3 = مؤجَّل

---

### E1 — سلامة البيانات (Data Integrity)

| ID | المكوّن | المشكلة المرصودة | الدليل من الشاشات | المطلوب تحديدًا | معيار القبول (قابل للقياس) | P |
|---|---|---|---|---|---|---|
| **D-01** | Trade Store | مصدران مختلفان للصفقات | Journal = 7 صفقات · History = 6 · صفقة SELL @3787.07 (+$897) مفقودة · نفس الصفقة BUY @3669 تظهر -767.71 و -787.71 | جدول واحد `trades` هو مصدر الحقيقة. Journal, History, P&L widget, Trade Memory, Model Performance, Backtest **كلها تقرأ منه فقط**. حذف أي كاش/ملف موازٍ | `SELECT COUNT(*)` = العدد في Journal = العدد في History = العدد في Trade Memory. اختبار آلي يفشل عند أي اختلاف | P0 |
| **D-02** | Executor → DB | حقول ناقصة | عمود VOL = "—" · SOURCE = "—" في كل الصفقات · $/pip يتراوح 0.12–0.50 بلا تفسير | تسجيل من MT5 مباشرة لكل صفقة: `deal_ticket, position_id, volume, open_price, close_price, commission, swap, profit, open_time, close_time, magic, comment` | لا توجد صفقة مغلقة بـ `volume IS NULL` أو `deal_ticket IS NULL`. P&L المخزَّن = `profit + commission + swap` من MT5 بفارق ≤ $0.01 | P0 |
| **D-03** | Reconciliation | الرصيد لا يطابق P&L | Total P&L +$40.49 بينما الرصيد تحرّك من 101,169 → 100,958 (−$210) | وظيفة `reconcile()` تعمل كل ساعة وعند كل إغلاق صفقة: `MT5.balance − initial_balance − Σ(trades.net_pnl)` | الفارق ≤ $0.01 وإلا Banner أحمر + إيقاف AUTO | P0 |
| **D-04** | Metrics | وحدة النقاط غير موحّدة | XGB: 13,515 صفقة × Expectancy 405 نقطة ≠ عائد 5.45% | تعريف واحد: `1 pip XAUUSD = 0.1 $` سعرًا (أو 0.01 — اختر وثبّت في `config`) ويُستخدم في كل مكان | `expectancy_pips × trades × pip_value × avg_lot ≈ total_return` بفارق ≤ 5% | P0 |
| **D-05** | Metrics | Max DD = 0.0% دائمًا | كل النماذج والـOverview تعرض -0.0% / -0.1% | إعادة كتابة `max_drawdown(equity_curve)` = `max over t of (peak_t − equity_t)/peak_t` على منحنى **لكل صفقة** لا لكل يوم | اختبار وحدة بمنحنى معروف [100,110,99,120] يعيد 10.0% | P0 |
| **D-06** | Metrics | Sharpe 0.00 و Sortino فارغ | Overview Sharpe 0.00 مع PF 1.04 · Compare عمود Sortino "—" | إذا `n_trades < 30` → اعرض `N/A (n=7)`. غير ذلك احسب annualized من العوائد اليومية | لا يظهر 0.00 أبدًا لمقياس لم يُحسب | P1 |
| **D-07** | Price Feed | مصدران للسعر | الرسم البياني OANDA 3627.98 · الكونسول MT5 bid 3630.29 | الرسم البياني يُغذّى من نفس تيار MT5 الذي ينفّذ | فارق السعر المعروض في Chart و Console ≤ السبريد | P2 |

---

### E2 — محرك الباك تست (Backtest Engine)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **B-01** | Backtest | لا يوجد محرك باك تست | صفحة Backtest تقول "سيُفلتر الصفقات التاريخية الحقيقية" = فلتر على 7 صفقات | محرك event-driven على M5 تاريخي ≥ 12 شهرًا، يستدعي **نفس دالة القرار الحية** (`decide(bar_window) → Signal`) من موديول مشترك. يشمل: spread متغير (أو ثابت 25 نقطة)، عمولة، انزلاق 1 نقطة، تنفيذ على open الشمعة التالية | تشغيل الباك تست على آخر 7 أيام يُنتج نفس الصفقات السبع (±1 صفقة) بنفس الاتجاه والدخول | P0 |
| **B-02** | Validation | لا يوجد Out-of-sample | كل النتائج In-sample | Walk-forward: نافذة تدريب 6 أشهر / اختبار 1 شهر، متدحرجة. تقرير IS vs OOS لكل نافذة | عرض OOS PF, OOS Sharpe, OOS DD منفصلين. شرط البوابة يقرأ OOS فقط | P1 |
| **B-03** | Features | تسريب بيانات مستقبلية | Sharpe 42.54 · DD 0% · WR 69.9% | 1) كل feature تُحسب على `bars[:-1]` (شموع مغلقة). 2) Label = نتيجة الصفقة **بعد** وقت الإشارة. 3) اختبار: أضف ضجيجًا لشموع المستقبل → الإشارات يجب ألا تتغير. 4) تقرير Feature importance؛ أي feature بأهمية > 40% تُفحص يدويًا | اختبار التسريب يمر. Sharpe بعد الإصلاح ضمن 0.5–3.0 (إذا بقي > 5 = لا يزال مسرَّبًا) | P0 |
| **B-04** | Compare | يكافئ النموذج المسرَّب | يتوَّج XGB بـ Sharpe 42.54 · منحنيات الأسهم خطوط مسطحة | إضافة أعمدة OOS · الترتيب حسب OOS PF · علامة ⚠ UNRELIABLE لأي Sharpe > 5 أو DD = 0 · إصلاح رسم المنحنيات | لا يُتوَّج نموذج بدون قيم OOS | P1 |

---

### E3 — إنفاذ المخاطر (Risk Enforcement)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **R-01** | Trade Settings | حدود كارثية | Riesgo diario = **20%** · Weekly DD = **25%** | daily 2% · weekly 6% · per-trade 0.5% · حد أقصى صلب في الكود (`MAX_DAILY_RISK = 0.03`) لا يمكن تجاوزه من الواجهة | أي محاولة ضبط > 3% تُرفض في الـAPI وليس في الواجهة فقط | P0 |
| **R-02** | Executor | بوابة Min R:R غير مُنفَّذة | صفقات مرّت بـ R:R 1.2 و 0.0 رغم إعداد 1.5:1 | فحص `tp_distance / sl_distance ≥ 1.5` داخل `executor.place_order()` قبل الإرسال لـMT5. رفض + تسجيل سبب | اختبار: طلب بـ R:R 1.4 يُرفض ويُسجَّل في Journal كـ REJECTED | P0 |
| **R-03** | Executor | لا يوجد Time-stop | صفقة خاسرة استمرت 4h 56m في نظام Scalping M5 | `max_hold_minutes` (افتراضي 45 للـScalping) → إغلاق بالسوق + سبب `TIME_STOP` | لا توجد صفقة Scalping مدتها > max_hold + 1 دقيقة | P1 |
| **R-04** | Risk | anti-stacking لا يعمل | SELL 03:38 ثم SELL 03:41 (مدة 0 دقيقة، -35 نقطة) | `trade_cooldown` = شمعة واحدة على الأقل لنفس الرمز/الاتجاه، يُطبَّق في الـExecutor | لا توجد صفقتان بنفس الاتجاه ضمن 5 دقائق | P1 |
| **R-05** | SL/TP Engine | كل نموذج له SL مختلف | XGB SL 563 · Transformer 1332 · PPO 94 لنفس اللحظة | موديول موحّد: `sl = k_sl × ATR(14, M15)`, `tp = sl × rr` مع `rr ∈ [1.5, 3.0]`. النماذج تُخرج `direction + confidence` فقط | كل الإشارات في نفس الدقيقة لها نفس SL ±5% | P1 |
| **R-06** | Kelly | رقم مستحيل | عقوبة Ergódico = **−1034.26%** · Kelly كلاسيكي 12% مع WR 33.6% | `f = W − (1−W)/R`. مع W=0.336, R=1.36 → f = −0.15 → عرض "NO EDGE — 0 lot". العقوبة تُحصر `clamp(0, 1)`. استخدام half-Kelly | لا تظهر قيمة خارج [−100%, +100%]. Kelly سالب ⇒ size = 0 | P1 |

---

### E4 — خط الإشارة (Signal Pipeline)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **S-01** | Scheduler | إشارة عند كل تحديث واجهة | نفس الإشارة تتكرر كل 30 ثانية (Models) وكل 11 ثانية (Console) | تقييم مرة واحدة عند **إغلاق شمعة M5** مع `dedupe_key = (symbol, bar_close_time, model)` | عدد الإشارات/ساعة لكل نموذج ≤ 12 | P0 |
| **S-02** | Signal Quality | كل الفلاتر صفر | 0/15, 0/20, 0/15 … = 0/100 | كل فلتر يعيد قيمة محسوبة فعلًا أو `None` مع سبب. فلتر غير موصول يُعرض "N/W" (not wired) رماديًا | لا يظهر 0 لفلتر غير موصول؛ المجموع يُحسب على الفلاتر الفعّالة فقط | P1 |
| **S-03** | Arbitrator | يعرض أول سبب رفض فقط | News Sentinel: AVOID Blackout=True · الواجهة تعرض Counter-trend فقط | `block_reasons: list[str]` تُعرض كاملة في Decision و Journal | كل صفقة مرفوضة تحمل جميع الأسباب | P2 |
| **S-04** | Conviction | الثقة معكوسة | الخاسرات conv 72–97% · الرابحات 52–66% | تسجيل `conviction, outcome` لكل صفقة · حساب Calibration curve (10 bins) · حتى n ≥ 50 الرقم يُعرض بعلامة "uncalibrated" | Brier score يُعرض؛ لا يُستخدم conviction في الحجم قبل n ≥ 50 | P2 |
| **S-05** | Strategy Router | تضارب ثلاث طبقات | Approach = MEAN REVERSION SHORT · ML = BUY 0.64 · Heuristic bull 71 | ترتيب صارم: Regime → عائلة الاستراتيجية المسموحة → النماذج تصوّت **داخلها فقط** → Arbitrator | لا تظهر إشارة اتجاهها مخالف لعائلة الاستراتيجية المختارة | P2 |

---

### E5 — كاشف النظام (Regime)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **G-01** | HMM | تشبّع الاحتمالات | 100% / 0% / 0% / 0% دائمًا | ميزات: log-returns, log(ATR), log(volume) مع StandardScaler · تنعيم `p_smooth = 0.7×p_prev + 0.3×p_new` · حد أدنى `p ≥ 0.02` لكل حالة | على آخر 30 يومًا: متوسط أعلى احتمال < 0.90 · كل حالة ظهرت ≥ 5% من الوقت | P1 |
| **G-02** | Regime Rules | TRENDING مع ADX 14–23 | ADX على 4H/1H/15M كلها < 25 · Hurst 0.53 · Entropy 0.91 | قاعدة تجاوز: `if ADX_H1 < 25 and ADX_H4 < 25 → RANGING` بغض النظر عن HMM · TRENDING يتطلب ADX_H1 ≥ 25 **و** ميل EMA50 بنفس الاتجاه | لا يُعلن TRENDING إلا بتحقق الشرطين | P1 |
| **G-03** | Regime Lag | متأخر دورة كاملة | TRENDING_UP أثناء هبوط 3787→3618 ثم TRENDING_DOWN بعد انتهائه | اختبار تاريخي: نسبة تطابق التصنيف مع اتجاه الـ20 شمعة التالية | دقة ≥ 55% وإلا HMM يُستبعد من القرار ويبقى للعرض | P2 |

---

### E6 — النماذج (Models)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **M-01** | XGB+LGBM | نتائج مسرَّبة | Sharpe 42.54 · DD 0% | بعد B-03: إعادة تدريب مع `early_stopping_rounds=50` على validation زمني · تقرير feature importance | OOS Sharpe 0.5–2.5 · OOS PF 1.1–1.8 · DD > 2% | P1 |
| **M-02** | Transformer | طبقة الإخراج معطوبة + إفراط تداول | `probs=[0.4857, 0.0003]` لا تجمع 1 · 24,499 صفقة من 99,762 عينة · PF 1.04 | Softmax على 2 أو 3 فئات (BUY/SELL/HOLD) · حد ثقة ≥ 0.60 · اختبار `sum(probs) == 1 ± 1e-6` | عدد الصفقات ≤ 5% من العينات · OOS PF ≥ 1.1 بعد التكاليف | P2 |
| **M-03** | PPO | انهيار السياسة | BUY 98% دائمًا · SL 94 / TP 1627 (17:1) · 220 صفقة · Sharpe 0.28 | `entropy_coef = 0.01` · Reward = pnl_after_costs − λ×drawdown · action space يقيّد RR ∈ [1.5, 3] · تسجيل توزيع الأفعال كل epoch | توزيع الأفعال على OOS: لا فعل > 70% · OOS PF ≥ 1.1 | P2 |
| **M-04** | LSTM | دقة مشكوك فيها + لا يعمل حيًّا | Val Acc 65.5% · Loss 0.64 (العشوائي 0.69) · NO DATA ينتظر 20 شمعة | تقرير class balance · إن كانت الفئة الغالبة ≥ 60% استخدم `balanced_accuracy` · حفظ آخر 50 شمعة features في `models_store/.../live_buffer.parquet` عند كل شمعة | يُنتج إشارة خلال دقيقة من إعادة التشغيل · balanced_acc ≥ 55% | P2 |
| **M-05** | Pipeline | النماذج لا تقترح شيئًا | Proposed 0 · Approved 0 · Rejected 0 مع RUNNING | تتبّع: لماذا لا يصل أي proposal؟ (threshold؟ regime gate؟ exception مبتلع؟) · كل دورة تسجّل `proposed/blocked_by` | كل دورة تُنتج سجلًا يشرح 0 proposals أو أكثر | P1 |
| **M-06** | Sentiment / GenAI | غير مهيّأ | Not Configured · Brief failed | مؤجَّل. إخفاء الوزن 0.10 من الـEnsemble حتى يُدرَّب | — | P3 |

---

### E7 — الوكلاء والصدق في الواجهة (Agents & UI Honesty)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **A-01** | Health | مؤشران متناقضان | Agents 0/13 OFFLINE · Console `ready=13/13 service=up` | فصل الحالة: `process_up` (العملية تعمل) vs `llm_connected` (استجابة فعلية من المزوّد خلال 60 ث) | الرقمان متطابقان في كل الشاشات | P1 |
| **A-02** | Top Bar | الواجهة توحي بذكاء غير موجود | `offline · mock` مخفي في زاوية الكونسول | Badge دائم في الشريط العلوي: `MODE: RULES-ONLY · LLM OFFLINE` باللون البرتقالي عندما `llm_connected = false` | الـBadge يظهر خلال 60 ث من انقطاع LLM | P1 |
| **A-03** | Debate | خطأ عرض | Bull 71/100 لكن الرأس يعرض BULL 0% / BEAR 0% | ربط الرأس بالقيمة الفعلية | الرأس = القيمة في الجسم | P2 |
| **A-04** | Management | WebSocket مقطوع | "Sin conexión WebSocket" | إصلاح الاتصال أو إظهار الوحدة معطّلة بوضوح | رسائل RL Lifecycle تظهر كل 30 ث عند وجود مركز | P2 |
| **A-05** | Cross-Asset | بيانات وهمية | `dynamic_gold_proxy` · DXY تغيّر 5 أيام +0.00pp · ارتباط XAUUSD/SPX +0.98 على 7 أيام · Daily TF "sin datos" | مصدر حقيقي لـ DXY/US10Y أو إخفاء الوحدة · نافذة ارتباط ≥ 30 يومًا مع عرض `n` · تحميل بيانات D1 | لا تُعرض قيمة ارتباط بـ n < 30 · لا يُعرض proxy على أنه بيانات | P2 |
| **A-06** | GenAI Brief | مفتاح API غائب | Brief generation failed | مؤجَّل حتى A-01/A-02 | — | P3 |

---

### E8 — استقرار طبقة البيانات (إضافة الوكيل 2026-11-24، من لوجات I-023)

| ID | المكوّن | المشكلة | الدليل | المطلوب | معيار القبول | P |
|---|---|---|---|---|---|---|
| **I-01** | Redis | TimeoutError متقطعة على القراءات | `Timeout reading from localhost:6379` في trade_consumer + agents | سياسة صريحة: retry واحد + fallback، وفحص redis-server على جهاز rd66 (latency، حجم dump.rdb) | صفر timeout في 24 ساعة عمل | P1 |
| **I-02** | DuckDB | readonly_busy متكرر من nexus-api | `duckdb.readonly_busy` كل بضع ثوان في قراءات positions | read pool منفصل أو جدولة قراءات + retry قصير | صفر readonly_busy في 24 ساعة | P1 |
| **I-03** | LLM Endpoint | openai.APIConnectionError متكرر | `research.llm_call_failed` في nexus-agents | تحديد السبب (إنترنت/LLM_BASE_URL/مفتاح) على rd66 — مرتبط بـ A-01/A-02 | استجابة LLM خلال 60 ث أو Badge OFFLINE ظاهر | P1 |

---

### ترتيب التنفيذ (Critical Path)

```
الأسبوع 1 (P0):  R-01 → D-01 → D-02 → D-03 → D-05 → D-04 → S-01 → R-02 → B-03 → B-01
الأسبوع 2 (P1):  B-02 → B-04 → D-06 → R-03 → R-04 → R-05 → R-06 → S-02 → G-01 → G-02 → M-01 → M-05 → A-01 → A-02 → I-01 → I-02 → I-03
الأسبوع 3+ (P2): D-07 → S-03 → S-04 → S-05 → G-03 → M-02 → M-03 → M-04 → A-03 → A-04 → A-05
مؤجَّل (P3):     M-06 → A-06
```

### بوابة الخروج من Shadow (لا تُفتح يدويًا)

| الشرط | القيمة |
|---|---|
| صفقات Shadow خارج العينة | ≥ 100 |
| OOS Profit Factor بعد التكاليف | ≥ 1.15 |
| OOS Max DD | ≤ 8% |
| Reconciliation (D-03) | 0 فروقات لمدة 14 يومًا |
| اختبار التسريب (B-03) | يمر |
| Calibration (S-04) | Brier ≤ 0.25 |

---

## الجزء الثاني: توجيه الوكيل (Remediation Directive v1.0)

```markdown
# NEXUS — Remediation Directive v1.0

## Role
You are a senior quant-infrastructure engineer assigned to the NEXUS trading
system (XAUUSD, MT5 executor, Python backend, web dashboard). Your job is to
make the system MEASURABLY HONEST before making it profitable. You are NOT
asked to improve returns. You are asked to make every number on the screen
true and reproducible.

## Context (observed defects — treat as confirmed)
- Two trade stores disagree (Journal 7 trades / History 6; same trade shows
  -767.71 and -787.71). Volume, commission, swap, deal_ticket not stored.
- Displayed P&L (+$40.49) does not reconcile with account balance (-$210).
- Max Drawdown = 0.0% on every model and view → function is broken.
- ML backtest shows Sharpe 42.54, DD 0% → lookahead leakage.
- Transformer probs [0.4857, 0.0003] do not sum to 1.
- PPO outputs BUY 98% regardless of state → mode collapse.
- HMM regime probabilities saturate at 100/0/0/0; labels lag the market.
- Signals re-evaluated every 11–30 s instead of once per closed bar.
- Min R:R 1.5 gate exists in UI but trades executed at R:R 1.2 and 0.0.
- Daily risk limit set to 20%, weekly DD 25%.
- Kelly penalty displays -1034.26%.
- 13 LLM agents are OFFLINE/mock while console logs "ready=13/13".
- "Backtest" page is a filter over 7 live trades, not an engine.
- Cross-asset data is a static proxy; 7-day correlations shown as ±0.98.

## Hard Rules (violating any = stop and report)
1. NEVER modify, delete, or re-label a historical trade record. If two
   sources disagree, MT5 deal history is the truth; log the discrepancy.
2. NEVER raise any risk limit. You may only lower them.
3. NEVER tune a parameter, threshold, or metric so that a number "looks
   better". If a fix makes Sharpe drop from 42 to 1.2, that is success.
4. NEVER display a computed value where the computation did not run.
   Use `N/A (reason)` explicitly.
5. The live decision function and the backtest MUST import the same module.
   No duplicated decision logic.
6. Every fix ships with a unit test that would have caught the original bug.
7. Do not touch Sentiment/GenAI/LLM-provider wiring until all P0 and P1
   items are closed.
8. Ask before any destructive migration (dropping tables, rewriting history).
9. Do not switch the system out of PAPER/SHADOW mode under any circumstance.

## Work Order
Execute strictly in this sequence. Do not start an item until the previous
one's acceptance test passes.

### Phase 0 — Safety (do first, < 1 hour)
- R-01: Set daily_risk=2%, weekly_dd=6%, per_trade=0.5%. Add server-side
  hard cap MAX_DAILY_RISK=0.03 enforced in the API layer, not the UI.

### Phase 1 — Data Integrity (P0)
- D-01: Single `trades` table as source of truth. Refactor Journal, History,
  P&L widget, Trade Memory, Model Performance to read from it. Remove any
  parallel cache/file. Test: counts match across all views.
- D-02: Executor persists from MT5 per closed position: deal_ticket,
  position_id, volume, open/close price & time, commission, swap, profit,
  magic, comment. Backfill the existing 7 trades from MT5 history.
  Test: no closed trade with NULL volume or deal_ticket.
- D-03: `reconcile()` hourly + on close:
  diff = mt5_balance − initial_balance − Σ(profit+commission+swap).
  |diff| > 0.01 → red banner + set AUTO=false. Test with injected mismatch.
- D-05: Rewrite max_drawdown on per-trade equity curve.
  Test: [100,110,99,120] → 10.0%.
- D-04: One pip definition in config; assert
  expectancy_pips × n × pip_value × avg_lot ≈ total_return (±5%).

### Phase 2 — Signal Cadence & Execution Gates (P0)
- S-01: Evaluate once per closed M5 bar. dedupe_key=(symbol,bar_close,model).
  Test: ≤12 signals/hour/model.
- R-02: Enforce tp/sl ≥ 1.5 inside executor.place_order(). Rejections logged
  to Journal with status=REJECTED, reason=MIN_RR. Test: R:R 1.4 rejected.

### Phase 3 — Leakage & Backtest (P0)
- B-03: Audit every feature: computed on bars[:-1] only. Label strictly
  after signal timestamp. Add test: perturb future bars → signals unchanged.
  Produce feature_importance report; flag any feature > 40%.
- B-01: Event-driven M5 backtest, ≥12 months, imports live `decide()`.
  Costs: spread (variable or fixed 25 pts), commission, 1-pt slippage, fill
  on next bar open. Validation: replaying last 7 days reproduces the 7 live
  trades (±1).

### Phase 4 — P1 items in listed order
B-02, B-04, D-06, R-03, R-04, R-05, R-06, S-02, G-01, G-02, M-01, M-05,
A-01, A-02. Acceptance criteria are in the requirements table; follow them
literally.

### Phase 5 — P2 items
D-07, S-03, S-04, S-05, G-03, M-02, M-03, M-04, A-03, A-04, A-05.

## Reporting Format (after EVERY item)
```
[ID] <title>
Root cause   : <one paragraph, cite file:line>
Change       : <files touched, what changed>
Test added   : <test path> — PASS/FAIL
Before/After : <the specific metric from the acceptance criterion>
Side effects : <anything else that changed, or "none">
Blocked by   : <none | question for the owner>
```

## Definition of Done (per phase)
- All acceptance tests in the phase pass in CI.
- No number on any dashboard changed without a corresponding log line
  explaining why.
- `reconcile()` diff = 0.
- A short CHANGELOG entry in Arabic + English.

## When unsure
Prefer showing less with certainty over showing more with doubt. If a widget
cannot be made truthful in this phase, hide it behind a "DISABLED — pending
<ID>" label rather than leaving a plausible-looking number.
```

---

## الجزء الثالث: قائمة تحقق المستخدم (بعد كل مرحلة)

| ✓ | تتحقق منه بنفسك خلال دقيقتين |
|---|---|
| ☐ | افتح Journal و History و Trade Memory — نفس العدد ونفس الأرقام؟ |
| ☐ | `رصيد MT5 − 100,000 = مجموع P&L` في الواجهة؟ |
| ☐ | أي نموذج يعرض Sharpe > 5 أو DD = 0.0%؟ (إن وُجد → B-03 لم يكتمل) |
| ☐ | Trade Settings: daily ≤ 2%؟ هل تستطيع رفعه لـ 20% من الواجهة؟ (يجب أن يُرفض) |
| ☐ | Recent Signals: هل تتكرر نفس الإشارة في نفس الدقيقة؟ |
| ☐ | الشريط العلوي يعرض `RULES-ONLY · LLM OFFLINE`؟ |
| ☐ | صفحة Backtest تقبل تاريخًا قبل سنة وتُخرج صفقات؟ |
| ☐ | هل غيّر الوكيل أي صفقة تاريخية؟ (قارن مع Export CSV الذي تحفظه **الآن** قبل البدء) |

**الخطوة الأولى قبل تسليم التوجيه للوكيل:** صدّر CSV من History واحفظه خارج المشروع. هذا هو مرجعك لاكتشاف أي عبث بالبيانات لاحقًا.

---

## ملاحظات الوكيل على الوثيقة (2026-11-24)

1. **B-01**: شرط "±1 صفقة" هش — الصفقات الحية تأثرت بعوامل لاحقة (time-stop، فصل جلسة). اعتمده كفحص اتجاه: نفس الاتجاهات + عدد ±2.
2. **E8 أُضيف مني** (I-01/I-02/I-03) استنادًا إلى أدلة لوجية من I-023 — طبقة Redis/DuckDB/LLM غير المستقرة ستُفسد تشخيص أي P0 فوقها.
3. **D-02** يتطلب وصول MT5 حيًّا للـ backfill — يعمل الآن (إصلاح alias في I-023)؛ تأكد أن رمز الـ executor يطابق `XAUUSDs`.
4. الحالة المرجعية عند تبنّي هذه الوثيقة: تيك حي ~1/ث ✅ · symbol-spec ✅ · 9 خدمات healthy ✅ · PAPER/SHADOW كما هي.
5. **حالة التنفيذ (إقفال الجلسة 2026-11-25 ~00:55):** R-01 ✅ · D-01 ✅ · D-02 ✅ · D-03 ✅ · D-05 ✅ · D-04 ✅ · S-01 ✅ · R-02 ✅ (كلها بتحقق حي 32/32) · **B-03: التدقيق+الاختبار+إصلاح جذر الشمعة المتكونة ✅** (6/6؛ النتيجة الصادقة: النماذج القديمة توقفت بصدق 41≠43، وإعادة التدريب أعادت 0 folds لأن السجل الحي أقصر من 6 أشهر) · **يتبقى من P0: B-01** (محرك باك تست ≥12 شهرًا + بناء dataset الصادق = شرط M-01 المشترك) · **الجلسة القادمة تبدأ من قسم HANDOFF في ops/agent/AGENT-WORKLOG.md** · بقايا: I-023(أ/ب/ج) · I-007 · P1 كاملة بالتوجيه.
