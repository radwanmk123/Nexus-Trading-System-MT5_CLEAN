"""P0 — أداة ترحيل آمنة: تُصدر INSERT لـdataset_registry ولا تُنفّذها.

الاستخدام (بعد نسخة معزولة، لا على قاعدة حية):
    .venv/Scripts/python.exe migrations/p0_registry_migration.py \
        --db <نسخة للقراءة فقط> --out migrations/p0_registry_inserts.sql

تفتح DuckDB بوضع read_only دائماً. ترفض المسار الحي data/training.duckdb.
لا تكتب في أي قاعدة بيانات. لا تعتمد أي Dataset (الحالة = valid دائماً).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.nexus_ml.dataset_gate import (  # noqa: E402
    BUILD_FEATURE_NAMES_43,
    MODEL_INPUT_FEATURE_NAMES_40,
    content_hash,
    dataset_id_for,
    feature_schema_hash,
    label_config_hash,
)

CFG43 = {
    "mode": "future1",
    "horizon": 1,
    "tp_atr": 1.5,
    "sl_atr": 1.0,
    "cost": 0.30,
    "with_spread": False,
    "with_economic": True,
}
CFG40 = {**CFG43, "with_economic": False}
SPLIT_RATIOS = [0.70, 0.15, 0.15]
SCHEMA_VERSION = 2
DATA_SOURCE = "broker_files+live_duckdb"
# training_dataset لا يحوي عمودي symbol/timeframe (انظر build_training_dataset.py:268).
# لذلك يُأخذان من الخريطة الصريحة أدناه ويُتحقق منهما عبر إعادة حساب الهوية.
SYMBOL = "XAUUSD"
TIMEFRAME = "M5"

# كل معرّف.label_config الخاص به: لا يوحَّد أي dataset قبل إثبات تطابق المحتوى.
KNOWN_IDS = (
    ("ds_2873c9c9c4f6c5bdc68ca862", SYMBOL, TIMEFRAME,
     list(BUILD_FEATURE_NAMES_43), CFG43),
    ("ds_d6e2b85575af7f37a90bf22e", SYMBOL, TIMEFRAME,
     list(MODEL_INPUT_FEATURE_NAMES_40), CFG40),
)


def sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _assert_safe_source(db_path: Path) -> Path:
    """قفل المسار: لا قاعدة حية، ولا أي مسار داخل data/، ولا samefile مع الحية."""
    import duckdb  # noqa: F401  # imported here to keep the guard self-contained

    live = (ROOT / "data" / "training.duckdb").resolve()
    resolved = db_path.resolve()
    data_dir = (ROOT / "data").resolve()
    if resolved == live or resolved.parent == data_dir or data_dir in resolved.parents:
        raise SystemExit("رفض: لا تُشغَّل الأداة على قاعدة البيانات الحية ولا داخل data/")
    if live.exists() and resolved.exists() and os.path.samefile(resolved, live):
        raise SystemExit("رفض: المسار يشير إلى ملف قاعدة البيانات الحية (samefile)")
    return resolved


def _validate_shape(con, dataset_id: str, row: tuple, fhash: str,
                    build_names) -> None:
    """فحص ما قبل الإصدار: تغطية التقسيمات، ترتيب الزمن، وثبات عقد البناء."""
    counts = dict(con.execute(
        "SELECT split, COUNT(*) FROM training_dataset WHERE dataset_id=? GROUP BY split",
        [dataset_id],
    ).fetchall())
    missing = [s for s in ("train", "val", "test") if not counts.get(s)]
    if missing:
        raise SystemExit(f"Dataset {dataset_id}: تقسيمات فارغة {missing} — لا يُصدر INSERT")
    extra = set(counts) - {"train", "val", "test"}
    if extra:
        raise SystemExit(f"Dataset {dataset_id}: تقسيمات غير متوقعة {sorted(extra)}")
    lo, hi, n, tr_lo, tr_hi, va_lo, va_hi, te_lo, te_hi = row
    if not (lo <= tr_lo < tr_hi < va_lo < va_hi < te_lo < te_hi <= hi):
        raise SystemExit(f"Dataset {dataset_id}: ترتيب الأزمنة يخالف ck_time_order")
    if int(n) != sum(counts.values()):
        raise SystemExit(f"Dataset {dataset_id}: عدد الصفوف لا يساوي مجموع التقسيمات")
    contract = con.execute(
        "SELECT COUNT(DISTINCT feature_schema_hash), COUNT(DISTINCT schema_version), "
        "COUNT(DISTINCT data_source) FROM training_dataset WHERE dataset_id=?",
        [dataset_id],
    ).fetchone()
    if contract != (1, 1, 1):
        raise SystemExit(f"Dataset {dataset_id}: عقد البناء غير ثابت في كل الصفوف")
    seen = con.execute(
        "SELECT DISTINCT feature_schema_hash, schema_version, data_source "
        "FROM training_dataset WHERE dataset_id=?",
        [dataset_id],
    ).fetchone()
    if seen != (fhash, SCHEMA_VERSION, DATA_SOURCE):
        raise SystemExit(
            f"Dataset {dataset_id}: عقد البناء المخزّن {seen} لا يطابق المتوقّع "
            f"{(fhash, SCHEMA_VERSION, DATA_SOURCE)}"
        )
    fcols = {str(r[0])[2:] for r in con.execute("DESCRIBE training_dataset").fetchall()
             if str(r[0]).startswith("f_")}
    if fcols != set(build_names):
        raise SystemExit(
            f"Dataset {dataset_id}: أعمدة f_* الفيزيائية {sorted(fcols)} "
            f"لا تطابق عقد البناء {sorted(build_names)} — لا يُصدر INSERT"
        )


def _verify_sql(sql: str) -> None:
    """تنفيذ INSERTs على DuckDB في الذاكرة فقط قبل كتابة أي ملف SQL."""
    import duckdb

    ddl = (ROOT / "migrations" / "p0_dataset_registry.sql").read_text(encoding="utf-8")
    con = duckdb.connect(":memory:")
    try:
        con.execute(ddl)
        con.execute(sql)
        count = con.execute("SELECT COUNT(*) FROM dataset_registry").fetchone()[0]
        if count != len(KNOWN_IDS):
            raise SystemExit(f"تحقق SQL: توقّع {len(KNOWN_IDS)} صفاً، وجد {count}")
    finally:
        con.close()


def emit_inserts(db_path: Path, *, created_at: datetime | None = None) -> str:
    import duckdb

    resolved = _assert_safe_source(db_path)
    con = duckdb.connect(str(resolved), read_only=True)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if "training_dataset" not in tables:
            raise SystemExit("training_dataset غير موجودة في هذه النسخة")
        created_at = created_at or datetime.now(timezone.utc).replace(tzinfo=None)
        lines: list[str] = [
            "-- P0: أرشيف فقط. لا اعتماد ضمني؛ كل الصفوف valid.",
            "-- راجع p0_dataset_registry.sql قبل أي تنفيذ على نسخة معزولة.",
        ]
        for dataset_id, symbol, timeframe, build_names, label_cfg in KNOWN_IDS:
            row = con.execute(
                "SELECT MIN(timestamp), MAX(timestamp), COUNT(*), "
                "MIN(CASE WHEN split='train' THEN timestamp END), "
                "MAX(CASE WHEN split='train' THEN timestamp END), "
                "MIN(CASE WHEN split='val' THEN timestamp END), "
                "MAX(CASE WHEN split='val' THEN timestamp END), "
                "MIN(CASE WHEN split='test' THEN timestamp END), "
                "MAX(CASE WHEN split='test' THEN timestamp END) "
                "FROM training_dataset WHERE dataset_id=?",
                [dataset_id],
            ).fetchone()
            if row is None or row[2] is None or int(row[2]) == 0:
                raise SystemExit(f"Dataset مفقودة أو فارغة: {dataset_id}")
            fhash = feature_schema_hash(symbol, build_names)
            _validate_shape(con, dataset_id, row, fhash, build_names)
            rebuilt = dataset_id_for({
                "schema_version": SCHEMA_VERSION,
                "symbol": symbol, "timeframe": timeframe,
                "feature_schema_hash": fhash,
                "dataset_row_count": int(row[2]),
                "dataset_min_ts": row[0], "dataset_max_ts": row[1],
                "data_source": DATA_SOURCE,
                "split_ratios_json": json.dumps(SPLIT_RATIOS),
                "label_config_json": json.dumps(label_cfg, sort_keys=True),
            })
            if rebuilt != dataset_id:
                raise SystemExit(
                    f"فشل إعادة إنتاج الهوية: {dataset_id} != {rebuilt}. "
                    "لا تُدرج الصف حتى يُصحَّح label_config."
                )
            values = {
                "dataset_id": dataset_id,
                "schema_version": SCHEMA_VERSION,
                "symbol": symbol,
                "timeframe": timeframe,
                "data_source": DATA_SOURCE,
                "dataset_feature_names_json": json.dumps(build_names),
                "feature_schema_hash": fhash,
                "label_config_json": json.dumps(label_cfg, sort_keys=True),
                "label_config_hash": label_config_hash(label_cfg),
                "split_ratios_json": json.dumps(SPLIT_RATIOS),
                "dataset_min_ts": row[0], "dataset_max_ts": row[1],
                "dataset_row_count": int(row[2]),
                "source_database": str(resolved),
                "source_table": "ohlcv",
                "source_min_ts": None, "source_max_ts": None,
                "train_start": row[3], "train_end": row[4],
                "val_start": row[5], "val_end": row[6],
                "test_start": row[7], "test_end": row[8],
                "model_input_feature_names_json": json.dumps(
                    [n for n in build_names if not n.startswith("eco_")]
                ),
                "horizon_bars": int(label_cfg["horizon"]),
                "content_hash": content_hash(str(resolved), dataset_id),
                "created_at": created_at,
                "dataset_status": "valid",
                "approved_by": None, "approved_at": None,
                "superseded_by": None, "rejection_reason": None,
            }
            cols = ", ".join(values)
            rendered = []
            for value in values.values():
                if value is None:
                    rendered.append("NULL")
                elif isinstance(value, str):
                    rendered.append(sql_string(value))
                elif isinstance(value, datetime):
                    rendered.append(sql_string(value.isoformat(sep=" ")))
                else:
                    rendered.append(str(value))
            lines.append(
                f"INSERT INTO dataset_registry ({cols}) VALUES ({', '.join(rendered)});"
            )
        sql = "\n".join(lines) + "\n"
        _verify_sql(sql)  # in-memory only; لا لمس لأي قاعدة حية
        return sql
    finally:
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, help="نسخة معزولة للقراءة فقط")
    ap.add_argument("--out", default=None, help="ملف SQL للإخراج؛ الافتراضي stdout")
    ap.add_argument("--created-at", default=None,
                    help="ISO UTC ثابت ل-created_at؛ الافتراضي وقت التشغيل (غير حتمي)")
    args = ap.parse_args()
    created = None
    if args.created_at:
        created = datetime.fromisoformat(args.created_at.replace("Z", "+00:00"))
        if created.tzinfo is not None:
            created = created.astimezone(timezone.utc).replace(tzinfo=None)
    sql = emit_inserts(Path(args.db), created_at=created)
    if args.out:
        out = Path(args.out)
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_text(sql, encoding="utf-8")
        tmp.replace(out)  # كتابة ذرية: لا ملف SQL ناقص عند الفشل
    else:
        print(sql, end="")


if __name__ == "__main__":
    main()
