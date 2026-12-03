# H10 — جرد ساكن شامل لاتصالات `duckdb.connect`

**النطاق:** `services/` + `migrations/` + `tests/` فقط.
**المنهج:** بحث نصي ساكن + قراءة يدوية للسياق حول كل سطر. لا قاعدة حية، لا تشغيل اختبارات، لا تعديل أي ملف مصدر.

## الأرقام الإجمالية

| المؤشر | القيمة |
|---|---:|
| مواضع `duckdb.connect(...)` الفعلية | **20** |
| منها حيّة (قابلة للتنفيذ) | **12** |
| منها أرشيفية (`.backup-*` / `.pre-snapshot-*`) | **8** |
| تطابق نصي مستبعد (ليس اتصالاً) | 1 — `services/nexus_data/duckdb_store.py:111` (وسمة سجل `"duckdb.connect_retry"`) |
| ممتثل كلياً (`read_only=True` **و** `SET threads=1`) | **0** |
| ينقصه `SET threads=1` | **20 / 20** (12 حيّة + 8 أرشيفية) |
| ينقصه `read_only=True` حيث يلزم | **1** (`tests/test_data/test_uq_ohlcv_bar.py:53`) |
| حالات مخالفة (تفشل شرطاً واحداً على الأقل من شرطي البند 2) | **20** ساكنة — منها **12** حيّة و**8** أرشيفية |

> لا يوجد أي ظهور لـ `SET threads=1` / `SET threads = 1` / `PRAGMA threads` داخل الأدلة الثلاثة (بحث ساكن: 0 نتيجة). لا يوجد غلاف `connect` مركزي يضيفه؛ كل اتصال مباشر.

## الجرد تفصيلياً (`path:line`)

الرموز: `✓` موجود، `✗` غائب. "الهدف" من السياق الساكن لا من تشغيل الكود.

| # | path:line | `read_only=True` | `SET threads=1` | الهدف (سياق) | التصنيف | ملاحظة |
|---:|---|---|---|---|---|---|
| 1 | `services/nexus_data/duckdb_store.py:60` | ✗ | ✗ | `CHECKPOINT` على `nexus.duckdb` لاستعادة WAL (`_checkpoint`) | كاتب مؤقت مشروع | كاتب مُعيَّن (nexus-data)، اتصال قصير يُغلق في `finally`؛ يظل ناقص `threads` |
| 2 | `services/nexus_data/duckdb_store.py:99` | ✗ | ✗ | الاتصال الدائم لخدمة البيانات: `CREATE TABLE IF NOT EXISTS` + `INSERT`/`UPDATE`/`DELETE` | كاتب مشروع (دائم، ليس مؤقتاً) | `read_only` لا ينطبق على الكاتب المالك؛ `threads` ناقص |
| 3 | `services/nexus_ml/dataset_gate.py:224` | ✓ | ✗ | `content_hash()` — قراءة `training_dataset` | ينقصه threads | — |
| 4 | `services/nexus_ml/dataset_gate.py:285` | ✓ | ✗ | `require_approved_dataset()` — قراءة `dataset_registry` | ينقصه threads | — |
| 5 | `migrations/p0_registry_migration.py:62` | ✓ | ✗ | emits INSERTs من نسخة معزولة؛ يرفض `data/training.duckdb` الحية صراحةً (`:58-60`) | ينقصه threads | أداة ترحيل آمنة ساكنة |
| 6 | `tests/test_data/test_uq_ohlcv_bar.py:29` | ✓ | ✗ | قراءة `PROD_DB` / `TRAIN_DB` (`:12-13`) | ينقصه threads | يقرأ قواعد حقيقية |
| 7 | `tests/test_data/test_uq_ohlcv_bar.py:43` | ✓ | ✗ | قراءة نفس القاعدتين للفهرس الفريد | ينقصه threads | — |
| 8 | `tests/test_data/test_uq_ohlcv_bar.py:53` | ✗ | ✗ | يفتح `PROD_DB` / `TRAIN_DB` **للكتابة** لاختبار رفض الإدراج المكرر | **ينقصه read_only** ⚠ | الإدراج متوقَّع الفشل بالقيد الفريد، لكن وضع الاتصال كاتب على قاعدة حقيقية |
| 9 | `tests/test_ml/test_walkforward_unified.py:70` | ✗ | ✗ | `tmp_path / "d.duckdb"` — بناء جدول مؤقت | كاتب مؤقت مشروع | معزول بـ `tmp_path`؛ `threads` ناقص |
| 10 | `tests/test_ml/test_training_dataset.py:34` | ✗ | ✗ | `db_path` من fixture `tmp_path / "t6.duckdb"` (`:70`) | كاتب مؤقت مشروع | `_write_ohlcv` + `CHECKPOINT`؛ `threads` ناقص |
| 11 | `tests/test_ml/test_training_dataset.py:95` | ✓ | ✗ | قراءة نفس قاعدة `tmp_path` بعد التخزين | ينقصه threads | — |
| 12 | `tests/test_ml/test_p0_dataset_gate.py:63` | ✗ | ✗ | `_connect()` مساعد يستدعيه fixture على `tmp_path / "training.duckdb"` (`:66-72`) | كاتب مؤقت مشروع | ملف الاختبار ينص صراحةً على «DuckDB مؤقت فقط» (`:3`) |
| 13 | `services/nexus_ml/traders_api.py.pre-snapshot-20261122-135432:1706` | ✓ | ✗ | `_load_dataset_training_data` — قراءة قاعدة التدريب | ينقصه threads | **أرشيف** (`.pre-snapshot-*`) |
| 14 | `services/nexus_ml/traders_api.py.backup-20261122-131933:1706` | ✓ | ✗ | نفس الدالة | ينقصه threads | **أرشيف** |
| 15 | `services/nexus_ml/traders_api.py.backup-20261122-175000:1751` | ✓ | ✗ | نفس الدالة | ينقصه threads | **أرشيف** |
| 16 | `services/nexus_ml/traders_api.py.backup-20261122-175000:1759` | ✓ | ✗ | نسخة لقطية `snap` عند قفل الكاتب | ينقصه threads | **أرشيف** |
| 17 | `services/nexus_ml/traders_api.py.backup-20261122-192904:1751` | ✓ | ✗ | نفس الدالة | ينقصه threads | **أرشيف** |
| 18 | `services/nexus_ml/traders_api.py.backup-20261122-192904:1759` | ✓ | ✗ | نسخة لقطية `snap` | ينقصه threads | **أرشيف** |
| 19 | `services/nexus_ml/traders_api.py.backup-20261122-195320:1768` | ✓ | ✗ | نفس الدالة | ينقصه threads | **أرشيف** |
| 20 | `services/nexus_ml/traders_api.py.backup-20261122-195320:1776` | ✓ | ✗ | نسخة لقطية `snap` (`:1731-1748`) | ينقصه threads | **أرشيف** |

## ملخص التصنيف (متنافذ)

| التصنيف | العدد | حيّ | أرشيف |
|---|---:|---:|---:|
| ممتثل | 0 | 0 | 0 |
| ينقصه threads (`read_only` موجود) | 14 | 6 | 8 |
| ينقصه read_only (كاتب على قاعدة حقيقية في اختبار) | 1 | 1 | 0 |
| كاتب مؤقت/مشروع (`read_only` غير مطلوب، و`threads` ناقص) | 5 | 5 | 0 |
| **الإجمالي** | **20** | **12** | **8** |

## ما يستحق قرار حَكَم

1. **القاعدة الساكنة:** لا اتصال واحد يستوفي الشرطين معاً؛ `SET threads=1` غائب في كل المواضع العشرين. إن كان البند 2 يلزمه لكل اتصال، فالعدد المخالف = 20 (أو 12 إن حُصِر الحيّ فقط).
2. **أعلى خطورة فردية:** `tests/test_data/test_uq_ohlcv_bar.py:53` — اتصال قابل للكتابة على `data/nexus.duckdb` و`data/train_copy.duckdb`. التوصية الساكنة: فصل حالة «اختبار رفض القيد» إلى نسخة `tmp_path`، أو إعادة صياغتها دون اتصال كاتب. لم يُجرَّ أي تعديل.
3. **كاتب مشروع:** `services/nexus_data/duckdb_store.py:60,99` كاتب مِلكي (مخطط + إدراج + `CHECKPOINT`)؛ استثناء `read_only` مبرر، لكن تبقى مسألة `threads`.
4. **أرشيف:** 8 مواضع في نسخ `traders_api.py` القديمة لا تُستورد كوحدة Python (لاحقات غير `.py`)؛ أُدرجت في الجرد للشمول لا لتُحاسَب كتشغيل حيّ. النسخة الحيّة `services/nexus_ml/traders_api.py` لا تحتوي أي `duckdb.connect` مباشر.
5. **إيجابية ساكنة:** `migrations/p0_registry_migration.py:58-60` يرفض صراحةً المسار الحيّ قبل الفتح، و`services/nexus_ml/dataset_gate.py:224,285` يفتحان بـ `read_only=True`.

## الربط بحكم حَكَم (الجولة 2)

- المرجع: **[`reports/hakam_verdict_round2.md` — البند 2](hakam_verdict_round2.md)** (متوقَّع: قاعدة «`read_only=True` لكل قارئ + `SET threads=1` لكل اتصال»).
- **تنبيه مصدرى:** ملف `reports/hakam_verdict_round2.md` غير موجود في هذه المساحة وقت كتابة هذا الجرد، لذلك صِيغ الربط بالمسار/البند المتوقعَين دون اقتباس نصّه. إن اختلفت صياغة البند 2، تُعاد مطابقة التصنيفات أعلاه على نصّه.

## حدود الجرد

- بحث نصي فقط: لا فتح DuckDB، لا استيراد للوحدات عبر `python -c`، لا pytest، لا كتابة في كود/قاعدة/إعدادات المشروع.
- الملفات التي كُتبت في هذه المهمة هي فقط هذا التقرير و`notes/h10_inventory_to_hakam.md`.
- لم يُفحص خارج `services/`, `migrations/`, `tests/`؛ مواضع `duckdb.connect` في `scripts/` أو `shared/` إن وُجدت فهي خارج النطاق المطلوب.
