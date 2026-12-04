# إصلاحات التدريب — 2026-12-04

هذه الدفعة تُغلق ثلاث علل موثّقة في `docs/TRAINING_REVIEW_2026-12-04.md`، وتضيف
أداة الاعتماد التي كانت السبب الفعلي في بقاء التدريب محجوباً.

## ما تغيّر

| # | الملف | التغيير |
|---|---|---|
| 1 | `services/nexus_ml/fold_schedule.py` **(جديد)** | دالة نقية `build_walk_forward_folds`: شرائح زمنية دقيقة `datetime64[s]` + فجوة تسمية صريحة `embargo_bars` + رفض `step < val` |
| 2 | `services/nexus_ml/training.py` | `_generate_folds` تستخدم الدالة الجديدة؛ `WalkForwardConfig.embargo_bars`؛ `fold_metadata` تُسجَّل مع كل تشغيل؛ النماذج تُدرَّب على **train فقط** (كانت xgboost/rf على كل البيانات)؛ `_evaluate_on_val` تُنتج accuracy/f1/log_loss حقيقية بدل accuracy لـxgboost فقط؛ LSTM يُدرَّب على train ويُقاس على val |
| 3 | `services/nexus_ml/models/lstm_sequence.py` | `evaluate(X, y)` جديدة للتحقق الخارجي؛ `val_split=0` يعني «لا تحقق داخلي» بلا اقتطاع ذيل الطيّة؛ المقاييس تُبلّغ `internal_val` بدل أصفار مضلّلة |
| 4 | `services/nexus_ml/traders_api.py` | شرط تحقّق صريح على تطابق نوافذ/تسميات LSTM (لمنع انحدار مستقبلي) |
| 5 | `migrations/approve_dataset.py` **(جديد)** | `--action register` ثم `--action approve` مع التحقق الكامل من الهوية والبصمة؛ يرفض أي تفويض غير مُدرَج |
| 6 | `tests/test_ml/test_fold_schedule.py` **(جديد)** | 12 اختباراً: الفجوة، الانزلاق، التكرار، الأطوال، الرفض |
| 7 | `tests/test_ml/test_walkforward_unified.py` | أُعيدت كتابته ليستدعي `_generate_folds` الحقيقية (كان يُعيد تنفيذ المنطق فلا يكشف شيئاً) |
| 8 | `tests/test_ml/test_sample_weight.py` | أُعيدت كتابته على عقد P0 الحقيقي (كان يعتمد `NEXUS_TRAIN_FORCE_REDIS` المُزال) |

## الأدلة المقاسة (تشغيل فعلي، لا ادّعاء)

| البند | قبل | بعد |
|---|---|---|
| الفجوة بين train وval (M5، ح=1) | شمعة واحدة | `embargo_bars × الفاصل` (4 شموع عند h=3) |
| الفجوة عند h=12 | شمعة | 13 شمعة |
| طيّات سنتين M5 | مقيّدة بالشهر | محسوبة على التواريخ الدقيقة |
| تقييم val | accuracy لـxgboost فقط، ونماذج مُدرَّبة على البيانات كلها | accuracy/f1/log_loss لـxgboost و rf على val خارجي، مع `n_val` |
| حالات التدريب الممكنة | لا مسار إلى `approved` | `migrations/approve_dataset.py` |

تشغيل من الطرف للطرف (30,000 شمعة M5 مُصنَّعة، 43 ميزة، triple-barrier h=3):

```
GATE PASSED: ds_3dec0d03d98a0123050a2cdc (29798, 40)
folds=3  meta={'gap_bars': 4.0, 'val_rows_reused': 1, ...}
 fold0 val=2026-02-01..2026-02-28 xgb_val={'xgboost': {'accuracy': 0.8496, 'f1': 0.0, 'n_val': 8061, ...}}
```

## كيف تُشغّلها على جهازك

```bat
cd /d D:\Nexus-Trading-System-MT5_CLEAN
git pull origin main

:: 1) تحقق من الاختبارات الجديدة (بلا خدمات)
.venv\Scripts\python.exe -m pytest tests/test_ml/test_fold_schedule.py tests/test_ml/test_walkforward_unified.py tests/test_ml/test_approve_dataset.py -q

:: 2) سجّل Dataset موجود في السجل بحالة valid
.venv\Scripts\python.exe migrations\approve_dataset.py --action register ^
  --db data\training.duckdb --dataset-id ds_xxxx ^
  --symbol XAUUSD --timeframe M5 ^
  --label-config-json "{\"mode\":\"triple_barrier\",\"horizon\":3,\"tp_atr\":1.5,\"sl_atr\":1.0,\"cost\":0.3,\"with_spread\":false,\"with_economic\":true}" ^
  --dry-run

:: 3) إن طابق العرض، اكتب
::   ثم اعتمد باسمك
.venv\Scripts\python.exe migrations\approve_dataset.py --action approve ^
  --db data\training.duckdb --dataset-id ds_xxxx --approved-by "اسمك" --content-hash --confirm

:: 4) تحقّق من البوابة
.venv\Scripts\python.exe -c "from services.nexus_ml.dataset_gate import require_approved_dataset as r; print(r('ds_xxxx','XAUUSD','M5').X.shape)"
```

> **لا تنسَ مطابقة متغيّر القاعدة**: الباني يقرأ `NEXUS_DATASET_DB` والبوابة تقرأ
> `NEXUS_TRAINING_DB`. اجعلهما نفس المسار في `.env` وإلا فالبوابة تبحث في قاعدة
> أخرى (TR-01 في تقرير المراجعة). هذا لم يُغيَّر كوداً هنا لأنه قرار تشغيلي يخصك.

## ملاحظة تصحيحية على تقرير المراجعة

بند **TR-04** في `docs/TRAINING_REVIEW_2026-12-04.md` كان **خطأً حسابياً**:
`sliding_window_view` يُنتج `N - seq_len + 1` نافذة، و`y[seq_len-1:]` بطوله نفسه
تماماً (1000 صف، seq=20 ⇒ 981 و981). أُبقي الكود الأصلي وأُضيف شرط تحقّق فقط،
وأُضيف اختبار `test_lstm_y_slicing_already_matches_windows` يمنع تكرار الخطأ.
