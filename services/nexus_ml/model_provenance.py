"""Model provenance guard — refuse to serve artifacts that no approved dataset explains.

Why this exists (edge audit, 2026-12-06)
----------------------------------------
``models_store/XAUUSD/traders_metadata.json`` advertised
``dataset_id = ds_2873c9c9c4f6c5bdc68ca862`` (a **40**-input contract) while the
artifact next to it (``xgboost_direction.json``) consumes **42** features, and
``trained_at`` (2026-11-23) precedes that dataset's approval (2026-11-29).
Its advertised win rate 0.699 / PF 3.62 fell to 0.48 / 0.95 out-of-sample.

The Dataset Gate protects training. This guard protects *serving*: an artifact
whose metadata cannot be tied to an approved registry row must not silently
drive decisions.

States
------
``verified``      metadata names an approved dataset with a matching contract.
``rejected``      metadata names a dataset that is missing/unapproved/mismatched.
``unverifiable``  registry could not be read (missing DB, lock, no metadata).
                  Callers fail **open** here: an unreadable registry is not
                  evidence of bad provenance, and crashing inference would be
                  worse than degrading to the rule-based fallback.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ALLOW_UNVERIFIED_ENV = "NEXUS_ALLOW_UNVERIFIED_MODELS"


@dataclass(frozen=True)
class ProvenanceVerdict:
    state: str                 # verified | rejected | unverifiable
    reason: str
    dataset_id: str | None = None
    expected_features: int | None = None
    registry_features: int | None = None

    @property
    def ok(self) -> bool:
        return self.state != "rejected"


def allow_unverified() -> bool:
    return os.getenv(ALLOW_UNVERIFIED_ENV, "0").strip().lower() in ("1", "true", "yes")


def _training_db_path() -> Path:
    raw = os.getenv("NEXUS_TRAINING_DB", "").strip() or "data/training.duckdb"
    path = Path(raw)
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parents[2] / path


def lookup_registry(dataset_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Read one ``dataset_registry`` row (read-only). Raises if DB is unreadable."""
    import duckdb

    path = db_path or _training_db_path()
    if not path.exists():
        raise FileNotFoundError(f"training DB not found: {path}")

    con = duckdb.connect(str(path), read_only=True)
    try:
        columns = [r[0] for r in con.execute("DESCRIBE dataset_registry").fetchall()]
        row = con.execute(
            "SELECT * FROM dataset_registry WHERE dataset_id = ?", [dataset_id]
        ).fetchone()
    finally:
        con.close()
    if row is None:
        return None
    return dict(zip(columns, row))


def verify_model_metadata(
    metadata_path: str | Path,
    expected_feature_count: int | None = None,
    db_path: Path | None = None,
) -> ProvenanceVerdict:
    """Compare an artifact's metadata with the dataset registry."""
    path = Path(metadata_path)
    if not path.exists():
        return ProvenanceVerdict("unverifiable", "no traders_metadata.json next to the artifact")

    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - malformed metadata is a real problem
        return ProvenanceVerdict("rejected", f"metadata unreadable: {exc}")

    dataset_id = str(meta.get("dataset_id") or "").strip()
    if not dataset_id:
        return ProvenanceVerdict("rejected", "metadata has no dataset_id")

    try:
        row = lookup_registry(dataset_id, db_path)
    except Exception as exc:  # noqa: BLE001 - registry unavailable
        return ProvenanceVerdict(
            "unverifiable", f"dataset registry unreadable: {exc}", dataset_id=dataset_id
        )

    if row is None:
        return ProvenanceVerdict(
            "rejected", f"dataset_id {dataset_id} is not in the registry", dataset_id=dataset_id
        )

    status = str(row.get("dataset_status") or "").lower()
    if status != "approved":
        return ProvenanceVerdict(
            "rejected", f"dataset_id {dataset_id} status is '{status}', not approved",
            dataset_id=dataset_id,
        )

    names_json = row.get("model_input_feature_names_json") or "[]"
    try:
        registry_features = len(json.loads(names_json))
    except Exception:  # noqa: BLE001
        registry_features = None

    if (
        expected_feature_count is not None
        and registry_features is not None
        and int(expected_feature_count) != int(registry_features)
    ):
        return ProvenanceVerdict(
            "rejected",
            f"artifact consumes {expected_feature_count} features but approved dataset "
            f"{dataset_id} declares {registry_features}",
            dataset_id=dataset_id,
            expected_features=int(expected_feature_count),
            registry_features=registry_features,
        )

    return ProvenanceVerdict(
        "verified",
        f"dataset {dataset_id} approved with {registry_features} model inputs",
        dataset_id=dataset_id,
        expected_features=expected_feature_count,
        registry_features=registry_features,
    )
