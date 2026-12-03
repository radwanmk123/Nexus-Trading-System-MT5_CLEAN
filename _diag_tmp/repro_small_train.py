"""Small-scale training sample repro for the training-failure root cause.

Loads the repo's OWN feature+label builder (scripts/train_m01_honest.py) on a
small temporal slice of data/backtest/m5_xauusd.parquet and trains the same
XGBoost config the honest retrain uses, with the same early-stopping protocol.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"D:\Nexus-Trading-System-MT5_CLEAN")
sys.path.insert(0, str(ROOT))

# P0: سكربت تشخيصي قديم — مُعطَّل قبل أي قراءة/تدريب.
from services.nexus_ml.dataset_gate import disabled_path  # noqa: E402

disabled_path("_diag_tmp.repro_small_train")

import logging
logging.getLogger("services.nexus_ml.rule_based_signal").setLevel(logging.WARNING)
logging.getLogger("lightgbm").setLevel(logging.CRITICAL)
from shared.logger import get_logger  # noqa: E402
get_logger("ml.repro")

spec = importlib.util.spec_from_file_location("train_m01_honest", ROOT / "scripts" / "train_m01_honest.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

df = pd.read_parquet(ROOT / "data" / "backtest" / "m5_xauusd.parquet")
X, y, ts = m.build_features_and_labels(df)
df = df[df["timestamp"].isin(set(ts))].reset_index(drop=True)
print(json.dumps({"full_X": list(X.shape), "n_bars": len(df), "label_up": float(np.mean(y == 1))}))

N = 4000  # small sample
Xs = X.tail(N).reset_index(drop=True)
ys = y.tail(N).reset_index(drop=True)
cut = int(len(Xs) * 0.8)
Xtr, ytr = Xs.iloc[:cut], ys.iloc[:cut]
Xva, yva = Xs.iloc[cut:], ys.iloc[cut:]

from sklearn.metrics import roc_auc_score, accuracy_score
import xgboost as xgb

mdl = xgb.XGBClassifier(
    n_estimators=200, max_depth=5, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
    eval_metric="logloss", early_stopping_rounds=30, random_state=42, n_jobs=4, verbosity=0,
)
mdl.fit(Xtr, ytr, eval_set=[(Xva, yva)], verbose=False)
ptr = mdl.predict_proba(Xtr)[:, 1]
p = mdl.predict_proba(Xva)[:, 1]
acc_tr = float(accuracy_score(ytr, (ptr > 0.5).astype(int)))
acc_va = float(accuracy_score(yva, (p > 0.5).astype(int)))
auc = float(roc_auc_score(yva, p)) if len(set(yva.tolist())) > 1 else float("nan")
majority = float(np.mean(yva == np.bincount(yva.astype(int)).argmax()))

print("REPRO_RESULT " + json.dumps({
    "sample_rows": int(len(Xs)),
    "train_rows": int(cut),
    "val_rows": int(len(Xs) - cut),
    "n_features": int(X.shape[1]),
    "n_labelled": int((y >= 0).sum()),
    "label_up_rate": float(np.mean(y == 1)),
    "train_acc": acc_tr,
    "val_acc": acc_va,
    "auc": auc,
    "majority_baseline": majority,
    "overfit_gap": acc_tr - acc_va,
}))
