# D-01 تدقيق مصادر الصفقات — الخطوة 1 (قراءة فقط، بدون أي تعديل)

> جلسة 2026-11-24 ~18:30 UTC · وفق خطة معتمدة من المستخدم (3 خطوات: تدقيق → توحيد → إضافة الصفقة المفقودة)
> هذه الخطوة: توثيق فقط. لا يوجد أي تغيير في الكود أو البيانات.

---

## 1. مصادر الصفقات المكتشفة (4 مخازن موازية — جوهر المشكلة)

### ① DuckDB `trades` — «History»
- **الملف:** `data/nexus.duckdb` · المخطط في `services/nexus_data/duckdb_store.py` L149.
- **الكاتب:** `_trade_close_consumer` في `services/nexus_data/main.py` L195+ — يستهلك Redis Stream `RedisStream.TRADE_CLOSE` (consumer group `nexus-data-trades-cg`) وينفّذ `insert_trade`.
- **الحقول:** id, symbol, side, entry_price, exit_price, pnl_pips, pnl_usd, rr_ratio, duration_s, session, conviction, opened_at, closed_at, strategy.
- **غيابات حرجة (تمهّد لـD-02):** لا volume، لا commission، لا swap، لا deal_ticket، لا position_id، لا magic.
- **القارئات:** `GET /api/data/trades` (nexus-data) → proxy `/api/trades` (nexus_api routers/trades.py) → صفحة History في الداشبورد + `/api/trades/stats` + كل performance endpoints (overall/equity-curve/daily/by-session/by-symbol في duckdb_store L457-556).

### ② Redis «Trade Memory» — «Journal»
- **المفاتيح:** `nexus:trade_memory:trades` (TTL 30 يوم)، `:metrics` (24h)، `:thresholds`، `:bias`، `:cooling_off`.
- **الكاتب:** listener في `services/nexus_ml/traders/trade_memory.py` (`_trade_close_listener` — يستهلك **نفس** Stream TRADE_CLOSE) + نافذة متدحرجة حتى 200 صفقة + backfill كل 10 دقائق من DuckDB عبر `/api/trades` (`_backfill_from_api`، source="historical").
- **القارئات:** `GET /api/intelligence/trade-memory` (nexus_api routers/intelligence.py L365) →
  - `dashboard/src/components/windows/TradeJournal.tsx` L56 ← **هذه نافذة Journal في الواجهة**
  - `TradeMemoryPanel.tsx` L183، `GatewayDiagnostic.tsx` L110
  - خدمات: `nexus_agents/main.py` L234/493، `daily_brief.py` L94، `research/researcher.py` L601، `arbitrator.py` L147.

### ③ DuckDB `execution_journal_orders/deals/slippage` — تدقيق فقط
- من MT5 `history_deals_get` عبر endpoint reconcile (`services/nexus_data/execution_journal.py`) — جدول **audit P3**، غير مربوط بالواجهة حاليًا. مفيد كمصدر للـbackfill.

### ④ Model Performance (leaderboard/compare)
- `services/nexus_ml/traders_api.py` L517 `model_comparison()` — يقرأ من **كائنات in-memory** لكل trader (`ml.performance`, `dl.performance`, `rl.performance`) — مصدر ثالث مستقل لا يقرأ جدول trades إطلاقًا.

---

## 2. الجذور التقنية لكل عرض من الأعراض الثلاثة

### فرق -767.71 / -787.71 لنفس الصفقة
`services/nexus_executor/main.py` L581 (`_position_monitor`): `pnl_usd = tracked.get("pnl_usd")` = **قيمة آخر استطلاع (poll كل 5 ثوانٍ) قبل الإغلاق**، وليس profit صفقة الإغلاق الفعلية من MT5. و`exit_price` تقديري (آخر سعر مستطلَع أو `_fetch_last_price`).
⇒ أي عرض يحسب من pips (مثل `/api/trades/stats`) والآخر يعرض `pnl_usd` المخزّن يعطيان رقمين. فرق ~$20 متسق مع حركة السعر بين آخر استطلاع والإغلاق الفعلي (بما فيه السبريد/الانزلاق).
**الإصلاح الصحيح (D-01+D-02 معًا):** عند نشر `TradeCloseEvent` يجيب Executor من `history_deals_get` بـposition_id (السجل الحقيقي) بدل snapshot الاستطلاع.

### الصفقة المفقودة SELL @3787.07 (+$897)
`_position_monitor` يكتشف الإغلاق **فقط أثناء عمله** (الصفقة تختفي من get_positions). أي إغلاق خارجي أو أثناء إعادة تشغيل الـExecutor لا يُنشر في TRADE_CLOSE ⇒ لا DuckDB ولا Trade Memory. MT5 history (المصدر الحقيقي) يملكها.
**الإصلاح:** INSERT من MT5 history (بدون تعديل أي صفقة موجودة — القاعدة #1) + backfill دوري يطابق execution_journal مع trades.

### Journal=7 / History=6
Journal = TradeJournal.tsx يقرأ **Redis trade-memory** (نافذة ≤200 قد تتضمن historical backfill). History = صفحة History تقرأ **DuckDB trades**. مخزنان مختلفان بعمرين مختلفين (TTL/نافذة) ⇒ عددان مختلفان.

---

## 3. خارطة الإصلاح المقترحة (الخطوات 2+3 — بانتظار الموافقة بندًا بندًا)

| # | البند | يلمس بيانات تاريخية؟ |
|---|---|---|
| 1 | توسيع جدول `trades` بأعمدة MT5: `volume, commission, swap, deal_ticket, position_id, magic, comment` (ALTER ADD COLUMN — لا حذف، خدمة D-02 معًا) | لا (إضافة أعمدة فقط) |
| 2 | Executor: عند الإغلاق يسحب profit/commission/swap/deal من MT5 deal history بدل snapshot الاستطلاع | لا (مستقبلًا فقط) |
| 3 | نافذتا Journal وTradeMemoryPanel تقرأان من `/api/trades` (DuckDB) — trade-memory يبقى طبقة thresholds/bias تُبنى من DB كمصدر | لا |
| 4 | Backfill: INSERT للصفقة المفقودة SELL @3787.07 من MT5 history (مطابقة execution_journal ↔ trades؛ إضافة الناقص فقط) | **نعم — INSERT فقط، صفر تعديل/حذف** |
| 5 | اختبار وحدة: `tests/test_d01_single_source.py` — تطابق العدّ عبر كل العروض + لا صفقة مغلقة بلا volume/deal_ticket | لا |

## 4. ملاحظات بيئة
- SMB اليوم 0.03–0.09 MB/s (DERP) — البحث الشامل بطيء؛ أداة `ops\agent\tools\check_smb_speed.ps1` (جديدة اليوم) تقيس في 30 ث.
- حرف قرص `Z:` مع أدوات Windows الأصلية (findstr) أسرع من grep عبر مسار MSYS.
