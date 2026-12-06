# Phase D/E — تنفيذ الإصلاحات واختبارات المسار الحرج (LSTM + Dataset Gate)

- **التاريخ:** 2026-12-06 (التوقيت المحلي للنظام)
- **المشروع:** `D:\Nexus-Trading-System-MT5_CLEAN` — `radwanmk123/Nexus-Trading-System-MT5_CLEAN`
- **HEAD المُدقَّق:** `cfd3257fb9c2f212776298c66fee247f02cc40df` (test: add local synchronization and verification report)
- **النطاق:** المرحلة D (تنفيذ) + المرحلة E (اختبارات) من خطة التنفيذ المعتمدة
- **حالة Git:** لا عمليات git write — كل التعديلات غير مُقدَّمة (uncommitted)

---

## A. ملخص تنفيذي

**المُدقَق:** مسار تدريب LSTM الكامل (سكربت → بوابة Dataset → تدريب → حفظ → تحميل في الخدمة)، وبناء Dataset الجديد، وتسجيل/اعتماده، وفحص أداة التسجيل.

**المُغيَّر:**
1. `scripts/train_lstm.py` — إعادة كتابة لتمرّ حصراً عبر `require_approved_dataset` (بدون مسار معطّل/احتياطي).
2. `scripts/build_training_dataset.py` — 3 إصلاحات: `tick_intensity` من جدول `ticks`؛ استبدال `±inf` في `corr_gold_dxy_20`؛ طبقة أمان non-finite لميزات cross-asset.
3. `migrations/approve_dataset.py` — إصلاح `_inspect_dataset`: اشتقاق أعمدة `f_*` من قيم هذا الـdataset الفعلية + إعادة ترتيبها حسب عقد معروف.
4. `tests/test_ml/test_p0_dataset_gate.py` — تحديث entrada `scripts:train_lstm` لتعكس المسار المُبوابة الجديد.
5. `docs/DATASET_T6.json` — تحديث ليعكس آخر بناء.

**غير المُغيَّر:** لا `.env`، لا LIVE، لا خدمة جديدة، لا شاشة/زر/endpoint جديد، لا pipeline موازٍ، لا تعديل على dataset معتمد سابق، لا git write.

**النتيجة:** LSTM يعمل فعلياً في الخدمة (`fitted: true`، إشارات حيّة) — الجذر السببي `CHECKPOINT_WITHOUT_SCALER` مُغلق.

---

## B. التشخيص (حقائق موثّقة)

| # | Finding | الدليل |
|---|---|---|
| 1 | نقطة حفظ LSTM القديمة بلا `feature_mean`/`feature_std` ⇒ رفض التحميل | `CHECKPOINT_WITHOUT_SCALER` في `services/nexus_ml/models/lstm_sequence.py:367-401`؛ سجل الخدمة |
| 2 | dataset المعتمد `ds_96988a771ed28e9e1a2d7a87` يفشل في embargo (5 دقائق = شمعة M5 واحدة < horizon+1 = شمعتين) | فحص البوابة السابق |
| 3 | فشل `non_finite_rows=42929` سببه **`±inf`** وليس `NaN` في `f_corr_gold_dxy_20` | `dbg_corr.py`: `+inf=28901, -inf=14028, finite=2491, null=0, nan=0` |
| 4 | سبب `inf`: `dxy_change_5d` تُملأ صفراً عند انقطاع البيانات ⇒ انحراف معياري 0 ⇒ `rolling.corr` يقسم على صفر | `scripts/build_training_dataset.py:184-186` |
| 5 | `fillna(0.0)` لا يعالج `inf` (خاصية pandas موثّقة) | إخفاق أول محاولة تصحيح |
| 6 | إعادة استدعاء `store_dataset` مباشرةً تحذف ولا تُدرج مكرراً — دفعتان 45420×2=90840 | `main()` يحذف يدوياً في `:697-702`، والمسار المباشر لا يفعل |
| 7 | `val_loss: NaN` في مقاييس التدريب **مقصود**: لا تحقق داخلي في LSTM (TR-07) | `lstm_sequence.py:243-247` + `tests/test_ml/test_phase1_leakage.py::TestLSTMNoInternalVal` |
| 8 | `_inspect_dataset` الأصلي يقرأ أعمدة الجدول الاتحادية (45 عموداً من مخططات سابقة) ويولّد fhash خاطئ `50d47ada4dde1824` | ملاحظة التسجيل الأولى |
| 9 | `SELECT * ... WHERE dataset_id=?` **لا يحلّ** المشكلة (أعمدة النتيجة = الاتحاد مهما كان الفلتر) | فحص `cur.description` |

---

## C. التعديلات (بالملف والوظيفة)

### 1. `scripts/train_lstm.py` (إعادة كتابة)
- حذف `disabled_path` (المسار المعطّل) واستبداله بـ`require_approved_dataset(dataset_id, symbol, timeframe)` كمصدر وحيد بلا احتياطي.
- بناء النوافذ الزمنية من **train split فقط**، آخر `max_rows=20000`، `sliding_window_view` بطول 20، الهدف = label آخر شمعة في النافذة.
- رفض صريح للـlabels الأحادية/المنحرفة (`single/degenerate label class`).
- الحفظ إلى `models_store/<SYM>/lstm_sequence.pt` عبر `model.save()` الذي يُرفق `feature_mean`/`feature_std`.

### 2. `scripts/build_training_dataset.py`
- **`_tick_intensity()`** (جديد، `:451+`): `log1p` لعدد ticks داخل الشمعة من جدول `ticks` (point-in-time، بلا تسريب)، و`0.0` عند غياب البيانات (سياسة fallback الموثّقة).
- **`corr_gold_dxy_20`** (`:184-190`): `.replace([np.inf, -np.inf], np.nan).fillna(0.0)` عند المصدر.
- **طبقة الأمان** (`:301-314`): لكل ميزات cross-asset — `to_numeric` → استبدال `±inf` → `fillna(0.0)`.

### 3. `migrations/approve_dataset.py` — `_inspect_dataset`
- اشتقاق أعمدة `f_*` كأعمدة **مملوءة فعلياً** في صفوف هذا الـdataset (`COUNT(col) > 0`) بدل `DESCRIBE` الاتحادي.
- عند تطابق المجموعة مع `BUILD_FEATURE_NAMES_45` أو `43` → إرجاع ترتيب العقد نفسه (الذي تتحقق منه البوابة حرفياً).
- **التحقق:** dry-run أعطى `feature_schema_hash=a8c18a179fa9aefb` و`dataset_id` مطابقاً، والdataset المعتمد القديم يُرجع 45 عموداً.

### 4. `tests/test_ml/test_p0_dataset_gate.py`
- entrada `scripts:train_lstm`: من `disabled_path(...)` إلى المطلوب `['--dataset-id", required=True', "require_approved_dataset("]` + الممنوع `["build_dataset("]` — أي: **مُبوابة لا معطّلة**، ويظل fail-closed.

---

## D. البيانات والـDataset

| البند | القيمة |
|---|---|
| قاعدة التدريب الفعّالة | `data/training_v3_ticks.duckdb` (`NEXUS_TRAINING_DB`) |
| قاعدة المصدر | `data/nexus.duckdb` |
| **Dataset الجديد** | `ds_aeac0989781c07b48734354a` |
| الصفوف | 45420 (train 31794 / val 6812 / test 6814 — مُصفّاة من embargo) |
| النافذة الزمنية | `2026-01-28 02:00:00` → `2026-10-28 02:35:00` |
| عقد البناء / إدخال النموذج | 45 ميزة (`a8c18a179fa9aefb`) / 42 ميزة |
| content_hash | `a36cd2a854cdfb33855c63ad8cf3fe8262144cb214e115368822feb762e5b47d` |
| التوزيع | up 22530 (0.496) / down 22890 (0.504) |
| label_config | `future1, horizon=1, tp=1.5, sl=1.0, cost=0.3, with_spread, with_economic` |
| الحالة | `approved` — `OWNER_DELEGATION:handbook_boot_20261129` @ `2026-12-06 02:40:23` |
| فحص البوابة | **GATE OK** — `X shape: (45420, 42)` |

**سلامة datasets الأخرى:** قبل الحذف تأكدت أن عدد الصفوف المستهدفة 90840 بالضبط؛ بعد الحذف بقي 14 dataset / 881066 صفاً لم تُمس. dataset المعتمد `ds_96988a771ed28e9e1a2d7a87` لم يتغيّر محتواه.

---

## E. تدريب LSTM والتحقق

```
authorized dataset: ds_aeac0989781c07b48734354a rows=45420 features=42
samples=19981 seq_len=20 features=42 up_share=0.489
train metrics: {"train_loss": 0.6928, "val_loss": NaN, "val_accuracy": NaN, "internal_val": 0.0}
saved: models_store\XAUUSD\lstm_sequence.pt
```

**فحص نقطة الحفظ (`ck_lstm.py`):**
- المفاتيح: `feature_mean, feature_std, hparams, input_size, state_dict, train_metrics`
- `feature_mean`: 42 عنصراً، 0 NaN · `feature_std`: 42 عنصراً، 0 NaN، **0 أصفار**

**التحقق من الخدمة (بعد إعادة تشغيل nexus-ml :9003):**

| Endpoint | النتيجة |
|---|---|
| `/health` | `status: healthy`, `lstm: true` ✓ |
| `/api/ml/models/status` | `ensemble_loaded: true`, `lstm: true` ✓ |
| `/api/ml/ensemble/lstm` | `fitted: true`, `input_features: 42`, `latest_signal: UP 0.5016 @ 02:59:45Z` ✓ |

**ملاحظة:** `val_loss: null` في الاستجابة ليس عيباً — لا تحقق داخلي في LSTM عمداً (TR-07)، والمقاييس الحقيقية من `evaluate()` على split خارجي.

---

## F. الاختبارات

**الcommands المنفّذة (من جذر المشروع، `.venv`):**

1. `python -m pytest tests/test_ml/test_p0_dataset_gate.py tests/test_ml/test_training_dataset.py tests/test_ml/test_approve_dataset.py tests/test_ml/test_feature_contract.py -q`
   → `1 failed, 32 passed` — الفشل: `test_all_23_training_paths_are_gated_or_disabled` (تشغيل **قبل** تحديث entrada الاختبار)

2. `python -m pytest <الأربعة + test_phase1_leakage.py> -q`
   → `1 failed, 55 passed` — الفشل: `TestCrossAssetHistory::test_alignment_is_backward_only`

3. `python -m pytest tests/test_ml/test_approve_dataset.py test_p0_dataset_gate.py test_training_dataset.py test_feature_contract.py test_approved_dataset_listing.py -q`
   → **`35 passed`** ✓ (بعد إصلاح `approve_dataset.py`)

4. `python -m pytest tests/test_ml -q` — **شامل لمجلد test_ml**
   → **`1 failed, 202 passed`** (`PYTEST_EXIT=1`)
   → الفشل الوحيد: `TestCrossAssetHistory::test_alignment_is_backward_only` — **مُثبت مسبقاً في HEAD** (انظر التحقيق أدناه).

5. `python -m pytest tests -q --ignore=tests/test_ml` — **باقي كل المجلدات**
   → **`12 failed, 377 passed`** (`PYTEST_EXIT=1`, 541s)
   → الفشلات:
   - `test_backtest/test_chunked_continuity.py::test_chunked_run_equals_continuous_run`
   - `test_backtest/test_engine_mechanics.py` (5 اختبارات)
   - `test_backtest/test_feature_mode.py::test_default_run_uses_full_live_feature_vector`
   - `test_backtest/test_no_lookahead.py` (2)
   - `test_backtest/test_precomputed_features.py::test_precomputed_features_are_used_verbatim`
   - `test_r01_risk_caps.py::test_ml_modes_use_shared_runtime_risk_policy`
   - `test_shared/test_decision_engine.py::test_pass_produces_sized_buy`

**الإجمالي: 13 failed / 579 passed.**

**تحقيق فشلات الـ12 (كلها مسبقة):**
- الأسباب الجذرية: `ImportError: RISK_PCT` (`services/nexus_backtest/engine.py:349` — الرمز غير معرّف أصلاً في `services/nexus_decision`) و`NameError: pytest is not defined` (`tests/test_r01_risk_caps.py:95` — يستخدم `pytest.approx` دون `import pytest`).
- **الملفات المصدرية لهذه الاختبارات غير معدّلة:** `git status --porcelain -- services/nexus_backtest services/nexus_decision services/nexus_risk shared/ tests/test_backtest tests/test_r01_risk_caps.py tests/test_shared/test_decision_engine.py` → **فارغ**.
- لا يستورد أي منها ملفاتي المعدّلة (`build_training_dataset` / `train_lstm` / `approve_dataset` / `DATASET_T6`): grep = لا نتائج.
- أُعيد تشغيل فاشلين اثنين **بلا متغيّرات بيئية** → نفس الفشل ⇒ ليس من بيئة التشغيل.
- **الخلاصة: 12 فشلاً مسبقاً في HEAD، خارج نطاق هذه التعديلات.**

**تحقيق الفشل المُتبقي (`test_alignment_is_backward_only`):**
- استُخرجت نسخة HEAD الأصلية للملف (`git show HEAD:...` — قراءة فقط) وشُغّل نفس الفحص عليها:
  → `HEAD failures: 56 => PRE-EXISTING FAILURE`
- **الخلاصة: فشل مسبق موجود في HEAD، ليس ناتجاً عن تعديلاتي.** تعديلي على `_attach_cross_asset_history` يمسّ `corr_gold_dxy_20` فقط، والخطأ في `dxy_level` (محاذاة as-of بفارق يوم).

**تحذير بيئة (ليس فشلاً):** `pytest_asyncio` يعلن `asyncio_default_fixture_loop_scope` غير مضبوط ⇒ `NativeCommandError` في PowerShell رغم `35 passed`.

---

## G. السلامة والإذن

| العملية | الحالة |
|---|---|
| LIVE / أوامر حقيقية | **لم تُنفَّذ** |
| `.env` | **لم يُعدَّل** |
| git write (add/commit/push/…) | **لم يُنفَّذ** |
| dataset معتمد سابق | **لم يتغيّر** |
| قاعدة تدريب جديدة | **لم تُنشأ** (نفس `training_v3_ticks.duckdb`) |
| استيراد تاريخي كبير | **لم يُنفَّذ** (النطاق 2026-01-28 → 2026-10-28 من بيانات موجودة) |
| إعادة تشغيل خدمة | `nexus-ml :9003` فقط عبر `restart_nexus_service.ps1 -Port 9003` (ضمن نطاق Phase D) |
| اعتماد dataset | عبر تفويض مُسجَّل `handbook_boot_20261129` (مهمة محددة، `consume_authorization`) |
| تدريب LSTM | عبر البوابة فقط (`require_approved_dataset`) — بلا fallback |

---

## H. العمل المتبقي

1. ~~**إكمال الاختبارات الشاملة**~~ — **مكتمل:** `tests/test_ml` = 202 passed/1 failed، باقي `tests/` = 377 passed/12 failed، الإجمالي **579 passed / 13 failed** (كل الفشلات مسبقة ومُتحقَّق منها في HEAD).
2. **Phase F (Git)** — يتطلب إذن صريح من المالك (لم يُمنح بعد). التعديلات جاهزة وغير مُقدَّمة.
3. فشلات مسبقة مُوثّقة خارج النطاق (مرشحة لإصلاح منفصل بموافقة):
   - `test_alignment_is_backward_only` — محاذاة `dxy_level` بفارق يوم (56 مطابقة، مُتحقَّق منها على نسخة HEAD).
   - `RISK_PCT` غير معرّف ⇒ 10 اختبارات backtest معطّلة.
   - `tests/test_r01_risk_caps.py` ينقصه `import pytest`.
4. النموذج المُدرَّب حالي `train_loss=0.6928` (تقريبًا عشوائي، إشارة 0.5016) — **لا يُعتبر له edge**؛ لا ترقية ولا تغيير سلوك تداول من هذا التدريب. الترقية تتطلب تقييم out-of-sample مقارن بالنموذج النشط + إذن صريح.

---

*التقرير أُعدّ من أدلة مباشرة (تشغيل، سجلات، فحوص DB، مراجع كود). لا ادعاءات غير مُتحقَّق منها.*
