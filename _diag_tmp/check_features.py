"""Check feature values for NaN/Inf"""
import numpy as np, pandas as pd
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))

ROOT = Path(r'D:\Nexus-Trading-System-MT5_CLEAN')
spec = __import__('importlib.util').util.spec_from_file_location('train_m01_honest', ROOT/'scripts'/ 'train_m01_honest.py')
m = __import__('importlib.util').util.module_from_spec(spec)
spec.loader.exec_module(m)

df = pd.read_parquet(ROOT/'data'/'backtest'/ 'm5_xauusd.parquet')
X, y, ts = m.build_features_and_labels(df)

nan_count = int(np.isnan(X.to_numpy()).sum())
inf_count = int(np.isinf(X.to_numpy()).sum())
print('NaN count in X:', nan_count)
print('Inf count in X:', inf_count)
print('Number of features:', X.shape[1])
print('Feature names (first 10):', list(X.columns)[:10])
means = np.nanmean(X, axis=0)
stds = np.nanstd(X, axis=0)
print('Any std == 0:', int((stds == 0).sum()))
print('Min std value:', float(stds.min()))
print('Max std value:', float(stds.max()))