"""
P7/T7.2 — train the LSTM sequence model and persist it for the live ensemble.

Uses the SAME production feature engine and labels as the baseline
(scripts/train_baseline.py), so the saved model is directly loadable by
services.nexus_ml.ensemble (models_store/<SYM>/lstm_sequence.pt).

Sequences are built chronologically with seq_len from DEFAULT_HPARAMS (20);
LSTMSequenceModel.train() itself reserves the LAST 15% as chronological
validation, so there is no time mixing.

Phase D (root-cause): training now goes ONLY through the Dataset Gate
(``require_approved_dataset``) with the approved dataset; the saved checkpoint
persists feature_mean/feature_std (F1924), so live inference no longer rejects
with CHECKPOINT_WITHOUT_SCALER.

Usage:
    .venv/Scripts/python.exe scripts/train_lstm.py --dataset-id <APPROVED_ID> [--symbol XAUUSD] [--timeframe M5]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402
from services.nexus_ml.models.lstm_sequence import LSTMSequenceModel  # noqa: E402

SEQ_LEN = 20
MAX_TRAIN_ROWS = int(os.getenv("NEXUS_LSTM_MAX_TRAIN_ROWS", "20000"))


def build_sequences(bundle, seq_len: int = SEQ_LEN, max_rows: int = MAX_TRAIN_ROWS):
    """Build chronological (N, seq_len, F) windows from the authorized bundle.

    Mirrors services/nexus_ml/traders_api._train_aux_model_sync: train-split
    rows only, last ``max_rows`` rows, window i ends at row i+seq_len-1, target
    = label of the last bar in the window.
    """
    X, y = bundle.X, bundle.y
    mask = np.asarray(bundle.split) == "train"
    X_tr, y_tr = X[mask], y[mask]
    X_use, y_use = X_tr[-max_rows:], y_tr[-max_rows:]
    if len(X_use) <= seq_len:
        raise ValueError(f"Need more than {seq_len} rows for LSTM, got {len(X_use)}")
    windows = np.lib.stride_tricks.sliding_window_view(X_use, seq_len, axis=0)
    seq = np.ascontiguousarray(windows.transpose(0, 2, 1), dtype=np.float32)
    y_seq = y_use[seq_len - 1:]
    if len(y_seq) != len(seq):
        raise ValueError(
            f"LSTM window/label length mismatch: windows={len(seq)} labels={len(y_seq)}"
        )
    return seq, y_seq, len(seq)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="M5")
    ap.add_argument("--dataset-id", required=True, help="معرّف Dataset معتمد صريحاً (gate)")
    ap.add_argument("--seq-len", type=int, default=SEQ_LEN)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--patience", type=int, default=3)
    ap.add_argument("--max-rows", type=int, default=MAX_TRAIN_ROWS)
    args = ap.parse_args()

    # P0: المصدر الوحيد هو بوابة Dataset المعتمدة؛ بلا احتياطي.
    bundle = require_approved_dataset(args.dataset_id, args.symbol, args.timeframe)
    print(f"authorized dataset: {bundle.dataset_id} rows={len(bundle.y)} features={len(bundle.feature_names)}")

    seq, y_seq, n_win = build_sequences(bundle, seq_len=args.seq_len, max_rows=args.max_rows)
    up_pct = float(np.mean(y_seq == 1))
    print(f"samples={n_win} seq_len={args.seq_len} features={len(bundle.feature_names)} up_share={up_pct:.3f}")
    if len(np.unique(y_seq)) < 2 or not (0.05 < up_pct < 0.95):
        raise SystemExit("single/degenerate label class — refusing to train")

    model = LSTMSequenceModel({"seq_len": args.seq_len, "epochs": args.epochs, "patience": args.patience})
    metrics = model.train(seq, y_seq, val_split=0.15)
    print("train metrics:", json.dumps({k: round(float(v), 4) for k, v in metrics.items()}))

    out = ROOT / "models_store" / args.symbol / "lstm_sequence.pt"
    model.save(out, mlflow_run=False)
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
