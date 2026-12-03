"""Agent 7 — run both production splitters over an H1-covering series; compare to logs/train_t73.log."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services_shim import make_trainer_folds, make_walk_forward_splits


def h1_timestamps(start: str = "2022-01-01", periods: int = 46000) -> pd.Series:
    ts = pd.date_range(start, periods=periods, freq="1H", tz="UTC")
    return ts


def trainer_periods(ts: np.ndarray, folds: list) -> list[dict]:
    arr = np.asarray(ts)
    out = []
    for tr, va in folds:
        tr_idx = np.nonzero(tr)[0]
        va_idx = np.nonzero(va)[0]
        out.append({
            "train_start": str(arr[tr_idx[0]]), "train_end": str(arr[tr_idx[-1]]),
            "val_start": str(arr[va_idx[0]]), "val_end": str(arr[va_idx[-1]]),
            "n_train": int(len(tr_idx)), "n_val": int(len(va_idx)),
        })
    return out


def main() -> None:
    ts = h1_timestamps()
    folds_tf = make_trainer_folds(ts.to_numpy())
    folds_base = make_walk_forward_splits(ts, train_months=6, val_months=1, step_months=1)

    tf_rows = trainer_periods(ts.to_numpy(), folds_tf)
    base_rows = []
    for tr, va in folds_base:
        arr = np.asarray(ts.to_numpy())[np.asarray(tr).astype(bool)]
        # rebuild properly
        idx_tr = np.asarray(tr, dtype=bool).nonzero()[0]
        idx_va = np.asarray(va, dtype=bool).nonzero()[0]
        base_rows.append({
            "train_start": str(ts.to_numpy()[idx_tr[0]]), "train_end": str(ts.to_numpy()[idx_tr[-1]]),
            "val_start": str(ts.to_numpy()[idx_va[0]]), "val_end": str(ts.to_numpy()[idx_va[-1]]),
            "n_train": int(len(idx_tr)), "n_val": int(len(idx_va)),
        })

    report = {"trainer_version": tf_rows, "baseline_version": base_rows}
    Path("_diag_tmp/agent07_h1_report.json").write_text(json.dumps(report, indent=2, default=str))
    print("TRAINER FOLDS:", len(tf_rows))
    for r in tf_rows[:3] + tf_rows[-3:]:
        print("  TF", r)
    print("BASELINE FOLDS:", len(base_rows))
    for r in base_rows[:3] + base_rows[-3:]:
        print("  BASE", r)

    # anomaly check for baseline version vs log
    log_folds = []
    import re
    for line in Path("logs/train_t73.log").read_text(encoding="utf-8").splitlines():
        m = re.match(r'^\{"n".*"fold": (\d+)', line)
        if not m:
            continue
        fold_no = int(m.group(1))
        obj = json.loads(line)
        log_folds.append({
            "fold": fold_no,
            "train_start": obj["train_period"].split("\u2192")[0],
            "train_end": obj["train_period"].split("\u2192")[1],
            "val_start": obj["val_period"].split("\u2192")[0],
            "val_end": obj["val_period"].split("\u2192")[1],
            "train_n": obj["train_n"], "val_n": obj["val_n"],
        })

    mismatch = []
    for lb in log_folds:
        cand = [r for r in base_rows if r["train_start"].startswith(lb["train_start"][:7])]
        if not cand:
            mismatch.append((lb, "NO MATCH in baseline version"))
            continue
        r = cand[0]
        if (r["train_start"][:7] != lb["train_start"][:7] or r["val_start"][:7] != lb["val_start"][:7]):
            mismatch.append((lb, r))
    print("MISMATCHES vs logs/train_t73.log:")
    for m in mismatch:
        print("  ", json.dumps(m, default=str))


if __name__ == "__main__":
    main()
