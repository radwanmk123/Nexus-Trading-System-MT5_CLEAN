"""P0 — بوابة Dataset المركزية الموحّدة.

نقطة فرض واحدة لكل مسارات التدريب: أي نموذج لا يستطيع التدريب إلا بعد أن
يُمرِّر طلبه عبر ``require_approved_dataset`` ويحصل على تفويض صريح.

القواعد:
- لا fallback إلى Redis أو Synthetic أو «أحدث Dataset».
- الحالة الوحيدة المسموحة للتدريب هي ``approved``.
- هوية البناء تُعاد حسابها بالكامل من السجل قبل أي تحميل.
- ``content_hash`` يُحسب من صفوف Dataset مرتّبة ويُقارن بالمسجّل.
- عقد الميزات: 43 للبناء، 40 للإدخال الفعلي.

هذه الوحدة لا تكتب في أي قاعدة بيانات، ولا تفتح إلا اتصال read_only.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import threading
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# عقد البناء (43) — الترتيب نفسه الذي أعاد 5787defa98ed99e0.
BUILD_FEATURE_NAMES_43: tuple[str, ...] = (
    "ema_9", "ema_21", "ema_50", "ema_200", "rsi", "macd", "macd_histogram",
    "macd_signal", "bb_lower", "bb_mid", "bb_upper", "bb_bandwidth", "bb_pct_b",
    "stoch_k", "stoch_d", "vwap", "atr", "adx", "di_plus", "di_minus",
    "ichi_conversion", "ichi_base", "ichi_span_a", "ichi_span_b",
    "trend_strength", "trend_score", "atr_normalized", "close", "atr_14",
    "tick_imbalance_20", "tick_imbalance_5",
    "dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score",
    "us10y_level", "us10y_change_5d", "gold_dxy_divergence",
    "corr_gold_dxy_20", "cross_asset_signal_pts",
    "eco_min_to_next_high", "eco_surprise_last24h", "eco_events_24h_back",
)

# عقد الإدخال (40) — نفس الترتيب بدون ميزات eco_* الثلاث.
MODEL_INPUT_FEATURE_NAMES_40: tuple[str, ...] = tuple(
    n for n in BUILD_FEATURE_NAMES_43 if not n.startswith("eco_")
)

# عقد 2026-11-30: ميزتان مشتقتان من 90M تيك (سبريد حقيقي + كثافة تيك).
BUILD_FEATURE_NAMES_45: tuple[str, ...] = BUILD_FEATURE_NAMES_43 + (
    "spread_real", "tick_intensity",
)
MODEL_INPUT_FEATURE_NAMES_42: tuple[str, ...] = tuple(
    n for n in BUILD_FEATURE_NAMES_45 if not n.startswith("eco_")
)

# الهاشات المعروفة؛ لا تُوحَّد إلا بإثبات المحتوى.
KNOWN_FEATURE_HASHES: dict[str, tuple[str, ...]] = {
    "5787defa98ed99e0": BUILD_FEATURE_NAMES_43,
    "c4784a8db339f1d8": MODEL_INPUT_FEATURE_NAMES_40,
    "a8c18a179fa9aefb": BUILD_FEATURE_NAMES_45,
    "bfaae0d3b51ddffe": MODEL_INPUT_FEATURE_NAMES_42,
}

ALLOWED_STATUSES = ("building", "valid", "approved", "superseded", "rejected")
TRAINABLE_STATUS = "approved"

# هوية اعتماد آلية صريحة بدل التوقيع البشري (لا توقيع بشري في هذه الجلسة).
# التفويض لا يُخترع: يجب أن يبدأ بالبادئة وأن يكون رمزه مُدرَجاً صراحةً في البيئة.
DELEGATION_APPROVAL_PREFIX = "OWNER_DELEGATION:"
DELEGATION_ALLOWLIST_ENV = "NEXUS_DATASET_APPROVAL_DELEGATIONS"


def _allowlisted_delegations() -> frozenset[str]:
    """قائمة السماح للتفويضات الآلية؛ غياب المتغيّر = رفض كل التفويضات."""
    raw = os.getenv(DELEGATION_ALLOWLIST_ENV, "")
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def is_valid_approval_identity(approver: Any) -> bool:
    """هوية بشرية أو تفويض مالك مُدرج؛ البادئة بلا إدراج صريح مرفوضة."""
    if not isinstance(approver, str) or not approver.strip():
        return False
    value = approver.strip()
    if value.startswith(DELEGATION_APPROVAL_PREFIX):
        token = value[len(DELEGATION_APPROVAL_PREFIX):].strip()
        return bool(token) and token in _allowlisted_delegations()
    return True


class DatasetIdentityError(RuntimeError):
    """رفض صريح قبل أي استدعاء لنموذج."""

    def __init__(self, *, field: str, expected: Any, actual: Any,
                 dataset_id: str | None = None) -> None:
        self.field = field
        self.expected = expected
        self.actual = actual
        self.dataset_id = dataset_id
        super().__init__(
            f"DatasetIdentityError field={field} expected={expected!r} "
            f"actual={actual!r} dataset_id={dataset_id!r}"
        )


class DatasetDisabledError(RuntimeError):
    """مسار تدريب مُعطَّل صراحةً في P0."""


@dataclass(frozen=True)
class DatasetBundle:
    """البيانات الموثّقة التي يُسمح للنموذج بتلكها فقط."""

    dataset_id: str
    X: Any
    y: Any
    ohlcv: Any
    sample_weight: Any
    timestamps: Any
    split: Any
    feature_names: list[str]
    registry: dict[str, Any]
    content_hash: str


# ─────────────────────────────────────────────────────────────────────────────
# التفويض: ContextVar مرتبط بسياق الطلب/المهمة (ينسخه asyncio.create_task
# وasyncio.to_thread تلقائياً). لا متغيّر عام لزج بين الطلبات المتزامنة.
# ─────────────────────────────────────────────────────────────────────────────

_LOCK = threading.RLock()
_AUTH_CTX: ContextVar[DatasetBundle | None] = ContextVar(
    "nexus_p0_authorized_dataset", default=None
)
_AUTH_TOKEN = object()
_DISABLED: set[str] = set()


def reset_authorization() -> None:
    """للاختبارات فقط: إلغاء أي تفويض في السياق الحالي."""
    _AUTH_CTX.set(None)


def get_authorized_bundle() -> DatasetBundle | None:
    return _AUTH_CTX.get()


def _authorize(bundle: DatasetBundle) -> None:
    _AUTH_CTX.set(bundle)


def authorize(bundle: DatasetBundle, *, _token: object | None = None) -> None:
    """للاستخدام الداخلي فقط؛ الاستدعاء العام يفشل مغلقاً."""
    if _token is not _AUTH_TOKEN:
        raise DatasetIdentityError(
            field="authorization", expected="gate-internal", actual="public call"
        )
    _authorize(bundle)


def consume_authorization() -> DatasetBundle | None:
    """إلغاء التفويض في نهاية مهمة التدريب؛ منع إعادة استخدامه لاحقاً."""
    bundle = _AUTH_CTX.get()
    _AUTH_CTX.set(None)
    return bundle


def assert_training_authorized(
    expected_dataset_id: str | None = None,
    expected_rows: int | None = None,
) -> None:
    """يُستدعى في بداية كل دالة تدريب. الفشل يمنع النموذج قبل fit()."""
    bundle = _AUTH_CTX.get()
    if bundle is None:
        raise DatasetIdentityError(
            field="training_authorization", expected="approved dataset bundle",
            actual="none",
        )
    if expected_dataset_id is not None and bundle.dataset_id != expected_dataset_id:
        raise DatasetIdentityError(
            field="training_authorization.dataset_id", expected=expected_dataset_id,
            actual=bundle.dataset_id, dataset_id=bundle.dataset_id,
        )
    if expected_rows is not None and len(bundle.y) != int(expected_rows):
        raise DatasetIdentityError(
            field="training_authorization.rows", expected=int(expected_rows),
            actual=len(bundle.y), dataset_id=bundle.dataset_id,
        )


def guard(method):
    """ديكوراتور خفيف يُضاف إلى دوال train/fit."""

    @functools.wraps(method)
    def _wrapped(*args, **kwargs):
        assert_training_authorized()
        return method(*args, **kwargs)

    _wrapped.__p0_guarded__ = True  # type: ignore[attr-defined]
    return _wrapped


def disabled_path(name: str) -> None:
    """يُستدعى في بداية المسارات البحثية/التشخيصية المُعطَّلة."""
    with _LOCK:
        _DISABLED.add(name)
    raise DatasetDisabledError(
        f"{name} معطَّل في P0: لا تدريب خارج بوابة Dataset المعتمدة"
    )


def is_disabled(name: str) -> bool:
    with _LOCK:
        return name in _DISABLED


# ─────────────────────────────────────────────────────────────────────────────
# أدوات الحساب — تُطابق scripts/build_training_dataset.py:43-61
# ─────────────────────────────────────────────────────────────────────────────

def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def feature_schema_hash(symbol: str, feature_names: list[str]) -> str:
    return _digest(json.dumps(
        {"symbol": symbol, "features": feature_names}, sort_keys=True
    ))[:16]


def label_config_hash(label_config: dict[str, Any]) -> str:
    return _digest(json.dumps(label_config, sort_keys=True))[:16]


def dataset_id_for(row: dict[str, Any]) -> str:
    """إعادة إنتاج dataset_id من الحقول المخزّنة (لا من docs/*.json)."""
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


def content_hash(db_path: str, dataset_id: str) -> str:
    """بصمة حتمية لصفوف Dataset، تُحسب بتيّار لتجنّب استهلاك ذاكرة كبير."""
    import duckdb

    con = duckdb.connect(db_path, read_only=True)
    try:
        con.execute("SET threads=1")
        present = {r[0] for r in con.execute("DESCRIBE training_dataset").fetchall()}
        base = ["dataset_id", "split", "timestamp", "y", "sample_weight",
                "horizon_bars", "o_open", "o_high", "o_low", "o_close", "o_volume"]
        fcols = sorted(c for c in present if c.startswith("f_"))
        cols = [c for c in base + fcols if c in present]
        select = ", ".join(f'"{c}"' for c in cols)
        cur = con.execute(
            f"SELECT {select} FROM training_dataset WHERE dataset_id=? "
            "ORDER BY timestamp, split",
            [dataset_id],
        )
        h = hashlib.sha256()
        # المواصفة: سطر JSON لكل صف بمفاتيح مرتّبة، بلا رأس وبلا created_at.
        while True:
            batch = cur.fetchmany(2048)
            if not batch:
                break
            for row in batch:
                values = {
                    col: (v.isoformat() if hasattr(v, "isoformat") else v)
                    for col, v in zip(cols, row)
                }
                h.update(json.dumps(
                    values, sort_keys=True, ensure_ascii=False,
                    separators=(",", ":"), default=str,
                ).encode("utf-8"))
                h.update(b"\n")
        return h.hexdigest()
    finally:
        con.close()


def default_training_db() -> str:
    """T-paths (TR-01): مصدر واحد بدل قراءة متغيّر خاص بهذه الوحدة."""
    from shared.training_paths import path_mismatch_warning, training_db_path

    warning = path_mismatch_warning()
    if warning:
        import logging
        logging.getLogger(__name__).warning(warning)
    return training_db_path()


# ─────────────────────────────────────────────────────────────────────────────
# نقطة الفرض المركزية
# ─────────────────────────────────────────────────────────────────────────────

def require_approved_dataset(
    dataset_id: str,
    symbol: str | None = None,
    timeframe: str | None = None,
    db_path: str | None = None,
) -> DatasetBundle:
    """التحقق الكامل ثم منح تفويض التدريب. أي فشل = رفض بلا تدريب."""
    import duckdb
    import numpy as np

    # لا تفويض معلّق من طلب/زوج سابق حتى لو فشل هذا التحقق.
    consume_authorization()
    if not dataset_id or not str(dataset_id).strip():
        raise DatasetIdentityError(
            field="dataset_id", expected="explicit id", actual=repr(dataset_id)
        )

    db = db_path or default_training_db()
    con = duckdb.connect(db, read_only=True)
    try:
        con.execute("SET threads=1")
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if "dataset_registry" not in tables:
            raise DatasetIdentityError(
                field="registry", expected="dataset_registry", actual="missing",
                dataset_id=dataset_id,
            )
        if "training_dataset" not in tables:
            raise DatasetIdentityError(
                field="training_dataset", expected="table", actual="missing",
                dataset_id=dataset_id,
            )

        cur = con.execute(
            "SELECT * FROM dataset_registry WHERE dataset_id=?", [dataset_id]
        )
        cols = [d[0] for d in cur.description]
        found = cur.fetchone()
        if found is None:
            raise DatasetIdentityError(
                field="dataset_id", expected="registered row", actual="missing",
                dataset_id=dataset_id,
            )
        reg = dict(zip(cols, found))

        status = reg.get("dataset_status")
        if status not in ALLOWED_STATUSES:
            raise DatasetIdentityError(
                field="dataset_status", expected="known status", actual=status,
                dataset_id=dataset_id,
            )
        if status != TRAINABLE_STATUS:
            raise DatasetIdentityError(
                field="dataset_status", expected=TRAINABLE_STATUS, actual=status,
                dataset_id=dataset_id,
            )
        # اعتماد صريح: هوية بشرية أو تفويض مالك مُدرج، مع وقت اعتماد.
        # لا يجوز تدريب صف بلا مُعتمد صالح ولا تفويض مُخترَع بالبادئة.
        _approved_by = reg.get("approved_by")
        _approved_at = reg.get("approved_at")
        if _approved_at is None or not is_valid_approval_identity(_approved_by):
            raise DatasetIdentityError(
                field="approved_by/approved_at",
                expected="approval identity (human or allowlisted owner delegation) + timestamp",
                actual=(_approved_by, _approved_at),
                dataset_id=dataset_id,
            )
        if symbol is not None and reg["symbol"] != symbol:
            raise DatasetIdentityError(
                field="symbol", expected=symbol, actual=reg["symbol"],
                dataset_id=dataset_id,
            )
        if timeframe is not None and reg["timeframe"] != timeframe:
            raise DatasetIdentityError(
                field="timeframe", expected=timeframe, actual=reg["timeframe"],
                dataset_id=dataset_id,
            )

        rebuilt = dataset_id_for(reg)
        if rebuilt != dataset_id:
            raise DatasetIdentityError(
                field="dataset_id(recomputed)", expected=dataset_id, actual=rebuilt,
                dataset_id=dataset_id,
            )

        build_names = list(json.loads(reg["dataset_feature_names_json"]))
        # عقد بنيوي صارم: يُسمح بعقدي البناء المعتمدين فقط (43 أو 40).
        allowed_contracts = (
            BUILD_FEATURE_NAMES_43, MODEL_INPUT_FEATURE_NAMES_40,
            BUILD_FEATURE_NAMES_45, MODEL_INPUT_FEATURE_NAMES_42,
        )
        if tuple(build_names) not in allowed_contracts:
            raise DatasetIdentityError(
                field="dataset_feature_names",
                expected=[list(c) for c in allowed_contracts],
                actual=build_names, dataset_id=dataset_id,
            )
        fhash = feature_schema_hash(reg["symbol"], build_names)
        if fhash != reg["feature_schema_hash"]:
            raise DatasetIdentityError(
                field="feature_schema_hash", expected=reg["feature_schema_hash"],
                actual=fhash, dataset_id=dataset_id,
            )
        # الهاش المعروف إلزامي أيضاً؛ أي هاش غير معروف يُرفض فوراً.
        known = KNOWN_FEATURE_HASHES.get(fhash)
        if known is None or tuple(build_names) != known:
            raise DatasetIdentityError(
                field="dataset_feature_names",
                expected=list(known or BUILD_FEATURE_NAMES_43),
                actual=build_names, dataset_id=dataset_id,
            )

        label_cfg = json.loads(reg["label_config_json"])
        lhash = label_config_hash(label_cfg)
        if lhash != reg["label_config_hash"]:
            raise DatasetIdentityError(
                field="label_config_hash", expected=reg["label_config_hash"],
                actual=lhash, dataset_id=dataset_id,
            )

        actual_hash = content_hash(db, dataset_id)
        if actual_hash != reg["content_hash"]:
            raise DatasetIdentityError(
                field="content_hash", expected=reg["content_hash"],
                actual=actual_hash, dataset_id=dataset_id,
            )

        n = con.execute(
            "SELECT COUNT(*) FROM training_dataset WHERE dataset_id=?", [dataset_id]
        ).fetchone()[0]
        if int(n) != int(reg["dataset_row_count"]):
            raise DatasetIdentityError(
                field="dataset_row_count", expected=int(reg["dataset_row_count"]),
                actual=int(n), dataset_id=dataset_id,
            )

        physical = {r[0] for r in con.execute("DESCRIBE training_dataset").fetchall()}
        f_physical = {c[2:] for c in physical if c.startswith("f_")}
        if f_physical != set(build_names):
            raise DatasetIdentityError(
                field="feature_columns", expected=sorted(build_names),
                actual=sorted(f_physical), dataset_id=dataset_id,
            )

        input_names = list(json.loads(reg["model_input_feature_names_json"]))
        allowed_inputs = (MODEL_INPUT_FEATURE_NAMES_40, MODEL_INPUT_FEATURE_NAMES_42)
        if tuple(input_names) not in allowed_inputs:
            raise DatasetIdentityError(
                field="model_input_feature_names",
                expected=[list(c) for c in allowed_inputs],
                actual=input_names, dataset_id=dataset_id,
            )
        if int(reg["horizon_bars"]) != int(label_cfg["horizon"]):
            raise DatasetIdentityError(
                field="horizon_bars", expected=int(label_cfg["horizon"]),
                actual=int(reg["horizon_bars"]), dataset_id=dataset_id,
            )

        order = [str(reg[k]) for k in
                 ("dataset_min_ts", "train_start", "train_end", "val_start",
                  "val_end", "test_start", "test_end", "dataset_max_ts")]
        if not (order[0] <= order[1] < order[2] < order[3] < order[4]
                < order[5] < order[6] <= order[7]):
            raise DatasetIdentityError(
                field="split_bounds", expected="strict increasing", actual=order,
                dataset_id=dataset_id,
            )

        # تحقق من تقسيمات الصفوف الفعلية لا من الحقول النصية وحدها.
        actual_splits = {
            r[0]: (r[1], r[2], int(r[3]))
            for r in con.execute(
                "SELECT split, MIN(timestamp), MAX(timestamp), COUNT(*) "
                "FROM training_dataset WHERE dataset_id=? GROUP BY split",
                [dataset_id],
            ).fetchall()
        }
        expected_splits = {
            "train": (reg["train_start"], reg["train_end"]),
            "val": (reg["val_start"], reg["val_end"]),
            "test": (reg["test_start"], reg["test_end"]),
        }
        if set(actual_splits) != set(expected_splits):
            raise DatasetIdentityError(
                field="split_names", expected=sorted(expected_splits),
                actual=sorted(actual_splits), dataset_id=dataset_id,
            )
        for split_name, (lo, hi) in expected_splits.items():
            got_lo, got_hi, count = actual_splits[split_name]
            if count <= 0 or str(got_lo) != str(lo) or str(got_hi) != str(hi):
                raise DatasetIdentityError(
                    field=f"split_bounds.{split_name}", expected=(str(lo), str(hi), ">0"),
                    actual=(str(got_lo), str(got_hi), count), dataset_id=dataset_id,
                )

        # Purge/embargo is mandatory: every train/val label's complete future
        # window must remain inside that same split. Require at least H omitted
        # bars between the final stored row of one split and the next split.
        horizon = int(reg["horizon_bars"])
        interval_diffs = []
        split_edges = {}
        for split_name in ("train", "val", "test"):
            split_rows = con.execute(
                "SELECT timestamp FROM training_dataset WHERE dataset_id=? AND split=? ORDER BY timestamp",
                [dataset_id, split_name],
            ).fetchall()
            split_ts = np.asarray([r[0] for r in split_rows], dtype="datetime64[ns]")
            if len(split_ts) > 1:
                diffs = np.diff(split_ts).astype("timedelta64[ns]").astype(np.int64)
                interval_diffs.extend(diffs[diffs > 0].tolist())
            split_edges[split_name] = (split_ts[0], split_ts[-1])
        if not interval_diffs:
            raise DatasetIdentityError(
                field="split_embargo", expected=f">={horizon} purged bars",
                actual="cannot determine bar interval", dataset_id=dataset_id,
            )
        bar_interval_ns = int(np.median(np.asarray(interval_diffs, dtype=np.int64)))
        for left, right in (("train", "val"), ("val", "test")):
            gap_ns = int(
                (split_edges[right][0] - split_edges[left][1])
                .astype("timedelta64[ns]").astype(np.int64)
            )
            gap_bars = gap_ns / max(bar_interval_ns, 1)
            if gap_bars < horizon + 1:
                raise DatasetIdentityError(
                    field=f"split_embargo.{left}_{right}",
                    expected=f"gap >= {horizon + 1} bar intervals",
                    actual=f"{gap_bars:.2f} intervals",
                    dataset_id=dataset_id,
                )

        if sum(v[2] for v in actual_splits.values()) != int(reg["dataset_row_count"]):
            raise DatasetIdentityError(
                field="split_row_sum", expected=int(reg["dataset_row_count"]),
                actual=sum(v[2] for v in actual_splits.values()), dataset_id=dataset_id,
            )

        # السماح فقط بمعرّفات أعمدة آمنة، ثم اقتباسها صراحةً (لا f-string خام).
        if not all(re.fullmatch(r"[A-Za-z0-9_]+", n) for n in input_names):
            raise DatasetIdentityError(
                field="model_input_feature_names", expected="safe identifiers",
                actual=input_names, dataset_id=dataset_id,
            )
        f_select = ", ".join(f'"f_{name}"' for name in input_names)
        df = con.execute(
            "SELECT split, timestamp, CAST(y AS DOUBLE) AS y, sample_weight, "
            "o_open, o_high, o_low, "
            f"o_close, o_volume, {f_select} FROM training_dataset WHERE dataset_id=? "
            "ORDER BY timestamp",
            [dataset_id],
        ).df()
    finally:
        con.close()

    fcols = [f"f_{name}" for name in input_names]
    X = df[fcols].to_numpy(dtype=np.float64)
    y_raw = df["y"].to_numpy(dtype=np.float64)
    ohlcv = df[["o_open", "o_high", "o_low", "o_close", "o_volume"]].to_numpy(
        dtype=np.float64
    )
    sw = df["sample_weight"].to_numpy(dtype=np.float64)
    ts = df["timestamp"].to_numpy(dtype="datetime64[ns]").astype("datetime64[s]")
    splits = df["split"].to_numpy(dtype=object)
    if len(X) != int(reg["dataset_row_count"]):
        raise DatasetIdentityError(
            field="loaded_rows", expected=int(reg["dataset_row_count"]),
            actual=len(X), dataset_id=dataset_id,
        )
    # غير المنتهي = رفض كامل للـdataset؛ لا حذف صامت للصفوف.
    mask = (np.isfinite(X).all(axis=1) & np.isfinite(ohlcv).all(axis=1)
            & np.isfinite(sw) & np.isfinite(y_raw))
    if not bool(mask.all()):
        raise DatasetIdentityError(
            field="non_finite_rows", expected=0, actual=int((~mask).sum()),
            dataset_id=dataset_id,
        )
    y = y_raw.astype(np.int64)

    bundle = DatasetBundle(
        dataset_id=dataset_id,
        X=X, y=y, ohlcv=ohlcv, sample_weight=sw, timestamps=ts, split=splits,
        feature_names=list(input_names),
        registry=reg,
        content_hash=actual_hash,
    )
    _authorize(bundle)
    return bundle
