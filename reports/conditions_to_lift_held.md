# وثيقة موحّدة لشروط رفع الحواجز المتبقية — للعَرْض على الحَكَم فقط

> **الصفة:** تجميع إرشادي لشروط واردة في مصادرها. **لا حكم جديد، لا توقيع، لا موافقة خطية، لا إذن تنفيذ، لا لمس قاعدة حية.**
> **جذور المسارات:** مسارات المشروع نسبية من `D:/Nexus-Trading-System-MT5_CLEAN/`. ملفات المجلس المذكورة أدناه نسبية من `C:/Users/rd66/AppData/Local/Temp/opencode/nexus_council/` ويُشار إليها بالبادئة `nexus_council/`.
> **القاعدة الحاكمة المُستشهد بها لا المُستحدثة:** الرفع مشروط بالدليل القابل لإعادة التشغيل والموافقة الخطية المحدِّدة (الملف/السطر/الأمر) (`nexus_council/reports/hakam_session_open.md:51-52`)؛ أي ادعاء جديد بعد اكتمال النصاب يُعيد البند إلى `HELD` (`nexus_council/reports/hakam_session_open.md:55`)؛ والردّ الكتابي بالحقول الثلاثة شرط سابق لأي خطوة (`nexus_council/reports/hakam_session_open.md:57`).
> **تنسيق كل حاجز:** الشرط المحدد → المالك → الدليل المطلوب (`command` أو `path:line`) → ما يُمنع قبل الرفع.

---

## 0) جدول مختصر

| # | الحاجز | الشرط المحدد | المالك | الدليل المطلوب | يُمنع قبل الرفع |
|---:|---|---|---|---|---|
| 1 | H10 (N3/N4) | `read_only=True` لكل قارئ + `SET threads=1` لكل اتصال؛ N3 مُعاد توليده من الحالة بعد قَلَم و`apply --check` جديد؛ N4 باستثناء خطي منفصل | نَقّاش/تحضير الرقع + ساعي (الجرد) + الحَكَم (استثناء N4) | `reports/h10_connection_inventory.md:10-19,27-46,60-64`؛ `nexus_council/notes/patch_prep_to_hakam.md:9,16,27` | تطبيق N3/N4، أو اعتبار N1 يُغلق H10، أو إضافة `SET threads=1` إلى رقعة عقد 40 المنفذة |
| 2 | `superseded_by` | رقعة بوابة ترفض `superseded_by IS NOT NULL` في النافذة `:323-328` قبل `_authorize` عند `:506`، ثم اختبار أخضر بموافقةخطية منفصلة وأربعة تواقيع | مهندس البوابة (نَقّاش) + مِحْك (الاختبار) + الحَكَم (الإذن) | `services/nexus_ml/dataset_gate.py:323-328,506`؛ `migrations/p0_dataset_registry.sql:46,49-61`؛ `nexus_council/notes/superseded_to_hakam.md:20-32` | إضافة الاختبار RED دائماً، تعديل التوقّع، اعتماد dataset أو تدريب، توقيع أو رقعة بلا حكم منفصل |
| 3 | تسريب المسار الحيّ | طوابع `actual_first_seen_at_utc` و`revised_previous_first_seen_at_utc` من المصدر في سجل append-only + تطبيق PIT في الباني الحيّ + جرد مستهلكي `eco_feats` | حاجِز + مستشار دلالات القيم + مهندس ميزات/ economic_store + الحَكَم | `notes/hajiz_to_hakam.md:9-24`؛ `services/nexus_features/main.py:363-367,414-419,522-523`؛ `services/nexus_data/economic_store.py:21-41,144-162,197-205` | منح شهادة «خالٍ من التسريب»، أو اعتماد/تدريب، أو إدخال `eco_*` في `X`، أو الاستناد إلى إثبات 11/11 المُصنَّع |
| 4 | إثبات محتوى `ds_d6e2...` | مخرج فحص `read_only=True` **و** `SET threads=1` على نسخة معزولة يُثبت: `content_hash` مُعاد حساب + 43 عمود `f_*` + حدود الـsplits + صفر صفوف non-finite، مع ردّ كتابي على السؤالين 1 و3 | مِداد/قَلَم لإنتاج المخرج ← مُشَكِّك لقبول الدليل | `nexus_council/notes/mushakkik_to_hakam.md:28,41-47`؛ `scripts/verify_dataset.py:5-16`؛ `nexus_council/reports/mizan_round2_review.md:11` | أي توقيع أو اعتماد `approved_by/at` أو تدريب قبل إيداع المخرج؛ واستنتاج المحتوى من الهوية وحدها |
| 5 | الردود على R2-1..R2-5 | ردّ كتابي لكل اعتراض بالحقول الثلاثة (اعتراض / ردّ / أثر على القرار) مع `path:line` أو أمر قابل لإعادة التشغيل — بما يشمل الاعتراضات الخمسة الجديدة | الحَكَم للردّ؛ مُشَكِّك للإقرار؛ أصحاب البنود للإصلاح | `nexus_council/reports/hakam_verdict_round2_signoff.md:5-13`؛ `nexus_council/reports/mushakkik_signoff.md:16,26`؛ `nexus_council/reports/hakam_adversary_round3_response.md:11-19` | اعتبار الردود القديمة تغطي الجولة 3؛ تطبيق رقعة قبل الردّ؛ استخدام `6 passed` كدليل رقعة؛ تعديل توقّعات الاختبار إلى الأخضر |
| 6 | التواقيع الأربعة | أربعة مقاعد لكل بند: الحَكَم + رئيس المجموعة + المستشار المختص + مراجع مستقل، بنص صريح ومحصور، وبلا إنابة؛ ونصاب **جديد** للبند 1 بعد إعادته إلى `HELD` | الحَكَم، ساعي، قَلَم/نَقّاش، مِيزان/مُشَكِّك (حسب البند) | `nexus_council/reports/signatures_ledger.md:9-29,38-40`؛ `nexus_council/reports/hakam_session_open.md:47-50`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:47-55` | اعتبار العدّ 4/4 إذناً بالتنفيذ؛ التوقيع عن الغير؛ مبادلة المقاعد؛ كلمة «تم الاتفاق» |

---

## 1) H10 — N3 / N4

- **الشرط المحدد:** قاعدة الاتصال: كل اتصال DuckDB بـ`read_only=True` **و** `SET threads=1`؛ أي استثناء كاتب مؤقت (`tmp_path`) خارج المشروع يجب أن يُوثَّق ويُمنح خطياً (`nexus_council/reports/hakam_session_open.md:53`؛ `nexus_council/reports/hakam_verdict_round2.md:92`). N3 يُعاد توليده من `migrations/p0_registry_migration.py` **بعد** رقعة قَلَم ويُعاد له `git apply --check`؛ N4 يحتاج موافقة خطية منفصلة على تحويل `_connect` في الاختبار إلى كاتب tmp. إلى أن يُغلقا يبقى H10 `HELD` ويمنع التوقيع النهائي (`nexus_council/reports/hakam_verdict_round2.md:27,42-43`). يُضاف إليه جرد حرفي لكل `duckdb.connect` في السلسلة بعد قَلَم مع وسمي `read_only`/`SET threads` أو سجل استثناءات موقّع (`nexus_council/notes/hakam_adversary_round3_to_group_head.md:51`).
- **المالك:** نَقّاش / تحضير الرقع (توليد N3)، ساعي (جرد السلسلة بعد قَلَم)، الحَكَم (الاستثناء الخطي لـN4)، وقَلَم بالنسبة للاتصالات التي تُدخلها رقعته (`:101,116` من `qalam_migration.patch` كما أُحيل في `nexus_council/reports/hakam_adversary_round3_response.md:17,39`).
- **الدليل المطلوب:**
  - `reports/h10_connection_inventory.md:10-19` — 20 موضع `duckdb.connect`، 12 حيّة + 8 أرشيفية، **صفر** `SET threads=1`، ومخالفة `read_only` في `tests/test_data/test_uq_ohlcv_bar.py:53`.
  - `rg -n "duckdb\.connect|SET threads=1|read_only=True" services migrations tests` — أمر جرد ساكن مذكور كمنهج في `reports/h10_connection_inventory.md:3-4,73`.
  - `nexus_council/notes/patch_prep_to_hakam.md:9,16,27` — `patches/n3_registry_threads.patch` (SHA `4181B6C9…9898C`) و`EXITCODE=0`؛ N4 «مرفوض وغير مماسّ».
  - `git -C <sandbox-بعد-قَلَم> apply --check --verbose patches/n3_registry_threads.patch` — إعادة الفحص المطلوبة في `nexus_council/reports/hakam_verdict_round2.md:43` و`nexus_council/reports/round2_execution_checklist.md:25,27`.
  - `services/nexus_ml/dataset_gate.py:224,285`؛ `migrations/p0_registry_migration.py:62`؛ `tests/test_ml/test_p0_dataset_gate.py:63` — مواضع E9 (`nexus_council/reports/hakam_verdict_round2.md:40`).
- **يُمنع قبل الرفع:** تطبيق N3 كما كانت (سياق غير مطابق) أو N4 بلا إعفاء؛ اعتبار N1 (الأسطر 4–30) مُغلقاً لـH10؛ إدراج `SET threads=1` في رقعة عقد 40 المنفذة؛ أي اتصال بقاعدة حية أو تشغيل اختبار دائم (`nexus_council/reports/hakam_verdict_round2.md:42,91`؛ `nexus_council/reports/composite_round2_check.md:298`).

## 2) `superseded_by`

- **الشرط المحدد:** رقعة بوابة مستقلة ترفض `superseded_by IS NOT NULL` في النافذة بين فحص الاعتماد اليدوي (`dataset_gate.py:323-328`) وفحص `symbol`، قبل أي `_authorize` عند `:506`؛ ثم اختبار أخضر بموافقة خطية منفصلة، ثم التواقيع الأربعة (`nexus_council/reports/hakam_verdict_round2.md:29,56`؛ `nexus_council/notes/superseded_to_hakam.md:31`). لا يُصلَح احمرار الاختبار بتعديل التوقّع (يعيد إنتاج R2-1) (`nexus_council/reports/hakam_verdict_round2_signoff.md:10`).
- **المالك:** مهندس البوابة (نَقّاش) لإضافة الفحص؛ مِحْك للاختبار؛ الحَكَم للموافقة الخطية وإdrivers النصاب؛ لا توقيع حالياً على البند (`nexus_council/reports/hakam_verdict_round2.md:29`).
- **الدليل المطلوب:**
  - `rg -n "superseded_by" services/nexus_ml/dataset_gate.py` — لا نتائج حالياً؛ موضع الشرط المفقود موثّق في `nexus_council/notes/superseded_to_hakam.md:24`.
  - `nexus_council/notes/superseded_to_hakam.md:10-20` — RED فعلي على نسخة sandbox بـ`read_only=True` و`SET threads=1`، بـ`DID NOT RAISE DatasetIdentityError` / `EXITCODE=1`؛ السجلات `temp/superseded_probe/probe_out.txt` و`probe_exit.txt`.
  - `migrations/p0_dataset_registry.sql:46,49-61` — الحقل موجود، لكن القيد `:59-61` يلزمه فقط عند `dataset_status='superseded'`؛ أي صف `approved` + `superseded_by` قانوني ويحتاج فحصاً صريحاً (`nexus_council/notes/superseded_to_hakam.md:25`).
  - `services/nexus_ml/dataset_gate.py:323-328,506`؛ `nexus_council/reports/hakam_verdict_round2_signoff.md:10,73` (البند 4 `HELD`، `mihk_tests.patch` `REJECT` كاختبار دائم).
- **يُمنع قبل الرفع:** إضافة `test_approved_but_superseded_dataset_is_rejected` إلى `tests/test_ml/test_p0_dataset_gate.py`؛ تعديل التوقّع؛ أي `approved_by/at` أو تدريب أو رقعة بلا موافقة منفصلة (`nexus_council/reports/hakam_verdict_round2.md:55`؛ `nexus_council/reports/hakam_verdict_round2_signoff.md:10`).

## 3) تسريب المسار الحيّ (`eco_*` / Actual)

- **الشرط المحدد:** إتاحة `actual_first_seen_at_utc` و`revised_previous_first_seen_at_utc` من المصدر في سجل append-only، وتطبيق point-in-time في باني المسار الحيّ كما في الباك تست، وجرد مستهلكي `eco_feats` قبل لمس المسار الحيّ؛ وأي إثبات لاحق بـ`read_only=True` و`SET threads=1` على نسخة معزولة (أو دليل ساكن موقّع بـ`path:line` إن تعذّر) (`nexus_council/reports/hakam_verdict_round2.md:30,62`؛ `nexus_council/reports/hakam_verdict_round2_signoff.md:13`). يُضاف إليه شرط القاعدة الدلالية: R0–R6 مع سجل `observed_at_utc` وعقد مزوّد يثبت رتيبية `change_id` وخريطة البلد ومعنى التغيير وأمر قراءة-only على لقطة مُثبَّتة الهاش (`notes/actual_conflict_to_hakam.md:33-37` في `nexus_council/`).
- **المالك:** حاجِز (تحليل التسريب)، مستشار دلالات القيم، مهندس `nexus_features` / `economic_store`، والحَكَم للإذن الخطي.
- **الدليل المطلوب:**
  - `nexus_council/notes/hajiz_to_hakam.md:9-24` — المسار الحيّ لا يجلب `fetched_at_utc`، `eco_feats` تُضاف لقاموس الميزات الحيّ، و`revised_previous` محذوف من DuckDB؛ التوصية: لا شهادة خلوّ من التسريب.
  - `services/nexus_features/main.py:363-367,414-419,522-523`؛ `services/nexus_data/economic_store.py:21-41,144-162,197-205`؛ `services/nexus_economic/__init__.py:132`؛ `services/nexus_backtest/features.py:109-116` (الباك تست وحده يمرّ عبر `events_available_at`).
  - `rg -n "eco_feats|first_seen|fetched_at_utc|events_available_at" services/nexus_features services/nexus_data services/nexus_economic` — أمر جرد ساكن للمستهلكين.
  - `nexus_council/reports/hajiz_leakage.md:110-113,126-127,137-140`؛ `reports/post_contract40_path_audit.md:74-89` — الاستثناء `scripts/shadow_evaluate.py:31-47` هو مسار قراءة تقييمي، وليس تدريباً، لكنه يحتاج قراراً موثّقاً بشأن «أحدث Dataset».
- **يُمنع قبل الرفع:** منح شهادة «خالٍ من التسريب»؛ أي اعتماد dataset أو تدريب؛ إدخال `eco_*` في `X`؛ إزالة التحفّظ على `scripts/shadow_evaluate.py:35-37` بلا قرار؛ الاستناد إلى إثبات 11/11 المُصنَّع كدليل إنتاج (`nexus_council/reports/hakam_verdict_round2.md:30,60`).

## 4) إثبات محتوى `ds_d6e2b85575af7f37a90bf22e`

- **الشرط المحدد:** يُودَع مخرج فحص بـ`read_only=True` **و** `SET threads=1` على `data/training.duckdb` (نسخة معزولة عند الإثبات) يُثبت **المحتوى** لا الهوية فقط: `content_hash` مُعاد حساب مستقلاً ومطابق للمخزَّن، 43 عمود `f_*` فعلياً، حدود كل split وعدد صفوفه، وصفر صفوف non-finite؛ ويُرَدّ فيه كتابةً على السؤالين 1 و3 قبل أي توقيع (`nexus_council/notes/mushakkik_to_hakam.md:28`؛ `nexus_council/notes/mushakkik_to_miwal.md:3`). العدد المتوقّع 99,762 (`scripts/verify_dataset.py:15`)؛ البصمة Different-for-same-bounds مسجّلة في `nexus_council/notes/midad_to_sa'i.md:13`، فلا يُوحَّد بين `ds_2873…` و`ds_d6e2…`.
- **المالك:** مِداد/قَلَم لإنتاج مخرج الفحص؛ مُشَكِّك لقبول الدليل ورفع شرطه؛ الحَكَم لتسجيل الإيداع؛ لا يُعتمد Dataset قبل اكتمال ذلك.
- **الدليل المطلوب:**
  - `nexus_council/notes/mushakkik_to_hakam.md:28,41-47` — نصّ الشرط وجدول «هل يحلّه mizan_07؟» (السؤال 3 = سلامة المحتوى: **لا**).
  - `scripts/verify_dataset.py:5-16` — السكربت الحالي (`duckdb.connect("data/training.duckdb", read_only=True)`، المعرّف عند `:10`، شرط 99,762 عند `:15`)؛ **تنبيه:** لا يضع `SET threads=1` ويستهدف المسار الحيّ، فلا يكفي وحده كدليل مُطابق للشرط.
  - `nexus_council/reports/mizan_round2_review.md:11` — 43 عموداً مادياً؛ `services/nexus_ml/dataset_gate.py:220-230,284,379-384,395-397` — قاعدة حساب البصمة وفحص الأعمدة؛ `nexus_council/notes/pit_schema_to_hakam.md` و`reports/pit_schema_design.md` — مخطط الإتاحة المرجعي.
  - `nexus_council/notes/miwal_to_hakam.md:9` — تحقّق عملي: `GATE_PROBE cfg40: REJECT field=dataset_feature_names`؛ لا يُترجم إلى اعتماد.
- **يُمنع قبل الرفع:** أي توقيع على بند يعتمد هذا المعرّف؛ ضبط `approved_by/at`؛ تدريب/`fit`؛ استنتاج سلامة المحتوى من تطابق الهاش أو من اختبارات مُصنَّعة وحدها (`nexus_council/reports/hakam_session_open.md:50`؛ `nexus_council/reports/hakam_verdict_round2_signoff.md:74`).

## 5) الردود على R2-1..R2-5

- **الشرط المحدد:** ردّ كتابي لكل اعتراض بالحقول الثلاثة (`اعتراض / الرد / أثر على القرار`) مع `path:line` أو أمر قابل لإعادة التشغيل (`nexus_council/reports/hakam_session_open.md:57`؛ `attendance/compliance.md:43` في `nexus_council/`). هذا يشمل **مجموعتين**: الأصلية في `nexus_council/reports/hakam_verdict_round2_signoff.md:7-13`، والخمسة الجديدة في `nexus_council/reports/hakam_adversary_round3_response.md:11-19`؛ والأخيرة «ردّ كتابي لا توقيع تنفيذي جديد» (`:4,32`).
- **المالك:** الحَكَم (الردّ)، مُشَكِّك (الإقرار بالاستلام: `nexus_council/reports/mushakkik_signoff.md:16,26`)، وأصحاب البنود للإصلاح المطلوب؛ ساعي أحال الاعتراضات الجديدة دون إذن (`nexus_council/notes/group_head_to_hakam.md:29-39`).
- **الدليل المطلوب (لكل اعتراض):**

| # | الشرط المتبقي | المالك | الدليل (`path:line` / command) | يُمنع قبل الرفع |
|---|---|---|---|---|
| R2-1 (أصلي) | شطب `6 passed` من سند أي رقعة؛ إصلاح خلل 21 UTC/تعاريف الجلسات أو إعفاء موقّع، ثم تشغيل بالتوقّعات الأصلية | قَلَم/صاحب `shared/sessions.py` + الحَكَم | `nexus_council/reports/hakam_verdict_round2_signoff.md:9`؛ `reports/r2_1_expectation_probe.md:112-127`؛ `logs/r2_1_expectation_probe_pytest.txt` (`2 failed, 4 passed`, `EXITCODE=1`) | استخدام الأخضر كدليل رقعة؛ تعديل التوقّعات؛ رفع حجز F1/F2 |
| R2-2 (أصلي) | مخرج تشغيل للاختبارات الخمسة + `EXITCODE` بعد إصلاح `dataset_gate.py:311-328`، ونتيجة اختبار سياقين فعلي (`to_thread`) | مِحْك + مهندس البوابة | `nexus_council/reports/hakam_verdict_round2_signoff.md:10`؛ `nexus_council/notes/superseded_to_hakam.md:10-20` | إضافة RED دائم، `ast.parse` كبديل تشغيل، اعتماد `round2_minimal.patch` |
| R2-3 (أصلي) | اختبار تعديل `X` في المكان يُرفض (أو هاش بايتات)، إعادة الـ15 اختباراً، وسجل نطاق يُدرج `rl_lifecycle.train` و`_AUTH_TOKEN` تحت «غير مغطّى» | سَدّ + مُشَكِّك | `nexus_council/reports/hakam_verdict_round2_signoff.md:11`؛ `nexus_council/reports/r2_3_inplace_probe.md` (`SHARES_MEMORY_AFTER_INPLACE=True`, `GUARD_AFTER_INPLACE=RETURNED`) | رقعة `sadd_01/02` أو توقيع عليها قبل الحكم المنفصل |
| R2-4 (أصلي) | سطح استعلام حالة بـ`path:line` + حالة `TestClient` تُظهر الفشل للعميل؛ وإلا يُصنَّف «تحسين تسجيل» لا إصلاح بوابة | مهندسا `main.py`/`traders_api.py` + الحَكَم | `nexus_council/reports/hakam_verdict_round2_signoff.md:12`؛ `reports/r2_4_status_probe.md:15-16,26-44,63-88`؛ `reports/training_status_design.md` (مسودة بلا تنفيذ) | تعديل `main.py`/`routers/ml.py` بلا حكم منفصل؛ اعتبار إعادة الرمي بعد الـ200 إصلاح بوابة؛ إلغاء الفحص المتزامن `:316-320`/`:513-519` |
| R2-5 (أصلي) | طوابع الإتاحة من المصدر في append-only + تطبيقها في المسار الحيّ + جرد مستهلكي `eco_feats` | حاجِز + مستشار دلالات القيم | `nexus_council/reports/hakam_verdict_round2_signoff.md:13`؛ `nexus_council/notes/hajiz_to_hakam.md:9-24` | رفع الحجز أو اعتماد/تدريب قبل الإصلاح؛ الاكتفاء بـ`denylist` بالاسم |
| R2-1 (جديد) | مساواة صارمة `set(fcols) == set(build_names)` في `qalam_migration.patch:89-92`، قرار موقّع يحدّد قاعدة إعادة حساب `content_hash` مع `path:line` للطرفين، ومخرج تشغيل لنسختين مختلفتي `f_*`، ثم 15 اختباراً و6/6 CFG40 | قَلَم + الحَكَم | `nexus_council/reports/hakam_adversary_round3_response.md:15,25`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:37,49` | اعتبار ردّ R2-1 الأصلي كافياً؛ تنفيذ رقعة قَلَم؛ نصاب قديم |
| R2-2 (جديد) | إبطال مرئي عبر نسخ السياق، واستخدام لمرة واحدة/ربط المستهلك، مع اختبار `to_thread` + إلغاء الأم + رفض العامل و`EXITCODE` | سَدّ + مهندسا الخدمة | `nexus_council/reports/hakam_adversary_round3_response.md:16`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:38,52` | تخفيف `np.shares_memory`؛ رقعة سَدّ قبل حكم منفصل |
| R2-3 (جديد) | جرد كل `duckdb.connect` بعد قَلَم مع الوسمين أو سجل استثناءات؛ إعادة `git apply --check` على الحالة الناتجة | ساعي + نَقّاش/قَلَم | `nexus_council/reports/hakam_adversary_round3_response.md:17`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:39,51` | اعتبار N1 مُغلقاً لـH10؛ تطبيق أي رقعة قبل الجرد |
| R2-4 (جديد) | قرار موقّع بإثبات منشأ محدّد + اختبار أخضر لـ`fit(ohlcv, features=<مشتقة>)`， أو إعلان تعطيل `features=` مع جرد المستدعين، وإعادة 15 و6/6 | سَدّ + الحَكَم | `nexus_council/reports/hakam_adversary_round3_response.md:18`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:40,53`؛ `services/nexus_ml/models/hmm_regime.py:101-112,153-157` | تخفيف الحارس؛ رقعة `sadd_02`؛ اعتبار المسار المشتق مغطّى باختبار حالي |
| R2-5 (جديد) | تطبيق الرقع على شجرة temp واحدة ونقل دفعة واحدة؛ إبطال مركزي يجعل `get_authorized_bundle()` يُعيد `None` عند أي فشل؛ اختبار حقن فشل بعد كل خطوة مع `EXITCODE` | ساعي + مهندس البوابة | `nexus_council/reports/hakam_adversary_round3_response.md:19`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:41,54`؛ `services/nexus_ml/dataset_gate.py:112-113,506` | التدرّج ملف/اختباراً على أجزاء؛ حالة مختلطة؛ رقعة قبل رفع الحجز |

> **تنبيه مصدرى مسجَّل:** ملف `reports/r2_4_status_probe.md` موجود الآن في مساحة المشروع (`reports/r2_4_status_probe.md:1-96`)، بينما سُجّل غيابه تحت مجلد المجلس وقت كتابة الحكم (`nexus_council/reports/hakam_verdict_round2_signoff.md:12`). لا يُترجم هذا التنبيه إلى حكم جديد.

## 6) التواقيع الأربعة

- **الشرط المحدد:** أربعة مقاعد لكل بند مُجاز: **الحَكَم + رئيس المجموعة + المستشار المختص + مراجع مستقل** (`nexus_council/reports/hakam_session_open.md:47`)، بنص توقيع صريح من صاحبه (`nexus_council/reports/hakam_verdict_round2_signoff.md:33-64`)، مع إفصاح الاستقلال ومنع الإنابة/المبادلة (`:48,50`). وبعد الادعاءات الجديدة، البند 1 عاد إلى `HELD` ويحتاج **نصاباً رباعياً جديداً** (`nexus_council/reports/hakam_session_open.md:55`؛ `nexus_council/reports/signatures_ledger.md:18`)؛ واكتمال العدّ لا يُنشئ إذناً بتنفيذ (`nexus_council/notes/hakam_adversary_round3_to_group_head.md:10,29`).
- **المالك (المقاعد بالاسم):**

| البند | الحَكَم | رئيس المجموعة | المستشار المختص | المراجع المستقل | الحالة المرصودة |
|---|---|---|---|---|---|
| 1 — `qalam_migration.patch` | `nexus_council/reports/hakam_round2.md:10` | `nexus_council/reports/group_head_signoff.md:23` | قَلَم — `nexus_council/reports/qalam_signoff.md:3` | مِيزان — `nexus_council/reports/mizan_signoff.md:9` | 4/4 عددياً، لكن `HELD` مجدداً بـR2-1 الجديد (`signatures_ledger.md:18`) |
| 2 / N1 — `naqqash_gate.patch:4-30` | `nexus_council/reports/hakam_round2.md:10` | `nexus_council/reports/group_head_signoff.md:23` | نَقّاش — `nexus_council/reports/naqqash_signoff.md:3,6,39` | مُشَكِّك — `nexus_council/reports/mushakkik_signoff.md:38-45` | 4/4 عددياً؛ بلا إذن تنفيذ (`signatures_ledger.md:29`) |
| 3 — `sadd_01/02` | `nexus_council/reports/hakam_round2.md:10,15` (على `HELD`) | غائب (`group_head_signoff.md:25`) | سَدّ غائب (`signatures_ledger.md:39`) | مِيزان غائب (`mizan_signoff.md:28,35`) | `HELD` بلا رقعة؛ لا يُطلب نصاب (`signatures_ledger.md:38-40`) |

- **الدليل المطلوب:** `nexus_council/reports/signatures_ledger.md:9-40`؛ `nexus_council/reports/hakam_verdict_round2_verification.md:7-19` (تنبي `:17` إلى أن جدول §3 في `hakam_verdict_round2_signoff.md:41-53` كُتب قبل التواقيع، فلا يُقرأ كنفي لها)؛ `nexus_council/reports/hakam_session_open.md:47-57`؛ `nexus_council/reports/round2_execution_checklist.md:3-4`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:47-55`.
- **يُمنع قبل الرفع:** التوقيع عن الغير أو مبادلة المقاعد؛ اعتبار 4/4 إذناً؛ الرقع على غير النطاق الحرفي (N3/N4، `round2_minimal.patch`، رقعا سَدّ، `wasl_services.patch`، `mihk_tests.patch`)؛ موافقة `approved_by/at` أو قاعدة حية أو `train/fit` أو خدمة أو git modifying؛ كلمة «تم الاتفاق» (`nexus_council/reports/hakam_session_open.md:50,63`).

---

## 7) حواجز مرتبطة لا تُرفع بحجة ما سبق (مرصودة من مصادرها)

| البند | الحالة المرصودة | السند |
|---|---|---|
| 3 — `sadd_01/02` | `HELD` بلا رقعة؛ الرقعتان «لا رقعة»؛ `wasl_services.patch` `REJECT` كما قُدِّمت | `nexus_council/reports/hakam_verdict_round2_signoff.md:11,72`؛ `nexus_council/reports/mizan_signoff.md:28-31` |
| `mihk_tests.patch` / `round2_minimal.patch` |الأول `REJECT` كاختبار دائم؛ الثاني غير معتمد أصلاً | `nexus_council/reports/hakam_verdict_round2_signoff.md:10,26-28`؛ `nexus_council/reports/hakam_verdict_round2.md:26-29` |
| بند الجلسات F1/F2 | `HELD` مستقل؛ `2 failed, 4 passed` / `EXITCODE=1` قائم | `nexus_council/reports/hakam_verdict_round2_signoff.md:9,73`؛ `reports/r2_1_expectation_probe.md:112-127` |
| سلامة الترحيل | `CONDITIONAL`: `samefile` مقابل `nexus.duckdb` FAIL جزئي، INSERT بلا معاملة، `:memory:` بلا `SET threads=1` | `nexus_council/notes/migration_safety_to_hakam.md:3,17-22`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:27,50` |
| الفحص المركّب | أربعة `git apply --check` بـ`exit 0` بالترتيب المعلن، لكنه **لا يُغلق أي حاجز** | `nexus_council/reports/composite_round2_check.md:296-298` |
| إعادة الاختبارات | 15 اختباراً و6/6 CFG40 بعد التطبيق لم تُجرَّ؛ أي فشل ⇒ تراجع من النسخة الاحتياطية | `nexus_council/reports/round2_execution_checklist.md:21-31`؛ `nexus_council/reports/hakam_verdict_round2.md:90` |

## 8) حدود هذه الوثيقة

هذه الوثيقة تجمع شروطاً منسوبة إلى مصادرها فقط. لم تُجرِّب رقعة، ولم تُفتح قاعدة حية، ولم تُشغَّل خدمة أو اختبار، ولم يُضف `approved_by/at`، ولم يُوقَّع أحد، ولم يُصدر حكم جديد. تُسليم هذه الوثيقة وملاحظة الإرسال `notes/held_conditions_to_hakam.md` إلى الحَكَم للعلم؛ أي رفع حجز أو إذن تنفيذ يبقى مختصاً به وحده وفق `nexus_council/reports/hakam_session_open.md:52`.
