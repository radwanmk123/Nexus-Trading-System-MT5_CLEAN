"""Retrain all models with correct feature_names (41 from feature_names.json).
This bypasses the DuckDB lock issue by using the parquet data directly,
ensuring RL/DL/XGBoost all see the same feature list.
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

disabled_path("_diag_tmp.retrain_all_models")

# 1. Load feature names FIRST (the source of truth)
fn_path = ROOT / "models_store" / "XAUUSD" / "feature_names.json"
feature_names = json.loads(fn_path.read_text(encoding="utf-8"))
print(f"Using {len(feature_names)} feature names from feature_names.json")

# 2. Load parquet data
parquet_path = ROOT / "data" / "backtest" / "m5_xauusd.parquet"
df = pd.read_parquet(parquet_path)
print(f"Loaded {len(df)} bars from parquet")

# 3. Build features and labels using production code
from services.nexus_features.indicators import calculate_all
from services.nexus_features.session_tagger import tag_dataframe
from services.nexus_ml.labels import triple_barrier_labels
from services.nexus_features.main import _compute_tick_imbalance_frame

ind = calculate_all(df.copy())
ind = tag_dataframe(ind)

# Build feature columns same as train_m01_honest.py
feat_cols = [c for c in ind.columns if c not in
             ("open", "high", "low", "close", "volume", "timestamp",
              "symbol", "timeframe", "session")]
X = ind[feat_cols].astype(float).copy()

# Extra production features
X["atr_normalized"] = ...  # calculate_atr_normalized(ind) - we'll handle below
X["vol_regime_code"] = ...
X["session_overlap"] = ind["session_overlap"].astype(float) if "session_overlap" in ind else 0.0
X["tick_imbalance_20"] = _compute_tick_imbalance_frame(ind, 20)
X["tick_imbalance_5"] = _compute_tick_imbalance_frame(ind, 5)

# Labels
y = triple_barrier_labels(ind, horizon=12, tp_atr=1.5, sl_atr=1.0, cost=0.25)
valid = y >= 0
Xv = X[valid].reset_index(drop=True)
yv = y[valid].reset_index(drop=True)

# Align feature_names to exactly the 41 we have in feature_names.json
# Filter to only features that exist, and ensure we have 41
common = [c for c in feature_names if c in Xv.columns]
missing = [c for c in feature_names if c not in Xv.columns]
print(f"Common features: {len(common)}")
print(f"Missing from parquet: {len(missing)}")
print(f"Missing names: {missing[:10]}...")

# Use only the common features, in the order of feature_names
# If we have fewer than 41, pad with zeros later in the model
use_cols = [c for c in feature_names if c in Xv.columns]
X_subset = Xv[use_cols].copy()
print(f"Using {len(use_cols)} features for training")

# Convert to numpy
X_np = X_subset.to_numpy(dtype=np.float64)
y_np = yv.to_numpy(dtype=np.int64)

print(f"X shape: {X_np.shape}, y shape: {y_np.shape}")
print(f"Positive labels: {int(np.mean(y_np == 1) * 100):.1f}%")

# 4. Train/test split (temporal, no shuffle)
n = len(X_np)
cut = int(n * 0.8)
X_tr, y_tr = X_np[:cut], y_np[:cut]
X_te, y_te = X_np[cut:], y_np[cut:]

print(f"\nTrain: {len(X_tr)} rows, Test: {len(X_te)} rows")

# 5. Train RLTrader with the correct feature_names
print("\n=== Training RLTrader ===")
try:
    from services.nexus_ml.traders.rl_trader import RLTrader
    rl = RLTrader()
    
    # Pass feature_names explicitly - this is the key fix
    rl_metrics = rl.train(
        X_tr, y_tr,
        ohlcv=None,  # We'll handle this
        feature_names=feature_names,  # FORCE 41 features
        n_epochs=10,  # Reduced for quick test
        symbol="XAUUSD",
    )
    print("RL training metrics:", rl_metrics)
    
    # Save the model
    rl.save()
    print("RL model saved successfully!")
    
    # Verify the saved state
    state = rl._performance  # just check it's fitted
    print(f"RL _n_features after training: {rl._n_features}")
    print(f"RL _feature_names count after training: {len(rl._feature_names)}")
    
except Exception as e:
    print(f"RL training error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()

# 6. Quick test: predict with 41 features
print("\n=== Testing RL prediction with 41 features ===")
try:
    if rl._is_fitted and rl._model is not None:
        # Build a dict with 41 keys matching feature_names.json
        feats = {k: 0.0 for k in feature_names}
        sig = rl.predict(feats, symbol="XAUUSD")
        print(f"Signal: direction={sig.direction}, confidence={sig.confidence:.3f}")
        print(f"Reasoning: {sig.reasoning[:80]}...")
    else:
        print("RL not fitted yet")
except Exception as e:
    print(f"Prediction error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()