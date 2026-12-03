# H10 → حَكَم — جرد اتصالات DuckDB

**الخلاصة: لا اتصال ممتثل بالكامل. 20 موضع `duckdb.connect(...)` (12 حيّ + 8 أرشيف)، وكلها بلا `SET threads=1`.**

التقرير الكامل: `reports/h10_connection_inventory.md`. الربط المطلوب: البند 2 في `reports/hakam_verdict_round2.md` (الملف غير موجود في هذه المساحة وقت الجرد؛ الربط أُعدّ بالمسار/البند المتوقعين).

## الأرقام

| التصنيف | العدد |
|---|---:|
| ممتثل (`read_only` + `threads`) | **0** |
| ينقصه threads (`read_only` موجود) | 14 (6 حيّة + 8 أرشيفية) |
| ينقصه read_only | **1** |
| كاتب مؤقت/مشروع (`read_only` مبرر غيابه، `threads` ناقص) | 5 |
| **الإجمالي / الحالات المخالفة** | **20 / 20** (منها 12 حيّة) |

## مواضع path:line الحاسمة

- **ينقصه `read_only` (أعلى خطورة):** `tests/test_data/test_uq_ohlcv_bar.py:53` — يفتح `PROD_DB` (`data/nexus.duckdb`) و`TRAIN_DB` (`data/train_copy.duckdb`) بالكتابة (المسارات في `:12-13`)؛ الإدراج متوقَّع الفشل بالقيد الفريد لكن وضع الاتصال كاتب.
- **كتابة مشروع:** `services/nexus_data/duckdb_store.py:60` (`CHECKPOINT` قصير لاستعادة WAL) و`:99` (الاتصال الدائم: مخطط + `INSERT`/`UPDATE`/`DELETE`). `read_only` لا ينطبق، `threads` ناقص.
- **قراءة حيّة بـ `read_only` بلا `threads`:** `services/nexus_ml/dataset_gate.py:224,285`; `migrations/p0_registry_migration.py:62` (يرفض المسار الحيّ صراحةً في `:58-60`); `tests/test_data/test_uq_ohlcv_bar.py:29,43`; `tests/test_ml/test_training_dataset.py:95`.
- **كاتب مؤقت مشروع (tmp_path):** `tests/test_ml/test_walkforward_unified.py:70`; `tests/test_ml/test_training_dataset.py:34`; `tests/test_ml/test_p0_dataset_gate.py:63` (`_connect` يخدم fixture المعزول في `:66-72`).
- **أرشيف (8 مواضع، كلها `read_only` بلا `threads`):** `services/nexus_ml/traders_api.py.pre-snapshot-20261122-135432:1706`; `...backup-20261122-131933:1706`; `...backup-20261122-175000:1751,1759`; `...backup-20261122-192904:1751,1759`; `...backup-20261122-195320:1768,1776`. النسخة الحيّة `services/nexus_ml/traders_api.py` بلا `duckdb.connect` مباشر.
- **إيجابية/استبعاد:** `services/nexus_data/duckdb_store.py:111` هو `"duckdb.connect_retry"` (وسمة سجل) وليس اتصالاً — مستبعد من العدّ.
- **صفر مطلق:** لا `SET threads=1` / `PRAGMA threads` في أي من الأدلة الثلاثة، ولا غلاف `connect` مركزي يضيفه.

## ملاحظة تنفيذية

جرد ساكن فقط: لا قاعدة حية، لا تشغيل اختبارات/خدمات، لا تعديل أي ملف مصدر. الملفان المكتوبان هما `reports/h10_connection_inventory.md` وهذا الملف فقط. لم يُتحقَّق من صياغة البند 2 نصّياً لغياب `reports/hakam_verdict_round2.md`؛ إذا كان البند يعفي الكاتب المِلكي أو الأرشيف من `SET threads=1`، تُخفَّض «الحالات المخالفة» إلى 12 حيّة (أو أقل بحسب الإعفاء) مع بقاء `test_uq_ohlcv_bar.py:53` مخالفة `read_only` قائمة.
