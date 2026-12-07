"""P0-approve (2026-12-04) — أداة اعتماد Dataset صريحة (إصلاح TR-06).

الخلفية: ``scripts/build_training_dataset.py`` يكتب جدول ``training_dataset``
فقط. ``migrations/p0_registry_migration.py`` يولّد INSERT لـ``dataset_registry``
بحالة ``valid`` **ولا يُنفّذه**. البوابة (``dataset_gate.require_approved_dataset``)
تتطلب ``dataset_status='approved'`` + ``approved_by`` صالح + ``approved_at``
⇒ لا يوجد مسار رسمي يحوّل Dataset مبنياً إلى Training-أهل. نتيجة ذلك: توقف
جميع المسارات عند 422 رغم أن البيانات سليمة.

هذه الأداة تقوم بخطوتين منفصلتين صراحةً:

1. ``--action register``: تحسب هوية البناء بالكامل من محتوى القاعدة (نفس دوال
   البوابة: ``dataset_id_for`` / ``content_hash`` / ``feature_schema_hash`` /
   ``label_config_hash``)، ثم تكتب صفاً في ``dataset_registry`` بحالة
   ``valid``. لا اعتماد.
2. ``--action approve``: تغيّر الحالة إلى ``approved`` وتثبت ``approved_by``
   و``approved_at`` — **بعد** التحقق من أن الهوية المُعاد حسابها تطابق الصف.
   الهوية المقبولة: اسم بشري صريح، أو ``OWNER_DELEGATION:<token>`` بشرط أن
   يكون الرمز مُدرَجاً في ``NEXUS_DATASET_APPROVAL_DELEGATIONS``.

مبادئ السلامة:
- لا تُلمس القاعدة إلا بعد ``--confirm`` صريح (كتابة مقصودة لا حادثة).
- ``--dry-run`` يعرض كل ما سيُكتب بلا كتابة.
- لا تفتح إلا الاتصال المطلوب ولا تُنشئ الدالة أي جدول آخر.
- لا تأخذ الحالة من أي ملف JSON؛ كل الحقول تُشتق من ``training_dataset``.

الاستخدام:
    # 1) تسجيل Dataset موجود
    python migrations/approve_dataset.py --action register \
        --db data/training.duckdb --dataset-id ds_xxxx --symbol XAUUSD \
        --timeframe M5 --label-config-json '{"mode":"triple_barrier","horizon":3,...}' --confirm

    # 2) اعتماد (مالك)
    python migrations/approve_dataset.py --action approve \
        --db data/training.duckdb --dataset-id ds_xxxx \
        --approved-by "radwan" --confirm
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SPLIT_RATIOS = [0.70, 0.15, 0.15]
SCHEMA_VERSION = 2
DATA_SOURCE_DEFAULT = "broker_files+live_duckdb"


# ── أدوات مشتركة مع البوابة (لا نُعيد تنفيذ المنطق) ─────────────────────────

def _gate_module():
    from services.nexus_ml import dataset_gate

    return dataset_gate


def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def feature_schema_hash(symbol: str, feature_names: list[str]) -> str:
    return _digest(json.dumps({"symbol": symbol, "features": feature_names},
                              sort_keys=True))[:16]


def label_config_hash(label_config: dict) -> str:
    return _digest(json.dumps(label_config, sort_keys=True))[:16]


def compute_dataset_id(row: dict) -> str:
    payload = json.dumps({
        "schema_version": int(row["schema_version"]),
        "symbol": row["symbol"],
        "timeframe": row["timeframe"],
        "feature_schema_hash": row["feature_schema_hash"],
        "n_rows": int(row["dataset_row_count"]),
        "ts_min": str(row["dataset_min_ts"]),
        "ts_max": str(row["dataset_max_ts"]),
        "data_source": row["data_source"],
        "split_ratios": json.loads(row["split_ratios_json"]),
        "label_config": json.loads(row["label_config_json"]),
    }, sort_keys=True)
    return "ds_" + _digest(payload)[:24]


def _inspect_dataset(db_path: str, dataset_id: str) -> dict:
    """يشتق كل حقول السجل من محتوى training_dataset (بلا أي ملف خارجي)."""
    import duckdb

    con = duckdb.connect(db_path, read_only=True)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if "training_dataset" not in tables:
            raise SystemExit(f"training_dataset غير موجود في {db_path}")
        rows = con.execute(
            "SELECT split, MIN(timestamp), MAX(timestamp), COUNT(*) "
            "FROM training_dataset WHERE dataset_id=? GROUP BY split",
            [dataset_id],
        ).fetchall()
        if not rows:
            raise SystemExit(f"لا صفوف للـdataset {dataset_id} في {db_path}")
        bounds = {r[0]: (r[1], r[2], int(r[3])) for r in rows}
        missing = {"train", "val", "test"} - set(bounds)
        if missing:
            raise SystemExit(f"تقسيمات ناقصة في الـdataset: {sorted(missing)}")

        # الترتيب الفيزيائي للأعمدة = ترتيب feature_names وقت البناء
        # (ALTER TABLE يضيفها بالتسلسل). الفرز الأبجدي كان يُغيّر الهاش.
        # FIX (Phase D): الجدول مشترك بين datasets بأمتعة مختلفة، وSELECT *
        # يُعيد الاتحاد دائماً بغضّظر عن الصفوف. المعيار الصحيح: عمود f_*
        # «مملوء» لهذا الـdataset = له قيمة غير NULL في صفوفه (الأعمدة
        # خارج عقد البناء تُدرجت NULL عند الإدراج الصريح).
        all_cols = [r[0] for r in con.execute("DESCRIBE training_dataset").fetchall()]
        fcols = []
        for c in all_cols:
            if not str(c).startswith("f_"):
                continue
            n_filled = con.execute(
                f'SELECT COUNT("{c}") FROM training_dataset WHERE dataset_id=?',
                [dataset_id],
            ).fetchone()[0]
            if n_filled:
                fcols.append(str(c)[2:])
        # الترتيب الفيزيائي لا يكفي: الجدول مشترك وأعمدة eco_* أُضيفت قبل هذا
        # الـdataset ⇒ موضعها الفيزيائي يسبق مواضعها في عقد البناء، وما ينتج
        # هو hash خاطئ (50d47ada… بدل a8c18a17…). عند تطابق المجموعة مع عقد
        # معروف نُعيد ترتيب العقد نفسه (وهو ما تتحقق منه البوابة حرفياً).
        gate = _gate_module()
        filled = set(fcols)
        for contract in (gate.BUILD_FEATURE_NAMES_45, gate.BUILD_FEATURE_NAMES_43,
                         gate.MODEL_INPUT_FEATURE_NAMES_42, gate.MODEL_INPUT_FEATURE_NAMES_40):
            if filled == set(contract):
                fcols = list(contract)
                break
        n_total = sum(v[2] for v in bounds.values())
        ts_min = con.execute(
            "SELECT MIN(timestamp) FROM training_dataset WHERE dataset_id=?", [dataset_id]
        ).fetchone()[0]
        ts_max = con.execute(
            "SELECT MAX(timestamp) FROM training_dataset WHERE dataset_id=?", [dataset_id]
        ).fetchone()[0]
        horizon = con.execute(
            "SELECT MAX(horizon_bars) FROM training_dataset WHERE dataset_id=?", [dataset_id]
        ).fetchone()[0]
    finally:
        con.close()

    return {
        "dataset_row_count": n_total,
        "feature_names": fcols,
        "dataset_min_ts": str(ts_min),
        "dataset_max_ts": str(ts_max),
        "horizon_bars": int(horizon or 1),
        "bounds": bounds,
    }


def _model_input_names(build_names: list[str]) -> list[str]:
    """عقد الإدخال: عقد البناء نفسه بلا eco_* (كما في dataset_gate)."""
    return [n for n in build_names if not n.startswith("eco_")]


def _approved_identity_ok(approved_by: str) -> bool:
    gate = _gate_module()
    return gate.is_valid_approval_identity(approved_by)


def register(args) -> int:
    import duckdb

    label_config = json.loads(args.label_config_json)
    info = _inspect_dataset(args.db, args.dataset_id)
    build_names = info["feature_names"]
    if not build_names:
        raise SystemExit("لا أعمدة ميزات f_* في الـdataset")
    input_names = _model_input_names(build_names)
    fhash = feature_schema_hash(args.symbol, build_names)

    gate = _gate_module()
    allowed = (gate.BUILD_FEATURE_NAMES_43, gate.MODEL_INPUT_FEATURE_NAMES_40,
               gate.BUILD_FEATURE_NAMES_45, gate.MODEL_INPUT_FEATURE_NAMES_42)
    if tuple(build_names) not in allowed:
        print(f"تحذير: مخطط الميزات ({len(build_names)}) غير مسجّل في KNOWN_FEATURE_HASHES "
              f"⇒ البوابة سترفضه حتى لو اعتمدته. أضِفه أولاً.")
    if fhash not in gate.KNOWN_FEATURE_HASHES:
        print(f"تحذير: feature_schema_hash={fhash} غير معروف للبوابة.")

    b = info["bounds"]
    row = {
        "dataset_id": args.dataset_id,
        "schema_version": SCHEMA_VERSION,
        "symbol": args.symbol,
        "timeframe": args.timeframe,
        "feature_schema_hash": fhash,
        "dataset_feature_names_json": json.dumps(build_names, ensure_ascii=False),
        "model_input_feature_names_json": json.dumps(input_names, ensure_ascii=False),
        "label_config_json": json.dumps(label_config, sort_keys=True),
        "label_config_hash": label_config_hash(label_config),
        "content_hash": args.content_hash or "",
        "dataset_status": "valid",
        "approved_by": None,
        "approved_at": None,
        "data_source": args.data_source,
        "source_database": args.data_source,
        "source_table": "ohlcv",
        "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
        "dataset_row_count": info["dataset_row_count"],
        "split_ratios_json": json.dumps(SPLIT_RATIOS),
        "dataset_min_ts": info["dataset_min_ts"],
        "dataset_max_ts": info["dataset_max_ts"],
        "train_start": str(b["train"][0]), "train_end": str(b["train"][1]),
        "val_start": str(b["val"][0]), "val_end": str(b["val"][1]),
        "test_start": str(b["test"][0]), "test_end": str(b["test"][1]),
        "horizon_bars": int(label_config.get("horizon", info["horizon_bars"])),
    }
    recomputed = compute_dataset_id(row)
    if recomputed != args.dataset_id:
        raise SystemExit(
            f"هوية غير مطابقة: dataset_id المحسوب = {recomputed} ≠ {args.dataset_id}. "
            "الـlabel_config أو symbol/timeframe لا يطابق ما بُني به الـdataset — "
            "استخدم نفس المدخلات الأصلية."
        )

    if not row["content_hash"]:
        row["content_hash"] = gate.content_hash(args.db, args.dataset_id)

    print(json.dumps({k: (str(v) if k.endswith("_ts") or isinstance(v, datetime) else v) for k, v in row.items()},
                     ensure_ascii=False, indent=1))
    if args.dry_run or not args.confirm:
        print("\n[dry-run] لم تُكتب أي بيانات. أضف --confirm للكتابة.")
        return 0

    con = duckdb.connect(args.db)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if "dataset_registry" not in tables:
            raise SystemExit("جدول dataset_registry غير موجود — نفّذ migrations/p0_registry_migration.py أولاً.")
        cols = [c[0] for c in con.execute("DESCRIBE dataset_registry").fetchall()]
        row = {k: v for k, v in row.items() if k in cols}
        con.execute(f"DELETE FROM dataset_registry WHERE dataset_id=?", [args.dataset_id])
        names = ", ".join(f'"{c}"' for c in row)
        marks = ", ".join("?" for _ in row)
        con.execute(f"INSERT INTO dataset_registry ({names}) VALUES ({marks})",
                    list(row.values()))
        con.execute("CHECKPOINT")
    finally:
        con.close()
    print(f"\nمسجّل بحالة valid: {args.dataset_id} (للتدريب يلزم --action approve)")
    return 0


def approve(args) -> int:
    import duckdb

    if not _approved_identity_ok(args.approved_by):
        raise SystemExit(
            f"هوية اعتماد مرفوضة: {args.approved_by!r}. "
            "استخدم اسمك الحقيقي، أو OWNER_DELEGATION:<token> بشرط إدراج الرمز في "
            "NEXUS_DATASET_APPROVAL_DELEGATIONS."
        )

    con = duckdb.connect(args.db, read_only=True)
    try:
        found = con.execute(
            "SELECT * FROM dataset_registry WHERE dataset_id=?", [args.dataset_id]
        )
        cols = [d[0] for d in found.description]
        rec = found.fetchone()
        if rec is None:
            raise SystemExit(f"لا صف في dataset_registry للـ{args.dataset_id} — سجّله أولاً.")
        row = dict(zip(cols, rec))
    finally:
        con.close()

    recomputed = compute_dataset_id(row)
    if recomputed != args.dataset_id:
        raise SystemExit(f"هوية السجل لا تُعاد إنتاجها: {recomputed} ≠ {args.dataset_id}")
    if args.content_hash is not None:
        gate = _gate_module()
        actual = gate.content_hash(args.db, args.dataset_id)
        if actual != row["content_hash"]:
            raise SystemExit(f"content_hash متغيّر: السجل={row['content_hash']} الفعلي={actual}")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    print(f"سيُعتمد: {args.dataset_id}")
    print(f"  الحالة الحالية : {row.get('dataset_status')}")
    print(f"  approved_by    : {args.approved_by}")
    print(f"  approved_at    : {now}")
    if args.dry_run or not args.confirm:
        print("\n[dry-run] لم تُكتب أي بيانات. أضف --confirm للكتابة.")
        return 0

    con = duckdb.connect(args.db)
    try:
        con.execute(
            "UPDATE dataset_registry SET dataset_status='approved', approved_by=?, approved_at=? "
            "WHERE dataset_id=?",
            [args.approved_by, now, args.dataset_id],
        )
        con.execute("CHECKPOINT")
    finally:
        con.close()
    print("\nتم الاعتماد. تحقق من البوابة:")
    print(f"  python -c \"from services.nexus_ml.dataset_gate import require_approved_dataset as r; "
          f"print(r('{args.dataset_id}','{row.get('symbol')}','{row.get('timeframe')}').X.shape)\"")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="تسجيل/اعتماد Dataset لبوابة P0")
    ap.add_argument("--action", choices=["register", "approve"], required=True)
    ap.add_argument("--db", default=os.getenv("NEXUS_TRAINING_DB",
                                              str(ROOT / "data" / "training.duckdb")))
    ap.add_argument("--dataset-id", required=True)
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="M5")
    ap.add_argument("--data-source", default=DATA_SOURCE_DEFAULT)
    ap.add_argument("--label-config-json", default=None,
                    help="إلزامي في register: نفس label_config المستخدم في البناء")
    ap.add_argument("--content-hash", default=None, nargs="?", const="",
                    help="اختياري: تحقّق من بصمة المحتوى قبل الاعتماد")
    ap.add_argument("--approved-by", default=None,
                    help="إلزامي في approve: اسم المالك أو OWNER_DELEGATION:<token>")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--confirm", action="store_true", help="إلزامي لأي كتابة")
    args = ap.parse_args()

    if args.action == "register":
        if not args.label_config_json:
            raise SystemExit("--label-config-json إلزامي في register")
        return register(args)
    if not args.approved_by:
        raise SystemExit("--approved-by إلزامي في approve")
    return approve(args)


if __name__ == "__main__":
    raise SystemExit(main())
