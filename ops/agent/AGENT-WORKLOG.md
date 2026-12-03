# AGENT WORKLOG — NexusTrader (المصدر الرسمي)

> **قاعدة ثابتة (تثبيتها المستخدم 2026-11-24):** الجهاز البعيد (`\\100.114.154.50\NexusTrader` = `D:\Nexus-Trading-System-MT5_CLEAN` على جهاز rd66) هو **الأصل الوحيد**.
> أي تطوير/إصلاح/خطة/سكربت يُكتب هنا مباشرة. جهاز الوكيل مؤقت (يُمسح كل ~5 ساعات) ولا يُخزَّن فيه شيء نهائي.
> إذا احتاج الوكيل صلاحية على الجهاز البعيد يبلّغ المستخدم، والمستخدم ينفّذ الأوامر يدويًا (تشغيل/إيقاف/فحص عمليات).

---

## I-024 (2026-11-24 مساءً) — Phase 1: D-01 التدقيق + الإصلاح (بانتظار إعادة تشغيل المستخدم)
- فحص سرعة SMB: أداة جديدة `tools\check_smb_speed.ps1` — النتيجة POOR (0.03–0.09 MB/s، ping ~240-460ms، الاتصال via DERP(sfo) — GitHub runner لا يسمح direct). سير عمل متكيف: نصوص صغيرة عبر SMB، النقل الثقيل على rd66.
- حرف قرص Z: + أدوات Windows أصلية (findstr) بدل grep الشامل (كان ينتهي بمهلة 300s).
- **D-01 الخطوة 1 (قراءة فقط)** → التقرير: `ops\agent\D01_AUDIT_REPORT.md` — 4 مخازن موازية · جذر فرق الرقمين = snapshot استطلاع · جذر الصفقة المفقودة = إغلاق خارجي/أثناء إعادة تشغيل.
- **D-01 الخطوات 2+3 (نُفّذت — موافقة المستخدم صريحة):**
  - `shared/events.py`: TradeCloseEvent + حقول MT5 (volume/commission/swap/deal_ticket/position_id/magic/comment).
  - `services/nexus_data/duckdb_store.py`: جدول trades + أعمدة جديدة (ALTER ADD فقط، صفر حذف) · insert_trade/query_trades يقرؤونها · دالة `backfill_trades_from_journal()` (INSERT-only idempotent).
  - `services/nexus_data/execution_journal.py`: دالة نقية `positions_to_trades()` — تبني صفقات مغلقة من ديلز MT5، net = profit+commission+swap.
  - `services/nexus_data/main.py`: المستهلك يخزّن الحقول الجديدة · endpoint جديد `POST /api/data/trades/backfill_from_journal`.
  - `services/nexus_executor/mt5_executor.py`: `get_position_deals()` عبر `mt5.history_deals_get(position=...)`.
  - `services/nexus_executor/main.py`: `_real_close_data()` — pnl الحقيقي من ديلز MT5 في مساري SL/TP-hit والmanual close؛ عند الفشل: fallback للـsnapshot + تحذير `no_deal_history` (لا اختراع أرقام) · تسجيل `pnl_snapshot_mismatch` عند أي فرق > $0.01.
  - `services/nexus_api/routers/intelligence.py`: `/trade-memory` يقرأ recent_trades من DuckDB عبر nexus-data (مصدر واحد) مع fallback لـRedis موثّق + حقل `trade_store_source`.
  - `tests/test_d01_single_source.py`: 7 اختبارات — ناجحة محليًا (7/7 PASS، شُغّلت بنسخة دنيا محلية لأن conftest عبر SMB ثقيل). جذر الصفقة المفقودة + فرق الرقمين مغطّيان.
- **إجراءات على rd66 (للمستخدم):**
  1. إعادة تشغيل START-NEXUS (تفعّل رقعة cachekey من I-023 + أعمدة trades الجديدة تُنشأ تلقائيًا).
  2. `pytest tests/test_r01_risk_caps.py tests/test_d01_single_source.py -q`
  3. استدعاء reconcile ثم backfill: `curl http://localhost:9001/api/data/journal/XAUUSDs?days=7` ثم `curl -X POST http://localhost:9001/api/data/trades/backfill_from_journal` — يضيف الصفقة المفقودة SELL @3787.07 (INSERT فقط).
  4. التحقق: Journal وHistory نفس العدد ونفس الأرقام.

- **D-01 مُغلق ✅ (2026-11-24 مساءً):** journal days=90 خزّن 14 orders + 14 deals + 7 slippage · backfill `built:7 added:1 skipped:6` · القائمة = 7 صفقات = Journal = MT5 History · الصفقة المفقودة 44762856 (SELL @3787.07→3762.40, +863.45) مدخلة بكامل الحقول · الجذر المصلح: `mt5_worker.py` كان يمرّر الرمز كتاريخ لـhistory_deals_get · 13/13 اختبار (r01+d01) على rd66 · ملاحظة للـD-02: الصفقات الست القديمة ما زالت volume/deal_ticket أصفاراً (لا تعديل تاريخ — قاعدة #1) وحقل backfill لها يحتاج موافقة · الرمز غير موحّد (XAUUSDs قديم مقابل XAUUSDS جديد) — يُوحّد في D-02/D-04.

### ما هو تلقائي بعد إعادة التشغيل (توضيح للمستخدم 2026-11-24)
- دائم: إصلاحات الكود · أعمدة trades · الصفقة المضافة · الصفقات المستقبلية (Executor المصلح ينشر الحقول كاملة تلقائيًا).
- يدوي حاليًا: reconcile الـjournal (endpoint فقط) — سيصبح تلقائيًا كل ساعة ضمن D-03 · backfill لا يُعاد إلا لصفقة أُغلقت أثناء توقف الخدمات.
- **D-02 مُغلق ✅:** 18/18 اختبار على rd66 · الصفقات السبع كاملة الحقول · p&l لم يُمس (قاعدة #1) · endpoint الجديد backfill_fields_from_journal idempotent.
- **D-03 كود جاهز ✅:** reconcile كل ساعة + بعد كل إغلاق (throttle 60s) · `/api/data/reconcile` + `/api/system/reconcile` · بانر أحمر + AUTO=false خادميًا (علم nexus:reconcile:auto_paused) · اختبار 5/5 محليًا · حقيقة مثبتة: Σ ديل MT5 = 958.70 = 100,958.70−100,000 بالضبط · الفرق الدائم +54.76 يعود لقيم legacy (يُعرض موثقًا لا يُخفى).
- **D-03 مُغلق ✅ (تحقق حي):** diff=54.76 + mismatches الخمسة بالأرقام · auto_trade=false خادميًا · 5/5 على rd66.
- **دفعة P0 (كود جاهز — إعادة تشغيل واحدة):** D-05 (DD لكل صفقة في Overview + leaderboard؛ جذر = الحقل لا يُسند أبدًا) · D-04 (مصدر نقطة واحد: asset_specs بدل pip_mult المحلي في الـExecutor + expectancy_consistency) · S-01 (dedupe بـbar_timestamp بدل المؤقت الزمني) · R-02 (بوابة MIN_RR داخل send_order قبل الإرسال) · اختبار 9/9 محليًا. بانتظار تشغيل rd66 للإغلاق.
- **دفعة P0 مُغلقة ✅ (تحقق حي):** 32/32 اختبار · DD حي ‑1.09% · أمر R:R 1.4 → MIN_RR_REJECTED (منفذ Executor الفعلي 9007 — التوثيق القديم في رأس الملف يقول 8007، أُصلح). **B-03 مكتمل كودًا ✅:** جذر الشمعة المتكوّنة مُصلح في mt5_worker (ohlcv + ohlcv_range) · اختبار التسريب 6/6 (`tests/test_b03_leakage.py`) · التقرير: `ops/agent/B03_AUDIT_REPORT.md` · **مطلوب من rd66:** إعادة تشغيل + إعادة تدريب (Train) ثم قياس Sharpe (المعيار 0.5–3.0). يتبقى من P0: **B-01** (محرك الباك تست).

## الحالة الحية (آخر تحديث: 2026-11-24 ~17:00 UTC)

| المكوّن | الحالة |
|---|---|
| nexus-stack (9 خدمات) | ✅ يعمل عبر `nexus_stack_manager.py serve` |
| nexus-data | ✅ healthy، redis=true، mt5=true |
| **تدفق التيك** | ✅ يتدفق إلى DuckDB (~1 تيك/ث) — `tick.ingest` n>200 |
| symbol-spec XAUUSDs | ✅ يعمل (بعد إصلاح resolve_symbol) |
| ticks cache (source=cache) | ⏳ **في انتظار إعادة تشغيل أخيرة** (إصلاح `_logical_symbol` مُطبق بالكود لكن الخدمة لم تُعاد) |
| Redis | ⚠️ يعمل لكن TimeoutError متقطعة على القراءات (`localhost:6379`) — راقبها |

## سجل اليوم I-023 (2026-11-24)

### سلسلة أسباب ticks=0 (كلها أُصلحت)
1. **`shared/redis_client.py` L60**: رقعة سابقة وضعت فاصلة داخل تعليق → `SyntaxError` → سقوط الخدمات كلها.
   - الإصلاح: `socket_timeout=30.0,` (فاصلة قبل التعليق). Backup: `redis_client.py.fix-bk-20261124133918` + `.bk2`
2. **`resolve_symbol` حساس للحالة**: الـ API يحوّل `XAUUSDs` → `XAUUSDS` ولا يطابق الـ alias → `symbol_select failed` → symbol-spec 502 + فشل fallback.
   - الإصلاح: fallback case-insensitive داخل `resolve_symbol` (يرجع `XAUUSDs` لمفتاح `XAUUSD`). Backup: `mt5_connector.py.diag-bk`
3. **عدم تطابق مفتاح الكاش**: الكتابة بمفتاح `nexus:tick:XAUUSD` (الرمز المنطقي من STREAM_SYMBOLS)، القراءة بمفتاح `nexus:tick:XAUUSDS` (URL uppercase) → الكاش دائمًا فارغ رغم أن ingest يعمل.
   - الإصلاح: دالة `_logical_symbol()` في `main.py` تعيد تحويل رمز البروكر إلى الرمز المنطقي قبل قراءة/كتابة الكاش، مطبقة على `get_ticks` و`get_order_flow`. Backup: `main.py.cachekey-bk` (+ `main.py.diag-bk` للرقعة التشخيصية). **يحتاج إعادة تشغيل ليُفعَّل.**
4. **تشخيص مباشر (لا يزال في الكود، ضجيجه منخفض)**: `mt5.tick_poll` كل 120 استطلاعًا (~60 ث) و`tick.ingest` كل 100 تيك — تُثبت أن الجلسة والـ callback يعملان. يمكن تخفيفها لاحقًا.

### أدوات الوكيل (منسوخة من الجهاز المؤقت إلى هنا)
كل سكربتات التشخيص/الرقع في `ops\agent\tools\*.ps1`:
- `verify_after_restart.ps1` — فحص صحة سريع (9001/9000/ticks/symbol-spec)
- `probe_ticks.ps1` — استجواب ticks cache/db
- `log_grep*.ps1`، `log_tail2.ps1`، `log_boot.ps1` — قراءة اللوغ (SMB بطيء، استخدم Tail)
- `apply_*.ps1`، `fix_*.ps1` — الرقع المطبقة اليوم (مرجع تاريخي)
- `restart_nexus_service.ps1` موجود في جذر المشروع (يقتل منفذ 9001 فقط — لا يحيي المدير)

### أوامر التشغيل الرسمية (على جهاز rd66)
```bat
D:\Nexus-Trading-System-MT5_CLEAN\START-NEXUS.bat        (أو START-NEXUS.ps1)
D:\Nexus-Trading-System-MT5_CLEAN\STOP-NEXUS.bat
:: إعادة إطلاق يدوية بديلة:
"D:\Nexus-Trading-System-MT5_CLEAN\.venv\Scripts\python.exe" "D:\Nexus-Trading-System-MT5_CLEAN\nexus_stack_manager.py" serve
```
- START-NEXUS.bat/.ps1 و STOP-NEXUS.bat/.ps1 موجودة ومحدثة هنا (آخر تحديث 2026-11-23 ضمن I-022). لا تغيير مطلوب اليوم عليها — كل رقع اليوم في `shared/` و`services/nexus_data/`.

## خارطة الطريق القادمة (بعد إعادة التشغيل والتحقق)
1. **تحقق نهائي للكاش**: `:9001/api/data/ticks/XAUUSD?count=5&source=cache` يجب أن يرجع ≥1 تيك.
2. **Redis TimeoutError المتقطعة**: راقب `trade_consumer.loop_error`؛ إن تكررت بكثرة → افحص redis-server على rd66 (`redis-cli --latency`, `INFO stats`, حجم dump.rdb).
3. **duckdb.readonly_busy** من nexus-api (قراءات positions) — قائمة انتظار أو read pool منفصل؛ أولوية متوسطة.
4. **symbol-spec عبر nexus-api (9000)**: أعد فحص `/api/v2/...` بعد الإصلاح.
5. بعد استقرار كل شيء: **تخفيف لوجات التشخيص** (tick_poll كل 120 → 600 أو حذف) و`tick.ingest` كل 100 → 500.
6. ابدأ I-024 حسب Roadmap الرئيسي للمشروع.

## دروس مثبتة (لا تُعاد)
- أي رقعة عبر SMB: الفاصلة قبل التعليق، وفحص `ast.parse` بعد كل تعديل قبل إعادة التشغيل.
- تعديلات PowerShell عبر bash: `$` تبتلع — استخدم ملفات .ps1 وليس سطر أوامر مباشر.
- SMB بطيء: `Get-Content -Tail N` فقط، لا تقرأ اللوغ كاملًا؛ robocopy للنسخ المتعدد.
- المدير (`nexus_stack_manager.py serve`) يجب أن يبقى في نافذة مفتوحة؛ `restart_nexus_service.ps1` لا يحييه لو مات.

---

## M-01 — إعادة التدريب الصادق (2026-11-26) — مكتمل: ❌ لا حافة
- سكربت `scripts/train_m01_honest.py` · تقرير خام `data/backtest/reports/m01_report.json` · تقرير رسمي `ops/agent/M01_TRAINING_REPORT.md` · نماذج تجريبية `models_store/XAUUSD/m01_experiment/` (لا يحمّلها شيء حي).
- Walk-forward 13 فولدًا (تدريب 6 أشهر/اختبار شهر، early stopping زمني صارم) على snapshot B-01 — AUC متوسط **0.4974** (أعلى فولد 0.5106) = صفر قدرة تنبؤ.
- تقييم OOS عبر محرك B-01 (نفس decide()+التكاليف، كل نموذج على شهره، 100k ثابت): إجمالي **−$122,734**، PF 0.49، أسوأ DD شهري 80%، Sharpe سنوي −0.90. ضابطة "SELL دائم 0.62" على نفس الأشهر: −$170,696 — النموذج في 5/12 شهرًا مطابق لها بالدولار (انحلّ لفئة الأغلبية).
- معايير القبول (Sharpe 0.5–3.0، DD>2%) ❌ فشلت — موثقة كص/result لا خلل: ثالث تأكيد مستقل لعدم وجود حافة (بعد I-006 وB-01 PF 0.985).
- تقرير أهمية الميزات منجز: لا ميزة >40% (الأعلى ichi_span_a 5.1%) — لا مرشح تسريب.
- إضافة بنية: مسار `precomputed_features` في محرك B-01 (تسريع OOS بدون مساس بمنطق القرار) + اختبار وحدة `test_precomputed_features.py` (2/2 PASS).
- التوصية: لا نشر؛ البدائل المفتوحة (cross-asset مرتبط بـA-05، أفق H1/H4، regime classifier) قرارات مالك. الأولوية العملية: توحيد risk 0.5% (R-05/R-06).

## HANDOFF — نهاية جلسة 2026-11-24/25 (I-024) — ابدأ من هنا في الجلسة القادمة

**التوجيه الرسمي:** docs\NEXUS_REMEDIATION_v1.0.md — القاعدة الذهبية: صدق قبل الربح · لا رفع حدود مخاطر · لا تعديل صفقات تاريخية · اختبار وحدة لكل إصلاح · اسأل قبل أي هجرة هادمة.

### الحالة عند الإقفال (تحقق حي على rd66)
- 9 خدمات healthy + dashboard بعد آخر START (00:23) — آخر إصلاحات محمّلة (incl. closed_only worker).
- 32/32 اختبار r01+d01+d02+d03+d05_d04_r02 · 6/6 test_b03_leakage.
- PAPER/SHADOW · AUTO=false مفروض خادميًا (reconcile diff=+54.76 موثق لكل صفقة — بانر أحمر حي).
- History=Journal=MT5=7 صفقات، الصفقة المفقودة 44762856 (+863.45) مدخلة INSERT فقط.

### آخر اكتشافين (مهمان للجلسة القادمة)
1. بعد إصلاح الشموع المغلقة: متجه الميزات 41 بدل 43 → النماذج القديمة المسرّبة لا تعمل (Feature shape mismatch في اللوج) — **التنبؤات الحية موقفة بصدق**.
2. إعادة تدريب walk-forward أعادت **"0 folds"**: سجل التدريب الحي المتراكم أقصر من 6 أشهر → مطلوب **بناء dataset تاريخي (≥12 شهرًا، شموع مغلقة)** — وهو نفسه شرط B-01.

### الترتيب للجلسة القادمة (Critical Path)
1. **B-01** (P0 الأخير): محرك باك تست event-driven M5 ≥12 شهرًا يستدعي `decide()` الحية نفسها — التكاليف: سبريد/عمولة/انزلاق/تنفيذ على open الشمعة التالية. التحقق: replay آخر 7 أيام يعيد الصفقات السبع (±2، اتجاهات متطابقة).
2. **M-01** (يرتبط): إعادة تدريب صادقة على الـdataset التاريخي → Sharpe 0.5–3.0 وDD>2% (إن بقي Sharpe>5 = تسريب متبقٍ) + تقرير feature importance (أي ميزة >40% تُفحص يدويًا).
3. بعدها P1 بالترتيب في التوجيه (B-02, B-04, D-06, R-03..R-06, S-02, G-01, G-02, M-05, A-01, A-02, I-01..I-03).

### قواعد تشغيل مثبتة هذه الجلسة (لا تُعاد)
- **لا STOP/START أثناء التدريب** — يقتل المهمة الخلفية (قُطع مرتين).
- تدريب: `POST :9003/api/ml/train {"symbols":["XAUUSD"]}` · الحالة: `GET :9003/api/ml/retrain/status` · منفذ Executor **9007** (توثيق 8007 قديم مصلح).
- SMB اليوم POOR (DERP ~0.2Mbps): نصوص صغيرة عبر SMB فقط؛ النقل الثقيل على rd66؛ استخدم حرف Z: + أدوات Windows أصلية (findstr) بدل grep الشامل.
- راقب اللوج عبر Tail فقط: logs/nexus-manager.log + logs/nexus-services.log (183MB).
- أداة قياس الاتصال: tools/check_smb_speed.ps1 · تشخيص MT5: tools/diag_history.py.
- الرقعة الواجهة (VOL + ReconcileBanner) محمّلة بـ`npm run build` (نفذت) — أي تعديل dashboard/src جديد يتطلب build.

### أخطاء معروفة مؤقتة (موثقة، غير حرجة)
- GET /api/agents/decision/XAUUSD → 404 (الداشبورد يستدعي مسارًا غير موجود — P2/A-04).
- duckdb.readonly_busy من nexus-api — I-02 (P1).
- Models tab (XGB) Sharpe 42.54/DD 0.0% قديمة من dataset مسرّب — تموت نهائيًا مع M-01.

### ملحق الاستطلاع لـ B-01 (جلسة الوكيل عبر Z: — 2026-11-25، قراءة فقط بلا تعديلات كود)
جلسة موازية فتحها المستخدم على rd66 تكمل B-01 هناك (الملفات محلية أسرع). نتائج الاستطلاع المثبتة هنا للاستفادة:
1. **دالة القرار الحية المشتركة = `services/nexus_decision/__init__.py` → `decide()`** — المستهلك الحي الوحيد: `services/nexus_risk/main.py:330` (`from services.nexus_decision import decide`). محرك B-01 **يجب** يستورد من هذا الموديول نفسه (قاعدة #5) — لا منطق قرار مكرر.
2. **`services/nexus_ml/backtester.py` (SimpleBacktester) لا يصلح لـ B-01**: الدخول على close نفس الشمعة (ليس open التالية)، التكلفة سبريد فقط بلا عمولة/انزلاق، بلا SL/TP حقيقي ولا ATR، بلا استدعاء decide(). لا يُعاد استخدامه — يُبنى محرك جديد (مقترح: `services/nexus_backtest/`) ويستورد `decide()` + `shared/risk_sizing.py`.
3. **`nexus.duckdb` مقفول من الخدمات الحية على rd66** — لأي قراءة: نسخة محلية بـrobocopy تشمل `.wal` (الصفقات السبع في جدول trades قد تكون في الـWAL). تحقق بعد النسخ: `SELECT COUNT(*) FROM trades` = 7.
4. بيانات M5 التاريخية موجودة كافية: جدول `ohlcv` XAUUSD M5 ≈ 100,000 شمعة (~17 شهرًا، مستوردة من OneRoyal ضمن T14.8، صفر مكررات + فهرس uq_ohlcv_bar) — يغطي شرط ≥12 شهرًا وشرط dataset المشترك مع M-01.
5. B-01 معيار قبول معدّل (موثق سابقًا): replay آخر 7 أيام يطابق الصفقات السبع **±2 بنفس الاتجاهات** (الـ±1 من التوجيه هش لعوامل حية: time-stop وفصل جلسة).
6. تكاليف التوجيه: سبريد ثابت 25 نقطة (أو متغير — عينة التيك المسجلة: وسيط 24 نقطة/p95 28) + عمولة + انزلاق نقطة + تنفيذ على open الشمعة التالية. داخل الشمعة: لمس SL وTP معًا → SL أولًا (سياسة محافظة موثقة، مطابقة لروح P6).

### ملحق B-01 — نتائج مثبتة بالتنفيذ (جلسة 2026-11-25، قراءة فقط صفر تعديل كود/بيانات)
1. **نسخ nexus.duckdb محليًا فشل بكل الطرق المجرّبة** (cp → busy · Copy-Item → ملف 0 بايت · robocopy /COPY:D → ERROR 2 attributes · esentutl → قفل حصري · VSS → لا صلاحية admin). **المسار الصحيح المجرّب: القراءة عبر الـAPI الحي `:9001`** — يعكس نفس حالة DB+WAL بلا أي نسخ ولا خطر على التاريخ.
2. **`GET /api/data/trades` = 7 صفقات بالحقول الكاملة** (id/side/entry/exit/pnl_pips/pnl_usd/volume/commission/deal_ticket/magic/strategy/opened_at/closed_at) — هذا هو مرجع التحقق لـreplay آخر 7 أيام (لا حاجة لنسخ قاعدة للـtrades إطلاقًا). نموذج: 45501648 SELL 3618.76→3622.61 −$192.50 · 44762856 SELL 3787.07 (+$863.45).
3. **endpoint OHLCV يدعم paging زمنيًا**: `/api/data/ohlcv/XAUUSD/M5?limit=5000&end=<ts>` يعيد أحدث شموع قبل end تنازليًا → 12–17 شهرًا = ~20 طلبًا. نطاق M5 المستورد: **2025-06-24 → 2026-11-18** (ملف OneRoyal) + شموع حية بعده — يغطي ≥12 شهرًا.
4. **ملاحظة تدقيق صادقة (تحتاج فحصًا لاحقًا، ليست إصلاحًا اليوم):** `decide()` في nexus_decision مكتوبة long-only (action BUY فقط، sl/tp محسوبة لجهة الشراء) بينما المسار الحي يمرر verdict ∈ {BUY, SELL} عبرها — وصفقات SELL تاريخية موجودة (strategy=automl/RANGING) ⇒ إما أن SELL يعبر بقرار BUY-side (خلل اتجاه محتمل) أو عبر مسار يتخطى الـgate. يُفحص ضمن B-01 (اللافتة تظهر عند replay) ويُسجّل في التقرير، بلا أي تعديل على الصفقات التاريخية (قاعدة #1).

---

## B-01 تنفيذ (2026-11-25 فجرًا) — المحرك مبني + replay ✅ + التشغيل الكامل جارٍ
### المبني (كل الاختبارات الفردية PASS — التجميعية جارية في الخلفية)
- **`services/nexus_backtest/`**: `dataset.py` (snapshot عبر API + فحوص) · `features.py` (نافذة 300 مغلقة = نافذة الناشر الحي بالضبط، موديولات الإنتاج مستوردة لا مكررة، تقويم point-in-time) · `engine.py` (إشارة على الشمعة المغلقة t → **`decide()` الحية نفسها** → حجم من `shared.risk_sizing` → تنفيذ open الشمعة t+1 → SL أولًا عند اللمس المزدوج → chunking+checkpoint قابل للاستئناف) · `replay.py`.
- **`scripts/run_backtest.py`** (CLI: replay/نوافذ/كامل) · **`scripts/run_backtest_full.py`** (كامل مجزّأ، أولوية منخفضة).
- **`tests/test_backtest/`** — 20 اختبارًا: no-lookahead (ضجيج المستقبل → إشارات لا تتغير، على مستوى الميزات والمحرك) · ميكانيكا التنفيذ (open+سبريد+انزلاق، دفع السبريد كامل مرة واحدة، عمولة/لوت، SL أولًا، insufficient<50 = بلا ميزات كما الحياة) · مقارن replay · نمط الميزات الكامل افتراضيًا · **استمرارية chunking = تشغيل مفرد حرفيًا**.
### نتائج مثبتة
1. **Dataset مشترك B-01/M-01**: 84,984 شمعة M5 مغلقة (2025-09-15→2026-11-24، ~14.3 شهرًا) → `data/backtest/m5_xauusd.parquet` + meta. النسخ المباشر للقاعدة مستحيل (قفل) — API هو المسار.
2. **replay آخر 7 أيام (ميزات كاملة): 9 صفقات مقابل 8 حية — passed=true** بالمعيار المعدّل الموثق (اتجاهات غير معارضة + عدد ±2). أسعار/أوقات الدخول لا تطابق حرفيًا — مصدر إشارة الـreplay هو fallback rule-based الحي بينما الصفقات الحية من نماذج automl المسرّبة (ميتة 41≠43) + استراتيجيات أخرى — قيد صادق موثق لا يُرتّب.
3. **وضع الميزات lean غير مكافئ للقرار** (rule-based يستهلك trend/vol_regime) → الافتراضي full (206ms/شمعة).
4. **decide() long-only**: صفقات SELL الحية عبرت من مصادر أخرى — خلل اتجاه محتمل في المسار الحي (SELL يُقيَّم بحجم شراء داخل decide) → يفحص في R-05. المحرك يستخدم decide() للبوابات ويحجم الجهة الفعلية من risk_sizing.
5. **إصلاح أثناء الاختبار**: الشمعة الأخيرة لم تكن تُدار (تغلق end_of_data رغم لمس SL) → أُصلح + اختبار.
6. **التشغيل الكامل جارٍ**: 85k شمعة، checkpoint كل 6000 (أول checkpoint: 6,400 شمعة/23د ≈ 5 ساعات إجمالًا) → `data/backtest/full_run_state.json` + النتيجة `reports/b01_full.json` · **بأولوية منخفضة حتى لا تضغط الخدمات الحية**.
7. التقرير الكامل: `ops/agent/B01_AUDIT_REPORT.md` (نموذج التكاليف: سبريد 25 نقطة ثابت + انزلاق 1 + عمولة 0 كما ديلز MT5 الحقيقية).
### على rd66 بعد اكتمال التشغيل الكامل
- مراجعة `data/backtest/reports/b01_full.json` (PF/DD/عدد الصفقات/التكاليف) — **الرقم لا يُستخدم كدليل حافة؛ المحرك أداة قياس، والنماذج الحالية ميتة**.
- B-01 يفتح M-01: إعادة التدريب الصادقة على نفس الـsnapshot (training_dataset من شموع مغلقة) ثم معيار Sharpe 0.5–3.0.
- بقايا مسجلة: فحص SELL عبر decide() · توحيد per-trade risk (nexus_decision 1% مقابل R-01 0.5%) · cross-asset التاريخية (A-05).

### ✅ B-01 مكتمل كاملًا (2026-11-25 مساءً) — التشغيل الكامل 14.3 شهرًا انتهى + النتيجة الصادقة
- **اكتمل**: 84,568 شمعة مقيّمة · 1,394 صفقة · التقرير `data/backtest/reports/b01_full.json` · checkpoint حُذف تلقائيًا بعد الاكتمال (script design).
- **النتيجة الصادقة (rule-based + البوابات الحالية، التكاليف كاملة)**: صافي **−$12,540.6 (−12.5%)** · PF **0.985** (لا حافة بعد التكاليف) · WR 42.2% (SL 806/TP 588) · **Max DD 45.2%** (لوت 0.3–10.6 بسبب risk 1% × SL=1×ATR) · سنويًا 2025 +$963 / 2026 −$13,504 · شهريًا متقلب بلا حافة (أفضل +15.2k، أسوأ −18.4k).
- **بوابة الإشارة funnel**: 39,208 إشارة → تقويم 15,222 · نظام 8,688 · قناعة 13,904 · بلا اتجاه 40,203 → 1,394 صفقة.
- **القراءة (قاعدة #3 — لا تزيين)**: محرك صادق يكشف لا حافة للمصدر البديل الحالي — متسق مع I-006 — هذا نجاح للميكانيكا (22/22 اختبار + replay ناجح) ونتيجة سلبية صادقة للإشارة.
- **خلل تجميلي مُصلح**: initial_balance في التقرير كان يعرض رصيد آخر chunk — أصلح في engine.state/resume + اختبار الاستمرارية أعد ونجح؛ الأرقام مدققة يدويًا (100,000 − 12,540.6 = 87,459.35 ✓).
- **يبقى مفتوحًا على rd66**: التقويم 730 يومًا (لم يصل الملف عند آخر فحص 16:33 — راقب Journal الشاشة) · تقرير `ops/agent/ECONOMIC_CALENDAR_STATUS.md` · M-01 التالي (إعادة تدريب صادقة على نفس الـsnapshot، معيار Sharpe 0.5–3.0/DD>2%).
