# RESUME_STATE — نقطة الاستئناف
آخر تحديث: 2026-11-29 (دفعة الدليل الـ62؛ القسم أدناه هو نقطة التسليم للدردشة الجديدة؛ ما بعده سجل تاريخي)

## الاستئناف الحالي — 2026-11-29 (جاهز للانتقال إلى دردشة جديدة)

### القيود الملزمة (لا تُكسر)
- PAPER/ديمو فقط؛ لا LIVE، لا صفقة جديدة، لا توقيع بشري، لا acceptance، لا `POST /api/ml/train` ولا `fit()` قبل موافقة منفصلة وتحديث `NEXUS_TRAINING_DB`.
- لا git (`add/commit/push/checkout/stash/restore`)؛ كل تغييرات المشروع غير ملتزمة.
- **استثناء 2026-11-29 بأمر مالك منفصل**: DDL وإنشاء `dataset_registry` والتدريب PAPER على `data/training.duckdb` مسموح بها اسمياً؛ الكتابة على `data/*.duckdb` محصورة في هذا الاستثناء وحده، وبيد المنسّق، ولا تُقرأ كتفويض LIVE أو توقيع بشري أو acceptance. نصوص السطرين 7-8 تبقى سارية في كل ما عداه.
- لا إيقاف/إعادة تشغيل خدمات إلا بإذن صريح (تم إذن تشغيل واحد وتم التنفيذ بنجاح في 2026-11-28/29). لا LLM خارجي ولا مفتاح API دون إذن منفصل.
- **H10 مفتوح**.

### قاعدة الوكلاء (استثناء هذه الدفعة: 62 بالضبط)
- القاعدة العامة ما زالت 50 وكيلاً (`A01..A50`)، لكن **دفعة 2026-11-29 استثناء صريح بأمر المالك: 62 وكيلاً بالضبط**، واحد لكل معرّف من معرّفات الدليل `C:\Users\rd66\Downloads\NEXUS_AGENTS_HANDBOOK_AR.docx` (01..62)، بلا أسماء أو slots جديدة؛ `NXC-202` ورد في سطر «يراجعه» داخل `NXC-002` وليس slotاً إضافياً.
- تقارير الوكلاء فقط تحت `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\reports\`؛ الكتابة داخل المشروع بيد المنسّق وحده، والسياق الكامل يُمرَّر لكل وكيل.
- الدفعة السابقة `batch_agent_workgroups_20261128` اكتملت 50/50؛ دفعة الدليل `handbook_boot_20261129` اكتملت 62/62 بتقرير لكل معرّف (`handbook_boot_<NN>_<id>_<topic>.md`)، مع خلاصة منسّق واحدة في المجلد نفسه.
- التذييل الحرفي الإلزامي في تقارير دفعة الـ62:
  `تعديل الدليل وإصلاح المنسّق والتدريب على الإنتاج بـDDL مسموح بها صراحةً؛ لا git، لا LIVE، لا توقيع بشري، لا acceptance؛ H10 مفتوح.`
- التذييل القديم خاص بدفعات الـ50 السابقة فقط ولا يُستخدم لهذه الدفعة: `لا تعديل مشروع، لا git، لا تشغيل، لا DDL حي، لا كتابة تنظيف، لا إيقاف/إعادة تشغيل خدمات، لا تدريب/POST train، لا توقيع، لا LIVE، لا acceptance؛ H10 مفتوح.`

### تعديل بوابة Dataset (بقرار مالك صريح 2026-11-29)
- حُسم تعارض `approved_by`/`approved_at` بـ«تعديل البوابة» لا بتوقيع بشري: `services/nexus_ml/dataset_gate.py` يقبل الآن `OWNER_DELEGATION:<token>` فقط إذا كان الرمز مدرجاً في `NEXUS_DATASET_APPROVAL_DELEGATIONS`؛ غير المُدرج والفارغ مرفوضان (fail-closed)، وهوية بشرية مقبولة كما كانت.
- `NEXUS_DATASET_APPROVAL_DELEGATIONS` **لم يُضبط** في `.env` ⇒ لا تفويض آلي مُفعّل عملياً؛ البوابة ما زالت ترفض الإنتاج عند `registry`، و`get_authorized_bundle()` = `None`، ولا `fit()` ولا POST ولا اعتماد dataset.
- نسخة ما قبل التعديل خارج المشروع: `...\nexus_council\archive\dataset_gate.py.backup_20261129`؛ اختباران جديدان في `tests/test_ml/test_p0_dataset_gate.py`؛ `python -m pytest tests/test_ml/test_p0_dataset_gate.py -q` ⇒ `17 passed` على DuckDB مؤقت.

### ما أُنجز في الواجهة (dashboard)
- `dashboard/src/lib/sensor-symbols.ts`: 26 شكلاً أداتياً واقعياً مع `symbolFor` / `layerGlyph` / `STATUS_SIGN` ومعجم عربي؛ القاعدة «الشكل = المعنى، اللون = الحالة» و✓/!/×/? و●/○ منفصلان عن الرسم.
- `dashboard/src/app/dashboard/data-readiness/page.tsx`: `GlyphArt` و`SensorGlyph` مع aria-label بديل، `MiniSpark`، مدرج نبض/سرعة لكل عائلة من نافذة 24 دورة GET محلية، استبعاد الحساس الموقوف، رتبة `unknown` موحّدة إلى 0.25، علامة مائية 0.38 بنفسجية، RTL بلا انعكاس SVG، خلايا وتفاصيل أحادية اللون.
- `dashboard/src/lib/data-readiness.ts`: 39 حساساً / 18 طبقة / `COUNTS.ledgerEntries = 28` (صُحّح في 2026-11-29 من 27 إلى 28 مطابقةً لـ`LEDGER.jsonl`)؛ `readiness-engine.ts`: 12 بروباً حياً، استدلال محلي قابل للتفسير، سقف ثقة 89%، بلا LLM خارجي.
- `npx tsc --noEmit` و`npm run build` ناجحان (صفحة 21.1 kB)، وفحص HTML ساكن وجد كل needles (المدرج، المعجم، 27 إدخال، H10، زر التدريب المحجوب).

### التشغيل الآن (بعد إذن صريح — قياس 2026-11-29)
- نُفّذ `START-NEXUS.ps1` بنتيجة معلنة `degraded`: supervisor PID `10524`، manager PID `9544`، dashboard PID `10704`، `trading_mode=paper`؛ الخدمات data/features/api/ml/news/risk/monitor=true وagents(9004)/executor(9007)=false في قياس الإقلاع.
- قياس حي لاحق (قراءة فقط): **لا مستمع على أي من `9000..9008` ولا على `3100`**، ولا عمليات للـPIDs 9544/6524/10704؛ المنفذ 6379 فقط يستمع (PID 3296، svchost). مع ذلك `.nexus-runtime/state.json` ما زال مختوماً عند 15:36:37 بـ`status=running` والخدمات التسع `true` ⇒ `state.json` **مختوم بزمنه وليس تحققاً حياً**؛ لا إعادة تشغيل دون إذن منفصل.
- قياس سابق في اليوم نفسه: `GET /dashboard/data-readiness` = 200 (241,054 بايت) و`GET /runtime-snapshot` = 200 (1,531 بايت)؛ `/api/runtime-snapshot` و`/health` على 3100 = 404. لم يُعد قياسها بعد انقطاع المنافذ.
- مقترحات تحسين لم تُطبَّق: معنى مرجعي واحد لكل أداة في المعجم (`N30`)، حصر لون العائلة في قسم المعجم (`N16`)، عرض «—» عند غياب دورتين (`N18`)، ترتيب بطاقة العائلة الرمز←النسبة←الخط←النافذة (`N31`).

### السجل الأرشيفي (Temp فقط)
- `LEDGER.jsonl` = 28/28 بـsha256 `9d096ba2370ac35fbf1db8b5623e3fcdde74fd80ff56a7c7af134a6c97c40fff` وسلسلة سليمة. لا إلحاق للدفعة N وفق رأي `N49`؛ سكربت `tools\finalize_workgroups_batch.py` جُهّز لكن **لم يُشغَّل**.
- الدوسيه والروستر: `...\reports\supervisor_dossier.md` و`...\reports\data_army50_named_roster.md`.

### أرقام وحقائق محذّرة
- أفضل PF `1.253 < 1.40` وWR `0.4074 < 0.52`؛ 73 استراتيجية = 64 `investigating` + 9 `rejected` + 0 `active`.
- النسب `10.4205%` و`27.5130%` و`35.9315%` و`7.3170%` = `CLAIMED_UTC_DIAGNOSTIC_ONLY`؛ `538,646` و«80 million ticks» = `CLAIMED/UNVERIFIED`.
- نسخة تدريب معزولة: 99,762 صفاً / 40 ميزة؛ إنتاج `data/training.duckdb`: 835,646 صفاً / 59 عموداً بلا `dataset_registry` ⇒ التدريب محجوب.
- السوق مغلق (السبت/الأحد 2026-11-28/29)؛ لم تُجرَ أي صفقة أو تداول حي.

### أول خطوة في الدردشة الجديدة
اقرأ هذا الملف ثم `docs/ACCEPTANCE_Q21.md` وأحدث تقارير Temp؛ الاستثناء المذكور أعلاه يسمح بـDDL/التدريب PAPER على `data/training.duckdb` بيد المنسّق، لكن لا يزال محجوباً عملياً حتى existence `dataset_registry` وصف معتمد و`NEXUS_TRAINING_DB` مطابق واجتياز `dataset_gate.py`؛ لا acceptance ولا LIVE ولا توقيع بشري ولا git ولا إعادة تشغيل خدمات دون إذن منفصل، ولا `POST /api/ml/train` ولا `fit()` قبل بوابة منفصلة؛ أبقِ H10 مفتوحاً.

## الحالة الحالية (سجل تاريخي — 2026-11-19)
- **P14 (PLAN_MASTER T0→T10) مكتملة بالكامل — كل المراحل منفذة بأدلة (docs/ACCEPTANCE_Q21.md).**
- **الحالة التشغيلية: shadow-only — لا نموذج معتمد للتداول بعد.** دورة Shadow الصادقة (14,838 صف test خارج العينة): ML 0.5053 / DL 0.5115 مقابل baseline 0.5115 → **لا نموذج اجتاز** → البقاء shadow حتى حافة حقيقية (I-006).
- الخدمات متوقفة (وضع الإيقاف كالعادة). MT5/Redis(WSL docker)/Ollama تعمل بلا ضرر.
- التصنيف الجديد بعد P14: **E (طبقة البيانات مغلقة) — الأداء بلا حافة بعد** (صادق).

## ما أُنجز في هذه الجلسة (branch audit/remediation-baseline)
1. **T0**: branch + نسخ أمنية data/backups/pre_T14 (DB+SHA256+Redis 59MB) + خط أساس docs/BASELINE_PRE_T14.json
2. **T1**: dedup (−41,127/−40,976) + فهرس فريد uq_ohlcv_bar (يرفض المكرر فعلياً)
3. **T2**: استيراد بيانات الوسيط كاملة من Downloads (928,641 صف XAUUSD كل الفريمات) + تِكات أسبوع (1.99M، سبريد حقيقي median 24 نقطة) — docs/IMPORT_BROKER_T2.json — إزاحة تصحيحية −3h لصفوف البث الحي (اصطلاح موحد)
4. **T3**: عقد البيانات shared/bar_contract.py (bar_id + تحقق صارم + حارس سباق + SET NX EX 30d)
5. **T4**: عقد Labels shared/label_contract.py (ق19.7 + حد أدنى 500/اتجاه + توزيع يومي)
6. **T5**: sample_weight (1/2/5) بدل التكرار + trade_id idempotency
7. **T6**: جدول training_dataset دائم (M5=98,911/M15=33,000/H1=8,253 — split 70/15/15 محفوظ + hash حتمي)
8. **T7**: Walk-forward موحد (timestamps حقيقية + بذرة 42 + قراءة dataset الموحد أولياً)
9. **T8**: تدريب صادق شامل ML+DL+RL (train/val/test منفصلة + baseline + metadata + إعادة بفرق 0.000) + HMM حقيقي 100k شمعة + بوابة منع synthetic
10. **T9**: /api/capabilities (defined≠loaded≠used_live) + صفحة Capabilities + NEXUS_DATA_URL مركزي fail-fast + حذف المهجور + عقد trades الكامل
11. **T10**: قائمة ق21 موقعة (docs/ACCEPTANCE_Q21.md) + وضع SHADOW رسمي + بوابة executor shadow-only + دورة shadow كاملة + kill switch فعلي

## قواعد الاستئناف (لأي وكيل)
1. اقرأ docs/ACCEPTANCE_Q21.md ثم docs/progress.json ثم هذا الملف.
2. **لا تفعيل أي نموذج للتداول** حتى دورة shadow حية تتفوق على baseline (majority).
3. وضع shadow جاهز: session:state mode=shadow → المنفذ يسجل shadow_trades فقط.
4. القاعدة الآن: 1,032,947 صف (كل الفريمات XAUUSD+BTCUSD) — مصدر رسمي من الوسيط.
5. بيانات Downloads للقراءة فقط · القاعدة القديمة Z للقراءة فقط.
6. الردود بالعربية دائماً · لا تداول حقيقي قبل P10 بقرار المستخدم.

## خطوات ما بعد P14 (مقترحة)
- **P10 مراجعة**: عرض نتائج T8 الصادقة على المستخدم (لا حافة) → قرار: إما تدريب أفضل (ميزات/آفاق مختلفة triple-barrier 5/15/60 بدل 1-bar) أو مراقبة shadow حية أطول.
- عينة تِكات أوسع (9 أشهر متاحة) → ميزة spread حقيقي في T6.
- كشف spark: BDucsacopy مؤجل.

## أوامر وتشغيل
- إطلاق خدمة: `set -a; eval "$(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' .env)" 2>/dev/null; set +a; export NEXUS_SERVICE_NAME=<svc> NEXUS_SERVICE_PORT=<port>; nohup .venv/Scripts/python.exe -m uvicorn services.<svc>.main:app --host 0.0.0.0 --port <port> > logs/<svc>.log 2>&1 &`
- المنافذ: API 9000 · data 9001 · features 9002 · ml 9003 · agents 9004 · news 9005 · risk 9006 · executor 9007 · monitor 9008 · dashboard 3100 · Redis 6379 (docker WSL) · Ollama 11434
- اختبار MT5: `mt5.initialize(path=MT5_PATH, login=..., password=..., server='OneRoyal-Demo')` → الرمز `XAUUSDs` (alias في .env)
- dataset: `.venv/Scripts/python.exe scripts/build_training_dataset.py --timeframe M5 [--rebuild]`
- تدريب صادق: `.venv/Scripts/python.exe scripts/train_traders_clean.py --timeframe M5 --dataset-id ds_34e6e9459d66ba296b5e5199`
- دورة shadow: `.venv/Scripts/python.exe scripts/shadow_evaluate.py ds_34e6e9459d66ba296b5e5199`
