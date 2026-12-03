"""Retrain RLTrader with feature count matching available data.
The root cause was: RL trained on 24 features, inference used 41 features → mismatch → NO_TRADE.
Fix: train RL on exactly the features producible, with feature_names list matching.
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

disabled_path("_diag_tmp.retrain_rl2")

# 1. Load feature names from the JSON (source of truth for inference)
fn_path = ROOT / "models_store" / "XAUUSD" / "feature_names.json"
all_feature_names = json.loads(fn_path.read_text(encoding="utf-8"))
print(f"feature_names.json has {len(all_feature_names)} names (cross-asset + technical)")

# 2. Load parquet and build features using production code
spec = __import__('importlib.util').util.spec_from_file_location(
    "train_m01_honest", ROOT / "scripts" / "train_m01_honest.py")
m = __import__('importlib.util').util.module_from_spec(spec)
spec.loader.exec_module(m)

df = pd.read_parquet(ROOT / "data" / "backtest" / "m5_xauusd.parquet")
X, y, ts = m.build_features_and_labels(df)
print(f"build_features_and_labels produces {X.shape[1]} features, {len(X)} rows")

# 3. Select ONLY the features that actually exist in the built data
# These are the 29 core technical indicators computable from OHLCV alone
available_cols = [c for c in X.columns if c in all_feature_names]
unavailable = [c for c in all_feature_names if c not in X.columns]
print(f"Available in built data: {len(available_cols)}")
print(f"Unavailable (cross-asset): {len(unavailable)}")
print(f"Unavailable names: {unavailable[:5]}...")

# 4. Subset X to only available features, maintaining the order from feature_names
# This ensures the feature list passed to RL exactly matches what the model sees
use_cols = [c for c in all_feature_names if c in X.columns]  # filters to available only
X_subset = X[use_cols].astype(float).copy()
X_np = X_subset.to_numpy(dtype=np.float64)
y_np = y.to_numpy(dtype=np.int64)

print(f"Training will use {X_np.shape[1]} features")
print(f"Feature names count: {len(use_cols)}")

# 5. Create simple OHLCV from parquet for RL environment
n = len(X_np)
ohlcv_np = df[["open", "high", "low", "close", "volume"]].to_numpy(dtype=np.float64)[:n]

# 6. Temporal train/test split (80/20, no shuffle)
cut = int(n * 0.8)
X_tr, y_tr = X_np[:cut], y_np[:cut]
X_te, y_te = X_np[cut:], y_np[cut:]
ohlcv_tr_cut = ohlcv_np[:cut]

print(f"\nTrain: {len(X_tr)} rows, Test: {len(X_te)} rows")

# 7. Train RLTrader with feature_names matching the 28 available features
# THIS IS THE KEY FIX: feature_names list length must match the actual feature matrix
print("\n=== Training RLTrader with feature_names matching available features ===")
try:
    from services.nexus_ml.traders.rl_trader import RLTrader
    rl = RLTrader()
    
    # CRITICAL: pass feature_names with EXACTLY the same count as X_np columns
    # This prevents the "got 41 features, model fitted on 24" mismatch error
    rl_metrics = rl.train(
        X_tr, y_tr,
        ohlcv=ohlcv_tr_cut,
        feature_names=use_cols,  # KEY FIX: length matches X_np.shape[1]
        n_epochs=10,
        symbol="XAUUSD",
    )
    print("RL training metrics:", rl_metrics)
    
    # Save the model
    rl.save()
    print("RL model saved successfully!")
    
    # Verify the saved state
    print(f"\nRL _n_features after training: {rl._n_features}")
    print(f"RL _feature_names count after training: {len(rl._feature_names)}")
    print(f"RL _feature_means shape: {rl._feature_means.shape}")
    print(f"RL _feature_stds shape: {rl._feature_stds.shape}")
    
    # 8. Test prediction WITHIN the trained feature space
    print("\n=== Testing RL prediction ===")
    if rl._is_fitted and rl._model is not None:
        # Build feature dict with ONLY the available features (28 names), values 0.0
        feats = {k: 0.0 for k in use_cols}
        sig = rl.predict(feats, symbol="XAUUSD")
        print(f"Signal: direction={sig.direction}, confidence={sig.confidence:.3f}")
        print(f"Reasoning: {sig.reasoning[:100]}...")
        
        # Also test with a nearly-zero vector to ensure no crash
        feats2 = {k: 0.0 for k in use_cols}
        sig2 = rl.predict(feats2, symbol="XAUUSD")
        print(f"Second signal: direction={sig2.direction}, confidence={sig2.confidence:.3f}")
    else:
        print("RL not fitted yet")
    
except Exception as e:
    print(f"RL training error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()