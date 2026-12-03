-- ============================================================
-- P0 — dataset_registry DDL. أرشيف فقط، لم يُنفَّذ على أي قاعدة حية.
-- 32 حقلاً بالضبط. لا DDL آخر، ولا تعديل على training_dataset.
-- ============================================================

CREATE TABLE IF NOT EXISTS dataset_registry (
    -- A. هوية البناء (1-13)
    dataset_id                     VARCHAR      NOT NULL PRIMARY KEY,  -- 1
    schema_version                 INTEGER      NOT NULL,              -- 2
    symbol                         VARCHAR      NOT NULL,              -- 3
    timeframe                      VARCHAR      NOT NULL,              -- 4
    data_source                    VARCHAR      NOT NULL,              -- 5
    dataset_feature_names_json     VARCHAR      NOT NULL,              -- 6
    feature_schema_hash            VARCHAR(16)  NOT NULL,              -- 7
    label_config_json              VARCHAR      NOT NULL,              -- 8
    label_config_hash              VARCHAR(16)  NOT NULL,              -- 9
    split_ratios_json              VARCHAR      NOT NULL,              -- 10
    dataset_min_ts                 TIMESTAMP    NOT NULL,              -- 11
    dataset_max_ts                 TIMESTAMP    NOT NULL,              -- 12
    dataset_row_count              BIGINT       NOT NULL,              -- 13

    -- B. المصدر الخام (14-17)
    source_database                VARCHAR      NOT NULL,              -- 14
    source_table                   VARCHAR      NOT NULL,              -- 15
    source_min_ts                  TIMESTAMP,                         -- 16
    source_max_ts                  TIMESTAMP,                         -- 17

    -- C. التقسيمات الناجية (18-23)
    train_start                    TIMESTAMP    NOT NULL,              -- 18
    train_end                      TIMESTAMP    NOT NULL,              -- 19
    val_start                      TIMESTAMP    NOT NULL,              -- 20
    val_end                        TIMESTAMP    NOT NULL,              -- 21
    test_start                     TIMESTAMP    NOT NULL,              -- 22
    test_end                       TIMESTAMP    NOT NULL,              -- 23

    -- D. عقد الإدخال (24-25)
    model_input_feature_names_json VARCHAR      NOT NULL,              -- 24
    horizon_bars                   INTEGER      NOT NULL,              -- 25

    -- E. السلامة ودورة الحياة (26-32)
    content_hash                   VARCHAR(64)  NOT NULL,              -- 26
    created_at                     TIMESTAMP    NOT NULL,              -- 27
    dataset_status                 VARCHAR      NOT NULL,              -- 28
    approved_by                    VARCHAR,                           -- 29
    approved_at                    TIMESTAMP,                         -- 30
    superseded_by                  VARCHAR,                           -- 31
    rejection_reason               VARCHAR,                           -- 32

    CONSTRAINT ck_dataset_status CHECK (
        dataset_status IN ('building','valid','approved','superseded','rejected')
    ),
    CONSTRAINT ck_approval_evidence CHECK (
        (dataset_status IN ('approved','superseded')
            AND approved_by IS NOT NULL AND approved_at IS NOT NULL)
        OR (dataset_status IN ('building','valid')
            AND approved_by IS NULL AND approved_at IS NULL)
        OR (dataset_status = 'rejected')
    ),
    CONSTRAINT ck_superseded_link CHECK (
        dataset_status <> 'superseded' OR superseded_by IS NOT NULL
    ),
    CONSTRAINT ck_rejection_reason CHECK (
        dataset_status <> 'rejected' OR rejection_reason IS NOT NULL
    ),
    CONSTRAINT ck_time_order CHECK (
        dataset_min_ts <= train_start
        AND train_start < train_end
        AND train_end < val_start
        AND val_start < val_end
        AND val_end < test_start
        AND test_start < test_end
        AND test_end <= dataset_max_ts
    ),
    CONSTRAINT ck_source_envelope CHECK (
        source_min_ts IS NULL OR source_max_ts IS NULL
        OR (source_min_ts <= dataset_min_ts AND dataset_max_ts <= source_max_ts)
    ),
    CONSTRAINT ck_positive_count CHECK (dataset_row_count > 0 AND horizon_bars > 0),
    CONSTRAINT ck_digest_shape CHECK (
        length(feature_schema_hash) = 16
        AND length(label_config_hash) = 16
        AND length(content_hash) = 64
    ),
    CONSTRAINT ck_nonempty_contracts CHECK (
        length(dataset_feature_names_json) > 0
        AND length(model_input_feature_names_json) > 0
        AND length(label_config_json) > 0
        AND length(split_ratios_json) > 0
    )
);

CREATE INDEX IF NOT EXISTS ix_registry_lookup
    ON dataset_registry(symbol, timeframe, dataset_status);
CREATE INDEX IF NOT EXISTS ix_registry_content
    ON dataset_registry(content_hash);
CREATE INDEX IF NOT EXISTS ix_registry_state
    ON dataset_registry(dataset_status);

-- ============================================================
-- خطوات الترحيل (مقترحة، غير منفَّذة) — راجع P0_DESIGN_FINAL §7.2:
-- M1 SHA-256 لملف training.duckdb قبل أي شيء.
-- M2 نسخة بايت للقراءة فقط خارج المشروع + هاشها.
-- M3 تنفيذ هذا الملف على نسخة معزولة فقط.
-- M4 إدراج صفّي ds_2873c9c9c4f6c5bdc68ca862 و ds_d6e2b85575af7f37a90bf22e
--    بالحالة valid (لا approved). لا توحيد بينهما قبل إثبات تطابق المحتوى.
-- M5 ملء 11-13 و18-23 و26 من القراءة الفعلية (content_hash بالمواصفة §4.2).
-- M6 ملء 6 و24 من عقدَي 43 و40 على التوالي؛ 7 من الهاش المقروء.
-- M7 ملء 2،5،8،9،10 من القيم المعروفة: 2، broker_files+live_duckdb،
--    label_config المستعاد، [0.70,0.15,0.15].
-- M8 16 و17 = NULL (نطاق المصدر الخام غير مقاس بعد).
-- M9 تشغيل G5-G9؛ أي فشل ⇒ rejected + rejection_reason وإيقاف الترحيل.
-- M10 مقارنة COUNT(*) والهاش قبل/بعد.
-- M11 توقّف بانتظار موافقة منفصلة لاعتماد معرّف واحد يدوياً.
-- لا DELETE ولا UPDATE على training_dataset. لا تشغيل servicios ولا استيراد.
-- ============================================================
