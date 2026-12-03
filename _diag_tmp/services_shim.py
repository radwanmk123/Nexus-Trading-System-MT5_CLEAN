"""Scratch shim (agent 07) — loads verbatim _generate_folds / walk_forward_splits."""
from __future__ import annotations

import ast
import textwrap
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _get_source(path: Path, cls_name: str | None, fn_name: str) -> str:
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


TRAIN_SRC = _get_source(
    ROOT / "services" / "nexus_ml" / "training.py", "WalkForwardTrainer", "_generate_folds",
)
BASE_SRC = _get_source(ROOT / "scripts" / "train_baseline.py", None, "walk_forward_splits")

TRAIN_SRC = textwrap.dedent(TRAIN_SRC)
BASE_SRC = textwrap.dedent(BASE_SRC)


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


def make_trainer_folds(timestamps, **overrides) -> list:
    ns: dict = {
        "np": np,
        "np_isin": np.isin,
        "np_array": np.array,
        "np_unique": np.unique,
        "list": list,
        "tuple": tuple,
        "logger": type("L", (), {"info": staticmethod(lambda *a, **k: None)})(),
    }
    exec(TRAIN_SRC, ns)
    generate_folds = ns["_generate_folds"]

    class FakeTrainer:
        pass

    t = FakeTrainer()
    t.cfg = WFConfig(**overrides)
    t._generate_folds = generate_folds.__get__(t)
    return list(t._generate_folds(np.array(timestamps, dtype="datetime64[M]")))


def make_walk_forward_splits(timestamps, train_months=6, val_months=1, step_months=1):
    ns = {"pd": pd, "np": np}
    exec(BASE_SRC, ns)
    return list(ns["walk_forward_splits"](pd.Series(timestamps), train_months=train_months, val_months=val_months))
