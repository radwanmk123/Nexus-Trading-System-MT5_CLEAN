"""Agent 7 — synthetic repro for walk-forward splitter audit.

Extracts the REAL production split logic (verbatim source) from:
  - services/nexus_ml/training.py        -> WalkForwardTrainer._generate_folds
  - scripts/train_baseline.py            -> walk_forward_splits

and runs it on synthetic month-series plus the real dataset timestamps.
"""
from __future__ import annotations

import ast
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def get_source(path: Path, cls_name: str | None, fn_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    if cls_name is None:
        fn = next(
            n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn_name
        )
    else:
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
        fn = next(
            n for n in cls.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn_name
        )
    return ast.get_source_segment(src, fn)


TRAIN_SRC = get_source(
    ROOT / "services" / "nexus_ml" / "training.py", "WalkForwardTrainer", "_generate_folds",
)
BASE_SRC = get_source(ROOT / "scripts" / "train_baseline.py", None, "walk_forward_splits")

from services_shim import make_trainer_folds, make_walk_forward_splits  # noqa: E402


@dataclass
class WFConfig:
    train_months: int = 6
    val_months: int = 1
    step_months: int = 1
    min_train_samples: int = 2000
    min_val_samples: int = 300
    model_dir: str = "./models_store"
    mlflow_experiment: str = "nexus_ml_walk_forward"
    seq_len: int = 20


def periods_for(ts: np.ndarray, train_mask, val_mask) -> dict:
    arr = np.asarray(ts)
    tr_idx = np.nonzero(train_mask)[0]
    va_idx = np.nonzero(val_mask)[0]
    return {
        "train_start": str(arr[tr_idx[0]]) if len(tr_idx) else None,
        "train_end": str(arr[tr_idx[-1]]) if len(tr_idx) else None,
        "val_start": str(arr[va_idx[0]]) if len(va_idx) else None,
        "val_end": str(arr[va_idx[-1]]) if len(va_idx) else None,
        "n_train": int(len(tr_idx)),
        "n_val": int(len(va_idx)),
    }


def main() -> None:
    out: dict = {"synthetic": {}, "synthetic_gap": {}, "real": {}}

    months = np.arange(
        np.datetime64("2022-01-01", "M"), np.datetime64("2027-01-01", "M"), dtype="datetime64[M]",
    )
    synth = np.repeat(months, 20).astype("datetime64[s]")
    folds = make_trainer_folds(synth)
    out["synthetic"] = {
        "n_folds": len(folds),
        "folds": [
            {**periods_for(synth, tr, va), "n_train_rows": int(tr.sum()), "n_val_rows": int(va.sum())}
            for tr, va in folds
        ],
    }

    months2 = np.delete(
        np.arange(np.datetime64("2022-01-01", "M"), np.datetime64("2027-01-01", "M"), dtype="datetime64[M]"),
        14,
    )
    synth2 = np.repeat(months2, 20).astype("datetime64[s]")
    folds2 = make_trainer_folds(synth2)
    out["synthetic_gap"] = {
        "n_folds": len(folds2),
        "folds": [
            {**periods_for(synth2, tr, va), "n_train_rows": int(tr.sum()), "n_val_rows": int(va.sum())}
            for tr, va in folds2
        ],
    }

    try:
        import duckdb

        con = duckdb.connect(str(ROOT / "data" / "training.duckdb"), read_only=True)
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        tbl = "training_dataset" if "training_dataset" in tables else "ohlcv"
        rows = con.execute(f"SELECT timestamp FROM {tbl} ORDER BY timestamp").fetchall()
        con.close()
        ts_real = np.array([r[0] for r in rows], dtype="datetime64[s]")
        real_folds = make_trainer_folds(ts_real)
        out["real"] = {
            "n_rows": int(len(ts_real)),
            "min": str(ts_real[0]),
            "max": str(ts_real[-1]),
            "n_unique_months": int(len(np.unique(ts_real.astype("datetime64[M]")))),
            "n_folds": len(real_folds),
            "folds": [
                {**periods_for(ts_real, tr, va), "n_train_rows": int(tr.sum()), "n_val_rows": int(va.sum())}
                for tr, va in real_folds
            ],
        }
    except Exception as e:  # noqa: BLE001
        out["real"] = {"error": f"{type(e).__name__}: {e}"}

    text = json.dumps(out, indent=2, default=str)
    tmpdir = Path(os.environ.get("DIAG_TMP_DIR", ROOT / "_diag_tmp"))
    tmpdir.mkdir(parents=True, exist_ok=True)
    (tmpdir / "repro_split_report.json").write_text(text, encoding="utf-8")
    print(text[:9000])


if __name__ == "__main__":
    main()
