# تقرير المرحلة A — التدقيق READ-ONLY الشامل (مرحلة التدقيق فقط)

- **التاريخ:** 2026-12-06 (تقريباً)
- **المعمارية:** D:\Nexus-Trading-System-MT5_CLEAN
- **الـ HEAD:** `cfd3257` (= origin/main)
- **حالة المستودع:** نظيف، عدد التغييرات المتتبَّعة = 0
- **نوع المرحلة:** A فقط — تدقيق read-only. لا تعديل كود، لا تدريب إنتاجي، لا استيراد تاريخي شامل، لا اعتماد dataset جديد، لا إعادة تشغيل خدمات.

## A. الملخص التنفيذي

1. تم تنفيذ المرحلة A وفق خطة العمل المحددة (6 مراحل: A تدقيق → B تقرير فجوات → C خطة تنفيذ → D تنفيذ → E اختبارات → F تسليم/غي).
2. تم تشغيل 4 فرق استكشاف متوازية + فحوصات مباشرة على الكود والاستعلامات الحية.
3. الفريقان (الشاشات/الأزرار) و(دورة حياة النماذج) و(خط أنابيب البيانات) سلّما تقاريرهما. الفريق الرابع (Features/Dataset/Gate) فشل التسليم بسبب نفاد الرصيد، وأُعيد تشغيله بتعليمات مختصرة، وما زال جاريا.
4. **النتيجة المحورية (مُثبتة مباشرة):** الخدمة الحية على `:9003` تُرجع قائمة datasets فارغة (`{"status":"ok","datasets":[]}`) بينما قاعدة `data/training_v3_ticks.duckdb` تُظهر وجود dataset معتمد واحد (`ds_96988a771ed28e9e1a2d7a87`). الخدمة الفعلية تقرأ قاعدة بلا dataset معتمد ⇒ **خلل في مسار قاعدة التدريب الفعالة**.
5. لا تعديلات فعلية على أي ملف أو قاعدة أو نموذج أو خدمة نُفِّذت خلال المرحلة A.

## B. نتائج الفرق الاستكشافية

### B.1 فرق الشاشات والأزرار — سلّم جزئياً
- لا يوجد زر "دورة كاملة" (import → dataset → gate → train → eval → promote).
- شاشة `/dashboard/data-import`: OHLCV فقط (زر واحد بدء/تحديث + refresh + timeframe chips).
- شاشة `/dashboard/data-readiness`: معاينة تنظيف الشوائب، sensor heatmap، إيقاف الحساس محلياً (display mask)، أزرار إيقاف/إعادة تشغيل الخدمة **disabled** (لا طلب يُرسل)، `بدء التدريب — محجوب هنا` disabled.
- 5 شاشات تدريب ترسل `POST /api/ml/traders/train` (models, ml-models, model-comparison, deep-learning, reinforcement-learning).
- 4 شاشات/ملفات polling `GET /api/ml/traders/status`.
- لا stop/cancel لمعاملات الاستيراد/التدريب؛ لا retry.
- RBAC غير موجود (bearer token فقط، صفحة login غير موجودة backend).
- عدة شاشات مترابطة (تكرار).
- ~40 endpoint ادعى الفريق وجودها — لم يُتحقق منها بصرياً قبل إبلاغه (مهمة مستمرة).

### B.2 فرق دورة حياة النماذج — سلّم
- مدعومة فعلياً: `ml` / `dl` / `rl` (Full Retraining فقط، لا partial_fit/warm_start).
- Aux: HMM/LSTM (challenger only عبر `/api/ml/traders/train` model_types)؛ Sentiment غير مدعوم.
- Model Registry **غير موجود** (بدائل: gate_ledger.jsonl + archive/ + dataset registry).
- Champion gate: PF≥1.15 / trades≥30 / DD≤0.35؛ rollback جزئي (أرشيف بدون كود استرجاع).
- Ensemble/Agents/Decision: مسارات ثابتة بلا إصدار.
- Drift: أداء الصفقات فقط، لا PSI/feature drift.
- حلقة التداول الذاتية تعمل ومقفلة بـ `NEXUS_AUTONOMOUS_ML=false`.
- حلقات إعادة التدريب التلقائية كلها معطلة.

### B.3 فرق خط أنابيب بيانات السوق — سلّم
- checkpoints في Redis لكل (symbol,timeframe); MAX(timestamp) من DB للعرض فقط.
- توقيت الشمعة = وقت الافتتاح + تصحيح UTC (`NEXUS_MT5_BROKER_UTC_OFFSET_HOURS=2`) + إسقاط الشمعة الجارية.
- OHLCV: unique index + ON CONFLICT DO UPDATE (تصحيحات تُطبَّق) — لكن إنشاء الفهرس قد يفشل بصمت.
- Ticks: INSERT عادي بلا unique constraint ⇒ خطر تكرار.
- لا overlap/lookback لبيانات متأخرة؛ backfill يدرج بلا تحقق OHLC؛ max_bars=5000 قد يقص نافذة.
- Quality/FPG: سكربتات offline فقط بلا endpoint.
- spread_real/tick_intensity من Redis live (لا من tick اصطناعي) + جدول spread_by_minute offline.
- economic_events كل 300s في nexus.duckdb؛ DXY/US10Y في Redis فقط.

### B.4 فرق Features/Dataset/Gate — الجاري

## C. الأدلة المباشرة المحققة خلال المرحلة A

### C.1 خلل مسار قاعدة التدريب الفعالة (أول عيوب محتملة)

- الفحص المباشر: `GET /api/traders/datasets/approved` (via gateway :9000 ومنفذ :9003) → `{"status":"ok","datasets":[]}`؛ مع فلتر symbol/timeframe → نفس النتيجة.
- الاستعلام المباشر على قاعدة (read-only duckdb):
  - `data/training.duckdb`: approved_id=0، rows=0، إجمالي approved=0.
  - `data/training_v3_ticks.duckdb`: approved_id=1، rows=99762 لـ `ds_96988a771ed28e9e1a2d7a87`، إجمالي approved=1.
- المصدر: `services/nexus_ml/traders_api.py:522-524` → `default_training_db()` ← `shared/training_paths.py` ← env/`NEXUS_TRAINING_DB`.
- الإجراء: لا تعديل؛ التسجيل فقط.

**الاشتباه بسبب:** `.env` مضمّن `NEXUS_TRAINING_DB=data/training_v3_ticks.duckdb`، لكن مضبوطة وقت آخر كتابة `12/6/2026 12:54:43` بينما بدأ الخدمة `12:48:00` (قد يكون انخفض المسار القديم عند تشغيل الخدمة). التحقيق الكامل (مقارنة وقت بدء العملية مع تحميل `.env` عبر `run.py`) يحتاج إجراء ثالث.

### C.2 قاعدة الاعتماد المعتمدة (baseline ثابت)

- dataset_id: `ds_96988a771ed28e9e1a2d7a87`
- status: approved
- approved_by: `OWNER_DELEGATION:handbook_boot_20261129`
- approved_at: `2026-11-30 02:07:45.379701`
- content_hash: `30b39ce4968aef0314fe9e3db70202e6ee03c0fe44e051de034b0a5c950f98c1`
- feature_schema_hash: `a8c18a179fa9aefb`
- label_config_hash: `2187dbbda6d25a91`
- dataset_row_count: 99762
- min_ts / max_ts: 2025-06-29 20:00:00 / 2026-11-20 21:45:00
- symbol / timeframe / schema_version: XAUUSD / M5 / 2
- splits: train 69833 / val 14964 / test 14965

### C.3 عقد الميزات — 45 مقابل 42

- `BUILD_FEATURE_NAMES_43` (hash `5787defa98ed99e0`): 43 feature (ema_9…eco_events_24h_back).
- `MODEL_INPUT_FEATURE_NAMES_40` = البعض بلا `eco_` = 40.
- `BUILD_FEATURE_NAMES_45` = 43 + `spread_real` + `tick_intensity` (hash `a8c18a179fa9aefb`) ← هو المعتمد.
- `MODEL_INPUT_FEATURE_NAMES_42` = من 45 بلا `eco_` = 42.
- feature_schema_hash للاعتماد = `a8c18a179fa9aefb` = **45 build features** (المتوافق مع البناء + spread/tick).

### C.4 فحوصات البوابة — `services/nexus_ml/dataset_gate.py`

- `require_approved_dataset` (سطرة ~306): يشمل فحوصاً على:
  - dataset_id غير فارغ (318)
  - هوية الاعتماد (366)
  - rebuilt dataset_id (385)
  - feature_schema_hash (404)
  - label_config_hash (420)
  - content_hash (427)
  - row_count (436)
  - horizon (458)
  - splits (488)
  - embargo بين splits (513-514)
  - مجموع الصفوف (537)
  - X rows vs row count (569)
- fallback DB عبر `default_training_db()` (291-299) → `shared/training_paths.training_db_path()`.

## D. جرد الأزرار — النتيجة المختصرة

- **موجود ويعمل:** تحديث البيانات، بدء/تحديث الاستيراد، تدريب ml/dl/rl/hmm/lstm (عبر المسارات المدعومة)، status/comparison/economic-backtest/mode/autonomous.
- **موجود ومعطل:** stop/restart الخدمات، stop training، full-cycle، RBAC.
- **غير موجود:** dataset build UI، auto-promotion UI، stop/cancel jobs، retry، auto data sync UI.

## E. الفجوات الحالية (مختصرة — سيُعاد توسيعها في تقرير المرحلة B)

1. **خلل مسار قاعدة التدريب:** الخدمة الفعلية لا تعرف dataset المعتمد.
2. لا زر دورة كاملة.
3. لا Model Registry.
4. لا stop/cancel training/data jobs.
5. لا RBAC.
6. عدة شاشات مترابطة/قديمة.

## F. الاختبارات المطلوبة قبل أي تنفيذ (مرحلة E)

- `tests/test_ml/test_p0_dataset_gate.py` وغيره من ملفات `tests/test_ml/` (gate، training dataset، feature contract، label contract، champion gate، approve dataset، approved dataset listing، training paths، leakage).
- `tests/test_data/` (bar contract, uq_ohlcv_bar, nexus economic).
- فحص TypeScript للوحة التحكم.

## G. الحالة الحالية والموجز

- المرحلة A: **قيد التنفيذ** (تجميع التقرير).
- الفريق الرابع: جارٍ.
- التالي: إتمام تقرير المرحلة A → إعداد تقرير المرحلة B (فجوات) → خطة المرحلة C → التوقف لانتظار التصريح.

## H. عمليات غير منفذة ولم تُفوَّت بسبب التفويض

- أي تعديل كود، تدريب، اعتماد dataset، استيراد تاريخي، إعادة تشغيل خدمات، Git write — **لم تُنفَّذ**.
