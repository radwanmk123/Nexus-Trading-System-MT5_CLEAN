# إلى الحَكَم — شروط رفع الحواجز المتبقية (إرسال وثيقة فقط)

- التاريخ: 2026-11-28.
- الوثيقة الكاملة: `reports/conditions_to_lift_held.md` — تجمع لكل حاجز: **الشرط المحدد / المالك / الدليل المطلوب (`command` أو `path:line`) / ما يُمنع قبل الرفع**.
- **الصفة:** تجميع إرشادي من مصادرها. **لا حكم جديد، لا توقيع، لا موافقة خطية، لا إذن تنفيذ.** لم تُشغَّل رقعة، ولا قاعدة حية، ولا خدمة/API/تدريب/اختبار، ولم يُمسَّ سطر مصدر أو إعداد أو بيانات.

## الخلاصة المرسَلة

| الحاجز | خلاصة الشرط | المالك | أهم سند |
|---|---|---|---|
| H10 (N3/N4) | `read_only=True` + `SET threads=1` لكل اتصال؛ N3 مُعاد توليده بعد قَلَم مع `apply --check` جديد؛ N4 باستثناء خطي منفصل | نَقّاش/تحضير الرقع + ساعي + الحَكَم | `reports/h10_connection_inventory.md:10-19,27-46`؛ `nexus_council/notes/patch_prep_to_hakam.md:9,16,27` |
| `superseded_by` | رفض الحقل في `dataset_gate.py:323-328` قبل `_authorize:506`، ثم اختبار أخضر موافَق عليه ونصاب رباعي | مهندس البوابة + مِحْك + الحَكَم | `nexus_council/notes/superseded_to_hakam.md:20-32`؛ `migrations/p0_dataset_registry.sql:46,59-61` |
| تسريب المسار الحيّ | طوابع `actual_first_seen_at_utc` / `revised_previous_first_seen_at_utc` من المصدر + PIT في الباني الحيّ + جرد `eco_feats` | حاجِز + مستشار دلالات القيم + مهندس الميزات | `nexus_council/notes/hajiz_to_hakam.md:9-24`؛ `services/nexus_features/main.py:414-419,522-523` |
| إثبات `ds_d6e2...` | مخرج `read_only=True` + `SET threads=1` على نسخة معزولة: `content_hash` مُعاد حساب + 43 `f_*` + حدود splits + صفر non-finite، وردّ كتابي على السؤالين 1 و3 | مِداد/قَلَم ← مُشَكِّك | `nexus_council/notes/mushakkik_to_hakam.md:28,41-47`؛ `scripts/verify_dataset.py:5-16` |
| R2-1..R2-5 | ردّ كتابي بالحقول الثلاثة لكل اعتراض — الأصلية والخمسة الجديدة؛ الردّ الجديد ليس توقيعاً تنفيذياً | الحَكَم + مُشَكِّك + أصحاب البنود | `nexus_council/reports/hakam_verdict_round2_signoff.md:5-13`؛ `nexus_council/reports/hakam_adversary_round3_response.md:11-19,31-32` |
| التواقيع الأربعة | أربعة مقاعد بالاسم لكل بند بلا إنابة؛ البند 1 عاد `HELD` فيحتاج نصاباً جديداً؛ العدّ 4/4 لا يُترجم إلى إذن | الحَكَم، ساعي، قَلَم/نَقّاش، مِيزان/مُشَكِّك | `nexus_council/reports/signatures_ledger.md:9-40`؛ `nexus_council/notes/hakam_adversary_round3_to_group_head.md:47-55` |

## نقاط تحتاج انتباهك عند القراءة

1. `nexus_council/reports/hakam_verdict_round2_verification.md:17` يسجّل تعارضاً بين جدول §3 في `hakam_verdict_round2_signoff.md:41-53` (كُتب قبل التواقيع) وملفات التواقيع الفعلية؛ الوثيقة تنقل التعارض كما هو دون تعديل أي ملف.
2. `nexus_council/reports/hakam_adversary_round3_response.md:25` نقل البند 1 إلى `HELD` بـR2-1 الجديد؛ و`notes/group_head_to_hakam.md` في `nexus_council/` أحال خمسة اعتراضات جديدة دون إذن.
3. R2-4 في الوثيقة مصنَّف كما ورد: **تحسين تسجيل فقط — لا إصلاح بوابة** (`reports/r2_4_status_probe.md:69`)؛ سطح الحالة المقترح في `reports/training_status_design.md` يبقى مسودة بلا تنفيذ.
4. `reports/post_contract40_path_audit.md:74-89` يسجّل استثناء `scripts/shadow_evaluate.py:31-47`: قراءة تقييمية بلا تدريب، لكنه يحتاج قراراً موثّقاً بشأن «أحدث Dataset».
5. لا يُفهم من هذه الوثيقة أن رفع حاجز واحد يرفع الباقي: البنود 3/4/5 وF1/F2 وN3/N4 تبقى `HELD` وفق مصادرها (`nexus_council/reports/hakam_verdict_round2_signoff.md:71-74`)، والفحص المركّب لا يُغلق حاجزاً (`nexus_council/reports/composite_round2_check.md:298`).

## ما كُتب في هذه المهمة

- `reports/conditions_to_lift_held.md`
- `notes/held_conditions_to_hakam.md` (هذا الملف)

لا شيء آخر. لا توقيع باسم أي مقعد، ولا كلمة «تم الاتفاق».
