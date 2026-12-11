"""Phase-3 experiment: triple-barrier labels + purged XGBoost on ds_2db1 (M15).

Hypothesis (from AFML literature + Mazonia/Parallax comparison): our current
1-bar direction labels train noise. Volatility-scaled triple-barrier labels
with a 12h vertical barrier (48 M15 bars), sampled only on trend-rule events
and purged at split boundaries, should produce a model whose trades clear
PF>=1.25 with CI lower >1.0 under realistic costs and a 1-per-direction cap.

Measurement only: nothing is saved into models_store and nothing is wired
into the live path. Candidate would need the full gate + owner approval.
"""
import json

import duckdb
import numpy as np
import pandas as pd
import xgboost as xgb

DB = r"D:\Nexus-Trading-System-MT5_CLEAN\data\training_v3_ticks.duckdb"
DS = "ds_2db1cf11213d44d3f25641b1"
OUT = r"C:\Users\rd66\AppData\Local\Temp\opencode\phase3_triple_barrier.txt"
L = []
def say(s=""):
    L.append(str(s))

CONTRACT_OZ = 100.0
SWAP_L = -66.8 / CONTRACT_OZ
SWAP_S = 27.9 / CONTRACT_OZ
SPREAD_RT = 0.2486
SLIP_SIDE = 0.745
VERTICAL = 48          # 48 M15 bars = 12h
PT_MULT, SL_MULT = 2.0, 1.0

con = duckdb.connect(DB, read_only=True)
reg = con.execute(
    "SELECT model_input_feature_names_json FROM dataset_registry WHERE dataset_id=?", [DS]
).fetchone()
feat_names = json.loads(reg[0])
# Registry input names are unprefixed; physical columns carry the f_ prefix
# (the Dataset Gate maps input names to f_* columns the same way).
physical = [c if c.startswith("f_") else f"f_{c}" for c in feat_names]
cols = ", ".join(physical)
df = con.execute(
    f"SELECT timestamp, split, o_open, o_high, o_low, o_close, y, {cols} "
    f"FROM training_dataset WHERE dataset_id=? ORDER BY timestamp", [DS]
).fetchdf()
con.close()
say(f"rows={len(df)} features={len(feat_names)} splits={df['split'].value_counts().to_dict()}")
say(f"span={df['timestamp'].iloc[0]} -> {df['timestamp'].iloc[-1]}")

df["timestamp"] = pd.to_datetime(df["timestamp"])
o = df["o_open"].to_numpy(dtype=float)
h = df["o_high"].to_numpy(dtype=float)
lo = df["o_low"].to_numpy(dtype=float)
cl = df["o_close"].to_numpy(dtype=float)
X = df[physical].to_numpy(dtype=np.float32)
X[~np.isfinite(X)] = 0.0
splits = df["split"].astype(str).to_numpy()
ts_index = pd.DatetimeIndex(df["timestamp"])
days = ts_index.normalize().to_numpy()

# ATR14 (EMA of TR) on M15.
prev_c = np.roll(cl, 1); prev_c[0] = cl[0]
tr = np.maximum(h - lo, np.maximum(np.abs(h - prev_c), np.abs(lo - prev_c)))
atr = pd.Series(tr).ewm(span=14, adjust=False).mean().to_numpy()

# Primary side: same trend rule used live (EMA9/50 + MACD histogram).
s = pd.Series(cl, index=ts_index)
e9 = s.ewm(span=9, adjust=False).mean()
e50 = s.ewm(span=50, adjust=False).mean()
macd = s.ewm(span=12, adjust=False).mean() - s.ewm(span=26, adjust=False).mean()
hist = macd - macd.ewm(span=9, adjust=False).mean()
side = np.zeros(len(cl), dtype=np.int8)
side[(e9.to_numpy() > e50.to_numpy()) & (hist.to_numpy() > 0)] = 1
side[(e9.to_numpy() < e50.to_numpy()) & (hist.to_numpy() < 0)] = -1

# Triple-barrier scan per signal bar: entry next open, barriers from ATR_i.
n = len(cl)
tb_y = np.full(n, -1, dtype=np.int8)     # 1=win, 0=lose/timeout-loss, -1 unused
tb_exit_idx = np.full(n, -1, dtype=np.int32)
tb_exit_px = np.full(n, np.nan)
signal_idx = np.where(side != 0)[0]
for i in signal_idx:
    if i + 1 >= n:
        continue
    entry = o[i + 1]
    d = int(side[i])
    pt_px = entry + d * PT_MULT * atr[i]
    sl_px = entry - d * SL_MULT * atr[i]
    end = min(i + 1 + VERTICAL, n - 1)
    outcome, exit_idx, exit_px = 0, end, cl[end]
    for j in range(i + 1, end + 1):
        hit_pt = (h[j] >= pt_px) if d > 0 else (lo[j] <= pt_px)
        hit_sl = (lo[j] <= sl_px) if d > 0 else (h[j] >= sl_px)
        if hit_pt and hit_sl:
            outcome, exit_idx, exit_px = 0, j, sl_px  # conservative: SL first
            break
        if hit_pt:
            outcome, exit_idx, exit_px = 1, j, pt_px
            break
        if hit_sl:
            outcome, exit_idx, exit_px = 0, j, sl_px
            break
    tb_y[i] = outcome
    tb_exit_idx[i] = exit_idx
    tb_exit_px[i] = exit_px
say(f"signal bars={len(signal_idx)} tb win rate={float((tb_y[signal_idx]==1).mean()):.3f}")

# Purge: drop samples whose label window crosses into the next split.
first_val = int(np.argmax(splits == "val")) if (splits == "val").any() else n
first_test = int(np.argmax(splits == "test")) if (splits == "test").any() else n
keep = np.zeros(n, dtype=bool)
for i in signal_idx:
    sp = splits[i]
    boundary = first_val if sp == "train" else first_test if sp == "val" else n + VERTICAL
    if i + VERTICAL < boundary:
        keep[i] = True
say(f"kept after purge: train={int((keep & (splits=='train')).sum())} val={int((keep & (splits=='val')).sum())} test={int((keep & (splits=='test')).sum())}")

trm = keep & (splits == "train")
tem = keep & (splits == "test")
model = xgb.XGBClassifier(
    n_estimators=300, max_depth=4, learning_rate=0.05,
    gamma=0.3, reg_alpha=0.5, reg_lambda=2.0, min_child_weight=5,
    subsample=0.9, colsample_bytree=0.9, eval_metric="logloss", n_jobs=4,
)
model.fit(X[trm], tb_y[trm])
proba = model.predict_proba(X[tem])[:, 1]
y_test = tb_y[tem]
pred = (proba >= 0.5).astype(int)
acc = float((pred == y_test).mean())


def auc_rank(yy, pp):
    yy = np.asarray(yy); pp = np.asarray(pp, dtype=float)
    order = np.argsort(pp, kind="mergesort")
    ranks = np.empty(len(pp), dtype=float)
    ranks[order] = np.arange(1, len(pp) + 1)
    srt = pp[order]; r = ranks[order]
    i = 0
    while i < len(srt):
        j = i
        while j + 1 < len(srt) and srt[j + 1] == srt[i]:
            j += 1
        if j > i:
            r[i:j+1] = r[i:j+1].mean()
        i = j + 1
    ranks[order] = r
    n1 = float(yy.sum()); n0 = float(len(yy) - yy.sum())
    return float((ranks[yy == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0)) if n1 and n0 else float("nan")


say(f"test(win-rate base={float(y_test.mean()):.3f}) acc@0.5={acc:.4f} auc={auc_rank(y_test, proba):.4f} proba_range=[{proba.min():.3f},{proba.max():.3f}]")


def rollovers_between(entry_ts, exit_ts):
    e = pd.Timestamp(entry_ts); x = pd.Timestamp(exit_ts)
    if x <= e:
        return 0
    cand = e.normalize() + pd.Timedelta(hours=22)
    if cand <= e:
        cand += pd.Timedelta(days=1)
    cnt = 0
    while cand <= x:
        cnt += 3 if cand.weekday() == 2 else 1
        cand += pd.Timedelta(days=1)
    return cnt


def pf(arr):
    if len(arr) == 0:
        return float("nan")
    w = arr[arr > 0].sum(); lo_ = -arr[arr < 0].sum()
    return float(w / lo_) if lo_ > 0 else float("inf")


def pf_ci(pnls, pndays, reps=1000, seed=7):
    rng = np.random.default_rng(seed)
    by_day = {}
    for j, dy in enumerate(pndays):
        by_day.setdefault(dy, []).append(pnls[j])
    arrs = [np.array(v) for v in by_day.values()]
    boots = []
    for _ in range(reps):
        pick = rng.integers(0, len(arrs), size=len(arrs))
        boots.append(pf(np.concatenate([arrs[k] for k in pick])))
    return float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


test_positions = np.where(tem)[0]
for thr in (0.50, 0.55, 0.60):
    for cap in (1, None):
        open_until = {1: -1, -1: -1}
        pnls, pndays = [], []
        chosen = test_positions[proba >= thr]
        probs = proba[proba >= thr]
        for i, pr in zip(chosen, probs):
            entry_idx = i + 1
            exit_idx = int(tb_exit_idx[i])
            if exit_idx < 0 or exit_idx >= n:
                continue
            d = int(side[i])
            if cap is not None and open_until[d] > entry_idx:
                continue
            if cap is not None:
                open_until[d] = exit_idx
            gross = d * (float(tb_exit_px[i]) - float(o[entry_idx]))
            n_roll = rollovers_between(ts_index[entry_idx], ts_index[exit_idx])
            swap = (SWAP_L if d > 0 else SWAP_S) * n_roll
            pnls.append(gross - SPREAD_RT - 2 * SLIP_SIDE + swap)
            pndays.append(days[i])
        if len(pnls) < 30:
            say(f"thr={thr} cap={cap}: n={len(pnls)} insufficient")
            continue
        arr = np.array(pnls)
        lo_, hi_ = pf_ci(arr, np.array(pndays, dtype=object))
        say(f"thr={thr} cap={cap}: n={len(arr)} PF={pf(arr):.3f} PF_CI95=[{lo_:.3f},{hi_:.3f}] mean={float(arr.mean()):.3f}")

say("GATE: PF>=1.25 AND CI_lower>1.0 AND n>=200 (test split, cap1, slip=0.745/side)")
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("written")
