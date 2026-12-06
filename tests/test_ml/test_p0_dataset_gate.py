"""P0 — بوابة Dataset إلزامية، حتميةContent Hash، وإغلاق مسارات التدريب.

الاختبارات تعمل على DuckDB مؤقت فقط. لا خدمات، لا قاعدة حية، لا تدريب فعلي.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.nexus_ml import dataset_gate as gate  # noqa: E402

# تجنّب تحميل services.nexus_ml.traders.__init__ (يستورد torch/xgboost) أثناء الاختبار.
_spec = importlib.util.spec_from_file_location(
    "p0_base_trader", ROOT / "services" / "nexus_ml" / "traders" / "base_trader.py"
)
_base_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _base_module
assert _spec.loader is not None
_spec.loader.exec_module(_base_module)
BaseModelTrader = _base_module.BaseModelTrader

SYMBOL = "XAUUSD"
TIMEFRAME = "M5"
LABEL_CONFIG = {
    "mode": "future1", "horizon": 1, "tp_atr": 1.5, "sl_atr": 1.0,
    "cost": 0.30, "with_spread": False, "with_economic": True,
}
SPLIT_RATIOS = [0.70, 0.15, 0.15]
SCHEMA_VERSION = 2
DATA_SOURCE = "broker_files+live_duckdb"


def _training_ddl() -> str:
    cols = [
        "dataset_id VARCHAR", "schema_version INTEGER", "feature_schema_hash VARCHAR",
        "data_source VARCHAR", "created_at TIMESTAMP", "split VARCHAR",
        "timestamp TIMESTAMP", "y INTEGER", "sample_weight DOUBLE",
        "horizon_bars INTEGER", "o_open DOUBLE", "o_high DOUBLE", "o_low DOUBLE",
        "o_close DOUBLE", "o_volume DOUBLE",
    ]
    cols += [f"f_{n} DOUBLE" for n in gate.BUILD_FEATURE_NAMES_43]
    return "CREATE TABLE training_dataset (" + ", ".join(cols) + ")"


def _registry_ddl() -> str:
    return (ROOT / "migrations" / "p0_dataset_registry.sql").read_text(encoding="utf-8")


def _connect(db: str):
    return duckdb.connect(db)


@pytest.fixture
def registry_db(tmp_path: Path) -> dict:
    """DuckDB معزول فيه training_dataset + dataset_registry كاملين."""
    db = str(tmp_path / "training.duckdb")
    con = _connect(db)
    con.execute(_training_ddl())
    con.execute(_registry_ddl())

    # One full horizon bar is purged at each train/val boundary:
    # train indices 0..14, embargo 15, val 16..18, embargo 19, test 20..23.
    raw_n = 24
    t0 = datetime(2026, 1, 1, 0, 0, 0)
    raw_timestamps = [t0 + timedelta(minutes=5 * i) for i in range(raw_n)]
    keep = list(range(15)) + list(range(16, 19)) + list(range(20, 24))
    timestamps = [raw_timestamps[i] for i in keep]
    n = len(timestamps)
    splits = ["train"] * 15 + ["val"] * 3 + ["test"] * 4
    created = datetime.now(timezone.utc).replace(tzinfo=None)

    fhash = gate.feature_schema_hash(SYMBOL, list(gate.BUILD_FEATURE_NAMES_43))
    reg = {
        "dataset_id": "",
        "schema_version": SCHEMA_VERSION,
        "symbol": SYMBOL,
        "timeframe": TIMEFRAME,
        "data_source": DATA_SOURCE,
        "dataset_feature_names_json": json.dumps(list(gate.BUILD_FEATURE_NAMES_43)),
        "feature_schema_hash": fhash,
        "label_config_json": json.dumps(LABEL_CONFIG, sort_keys=True),
        "label_config_hash": gate.label_config_hash(LABEL_CONFIG),
        "split_ratios_json": json.dumps(SPLIT_RATIOS),
        "dataset_min_ts": timestamps[0],
        "dataset_max_ts": timestamps[-1],
        "dataset_row_count": n,
        "source_database": db,
        "source_table": "ohlcv",
        "source_min_ts": None,
        "source_max_ts": None,
        "train_start": timestamps[0],
        "train_end": timestamps[14],
        "val_start": timestamps[15],
        "val_end": timestamps[17],
        "test_start": timestamps[18],
        "test_end": timestamps[-1],
        "model_input_feature_names_json": json.dumps(
            list(gate.MODEL_INPUT_FEATURE_NAMES_40)
        ),
        "horizon_bars": int(LABEL_CONFIG["horizon"]),
        "content_hash": "",
        "created_at": created,
        "dataset_status": "approved",
        "approved_by": "P0-TEST",
        "approved_at": created,
        "superseded_by": None,
        "rejection_reason": None,
    }
    reg["dataset_id"] = gate.dataset_id_for(reg)

    rows = []
    for i, ts in enumerate(timestamps):
        o = 100.0 + i * 0.1
        features = [float(i + 1) + j * 0.01 for j in range(43)]
        rows.append([
            reg["dataset_id"], SCHEMA_VERSION, fhash, DATA_SOURCE, created,
            splits[i], ts, i % 2, 1.0, 1, o, o + 1.0, o - 1.0, o + 0.2,
            1000.0 + i, *features,
        ])
    placeholders = ", ".join(["?"] * len(rows[0]))
    con.executemany(f"INSERT INTO training_dataset VALUES ({placeholders})", rows)
    # content_hash يفتح اتصال read_only؛ لا يجوز أن يبقى كاتب مفتوحاً على نفس الملف.
    con.close()
    reg["content_hash"] = gate.content_hash(db, reg["dataset_id"])
    con = _connect(db)

    cols = list(reg)
    con.execute(
        f"INSERT INTO dataset_registry ({', '.join(cols)}) "
        f"VALUES ({', '.join(['?'] * len(cols))})",
        [reg[c] for c in cols],
    )
    con.close()
    gate.reset_authorization()
    yield {"db": db, "dataset_id": reg["dataset_id"], "registry": reg, "n": n}
    gate.reset_authorization()


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _func_src(rel: str, name: str) -> str:
    src = _src(rel)
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return "\n".join(src.splitlines()[node.lineno - 1:node.end_lineno])
    raise AssertionError(f"function not found: {rel}:{name}")


def _guard_precedes(rel: str, func: str, guard: str, pattern: str) -> None:
    body = _func_src(rel, func)
    g = body.find(guard)
    t = re.search(pattern, body)
    assert g >= 0, f"missing guard {guard!r} in {rel}:{func}"
    assert t is not None, f"no training marker in {rel}:{func}"
    assert g < t.start(), f"guard must run before model marker in {rel}:{func}"


# ── 1. العقد والحتمية ────────────────────────────────────────────────────────

def test_feature_contract_43_40_and_known_hashes() -> None:
    assert len(gate.BUILD_FEATURE_NAMES_43) == 43
    assert len(gate.MODEL_INPUT_FEATURE_NAMES_40) == 40
    assert not any(n.startswith("eco_") for n in gate.MODEL_INPUT_FEATURE_NAMES_40)
    assert gate.MODEL_INPUT_FEATURE_NAMES_40 == tuple(
        n for n in gate.BUILD_FEATURE_NAMES_43 if not n.startswith("eco_")
    )
    assert gate.feature_schema_hash(SYMBOL, list(gate.BUILD_FEATURE_NAMES_43)) == (
        "5787defa98ed99e0"
    )
    assert gate.feature_schema_hash(SYMBOL, list(gate.MODEL_INPUT_FEATURE_NAMES_40)) == (
        "c4784a8db339f1d8"
    )


def test_content_hash_deterministic_and_tamper_proof(registry_db: dict) -> None:
    db = registry_db["db"]
    dsid = registry_db["dataset_id"]
    h1 = gate.content_hash(db, dsid)
    h2 = gate.content_hash(db, dsid)
    assert h1 == h2 == registry_db["registry"]["content_hash"]
    assert len(h1) == 64

    con = _connect(db)
    con.execute(
        "UPDATE training_dataset SET f_rsi=f_rsi+1 WHERE dataset_id=? AND split='test'",
        [dsid],
    )
    con.close()
    assert gate.content_hash(db, dsid) != h1

    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset(dsid, db_path=db)
    assert exc.value.field == "content_hash"
    assert gate.get_authorized_bundle() is None


# ── 2. الفرض المركزي ─────────────────────────────────────────────────────────

def test_approved_dataset_loads_40_features_and_authorizes(registry_db: dict) -> None:
    bundle = gate.require_approved_dataset(
        registry_db["dataset_id"], SYMBOL, TIMEFRAME, db_path=registry_db["db"]
    )
    assert bundle.X.shape == (registry_db["n"], 40)
    assert bundle.y.shape == (registry_db["n"],)
    assert bundle.ohlcv.shape == (registry_db["n"], 5)
    assert bundle.feature_names == list(gate.MODEL_INPUT_FEATURE_NAMES_40)
    assert set(bundle.split) == {"train", "val", "test"}
    assert gate.get_authorized_bundle() is bundle
    gate.assert_training_authorized()


def test_unapproved_dataset_is_rejected(registry_db: dict) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    con = _connect(db)
    con.execute(
        "UPDATE dataset_registry SET dataset_status='valid', approved_by=NULL, "
        "approved_at=NULL WHERE dataset_id=?", [dsid]
    )
    con.close()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset(dsid, db_path=db)
    assert exc.value.field == "dataset_status"
    assert gate.get_authorized_bundle() is None


def test_allowlisted_owner_delegation_is_accepted(
    registry_db: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    monkeypatch.setenv(gate.DELEGATION_ALLOWLIST_ENV, "handbook_boot_20261129")
    con = _connect(db)
    con.execute(
        "UPDATE dataset_registry SET approved_by=? WHERE dataset_id=?",
        [f"{gate.DELEGATION_APPROVAL_PREFIX}handbook_boot_20261129", dsid],
    )
    con.close()
    bundle = gate.require_approved_dataset(dsid, SYMBOL, TIMEFRAME, db_path=db)
    assert bundle.X.shape == (registry_db["n"], 40)


def test_unlisted_owner_delegation_is_rejected(
    registry_db: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    monkeypatch.delenv(gate.DELEGATION_ALLOWLIST_ENV, raising=False)
    con = _connect(db)
    con.execute(
        "UPDATE dataset_registry SET approved_by=? WHERE dataset_id=?",
        [f"{gate.DELEGATION_APPROVAL_PREFIX}invented_token", dsid],
    )
    con.close()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset(dsid, db_path=db)
    assert exc.value.field == "approved_by/approved_at"
    assert gate.get_authorized_bundle() is None


def test_wrong_feature_contract_is_rejected(registry_db: dict) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    names = list(gate.BUILD_FEATURE_NAMES_43)[:-1]
    con = _connect(db)
    con.execute(
        "UPDATE dataset_registry SET dataset_feature_names_json=? WHERE dataset_id=?",
        [json.dumps(names), dsid],
    )
    con.close()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset(dsid, db_path=db)
    assert exc.value.field == "dataset_feature_names"
    assert gate.get_authorized_bundle() is None


def test_recomputed_identity_must_match(registry_db: dict) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    con = _connect(db)
    con.execute(
        "UPDATE dataset_registry SET dataset_id=? WHERE dataset_id=?",
        ["ds_tampered_identity", dsid],
    )
    con.close()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset("ds_tampered_identity", db_path=db)
    assert exc.value.field == "dataset_id(recomputed)"


def test_missing_registry_fails_closed(registry_db: dict) -> None:
    db, dsid = registry_db["db"], registry_db["dataset_id"]
    con = _connect(db)
    con.execute("DROP TABLE dataset_registry")
    con.close()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset(dsid, db_path=db)
    assert exc.value.field == "registry"


def test_missing_id_fails_closed() -> None:
    with pytest.raises(gate.DatasetIdentityError) as exc:
        gate.require_approved_dataset("")
    assert exc.value.field == "dataset_id"


# ── 3. الحارس عند النموذج ────────────────────────────────────────────────────

def test_base_trader_wraps_every_subclass_train(tmp_path: Path, registry_db: dict) -> None:
    class _DummyTrader(BaseModelTrader):
        def __init__(self) -> None:
            super().__init__("ml", "dummy", model_dir=str(tmp_path / "traders"))
            self.calls = 0

        def train(self, X, y, **kwargs):  # type: ignore[no-untyped-def]
            self.calls += 1
            return {"ok": 1.0}

        def predict(self, X, session):  # type: ignore[no-untyped-def]
            raise NotImplementedError

        def save(self, path=None):  # type: ignore[no-untyped-def]
            return None

        def load(self, path=None):  # type: ignore[no-untyped-def]
            return False

    gate.reset_authorization()
    trader = _DummyTrader()
    with pytest.raises(gate.DatasetIdentityError) as exc:
        trader.train(np.zeros((2, 1)), np.zeros(2))
    assert exc.value.field == "training_authorization"
    assert trader.calls == 0

    gate.require_approved_dataset(
        registry_db["dataset_id"], db_path=registry_db["db"]
    )
    trader.train(np.zeros((2, 1)), np.zeros(2))
    assert trader.calls == 1


def test_model_level_guards_precede_training_calls() -> None:
    gate.reset_authorization()
    _guard_precedes(
        "services/nexus_ml/training.py", "train_all_models",
        "assert_training_authorized()", r"self\._train_xgboost\(",
    )
    _guard_precedes(
        "services/nexus_ml/models/hmm_regime.py", "fit",
        "assert_training_authorized()", r"\.fit\(|_model\.fit\(",
    )
    _guard_precedes(
        "services/nexus_ml/traders/rl_lifecycle.py", "train",
        "assert_training_authorized()", r"_build_lifecycle_net\(",
    )
    # كل نموذج داخلي يحمل حارساً مباشراً على train/fit، لا بحكم المستدعي فقط.
    for rel in (
        "services/nexus_ml/models/xgboost_direction.py",
        "services/nexus_ml/models/lightgbm_regime.py",
        "services/nexus_ml/models/lstm_sequence.py",
        "services/nexus_ml/models/isolation_anomaly.py",
        "services/nexus_ml/models/random_forest_features.py",
    ):
        tree = ast.parse(_src(rel))
        methods = [
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name in ("train", "fit")
        ]
        assert methods, f"no train/fit in {rel}"
        assert all(
            any(isinstance(d, ast.Name) and d.id == "guard" for d in n.decorator_list)
            or "assert_training_authorized()" in _func_src(rel, n.name)
            for n in methods
        ), f"{rel}: train/fit must be guarded"

    base = _src("services/nexus_ml/traders/base_trader.py")
    assert "__init_subclass__" in base
    assert "cls.train = _guarded_train" in base
    assert "assert_training_authorized()" in base
    with pytest.raises(gate.DatasetIdentityError):
        gate.assert_training_authorized()


def test_authorization_is_bound_and_consumed(registry_db: dict) -> None:
    bundle = gate.require_approved_dataset(
        registry_db["dataset_id"], db_path=registry_db["db"]
    )
    with pytest.raises(gate.DatasetIdentityError) as wrong_id:
        gate.assert_training_authorized(expected_dataset_id="ds_other")
    assert wrong_id.value.field == "training_authorization.dataset_id"
    with pytest.raises(gate.DatasetIdentityError) as wrong_rows:
        gate.assert_training_authorized(expected_rows=1)
    assert wrong_rows.value.field == "training_authorization.rows"

    gate.assert_training_authorized(expected_dataset_id=bundle.dataset_id,
                                    expected_rows=len(bundle.y))
    assert gate.consume_authorization() is bundle
    assert gate.get_authorized_bundle() is None
    with pytest.raises(gate.DatasetIdentityError):
        gate.assert_training_authorized()


# ── 4. إغلاق مسارات التدريب الـ23 ───────────────────────────────────────────

PATH_CHECKS = [
    # (الاسم, الملف, مقاطع مطلوبة, مقاطع ممنوعة)
    ("main:/api/ml/train", "services/nexus_ml/main.py",
     ["dataset_id: str = Field(min_length=1)", "require_approved_dataset("], []),
    ("main:_auto_retrain_loop", "services/nexus_ml/main.py",
     ['disabled_path("main._auto_retrain_loop")'],
     ["asyncio.create_task(_auto_retrain_loop())"]),
    ("traders_api:/api/traders/train", "services/nexus_ml/traders_api.py",
     ["dataset_id: str = Field(min_length=1)",
      "require_approved_dataset(req.dataset_id, sym.strip().upper(), tf)"],
     []),
    ("traders_api:_auto_retrain_callback", "services/nexus_ml/traders_api.py",
     ['disabled_path("traders_api._auto_retrain_callback")'], []),
    ("traders_api:startup_bootstrap", "services/nexus_ml/traders_api.py",
     ["لا تدريب تلقائي عند الإقلاع"], []),
    ("traders_api:lifecycle_retrain", "services/nexus_ml/traders_api.py",
     ['disabled_path("traders_api._retrain_lifecycle_if_enough_data")'], []),
    ("traders_api:hmm_real_retrain", "services/nexus_ml/traders_api.py",
     ['disabled_path("traders_api._retrain_hmm_on_real_data")'], []),
    ("traders_api:hmm_synthetic_bootstrap", "services/nexus_ml/traders_api.py",
     ['disabled_path("traders_api._bootstrap_hmm_regime")'],
     ["_generate_synthetic_data()"]),
    ("scripts:train_traders_clean:ML", "scripts/train_traders_clean.py",
     ['--dataset-id", required=True', "require_approved_dataset("],
     ["build_dataset(args.symbol, args.timeframe)"]),
    ("scripts:train_traders_clean:DL", "scripts/train_traders_clean.py",
     ['--dataset-id", required=True', "require_approved_dataset("],
     ["build_dataset(args.symbol, args.timeframe)"]),
    ("scripts:train_traders_clean:RL", "scripts/train_traders_clean.py",
     ['--dataset-id", required=True', "require_approved_dataset("],
     ["build_dataset(args.symbol, args.timeframe)"]),
    ("scripts:train_ensemble_from_dataset", "scripts/train_ensemble_from_dataset.py",
     ['--dataset-id", required=True', "require_approved_dataset("],
     ["ORDER BY max(created_at) DESC LIMIT 1"]),
    ("scripts:train_lstm", "scripts/train_lstm.py",
     ['--dataset-id", required=True', "require_approved_dataset("],
     ["build_dataset("]),
    ("scripts:train_baseline", "scripts/train_baseline.py",
     ['disabled_path("scripts.train_baseline")'], []),
    ("scripts:train_m01_honest", "scripts/train_m01_honest.py",
     ['disabled_path("scripts.train_m01_honest")'], []),
    ("scripts:retrain_hmm_real", "scripts/retrain_hmm_real.py",
     ['disabled_path("scripts.retrain_hmm_real")'], []),
    ("scripts:backtest_strategy", "scripts/backtest_strategy.py",
     ['disabled_path("scripts.backtest_strategy")'], []),
    ("bootstrap_ensemble:http_trigger", "bootstrap_ensemble.py",
     ['disabled_path("bootstrap_ensemble")'], []),
    ("_diag_tmp:retrain_all_models", "_diag_tmp/retrain_all_models.py",
     ['disabled_path("_diag_tmp.retrain_all_models")'], []),
    ("_diag_tmp:retrain_rl", "_diag_tmp/retrain_rl.py",
     ['disabled_path("_diag_tmp.retrain_rl")'], []),
    ("_diag_tmp:retrain_rl2", "_diag_tmp/retrain_rl2.py",
     ['disabled_path("_diag_tmp.retrain_rl2")'], []),
    ("_diag_tmp:retrain_rl3", "_diag_tmp/retrain_rl3.py",
     ['disabled_path("_diag_tmp.retrain_rl3")'], []),
    ("_diag_tmp:repro_small_train", "_diag_tmp/repro_small_train.py",
     ['disabled_path("_diag_tmp.repro_small_train")'], []),
]


def test_all_23_training_paths_are_gated_or_disabled() -> None:
    # 22 استدعاءً مباشراً + 1 محفّز HTTP. ثلاثة استدعاءات ML/DL/RL في نفس الملف
    # تُعدّ ثلاثة مسارات مستقلة، وخمسة نماذج داخلية تُغطّى بحارس train_all_models.
    assert len(PATH_CHECKS) == 23
    for label, rel, required, forbidden in PATH_CHECKS:
        text = _src(rel)
        for snippet in required:
            assert snippet in text, f"{label}: missing {snippet!r}"
        for snippet in forbidden:
            assert snippet not in text, f"{label}: forbidden {snippet!r}"

    clean = _src("scripts/train_traders_clean.py")
    assert clean.count("= ml.train(") + clean.count("= dl.train(") + clean.count("= rl.train(") == 3
    ensemble = _src("scripts/train_ensemble_from_dataset.py")
    assert "trainer.train_all_models(" in ensemble
    main_src = _src("services/nexus_ml/main.py")
    assert main_src.count("trainer.train_all_models(") == 2  # مباشر + auto (مُعطَّل)
    traders = _src("services/nexus_ml/traders_api.py")
    assert traders.count("trader.train(") == 3  # ml/dl/rl
    startup = _func_src("services/nexus_ml/traders_api.py", "startup_traders")
    assert "_run_training(" not in startup
    assert "_bootstrap_hmm_regime(" not in startup
    assert "_retrain_lifecycle_if_enough_data(" not in startup


def test_no_training_fallback_sources_remain() -> None:
    traders = _src("services/nexus_ml/traders_api.py")
    assert "NEXUS_ALLOW_SYNTHETIC_TRAINING" not in traders
    assert "NEXUS_TRAIN_FORCE_REDIS" not in traders
    assert "NEXUS_TRAIN_DATASET_ID" not in traders
    assert re.search(r"_generate_synthetic_data\s*\(", traders) is None
    assert "ORDER BY created_at DESC LIMIT 1" not in traders

    fetch = _func_src("services/nexus_ml/traders_api.py", "_fetch_training_data")
    assert "lrange" not in fetch
    assert "require_approved_dataset" not in fetch  # يستهلك التفويض الممنوح متزامناً
    assert "get_authorized_bundle" in fetch

    main_fetch = _func_src("services/nexus_ml/main.py", "_fetch_training_data")
    assert "lrange" not in main_fetch
    assert "get_authorized_bundle" in main_fetch


def test_hardening_guards_present() -> None:
    src = _src("services/nexus_ml/dataset_gate.py")
    for marker in (
        "ContextVar(", "approved_by/approved_at", "non_finite_rows",
        "split_row_sum", "loaded_rows", 're.fullmatch(r"[A-Za-z0-9_]+", n)',
        "consume_authorization", "MODEL_INPUT_FEATURE_NAMES_40",
    ):
        assert marker in src, f"gate hardening missing: {marker}"
    proxy = _src("services/nexus_api/routers/ml.py")
    assert proxy.count("_require_dataset_id(body)") == 2
    assert "force retrain disabled" in proxy
    assert "force retrain disabled" in _src("services/nexus_ml/traders_api.py")
    assert "timeframe: str = Field(min_length=1)" in _src("services/nexus_ml/main.py")


def test_migration_artifacts_exist_without_live_execution() -> None:
    ddl = _registry_ddl()
    assert "CREATE TABLE IF NOT EXISTS dataset_registry" in ddl
    assert ddl.count("-- ") >= 32
    migration = _src("migrations/p0_registry_migration.py")
    assert "read_only=True" in migration
    assert '"dataset_status": "valid"' in migration
    assert '"approved_by": None' in migration
