"""Retrain RLTrader with proper NaN handling.
Root cause: RL trained on 24 features, inference used 41 → mismatch → NO_TRADE.
Fix: train on available features with NaN filled, feature_names count matched.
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

disabled_path("_diag_tmp.retrain_rl3")

# 1. Load feature names from JSON (source of truth for inference count)
fn_path = ROOT / "models_store" / "XAUUSD" / "feature_names.json"
all_feature_names = json.loads(fn_path.read_text(encoding="utf-8"))
print(f"feature_names.json has {len(all_feature_names)} names")

# 2. Load parquet and build features using production code
spec = __import__('importlib.util').util.spec_from_file_location(
    "train_m01_honest", ROOT / "scripts" / "train_m01_honest.py")
m = __import__('importlib.util').util.module_from_spec(spec)
spec.loader.exec_module(m)

df = pd.read_parquet(ROOT / "data" / "backtest" / "m5_xauusd.parquet")
X, y, ts = m.build_features_and_labels(df)

# 3. Fill NaN values - critical step! The raw features have 431 NaN entries.
# The RL trainer uses: X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
X_filled = np.nan_to_num(X.to_numpy(dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
print(f"After nan_to_num: NaN={np.isnan(X_filled).sum()}, Inf={np.isinf(X_filled).sum()}")
print(f"Shape: {X_filled.shape}")

# 4. Select ONLY the features that actually exist in the built data
available_cols = [c for c in X.columns if c in all_feature_names]
use_cols = [c for c in all_feature_names if c in X.columns]  # filtered to available

# Subset the filled data to only available features
X_use = X_filled[:, [list(X.columns).index(c) for c in use_cols]]  # reorder to match use_cols order
print(f"Using {X_use.shape[1]} features after selection")

# 5. Temporal train/test split
n = X_use.shape[0]
cut = int(n * 0.8)
X_tr, y_tr = X_use[:cut], y.to_numpy(dtype=np.int64)[:cut]
X_te, y_te = X_use[cut:], y.to_numpy(dtype=np.int64)[cut:]

# 6. Create OHLCV for RL environment
ohlcv_np = df[["open", "high", "low", "close", "volume"]].to_numpy(dtype=np.float64)[:n]
ohlcv_tr_cut = ohlcv_np[:cut]

print(f"\nTrain: {len(X_tr)} rows, Test: {len(X_te)} rows")
print(f"Feature names count: {len(use_cols)} (will match RL _feature_names)")

# 7. Train RLTrader with feature_names matching the available features
print("\n=== Training RLTrader with feature_names matching ===")
try:
    from services.nexus_ml.traders.rl_trader import RLTrader
    rl = RLTrader()
    
    # KEY FIX: feature_names length MUST match X_tr number of columns
    # This prevents the "got 41 features, model fitted on 24" mismatch error
    rl_metrics = rl.train(
        X_tr, y_tr,
        ohlcv=ohlcv_tr_cut,
        feature_names=use_cols,  # CRITICAL: exact match to trained features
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
    print(f"RL _feature_means (first 3): {rl._feature_means[:3]}")
    print(f"RL _feature_stds (first 3): {rl._feature_stds[:3]}")
    
    # 8. Test prediction WITHIN the trained feature space
    print("\n=== Testing RL prediction ===")
    if rl._is_fitted and rl._model is not None:
        # Build feature dict with ONLY the available features, values 0.0 (filled)
        feats = {k: 0.0 for k in use_cols}
        sig = rl.predict(feats, symbol="XAUUSD")
        print(f"Signal: direction={sig.direction}, confidence={sig.confidence:.3f}")
        print(f"Reasoning: {sig.reasoning[:100]}...")
    else:
        print("RL not fitted yet - metrics may indicate error")
    
except Exception as e:
    print(f"RL training error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()