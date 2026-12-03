// batch_dashboard_sensors_20261128 — كتالوج حساسات جاهزية البيانات.
// مصدر الكتالوج: Temp/opencode/nexus_council/reports/batch_dashboard_h02_sensors.json
// (23 حساساً عبر 12 مرحلة، أعدّها H02 / slot A01 «الميزان»).
// كل حساس مرتبط بمصدر قراءة فقط وبشفرة المشروع التي تُنتج قيمته — لا توقيع ولا acceptance.

export type SensorStatus = 'ok' | 'warn' | 'fail' | 'unknown';
export type Probe =
  | 'bars' | 'barsDeviation' | 'ticks' | 'features' | 'mode' | 'retrain' | 'static'
  // batch_mt5_live_sensors_20261128 — عائلات جديدة (قراءة فقط).
  | 'mt5' | 'tickLive' | 'candleSource' | 'registry' | 'econStats' | 'econEvents'
  | 'dst' | 'quality' | 'runtime' | 'dbStats' | 'apiPulse';

export interface SensorDef {
  id: string;
  name: string;
  layer: string;
  stage: number;
  codeRef: string;
  source: string;
  expected: string;
  fault: string;
  probe: Probe;
  staticStatus?: SensorStatus;
  staticValue?: string;
}

export const SENSORS: SensorDef[] = [
  // L1 · استيراد / شموع
  { id: 'H02-IMP-001', name: 'عدّ الشموع عبر الأطر الثمانية', layer: 'استيراد', stage: 1, codeRef: 'F06:1 / postfix:26', source: 'GET :9001/api/data/import/progress/XAUUSD', expected: 'M1 100,000 + M5 102,176 + M15 72,316 + M30 35,699 + H1 18,322 + H4 9,179 + D1 1,529 + W1 158 = 339,379 شمعة، بانحراف صفر مع الشاشة.', fault: 'عدّ الشموع لا يساوي 339,379؛ راجع الأطر الثمانية قبل أي اشتقاق.', probe: 'bars' },
  { id: 'H02-IMP-002', name: 'فصل نطاق bars_total و21 إطاراً', layer: 'استيراد', stage: 2, codeRef: 'F06:1', source: 'reports/batch_f06_number_reconciliation.md:1 / postfix:26', expected: '1,004,720 وbars_total ينتميان لنطاق 21 إطاراً مختلف؛ لا يُجمعان مع 339,379 ولا يُستبدلان بها.', fault: 'خلط نطاقي العدّ: 339,379 شمعة شاشة مقابل 1,004,720 أو bars_total.', probe: 'static', staticStatus: 'ok', staticValue: 'نطاق 21 إطاراً منفصل' },
  { id: 'H02-CDL-001', name: 'انحراف شموع الشاشة مقابل السجل', layer: 'شموع', stage: 3, codeRef: 'F06:1 / postfix:26', source: 'GET :9001/api/data/import/progress/XAUUSD → db_timeframes', expected: 'انحراف صفر بين شاشة الأطر الثمانية وسجل الشموع.', fault: 'انحراف غير صفري في عدّ الشموع؛ لا تعتمد الرقم.', probe: 'barsDeviation' },
  { id: 'H02-CDL-002', name: 'فصل الشموع عن التيكات', layer: 'شموع', stage: 4, codeRef: 'F06:3 / postfix:26', source: '/api/data/ticks, /api/v2/market/ticks / F06:3', expected: '2,106,119 تيك لقطة غير مقفلة (2026-10-01→11-27)؛ 1,000 من API سقف استجابة لا إجمالي؛ التيكات لا تُجمع مع الشموع.', fault: 'خلط كيانات: تيكات أو سقف API يُعاملان كشموع أو يُجمَعان معها.', probe: 'static', staticStatus: 'ok', staticValue: 'تيكات منفصلة عن الشموع' },
  // L2 · ميزات / عقد
  { id: 'H02-FTR-001', name: 'عقد أعمدة training_dataset', layer: 'ميزات', stage: 5, codeRef: 'postfix:13 / F06:2 / dataset_gate.py:399-405', source: 'duckdb: training_dataset (النسخة المعزولة فقط)', expected: 'بعد إسقاط f_spread_real: 43 عمود f_ فيزيائياً (بما فيها eco_*) و40 إدخالاً للنموذج؛ إنتاج data/training.duckdb لم يُلمس ويبقى 835,646 صفاً و44 ميزة.', fault: 'عقد أعمدة غير مطابق: 44 قديمة أو خلط بين النسخة المعزولة والإنتاج.', probe: 'static', staticStatus: 'ok', staticValue: '43 فيزيائي / 40 إدخال (معزول)' },
  { id: 'H02-FTR-002', name: 'فصل سجل Redis عن صفوف التدريب', layer: 'ميزات', stage: 6, codeRef: 'F06:4 / postfix:26', source: 'LLEN nexus:features:history:XAUUSD', expected: '362 سجلاً متداولاً (أول سجل 41 ميزة، آخر 44 بمفاتيح features.) و99,762 سجل قديم خارج البوابة؛ ليست صفوف تدريب ولا تيكات ولا شموعاً.', fault: 'سجلات Redis تُجمَع مع training_dataset أو تُرفع كصفوف تدريب.', probe: 'static', staticStatus: 'ok', staticValue: '362 سجل Redis منفصل' },
  { id: 'H02-CNT-001', name: 'هاشات العقد المعتمدة', layer: 'عقد', stage: 7, codeRef: 'dataset_gate.py:31-53,351-373', source: 'services/nexus_ml/dataset_gate.py KNOWN_FEATURE_HASHES', expected: 'BUILD_FEATURE_NAMES_43 إلى 5787defa98ed99e0؛ MODEL_INPUT_FEATURE_NAMES_40 إلى c4784a8db339f1d8 بلا eco_*؛ أي هاش آخر يُرفض.', fault: 'DatasetIdentityError field=dataset_feature_names: عقد غير معروف أو ترتيب مغاير.', probe: 'static', staticStatus: 'ok', staticValue: '5787defa… / c4784a8d…' },
  // L3 · السجل
  { id: 'H02-REG-001', name: 'وجود dataset_registry بالقيود', layer: 'سجل', stage: 8, codeRef: 'postfix:12 / dataset_gate.py:292-296', source: 'duckdb: dataset_registry (النسخة المعزولة)', expected: '32 حقلاً من migrations/p0_dataset_registry.sql مع كل قيود ck_*.', fault: 'DatasetIdentityError field=registry expected=dataset_registry actual=missing.', probe: 'static', staticStatus: 'ok', staticValue: '32 حقلاً · قيود ck_*' },
  { id: 'H02-REG-002', name: 'الاعتماد اليدوي الصريح', layer: 'سجل', stage: 9, codeRef: 'postfix:17,36 / dataset_gate.py:315-332', source: 'dataset_registry.dataset_status / approved_by / approved_at', expected: 'dataset_status=approved مع approved_by=OWNER_DELEGATION:batch_fix_data_readiness_20261128 وapproved_at=2026-11-28 17:44:11Z؛ هذا تفويض مالك لا توقيع بشري.', fault: 'DatasetIdentityError field=dataset_status أو approved_by/approved_at: لا تدريب بلا اعتماد يدوي.', probe: 'static', staticStatus: 'warn', staticValue: 'OWNER_DELEGATION — تفويض لا توقيع' },
  // L4 · الهوية
  { id: 'H02-IDN-001', name: 'إعادة إنتاج dataset_id', layer: 'هوية', stage: 10, codeRef: 'dataset_gate.py:203-217,344-349 / postfix:14', source: 'dataset_id_for(row)', expected: 'ds_2873c9c9c4f6c5bdc68ca862 من الحقول المخزّنة لا من docs/*.json؛ إعادة الإنتاج true.', fault: 'DatasetIdentityError field=dataset_id(recomputed): الهاش المعاد حسابه لا يطابق المطلوب.', probe: 'static', staticStatus: 'ok', staticValue: 'ds_2873c9…c862 مطابق' },
  { id: 'H02-IDN-002', name: 'بصمة صفوف المحتوى', layer: 'هوية', stage: 11, codeRef: 'dataset_gate.py:220-256,383-388 / postfix:15', source: 'content_hash(db_path, dataset_id) — duckdb read_only', expected: '81c9248915ca8253368d74eaec8c2860b6659dd74c53f801561c1df2b08c70f2 على 99,762 صفاً مرتّبة بـ timestamp,split بلا created_at.', fault: 'DatasetIdentityError field=content_hash: الصفوف لا تطابق البصمة المسجّلة.', probe: 'static', staticStatus: 'ok', staticValue: '81c92489…70f2' },
  // L5 · التقسيمات
  { id: 'H02-SPL-001', name: 'حدود train وval وtest', layer: 'تقسيمات', stage: 12, codeRef: 'postfix:16 / dataset_gate.py:420-428', source: 'dataset_registry split bounds', expected: 'train 2025-06-29 22:00 إلى 2026-06-24 04:40، ثم val 04:45 إلى 2026-09-08 16:50، ثم test 16:55 إلى 2026-11-20 23:45، بترتيب تام.', fault: 'DatasetIdentityError field=split_bounds: الحدود غير متزايدة أو محرّفة.', probe: 'static', staticStatus: 'ok', staticValue: 'train/val/test صارم' },
  { id: 'H02-SPL-002', name: 'تحقق صفوف التقسيمات الفعلية', layer: 'تقسيمات', stage: 13, codeRef: 'dataset_gate.py:430-460', source: 'SELECT split, MIN/MAX(timestamp), COUNT(*) FROM training_dataset GROUP BY split', expected: 'المجموعة train وval وtest فقط، كل تقسيم أكبر من صفر وبنفس الحدود، ومجموع الصفوف 99,762.', fault: 'DatasetIdentityError field=split_names أو split_row_sum: تقسيم ناقص أو مجموع لا يساوي عدد الصفوف.', probe: 'static', staticStatus: 'ok', staticValue: '99,762 صفاً · 3 تقسيمات' },
  // L6 · البوابة
  { id: 'H02-GAT-001', name: 'تفويض البوابة ثم الاستهلاك', layer: 'بوابة', stage: 14, codeRef: 'postfix:22 / dataset_gate.py:270-288,503-510', source: 'require_approved_dataset(...); consume_authorization()', expected: 'dry-run قراءة فقط يعيد bundle من 99,762 صفاً و40 ميزة وcontent_hash مطابق، ثم consume_authorization() فوراً؛ بلا fit() وبلا POST /api/ml/train.', fault: 'DatasetIdentityError field=training_authorization أو authorization: تفويض مفقود أو مُعاد استخدامه.', probe: 'static', staticStatus: 'ok', staticValue: 'dry-run نجح · أُلغي التفويض' },
  { id: 'H02-GAT-002', name: 'المسارات المعطّلة', layer: 'بوابة', stage: 15, codeRef: 'dataset_gate.py:171-183', source: 'disabled_path(name) / is_disabled(name)', expected: 'أي مسار بحثي أو تشخيصي خارج البوابة يُسجَّل ويُرفض بـ DatasetDisabledError.', fault: 'مسار تدريب خارج require_approved_dataset لم يُرفض.', probe: 'static', staticStatus: 'ok', staticValue: 'DatasetDisabledError مفعّل' },
  // L7 · النموذج / الحافة
  { id: 'H02-MDL-001', name: 'عقد إدخال النموذج الآمن', layer: 'نموذج', stage: 17, codeRef: 'dataset_gate.py:407-418,462-475,479-481', source: 'assert_training_authorized() / f_<name> columns', expected: '40 اسماً آمناً بالنمط [A-Za-z0-9_]+ بالترتيب المعتمد، X=(99,762,40) float64، y int64؛ لا fit() في هذه الدفعة.', fault: 'DatasetIdentityError field=model_input_feature_names: أسماء غير آمنة أو ترتيب أو عدد مختلف.', probe: 'static', staticStatus: 'ok', staticValue: '40 اسماً [A-Za-z0-9_]+' },
  { id: 'H02-MDL-002', name: 'صفوف غير منتهية', layer: 'نموذج', stage: 18, codeRef: 'dataset_gate.py:493-500', source: 'np.isfinite(X/ohlcv/sample_weight/y)', expected: 'صفر صفوف غير منتهية؛ الرفض كامل بلا حذف صامت.', fault: 'DatasetIdentityError field=non_finite_rows expected=0: صفوف NaN أو Inf مُمرَّرة أو محذوفة صمتياً.', probe: 'static', staticStatus: 'ok', staticValue: 'صفر صفوف NaN/Inf' },
  { id: 'H02-EDG-001', name: 'لا حافة ML معتمدة', layer: 'حافة', stage: 19, codeRef: 'postfix:34', source: 'reports/batch_fix_data_readiness_20261128_postfix_report.md:34', expected: 'لا نموذج معتمد ولا حافة ML ولا ترقية إلى الإنتاج؛ النسخة المعزولة تحتاج موافقة صريحة وتحديث NEXUS_TRAINING_DB ولم يحدثا.', fault: 'حافة ML أو نموذج مُعلَن اعتماده بلا موافقة منفصلة.', probe: 'static', staticStatus: 'fail', staticValue: 'لا حافة معتمدة' },
  { id: 'H02-EDG-002', name: 'أرقام CLAIMED وUNVERIFIED', layer: 'حافة', stage: 20, codeRef: 'F06:5 / postfix:26', source: 'reports/batch_f06_number_reconciliation.md:5', expected: '538,646 و80M CLAIMED/UNVERIFIED بلا أثر نصي؛ لا يُرفعان إلى أرقام معتمدة.', fault: 'رقم غير موثّق (538,646 أو 80M) دخل لوحة القياس كحقيقة.', probe: 'static', staticStatus: 'warn', staticValue: '538,646 / 80M CLAIMED' },
  // L8 · الوضع / الأرشيف
  { id: 'H02-MOD-001', name: 'وضع PAPER وديمو فقط', layer: 'وضع', stage: 21, codeRef: 'postfix:3,34,36', source: 'GET :9000/api/system/mode', expected: 'PAPER وديمو فقط؛ صفر LIVE وصفر صفقة جديدة وصفر توقيع بشري وصفر acceptance.', fault: 'تجاوز وضع PAPER إلى LIVE أو ادّعاء توقيع أو acceptance.', probe: 'mode' },
  { id: 'H02-MOD-002', name: 'H10 ما زال مفتوحاً', layer: 'وضع', stage: 22, codeRef: 'postfix:34', source: 'reports/batch_fix_data_readiness_20261128_postfix_report.md:34', expected: '18 موضعاً بلا SET threads=1 و tests/test_data/test_uq_ohlcv_bar.py:53 ما زالت مفتوحة؛ لا يُغلق H10 في هذه الدفعة.', fault: 'إغلاق H10 أو إخفاء مواضع SET threads=1 الناقصة.', probe: 'static', staticStatus: 'warn', staticValue: 'H10 مفتوح' },
  { id: 'H02-ARC-001', name: 'النسخة الاحتياطية والمعزولة', layer: 'أرشيف', stage: 23, codeRef: 'postfix:9-11,18', source: 'backups/training_pre_fix_20261128.duckdb; isolated/training_fixed_20261128.duckdb', expected: 'هاش قبل وبعد 1c27f51984d15b7a43d4f9e259e11692341e311248f3bff95ec398163de51cb1 متطابق مع النسخة الاحتياطية؛ نسخة العمل خارج المشروع؛ صفر DDL وكتابة على data/training.duckdb وdata/nexus.duckdb.', fault: 'تغيّر هاش المصدر أو كتابة حية في قواعد الإنتاج.', probe: 'static', staticStatus: 'ok', staticValue: 'هاش 1c27f519… متطابق' },
  { id: 'H02-ARC-002', name: 'سقف الدفعة والأرشيف', layer: 'أرشيف', stage: 24, codeRef: 'postfix:30', source: 'reports/data_army50_named_roster.md / postfix §4', expected: '50 بالضبط: 4 مستشارون و10 رؤساء و36 منفّذاً منهم 2 للأرشيف؛ لا slot جديد ولا تجاوز السقف.', fault: 'تجاوز سقف 50 أو إنشاء slot إضافي أو حساس خارج الكتالوج.', probe: 'static', staticStatus: 'ok', staticValue: '50 بالضبط · 24 إدخال أرشيف' },
  // ── batch_mt5_live_sensors_20261128 · K01..K50 داخل A01..A50 ──
  // مصادر حقيقية: /health، /api/data/ticks، /api/data/ohlcv-source،
  // /api/data/import/registry، /api/data/economic/{stats,events}، runtime-snapshot.
  { id: 'K03-MT5-001', name: 'اتصال MT5 الحي', layer: 'MT5', stage: 25, codeRef: 'mt5_worker.py:56-73 / main.py:702-732', source: 'GET :9001/health → mt5', expected: 'mt5=true وصفر انقطاع غير مستعاد؛ السوق المغلق ليس عطلاً في الاتصال.', fault: 'اتصال MT5 غير متاح أو انقطاع غير مستعاد.', probe: 'mt5' },
  { id: 'K03-CDL-004', name: 'مصدر الشمعة الحديثة', layer: 'شموع', stage: 26, codeRef: 'main.py:933-962 / mt5_worker.py:205-235', source: 'GET :9001/api/data/ohlcv-source/XAUUSD/M5', expected: 'المصدر duckdb أو mt5_live مع طابع حديث؛ الشمعة الجارية مستبعدة من التخزين.', fault: 'مصدر الشمعة مجهول أو طابعها قديم دون سبب سوق مغلق.', probe: 'candleSource' },
  { id: 'K02-TCK-001', name: 'نبض التكت الحي', layer: 'تكت', stage: 27, codeRef: 'mt5_connector.py:663-699 / main.py:181-203', source: 'GET :9001/api/data/ticks/XAUUSD?count=50', expected: 'تصاعد عدد التكتات أو طابع أحدث تكت؛ السقف 1000 هو حد استجابة لا إجمالي.', fault: 'لا تكتات أو طابع راكد مع سوق مفتوح.', probe: 'tickLive' },
  { id: 'K02-TCK-002', name: 'فصل كيان التكت عن الشمعة', layer: 'تكت', stage: 28, codeRef: 'F06:3 / duckdb_store.py:128,137', source: 'duckdb_store.py → ticks.timestamp مقابل ohlcv.timestamp', expected: 'التيكات تُخزَّن في ticks والشموع في ohlcv؛ لا يُجمَعان ولا يُستبدل أحدهما بالآخر.', fault: 'خلط كيانات التكت والشمعة في العدّ أو الطوابع.', probe: 'static', staticStatus: 'ok', staticValue: 'كيانان منفصلان' },
  { id: 'K32-CDL-005', name: 'سجل الرصيد التدريجي', layer: 'شموع', stage: 29, codeRef: 'backfill.py:40-43,411-422 / duckdb_store.py:242-252', source: 'GET :9001/api/data/import/registry/XAUUSD', expected: 'سجل الاستيراد + إحصاء ohlcv الفعلي؛ لا إعادة سحب تلقائية (timestamp > last_ts وuq_ohlcv_bar).', fault: 'سجل الاستيراد لا يطابق صفوف ohlcv أو إعادة سحب غير مضبوطة.', probe: 'registry' },
  { id: 'K05-ECO-001', name: 'نبض التقويم الاقتصادي', layer: 'تقويم', stage: 30, codeRef: 'economic_store.py:167-220 / main.py:665-697', source: 'GET :9001/api/data/economic/stats', expected: 'تحديث دوري كل 5 دقائق وعدد أحداث أكبر من صفر؛ الأحداث بزمن UTC.', fault: 'إحصاء التقويم غير متاح أو راكد.', probe: 'econStats' },
  { id: 'K05-ECO-002', name: 'أحداث التقويم point-in-time', layer: 'تقويم', stage: 31, codeRef: 'mql5/economic_calendar_export.mq5:101-156 / services/nexus_economic/__init__.py:27-40', source: 'GET :9001/api/data/economic/events?limit=50', expected: 'أحداث فريدة بـevent_id وtime_utc، بلا انزياح أعمدة؛ CSV لقطات إلحاق لا سجل نهائي.', fault: 'أحداث مكررة أو انزياح أعمدة أو طابع غير UTC.', probe: 'econEvents' },
  { id: 'K35-ECO-003', name: 'ربط eco_* بزمن الشمعة', layer: 'تقويم', stage: 32, codeRef: 'nexus_features/main.py:324-409', source: 'GET :9002/api/features/XAUUSD/M5 → eco_*', expected: 'كل ميزة اقتصادية مرتبطة بطابع الشمعة التي عرفت الحدث قبلها (point-in-time).', fault: 'ميزة eco_* بلا ربط زمني صريح بالشمعة.', probe: 'static', staticStatus: 'warn', staticValue: 'الربط موثّق بالكود، غير مقاس حياً' },
  { id: 'K06-DST-001', name: 'إزاحة الوسيط صيفاً وشتاءً', layer: 'توقيت', stage: 33, codeRef: 'notes/sessions_to_hakam.md:21-29 / reports/session_definitions.md:73,77,103', source: 'وثائق الجلسات + TimeTradeServer()-TimeGMT()', expected: '+2 مؤكد شتاءً؛ +3 صيفاً مستنتَج غير موثّق؛ UTC = broker − 2/3.', fault: 'اعتماد إزاحة +3 كحقيقة أو خلط صيفي/شتوي بلا دليل.', probe: 'dst', staticStatus: 'warn', staticValue: '+2 مؤكد · +3 مستنتَج' },
  { id: 'K06-DST-002', name: 'توافق الشموع التاريخية مع DST', layer: 'توقيت', stage: 34, codeRef: 'reports/csv_shift_root_cause.md:84 / ops/agent/B01_AUDIT_REPORT.md:104', source: 'انزياح CSV موثّق؛ لا فحص DST لكل شمعة تاريخية', expected: 'كل شمعة تاريخية مُحوَّلة بنفس إزاحة الفترة (شتوية/صيفية) وبطابع UTC متزايد.', fault: 'شموع تاريخية بانزياح موثّق أو قفزة ساعة غير مبررة.', probe: 'static', staticStatus: 'unknown', staticValue: 'غير مقاس لكل شمعة' },
  { id: 'K23-QLT-001', name: 'تكرار الشموع', layer: 'جودة', stage: 35, codeRef: 'duckdb_store.py:242-252 / tests/test_data/test_uq_ohlcv_bar.py:53', source: 'uq_ohlcv_bar + ON CONFLICT DO UPDATE', expected: 'صفر مكرر؛ الفهرس الوحيد يمنع الازدواج، لكن العدد الحي غير مقاس.', fault: 'صف مكرر أو تجاهل الفهرس الوحيد.', probe: 'quality', staticStatus: 'warn', staticValue: 'حماية بالفهرس · عدد حي غير مقاس' },
  { id: 'K24-QLT-002', name: 'فجوات الشموع', layer: 'جودة', stage: 36, codeRef: 'mt5_worker.py:205-265 / backfill.py:40-43', source: 'تتابع الطوابع داخل كل timeframe', expected: 'فجوات محسوبة بمضاعفة الإطار، مع استثناء السوق المغلق والعطلات.', fault: 'فجوة غير مبررة بين شمعتين متتاليتين.', probe: 'quality', staticStatus: 'unknown', staticValue: 'مقياس الفجوة غير مُفعّل' },
  { id: 'K25-QLT-003', name: 'قيم شاذة وطوابع مستقبلية', layer: 'جودة', stage: 37, codeRef: 'dataset_gate.py:493-500 / duckdb_store.py:270-291', source: 'np.isfinite + منطق OHLC + طابع ≤ الآن', expected: 'صفر NaN/Inf، high>=max(open,close,low)، low<=min(...)، وصفر طابع مستقبلي.', fault: 'قيمة غير منتهية أو OHLC غير منطقي أو طابع مستقبلي.', probe: 'quality', staticStatus: 'warn', staticValue: 'قواعد موجودة · عدّ حي غير مقاس' },
  { id: 'K37-OPS-001', name: 'حالة المدير وPID', layer: 'تشغيل', stage: 38, codeRef: 'nexus_stack_manager.py:272-310 / .nexus-runtime/state.json', source: 'GET /runtime-snapshot → state.json', expected: 'status=running وdashboard=true وكل الخدمات true؛ PID مُختم بزمنه لا إثبات حياة.', fault: 'degraded أو dashboard=false أو PID قديم بلا تحقق حي.', probe: 'runtime' },
  { id: 'K38-OPS-002', name: 'جاهزية ملفات القواعد ومساراتها', layer: 'تشغيل', stage: 39, codeRef: 'main.py:43 / .env.example:29 / verify_restored_db.py', source: 'GET /runtime-snapshot → db[].exists, bytes, mtime', expected: 'nexus.duckdb وtraining.duckdb موجودان بميتاداتا حديثة؛ لا DDL ولا اتصال كتابة من الشاشة.', fault: 'ملف مفقود أو طابع قديم أو محاولة كتابة حية.', probe: 'dbStats' },
  { id: 'K39-OPS-003', name: 'نبض واجهات API', layer: 'تشغيل', stage: 40, codeRef: 'main.py:702-732 / nexus_stack_manager.py:31-40', source: 'GET :9000..9003/health', expected: 'أربعة نبضات 200 متزامنة؛ العدّاد يتصاعد مع كل دورة استطلاع.', fault: 'أي نقطة نهاية لا تُجيب 200 أو نبض راكد.', probe: 'apiPulse' },
];

export const ISOLATED_FIX = {
  batch: 'batch_fix_data_readiness_20261128',
  datasetId: 'ds_2873c9c9c4f6c5bdc68ca862',
  rows: 99762,
  features: 40,
  contentHash: '81c9248915ca8253368d74eaec8c2860b6659dd74c53f801561c1df2b08c70f2',
  liveHashBefore: '1c27f51984d15b7a43d4f9e259e11692341e311248f3bff95ec398163de51cb1',
  liveHashAfter: '1c27f51984d15b7a43d4f9e259e11692341e311248f3bff95ec398163de51cb1',
  approvalMarker: 'OWNER_DELEGATION:batch_fix_data_readiness_20261128',
  h10Open: true,
} as const;

export const DASHBOARD_AGENTS = [
  { id: 'H01', slot: 'A10 «السجل»', name: 'المخطّط', task: 'تصميم الشاشة والربط', report: 'batch_dashboard_h01_design.md' },
  { id: 'H02', slot: 'A01 «الميزان»', name: 'مُجهّز الحساسات', task: 'كتالوج الحساسات وربطها بالشاشة', report: 'batch_dashboard_h02_sensors.md' },
  { id: 'H03', slot: 'A40 «الختم»', name: 'المُختبر', task: 'خطة اختبار ومنع POST', report: 'batch_dashboard_h03_tests.md' },
  { id: 'H04', slot: 'A50 «الخاتم»', name: 'المراجع', task: 'قائمة تحقق الحوكمة', report: 'batch_dashboard_h04_review.md' },
] as const;

export const COUNTS = {
  bars: 339379,
  trainingRows: 835646,
  ticks: 2106119,
  redisRecords: 362,
  ledgerEntries: 28,
  sensors: 39,
  stages: 12,
  extendedSensors: 16,
  cycles: 50,
} as const;

export const EXTENDED_BATCH = {
  batch: 'batch_mt5_live_sensors_20261128',
  cycles: 'K01..K50',
  slots: 'A01..A50',
  note: 'استدلال محلي قابل للتفسير، لا نموذج LLM خارجي؛ لا كتابة حية ولا بدء تدريب.',
} as const;
