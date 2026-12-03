"""Retrain RLTrader with correct feature_names (41 from feature_names.json).
Bypasses DuckDB lock by using parquet data directly.
Key fix: force feature_names=41 to match feature_names.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"D:\Nexus-Trading-System-MT5_CLEAN")
sys.path.insert(0, str(ROOT))

# P0: سكربت تشخيصي قديم — مُعطَّل قبل أي قراءة/تدريب.
from services.nexus_ml.dataset_gate import disabled_path  # noqa: E402

disabled_path("_diag_tmp.retrain_rl")

# 1. Load feature names FIRST (the source of truth)
fn_path = ROOT / "models_store" / "XAUUSD" / "feature_names.json"
feature_names = json.loads(fn_path.read_text(encoding="utf-8"))
print(f"Using {len(feature_names)} feature names from feature_names.json")

# 2. Load parquet data
parquet_path = ROOT / "data" / "backtest" / "m5_xauusd.parquet"
df = pd.read_parquet(parquet_path)
print(f"Loaded {len(df)} bars from parquet")

# 3. Build features using the M-01 honest script's build_features_and_labels
from shared.logger import get_logger
import logging
logging.getLogger("services.nexus_ml.rule_based_signal").setLevel(logging.WARNING)
logging.getLogger("lightgbm").setLevel(logging.CRITICAL)

spec = __import__('importlib.util').util.spec_from_file_location(
    "train_m01_honest", ROOT / "scripts" / "train_m01_honest.py")
m = __import__('importlib.util').util.module_from_spec(spec)
spec.loader.exec_module(m)

X, y, ts = m.build_features_and_labels(df)
print(f"Built features: {X.shape[1]} columns, {len(X)} rows")

# 4. Select only the 41 features we need, in the order of feature_names
use_cols = [c for c in feature_names if c in X.columns]
print(f"Found {len(use_cols)} of {len(feature_names)} features in built data")

# Subset X to only those columns
X_subset = X[use_cols].astype(float).copy()
X_np = X_subset.to_numpy(dtype=np.float64)
y_np = y.to_numpy(dtype=np.int64)

print(f"X_np shape: {X_np.shape}, y_np shape: {y_np.shape}")
print(f"Positive labels: {float(np.mean(y_np == 1) * 100):.1f}%")

# 5. Create simple OHLCV from parquet for RL environment
n = len(X_np)  # define n here
ohlcv_np = df[["open", "high", "low", "close", "volume"]].to_numpy(dtype=np.float64)
# Use only the training portion
ohlcv_tr = ohlcv_np[:n]  # same length as X

# 6. Temporal train/test split
cut = int(n * 0.8)
X_tr, y_tr = X_np[:cut], y_np[:cut]
X_te, y_te = X_np[cut:], y_np[cut:]
ohlcv_tr_cut = ohlcv_tr[:cut]
ohlcv_te_cut = ohlcv_np[cut:]

print(f"\nTrain: {len(X_tr)} rows, Test: {len(X_te)} rows")

# 7. Train RLTrader with the correct feature_names (THE KEY FIX)
print("\n=== Training RLTrader with feature_names=41 ===")
try:
    from services.nexus_ml.traders.rl_trader import RLTrader
    rl = RLTrader()
    
    # Pass feature_names explicitly - this forces the model to use 41 features
    # matching feature_names.json, fixing the root cause of the mismatch
    # Also pass ohlcv which is REQUIRED
    rl_metrics = rl.train(
        X_tr, y_tr,
        ohlcv=ohlcv_tr_cut,  # REQUIRED: OHLCV data for environment
        feature_names=feature_names,  # FORCE 41 features - KEY FIX
        n_epochs=10,  # Reduced for quick test
        symbol="XAUUSD",
    )
    print("RL training metrics:", rl_metrics)
    
    # Save the model
    rl.save()
    print("RL model saved successfully!")
    
    # Verify the saved state has correct feature count
    print(f"RL _n_features after training: {rl._n_features}")
    print(f"RL _feature_names count after training: {len(rl._feature_names)}")
    print(f"RL _feature_means shape: {rl._feature_means.shape if rl._feature_means is not None else 'N/A'}")
    print(f"RL _feature_stds shape: {rl._feature_stds.shape if rl._feature_stds is not None else 'N/A'}")
    
    # 8. Test prediction with a dict of 41 features
    print("\n=== Testing RL prediction with 41 features ===")
    if rl._is_fitted and rl._model is not None:
        # Build a dict with 41 keys matching feature_names.json, all 0.0
        feats = {k: 0.0 for k in feature_names}
        sig = rl.predict(feats, symbol="XAUUSD")
        print(f"Signal: direction={sig.direction}, confidence={sig.confidence:.3f}")
        print(f"Reasoning: {sig.reasoning[:100]}...")
    else:
        print("RL not fitted yet - something went wrong")
    
except Exception as e:
    print(f"RL training error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()