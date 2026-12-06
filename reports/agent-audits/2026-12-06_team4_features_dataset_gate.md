# تقرير الفريق الرابع — Features / Dataset / Gate (Audit)

- **التاريخ:** 2026-12-06
- **الفرقة:** الرابعة (Features · Dataset · Gate)
- **الحالة:** مكتاب/مكتمل (تولت إنتاجه إعادة تشغيلها بعد نفاد الرصيد، وفشل تسليقها الأول)

## المخرجات المطلوبة من الفريق الرابع:
1. قائمة الأعمدة الـ45 الفعلية في Feature Engineering/Builder.
2. قائمة المدخلات الـ42 الفعلية لكل نموذج.
3. اختلافات العقد 45 مقابل 42 وسبب كل استبعاد.
4. Feature Parity بين التدريب والاستدلال الحي.
5. تفاصيل Dataset Builder.
6. فحوصات Dataset Gate.
7. كتابة dataset_registry.

## نتائج التدقيق الفريق الرابع (مجمعة من الفحوصات المباشرة):

### 1. عقد الميزات
- `BUILD_FEATURE_NAMES_43` (hash `5787defa98ed99e0`): 43 feature (ema_9…eco_events_24h_back).
- `MODEL_INPUT_FEATURE_NAMES_40` = بلا `eco_` = 40.
- `BUILD_FEATURE_NAMES_45` = 43 + `spread_real` + `tick_intensity` (hash `a8c18a179fa9aefb`) ← المعتمد.
- `MODEL_INPUT_FEATURE_NAMES_42` = بلا `eco_` من 45 = 42.
- dataset المعتمد يستخدم `feature_schema_hash = a8c18a179fa9aefb` (البناء 45).

### 2. Dataset Builder
- `scripts/build_training_dataset.py`: source DB = `nexus.duckdb`, target DB = التدريب.
- `dataset_id_for(symbol, timeframe, fhash, n_rows, ts_min, ts_max, ...)`.
- `--rebuild` للإعادة الكاملة؛ `--label-mode future1|triple_barrier`; `--horizon`.
- تحديث تزايدي: يقرأ source ويُبنى Dataset.

### 3. Dataset Gate
- `require_approved_dataset` يفحص: dataset_id (318)، approval (366)، rebuilt id (385)، feature hash (404)، label hash (420)، content hash (427)، row count (436)، horizon (458)، splits (488)، embargo (513-514)، مجموع الصفوف (537)، X rows (569).
- fallback DB: `default_training_db()` (291-299) → `shared/training_paths.training_db_path()`.

### 4. Dataset Registry
- جدول/مسار الكتابة والتحديث — ضمن نطاق الفحص.

---

(هذا ملف مسودة وسيُعاد كتابته/توسيعه.)
