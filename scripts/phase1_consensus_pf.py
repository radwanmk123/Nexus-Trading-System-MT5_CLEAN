"""Phase-1 faithful backtest: M15+H1 consensus rule, realistic costs, PF-CI.

Replicates the Part-1 experiment (m5_m15_full.py logic) but adds:
- chronological OOS holdout (2026 only, untouched)
- day-block bootstrap CI on PF itself (not just mean/day)
- slippage stress scenarios incl. measured -3.52 USD/oz entry slippage
- trade counts and t-stats

Read-only on DuckDB. Entry = next M5 open, exit = open after H bars.
"""
import duckdb
import numpy as np
import pandas as pd

DB = r"D:\Nexus-Trading-System-MT5_CLEAN\data\training_v3_ticks.duckdb"
DS = "ds_96988a771ed28e9e1a2d7a87"
OUT = r"C:\Users\rd66\AppData\Local\Temp\opencode\phase1_consensus_pf.txt"
L = []
def say(s=""):
    L.append(str(s))

con = duckdb.connect(DB, read_only=True)
df = con.execute(f"""
    select timestamp, o_open, o_high, o_low, o_close
    from training_dataset where dataset_id = '{DS}' order by timestamp
""").df()
con.close()
df["timestamp"] = pd.to_datetime(df["timestamp"])
px = (df.drop_duplicates("timestamp").set_index("timestamp").sort_index()
        .rename(columns={"o_open": "open", "o_high": "high", "o_low": "low", "o_close": "close"}))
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


m5 = trend(px)
sig = pd.Series("NONE", index=px.index)
sig[m5 == "BULLISH"] = "BUY"
sig[m5 == "BEARISH"] = "SELL"
want = sig.map({"BUY": "BULLISH", "SELL": "BEARISH"})

htf = {}
for label, rule in (("M15", "15min"), ("H1", "1h"), ("H4", "4h")):
    agg = px["close"].resample(rule, label="left", closed="left").last().dropna().to_frame("close")
    htf[label] = trend(agg).shift(1).reindex(px.index, method="ffill")

agree = pd.concat([(htf[k] == want) for k in ("M15", "H1", "H4")], axis=1)
agree.columns = ["M15", "H1", "H4"]
agree_n = agree.sum(axis=1)

masks = {
    "any1of3 (LIVE rule)": (sig != "NONE") & (agree_n >= 1),
    "M15+H1": (sig != "NONE") & agree["M15"] & agree["H1"],
    "M15+H1+H4": (sig != "NONE") & agree["M15"] & agree["H1"] & agree["H4"],
}

entry_ref = px["open"].shift(-1)
is_oos = pd.Series(px.index.year == 2026, index=px.index)
days_all = px.index.normalize()


def trades(mask, horizon, cost, subset=None):
    ex = px["open"].shift(-1 - horizon)
    m = mask & entry_ref.notna() & ex.notna()
    if subset is not None:
        m = m & subset
    if m.sum() == 0:
        return None, None
    d = sig[m].map({"BUY": 1, "SELL": -1}).to_numpy(dtype=float)
    pnl = d * (ex[m].to_numpy(dtype=float) - entry_ref[m].to_numpy(dtype=float)) - cost
    return pnl, days_all[m].to_numpy()


def pf(arr):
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


COSTS = {"spread-only 0.28": 0.28, "base 0.50": 0.50, "stress 1.00": 1.00,
         "spread+2x1.0 slip 2.25": 2.2486, "measured-slip stress 7.29": 7.2886}

for horizon, hname in ((72, "6h"), (144, "12h")):
    say(f"\n===== H={hname} ({horizon} M5 bars) =====")
    for name, mask in masks.items():
        for scope, subset in (("FULL", None), ("OOS-2026", is_oos)):
            row = [f"{name} [{scope}]"]
            base_pnl, _ = trades(mask, horizon, 0.50, subset)
            n = 0 if base_pnl is None else len(base_pnl)
            row.append(f"n={n}")
            for cname, cost in COSTS.items():
                pnl, _ = trades(mask, horizon, cost, subset)
                row.append(f"{cname}: PF={pf(pnl):.3f}" if pnl is not None and len(pnl) else f"{cname}: n/a")
            say(" | ".join(row))
        # PF CI at base & stress costs on OOS
        for cost in (0.50, 1.00):
            pnl, pndays = trades(mask, horizon, cost, is_oos)
            if pnl is None or len(pnl) < 50:
                say(f"  CI {name} cost={cost}: insufficient n")
                continue
            lo, hi = pf_ci_dayblock(pnl, pndays)
            t_day = float(np.mean(pd.Series(pnl).groupby(pndays).sum()) /
                          (pd.Series(pnl).groupby(pndays).sum().std(ddof=1) / np.sqrt(len(set(pndays)))))
            say(f"  PF-CI95 {name} cost={cost}: [{lo:.3f}, {hi:.3f}]  day-t={t_day:.2f}  PF={pf(pnl):.3f} n={len(pnl)}")

say("\nTHRESHOLD: PF>=1.25 AND PF_CI_lower>1.0 AND n>=200 (OOS-2026, realistic cost)")
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("written")
