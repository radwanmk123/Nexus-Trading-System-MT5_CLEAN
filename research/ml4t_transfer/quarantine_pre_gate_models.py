"""Quarantine the pre-gate model bundle (edge audit, 2026-12-06).

Why
---
The bundle beside ``models_store/XAUUSD/traders_metadata.json`` cannot be tied
to an approved dataset:

  * metadata names              ds_2873c9c9c4f6c5bdc68ca862  -> 40 model inputs
  * the artifact consumes        42 features
  * metadata trained_at          2026-11-23  -> 6 days BEFORE that dataset was
                                 approved (2026-11-29)
  * its advertised metrics       WR 0.699 / PF 3.62 / Sharpe 42.5 (in-sample)
  * measured out-of-sample       WR 0.48 / PF 0.95 / AUC 0.512

Behaviour
---------
Files are MOVED (not deleted) into ``quarantine/pre_gate_20261130/`` with a
SHA-256 manifest, so restoration is a single copy back. ``feature_names.json``
stays (it is a schema, not a model) and ``lstm_sequence.pt`` stays (it carries
honest validation metrics, 0.4918, and is not part of the false-edge claim).

Usage:
    python research/ml4t_transfer/quarantine_pre_gate_models.py --dry-run
    python research/ml4t_transfer/quarantine_pre_gate_models.py --apply
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "models_store" / "XAUUSD"
TARGET = MODEL_DIR / "quarantine" / "pre_gate_20261130"

ARTIFACTS = (
    "xgboost_direction.json",
    "lgbm_regime.txt",
    "rf_features.joblib",
    "isolation_anomaly.joblib",
    "traders_metadata.json",
)

REASON = {
    "xgboost_direction.json": (
        "42 features vs metadata dataset ds_2873 (40 inputs); trained_at "
        "2026-11-23 predates approval 2026-11-29; in-sample PF 3.62 collapsed "
        "to 0.95 out-of-sample (AUC 0.512)"
    ),
    "lgbm_regime.txt": "same pre-gate bundle; no approved-dataset provenance",
    "rf_features.joblib": "same pre-gate bundle; no approved-dataset provenance",
    "isolation_anomaly.joblib": "same pre-gate bundle; no approved-dataset provenance",
    "traders_metadata.json": (
        "the provenance record that contradicts the artifacts it describes "
        "(dataset contract and training date)"
    ),
}

KEEP = {
    "feature_names.json": "schema only — still needed for feature alignment",
    "lstm_sequence.pt": "kept: separate artifact, honest val_acc 0.4918, not in the false-edge claim",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="perform the move")
    parser.add_argument("--dry-run", action="store_true", help="report only (default)")
    args = parser.parse_args()
    apply = args.apply and not args.dry_run

    if not MODEL_DIR.exists():
        raise SystemExit(f"model dir not found: {MODEL_DIR}")

    present = [name for name in ARTIFACTS if (MODEL_DIR / name).exists()]
    print(f"model dir : {MODEL_DIR}")
    print(f"target    : {TARGET}")
    print(f"mode      : {'APPLY' if apply else 'DRY-RUN'}")
    print(f"artifacts : {len(present)}/{len(ARTIFACTS)} present")

    manifest: dict[str, object] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "pre-gate bundle cannot be tied to an approved dataset (2026-12-06 edge audit)",
        "report": "reports/agent-audits/2026-12-06_edge_audit_and_repair.md",
        "artifacts": [],
        "kept": KEEP,
    }

    if apply:
        TARGET.mkdir(parents=True, exist_ok=True)

    for name in present:
        src = MODEL_DIR / name
        digest = sha256(src)
        size = src.stat().st_size
        entry = {
            "file": name,
            "sha256": digest,
            "bytes": size,
            "reason": REASON.get(name, "pre-gate bundle"),
        }
        manifest["artifacts"].append(entry)
        print(f"  {name:28s} {size:>10,} bytes  {digest[:16]}…")
        if apply:
            shutil.move(str(src), str(TARGET / name))

    if apply:
        (TARGET / "MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nmoved {len(present)} files -> {TARGET}")
        print(f"manifest written: {TARGET / 'MANIFEST.json'}")
        remaining = sorted(p.name for p in MODEL_DIR.iterdir() if p.is_file())
        print(f"remaining files in model dir: {remaining}")
    else:
        print("\nno change (dry-run). Re-run with --apply to move.")


if __name__ == "__main__":
    main()
