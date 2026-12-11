"""Phase-2 selection experiment: best-signal choice under exposure caps.

Question: with a realistic cap of 1 open position per direction, first-come
signals waste slots on mediocre setups. Does choosing the best pending
candidate (HTF agreement count, then displacement) instead of the first
arrival improve OOS PF enough to clear the gate?

Variants (all M15+H1 base unless noted, primary horizon 12h = 144 M5 bars):
  V0 first-come cap1 (baseline from Phase-1 realistic)
  V1 cap1 + H4 also agrees (stricter subset, first-come)
  V2 cap1 + displacement gate (signal-bar body >= 1.0x ATR14)
  V4 cap1 + pending-pool best-of-window selection (freshness 3h)

Data: training_dataset bars (to 2026-11-20) merged with live M5 bars
fetched from the data service API (DuckDB owner) when available.
Costs: measured spread 0.2486 RT + signed swap (Wed x3) + slippage grid.
OOS = calendar 2026. Read-only; no live behavior change.
"""
import os

import duckdb
import httpx
import numpy as np
import pandas as pd

DB = r"D:\Nexus-Trading-System-MT5_CLEAN\data\training_v3_ticks.duckdb"
DS = "ds_96988a771ed28e9e1a2d7a87"
OUT = r"C:\Users\rd66\AppData\Local\Temp\opencode\phase2_selection.txt"
L = []
def say(s=""):
    L.append(str(s))

CONTRACT_OZ = 100.0
SWAP_LONG_PER_OZ = -66.8 / CONTRACT_OZ
SWAP_SHORT_PER_OZ = 27.9 / CONTRACT_OZ
ROLLOVER_HOUR_UTC = 22
SPREAD_RT = 0.2486
# Re-measured 2026-12-12 from 28 MT5 opening deals vs bar opens (broker
# offset -2h): median adverse deviation 0.745 USD/oz per side (mean 0.509).
SLIP_PRIMARY = float(os.getenv("PHASE2_SLIP_SIDE", "0.745"))


def load_px():
    con = duckdb.connect(DB, read_only=True)
    df = con.execute(f"""
        select timestamp, o_open, o_high, o_low, o_close
        from training_dataset where dataset_id = '{DS}' order by timestamp
    """).df()
    con.close()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None)
    px = (df.drop_duplicates("timestamp").set_index("timestamp").sort_index()
            .rename(columns={"o_open": "open", "o_high": "high", "o_low": "low", "o_close": "close"}))
    # Live extension via data-service API (owner of nexus.duckdb).
    try:
        extra = []
        for chunk_end in ("2026-12-01T00:00:00Z", "2027-01-01T00:00:00Z"):
            r = httpx.get(
                "http://127.0.0.1:9001/api/data/ohlcv/XAUUSD/M5",
                params={"start": "2026-11-20T00:00:00Z", "end": chunk_end, "limit": 5000},
                timeout=120,
            )
            if r.status_code == 200 and isinstance(r.json(), list):
                extra.extend(r.json())
        if extra:
            edf = pd.DataFrame(extra)
            edf["timestamp"] = pd.to_datetime(edf["timestamp"], utc=True).dt.tz_localize(None)
            edf = edf.set_index("timestamp").sort_index()
            edf = edf[~edf.index.duplicated(keep="last")]
            px = pd.concat([px, edf[["open", "high", "low", "close"]]])
            px = px[~px.index.duplicated(keep="last")].sort_index()
            say(f"live extension bars={len(edf)} merged rows={len(px)} last={px.index[-1]}")
        else:
            say("live extension: API returned no bars (training only)")
    except Exception as e:
        say(f"live extension failed ({type(e).__name__}: {str(e)[:150]}); training only")
    return px


px = load_px()
say(f"rows={len(px)} span={px.index[0]} -> {px.index[-1]}")


def trend(bars):
    c = bars["close"]
    e9 = c.ewm(span=9, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean()
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    t = pd.Series("NEUTRAL", index=bars.index)
    t[(e9 > e50) & (hist > 0)] = "BULLISH"
    t[(e9 < e50) & (hist < 0)] = "BEARISH"
    return t


m5t = trend(px)
sig = pd.Series("NONE", index=px.index)
sig[m5t == "BULLISH"] = "BUY"
sig[m5t == "BEARISH"] = "SELL"
want = sig.map({"BUY": "BULLISH", "SELL": "BEARISH"})

htf = {}
for label, rule in (("M15", "15min"), ("H1", "1h"), ("H4", "4h")):
    agg = px["close"].resample(rule, label="left", closed="left").last().dropna().to_frame("close")
    htf[label] = trend(agg).shift(1).reindex(px.index, method="ffill")

agree = pd.concat([(htf[k] == want) for k in ("M15", "H1", "H4")], axis=1)
agree.columns = ["M15", "H1", "H4"]
agree_n = agree.sum(axis=1)
base_mask = (sig != "NONE") & agree["M15"] & agree["H1"]

# ATR14 (Wilder-ish EMA of TR) and displacement ratio of the signal bar.
tr = pd.concat([
    px["high"] - px["low"],
    (px["high"] - px["close"].shift(1)).abs(),
    (px["low"] - px["close"].shift(1)).abs(),
], axis=1).max(axis=1)
atr14 = tr.ewm(span=14, adjust=False).mean()
body = (px["close"] - px["open"]).abs()
disp = (body / atr14.replace(0, np.nan)).fillna(0.0)

opens = px["open"].to_numpy(dtype=float)
sigvals = sig.to_numpy()
agree_n_arr = agree_n.to_numpy(dtype=float)
disp_arr = disp.to_numpy(dtype=float)
h4_ok = agree["H4"].to_numpy(dtype=bool)
days_all = px.index.normalize()
years = px.index.year.to_numpy()


def rollovers_between(entry_ts, exit_ts):
    e = pd.Timestamp(entry_ts); x = pd.Timestamp(exit_ts)
    if x <= e:
        return 0
    cand = e.normalize() + pd.Timedelta(hours=ROLLOVER_HOUR_UTC)
    if cand <= e:
        cand += pd.Timedelta(days=1)
    n = 0
    while cand <= x:
        n += 3 if cand.weekday() == 2 else 1
        cand += pd.Timedelta(days=1)
    return n


def trade_pnl(entry_idx, exit_idx, direction, slip):
    d = 1.0 if direction == "BUY" else -1.0
    gross = d * (opens[exit_idx] - opens[entry_idx])
    n_roll = rollovers_between(px.index[entry_idx], px.index[exit_idx])
    swap = (SWAP_LONG_PER_OZ if d > 0 else SWAP_SHORT_PER_OZ) * n_roll
    return gross - SPREAD_RT - 2.0 * slip + swap


def pf(arr):
    if len(arr) == 0:
        return float("nan")
    w = arr[arr > 0].sum(); lo = -arr[arr < 0].sum()
    return float(w / lo) if lo > 0 else float("inf")


def pf_ci_dayblock(pnls, pndays, reps=1000, seed=7):
    rng = np.random.default_rng(seed)
    by_day = {}
    for j, dy in enumerate(pndays):
        by_day.setdefault(dy, []).append(pnls[j])
    day_arrays = [np.array(v) for v in by_day.values()]
    boots = []
    for _ in range(reps):
        pick = rng.integers(0, len(day_arrays), size=len(day_arrays))
        boots.append(pf(np.concatenate([day_arrays[k] for k in pick])))
    return float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def simulate_firstcome(horizon, slip, extra_gate=None):
    """Cap1/dir, discard signal if its direction slot is busy at entry."""
    open_until = {"BUY": -1, "SELL": -1}
    pnls, pndays = [], []
    idxs = np.where(base_mask.to_numpy())[0]
    for i in idxs:
        if years[i] != 2026:
            continue
        direction = sigvals[i]
        if extra_gate == "h4" and not h4_ok[i]:
            continue
        if extra_gate == "disp" and disp_arr[i] < 1.0:
            continue
        entry_idx = i + 1
        exit_idx = i + 1 + horizon
        if exit_idx >= len(opens):
            continue
        if open_until[direction] > entry_idx:
            continue
        open_until[direction] = exit_idx
        pnls.append(trade_pnl(entry_idx, exit_idx, direction, slip))
        pndays.append(days_all[i])
    return np.array(pnls), np.array(pndays, dtype=object)


def simulate_best_of_window(horizon, slip, freshness_bars=36):
    """Cap1/dir with pending pool: on a free slot take the best pending
    candidate (HTF count, then displacement) whose signal is <= freshness
    bars old. Entry at the current bar open (delayed entries allowed)."""
    busy_until = {"BUY": -1, "SELL": -1}
    pending = {"BUY": [], "SELL": []}  # (signal_idx, score_tuple)
    pnls, pndays = [], []
    n = len(opens)
    base_idx_set = set(np.where(base_mask.to_numpy())[0].tolist())
    for t in range(1, n - 1):
        s = t - 1
        if s in base_idx_set and years[s] == 2026:
            if sigvals[s] in ("BUY", "SELL"):
                score = (float(agree_n_arr[s]), float(disp_arr[s]))
                pending[sigvals[s]].append((s, score))
        for direction in ("BUY", "SELL"):
            # expire stale pending
            pending[direction] = [
                (si, sc) for (si, sc) in pending[direction]
                if t - (si + 1) <= freshness_bars
            ]
            if busy_until[direction] > t:
                continue
            if not pending[direction]:
                continue
            exit_idx = t + horizon
            if exit_idx >= n:
                continue
            # best pending wins the free slot now
            best = max(pending[direction], key=lambda x: x[1])
            pending[direction].remove(best)
            si, _sc = best
            busy_until[direction] = exit_idx
            pnls.append(trade_pnl(t, exit_idx, direction, slip))
            pndays.append(days_all[si])
    return np.array(pnls), np.array(pndays, dtype=object)


say(f"slip_primary={SLIP_PRIMARY}/side spread_rt={SPREAD_RT} swapL={SWAP_LONG_PER_OZ:.3f} swapS={SWAP_SHORT_PER_OZ:.3f}")
for horizon, hname in ((144, "12h"), (72, "6h")):
    say(f"\n===== H={hname} OOS-2026 cap1/dir slip={SLIP_PRIMARY} +swap+spread =====")
    variants = [
        ("V0 first-come", lambda: simulate_firstcome(horizon, SLIP_PRIMARY, None)),
        ("V1 +H4 agree", lambda: simulate_firstcome(horizon, SLIP_PRIMARY, "h4")),
        ("V2 +disp>=1.0", lambda: simulate_firstcome(horizon, SLIP_PRIMARY, "disp")),
        ("V4 best-of-window", lambda: simulate_best_of_window(horizon, SLIP_PRIMARY)),
    ]
    for vname, fn in variants:
        pnl, pndays = fn()
        if len(pnl) < 50:
            say(f"{vname}: n={len(pnl)} insufficient")
            continue
        lo, hi = pf_ci_dayblock(pnl, pndays)
        say(f"{vname}: n={len(pnl)} PF={pf(pnl):.3f} PF_CI95=[{lo:.3f},{hi:.3f}] mean={float(pnl.mean()):.3f}")

say("\nGATE: PF>=1.25 AND CI_lower>1.0 AND n>=200")
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("written")
