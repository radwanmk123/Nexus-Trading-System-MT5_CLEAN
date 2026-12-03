# أثر `SET threads=1` على بوابة Dataset وأداة الترحيل — تحليل أداء

**الحكم: آمن** (من ناحية `content_hash` والترتيب والتكلفة الزمنية، مع إشعار جانبي موثَّق أدناه: الإعداد نطاقه «نسخة DuckDB المشتركة» لا الاتصال وحده).

**المنهج:** فحص ساكن + microbenchmark مؤقت على قاعدة **مُصنَّعة** خارج المشروع فقط، على DuckDB 1.5.6 (البيئة: Python 3.11.16، Windows، 8 أنوية)، مع `SET threads=1`. لا قاعدة حية، لا خدمات، لا اختبارات pytest، لا تعديل أي ملف مصدر/إعداد. المخرجات الحرفية أدناه نُسخت من سجلات التشغيل في `C:\Users\rd66\AppData\Local\Temp\opencode\threads_bench\` (السكربتات والقواعد المؤقتة هناك فقط). الملفان المكتوبان في هذه المهمة هما هذا التقرير و`notes/threads_to_hakam.md`.

---

## 1. التحليل الساكن — أين يؤثر الإعداد؟

### 1.1 `services/nexus_ml/dataset_gate.py`

| الموضع | الدور | أثر `threads` المتوقَّع ساكنياً |
|---|---|---|
| `:224` | `duckdb.connect(db_path, read_only=True)` داخل `content_hash()` | الإعداد الجديد يُوضع هنا مباشرة بعد الفتح؛ `SET` لا يكتب في الملف ويُسمح به في وضع `read_only` (تأكيد عملي في القسم 2). |
| `:226-231` | `DESCRIBE training_dataset` ثم `sorted(c for c in present if c.startswith("f_"))` | ترتيب الأعمدة مشتق من `sorted()` في Python، لا من خطة الاستعلام → مستقل عن عدد الخيوط. |
| `:232-236` | `SELECT <cols> FROM training_dataset WHERE dataset_id=? ORDER BY timestamp, split` | الترتيب صريح في SQL. الخيوط تغيّر خوارزمية الفرز لا مفتاحه. |
| `:237-253` | SHA-256 على `json.dumps(values, sort_keys=True, separators=(",", ":"), default=str)` + `\n` لكل صف، دفعات `fetchmany(2048)` | القيم والمفاتيح والتنسيق ثابتة؛ عدد الخيوط لا يدخل في بيانات البصمة. |
| `:285` | `duckdb.connect(db, read_only=True)` داخل `require_approved_dataset()` | ثانية الاتصالات التي سيشملها الإعداد. |
| `:299-309`, `:386-471` | قراءة السجل، العدّ، `GROUP BY split`، ثم التحميل النهائي `ORDER BY timestamp` | نفس الاستدلال: مفاتيح ترتيب صريحة، لا اعتماد على ترتيب المسح الفيزيائي. |
| `:379` | يستدعي `content_hash(db, dataset_id)` بينما `con` من `:285` ما زال مفتوحاً | نقطتا الفتح تشيران إلى نفس الملف في نفس العملية → تتشاركان نسخة DuckDB (انظر 1.3). |

الاختبار الساكن ذو الصلة: `tests/test_ml/test_p0_dataset_gate.py:186-205` يثبت أن الهاش حتمي/mtamper-proof؛ تغيير `threads` لا يمسّ المنطق الذي يختبره.

### 1.2 `migrations/p0_registry_migration.py`

| الموضع | الدور | أثر `threads` المتوقَّع ساكنياً |
|---|---|---|
| `:58-60` | يرفض صراحةً `data/training.duckdb` الحية قبل أي فتح | لا قاعدة حية في هذه المهمة، والرفض يبقى كما هو. |
| `:62` | `duckdb.connect(str(db_path), read_only=True)` | موضع الإعداد الثالث. |
| `:72-88` | `MIN/MAX/COUNT` و`LIMIT 1` للبيانات الوصفية | قيم مجمّعة لا تتأثر بالتوازي. |
| `:90-104` | إعادة إنتاج `dataset_id` وفشل صريح إن اختلف | حساب Python خالص. |
| `:128` | `content_hash(str(db_path), dataset_id)` أثناء بقاء `con` من `:62` مفتوحاً | نفس ملاحظة المشاركة في 1.1. |
| `:129` | `created_at = datetime.now(...)` | غير حتمي أصلاً، لكنه **خارج `content_hash`** ولا علاقة له بـ`threads`؛ لا يُغيّر الحكم. |
| `:134-147` | ترتيب الأعمدة من ترتيب إدراج dict ثابت | لا علاقة له بخيوط DuckDB. |

### 1.3 ملاحظة نطاق الإعداد (نتيجة ساكنة + تحقق عملي)

`SET threads=1` في DuckDB Python يضبط **النسخة (instance) المشتركة**، لا الاتصال فقط: كل الاتصالات المفتوحة على نفس ملف القاعدة داخل العملية ترى القيمة، وتستمر حتى إغلاق آخر اتصال. هذا يعني أن إضافة السطر في `dataset_gate.py:224` ستُطبَّق أيضاً على الاتصال الخارجي في `:285` أثناء `require_approved_dataset`، وعلى الاتصال في `p0_registry_migration.py:62` أثناء حساب `:128`. **لا يغيّر النتائج**، لكنه يوسّع أثر الأداء إلى بقية استعلامات تلك النسخة. لا يوجد في DuckDB 1.5.6 ضبط `threads` لكل اتصال على حدة.

### 1.4 خطر نظري: التعادل في مفتاح الترتيب

DDL الخاص بـ`training_dataset` في `scripts/build_training_dataset.py:268-284` **لا يحتوي UNIQUE/PRIMARY KEY** على `(dataset_id, timestamp)`. لذلك فإن `ORDER BY timestamp, split` قد يواجه صفوفاً متعادلة المفتاح. هذا هو الموضع الوحيد الذي كان يمكن أن يتأثر نظرياً بعدد الخيوط؛ اختُبر تحديداً في القسم 2 (حالة C والاختبار الشامل).

---

## 2. المخرج الحرفي (microbenchmark على قاعدة مُصنَّعة خارج المشروع)

### 2.1 الهوية والحتمية والزمن — `bench_threads.py`

السكربت يبني 120,000 صف بـ43 عمود `f_*` و5 أعمدة `o_*`، ويحمّل `dataset_gate.py` من ملفه بـ`-B`/`sys.dont_write_bytecode=True`، ثم يحقن `SET threads=1` عبر غلاف على `duckdb.connect` دون تعديل المصدر. المخرج كما طُبع:

```text
=== BIENTOCRAFT: microbenchmark SET threads=1 (synthetic, outside project) ===
python: 3.11.16 | duckdb: 1.5.6
db: C:\Users\rd66\AppData\Local\Temp\opencode\threads_bench\synthetic_training.duckdb | rows regular: 120000 | rows ties: 120
read_only SET threads=1: OK | threads default: 8 | after SET: 1

--- A. content_hash identity and determinism ---
regular default #1 : be3a1364e9de423db113755914b2dcb703600677fc3d99ae7d0c92b84bbe0d39
regular default #2 : be3a1364e9de423db113755914b2dcb703600677fc3d99ae7d0c92b84bbe0d39
regular threads=1 #1: be3a1364e9de423db113755914b2dcb703600677fc3d99ae7d0c92b84bbe0d39
regular threads=1 #2: be3a1364e9de423db113755914b2dcb703600677fc3d99ae7d0c92b84bbe0d39
default stable: True | threads1 stable: True | CROSS-EQUAL: True

--- B. ordered row stream (gate ORDER BY timestamp, split) ---
rows: 120000 120000 | fingerprint default: 9d2b7cfaefef1f6b558e9b5aed1888a43d3bfde5d7f050665123588522b1a906
fingerprint threads=1 : 9d2b7cfaefef1f6b558e9b5aed1888a43d3bfde5d7f050665123588522b1a906 | ORDER-EQUAL: True

--- C. tie case: duplicate (timestamp, split) keys, varying f_0 ---
tie rows: 120 120
tie content_hash default : c6651b5d99f91d73a358afa95134c8e8f5fdccde89a7d1090bdeac3f8b0cda69
tie content_hash threads=1: c6651b5d99f91d73a358afa95134c8e8f5fdccde89a7d1090bdeac3f8b0cda69
tie ORDER-EQUAL: True | tie HASH-EQUAL: True

--- D. wall clock, content_hash() end-to-end, ms (ms) ---
run 01 default  :  9767.51 ms
run 01 threads=1:  9990.06 ms
run 02 threads=1:  8667.47 ms
run 02 default  :  9235.30 ms
run 03 default  :  9529.97 ms
run 03 threads=1:  8845.88 ms
run 04 threads=1:  8631.04 ms
run 04 default  :  8515.12 ms
run 05 default  :  8566.10 ms
run 05 threads=1:  8650.23 ms
default   n=5 min=8515.12 median=9235.30 mean=9122.80 ms
threads=1 n=5 min=8631.04 median=8667.47 mean=8956.93 ms
delta median = -567.83 ms (-6.1%)

--- E. cost of the SET itself ---
SET threads=1 execute only: 146.01 us/op (1000 ops)
read_only connect + SET + close: 20.969 ms/op (100 ops)
=== END ===
```

القراءة: الهاش متطابق تماماً في الأربع عمليات (افتراضي/خيوط واحدة)، ومطابق لتوقيع تدفّق الصفوف المرتّبة. فروق الزمن (8515–9767 ms مقابل 8631–9990 ms) متداخلة؛ وسيط `threads=1` **أسرع** بـ6.1% في هذه العيّنة، أي لا توجد تكلفة زمنية قابلة للإثبات. تكلفة `SET` نفسها ~146 ميكروثانية لكل تنفيذ.

### 2.2 إجهاد التعادل — `bench_ties.py`

100,000 صف كلها بنفس `(timestamp, split)` وقيم `f_0` مختلفة؛ مقارنة بصمة التدفق المرتّب تحت 1/2/8/الافتراضي، ثم زمن الاستعلام على مستوى DuckDB:

```text
=== TIE STRESS: 100000 rows, identical (timestamp, split) ===
duckdb: 1.5.6
threads=None rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=   1 rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=None rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=   1 rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=   2 rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=   8 rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
threads=   1 rows=100000 fingerprint=a356077ec5b69f4254a0251dd92e0c09575c5d55030034896370ad169617923b
ALL-EQUAL: True
--- aggregate (ms) ---
default    min=    4.13 median=    6.65 max=   35.27 runs=[35.27, 4.13, 6.65]
threads=1  min=    3.85 median=    3.86 max=    3.91 runs=[3.91, 3.85, 3.86]
--- full ORDER BY materialize (ms) ---
default    min=  107.82 median=  113.14 max=  115.65 runs=[115.65, 113.14, 107.82]
threads=1  min=  113.48 median=  118.91 max=  128.00 runs=[128.0, 118.91, 113.48]
=== END ===
```

القراءة: حتى مع 100,000 تعادل كامل في مفتاح الفرز، بصمة الترتيب واحدة تحت كل قيم `threads`. فرق الفرز على مستوى DB (+5.8% في الوسيط: 113.14 → 118.91 ms) صغير ومقبول، ويختفي ضمن ضجيج القياس مقارنةً بزمن تجزئة Python الذي يهيمن على `content_hash`.

### 2.3 نطاق الإعداد بين الاتصالات — `bench_isolation.py`

```text
A initial: 8
B before SET: 8
A after SET threads=1: 1
B after A's SET (already open): 1
C opened while A open: 1
B after A closed: 1
C after A closed: 1
D opened after all closed: 8
```

القراءة: `SET threads=1` ينتقل إلى كل اتصال يشارك نفس ملف القاعدة في العملية (وحتى الاتصالات المفتوحة قبله)، ويبقى سارياً حتى إغلاق آخر اتصال. هذا هو الإشعار الجانبي الوحيد: التغيير المطلوب سيجعل استعلامات `require_approved_dataset` اللاحقة و`emit_inserts` تعمل بخيط واحد أيضاً. لا أثر على القيم أو الترتيب، وأثره الزمني ضمن الأرقام المعروضة أعلاه.

---

## 3. الإجابة المباشرة على الأسئلة

| السؤال | الجواب | الدليل |
|---|---|---|
| هل يتغيّر `content_hash`؟ | **لا.** نفس البصمة الـ64 hex تحت الافتراضي و`threads=1`، مع تكرارين لكل منهما. | 2.1-A، 2.1-C |
| هل يتغيّر الترتيب؟ | **لا.** بصمة تدفّق `ORDER BY timestamp, split` متطابقة؛ واختبار 100k تعادل كامل متطابق تحت 1/2/8/الافتراضي. | 2.1-B، 2.2 |
| هل التكلفة الزمنية مقبولة؟ | **نعم.** لا انحدار مُقاس: وسيط `content_hash` أقل بـ6.1% (ضمن الضجيج)، وفرز DB +5.8% كحد أقصى، و`SET` نفسه ~146 µs. | 2.1-D/E، 2.2 |

## 4. الحكم والقيود

**الحكم: آمن.** إضافة `SET threads=1` بعد `duckdb.connect(..., read_only=True)` في `dataset_gate.py:224,285` و`p0_registry_migration.py:62` لا تُغيّر `content_hash` ولا الترتيب، ولا تُضيف تكلفة زمنية ذات دلالة على هذه البيئة.

**قيود يجب أن يعرفها حَكَم:**
1. القياس على بيانات مُصنَّعة (120k صف + 100k تعادل) وليس على قاعدة الإنتاج؛ لم تُفتح أي قاعدة حية. الاستنتاج ساري لترتيب/هاش DuckDB 1.5.6 على Windows؛ النظريّة SQL لا تضمن ترتيب الصفوف المتعادلة، لكن السلوك العملي هنا ثابت تحت كل قيم `threads` المختبرة.
2. الإعداد مشترك بين الاتصالات (2.3)؛ إن كان الهدف «اتصال واحد فقط» فلا يمكن تحقيقه بهذه الصيغة في DuckDB 1.5.6.
3. `\n` يُضاف لكل صف في `content_hash`؛ أي تغيير لاحق في هذا التنسيق أو في قائمة الأعمدة يغيّر الهاش بغض النظر عن `threads` (خارج نطاق هذا الفحص).
4. لم يُشغَّل pytest، ولم تُجرَّب الأداة على نسخة حقيقية؛ التوصية العملية عند التنفيذ: إعادة `test_content_hash_deterministic_and_tamper_proof` على نسخة معزولة للتأكيد النهائي.
