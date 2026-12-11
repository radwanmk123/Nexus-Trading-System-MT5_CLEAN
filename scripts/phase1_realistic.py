"""Phase-1 realistic backtest: consensus rule with exposure caps, swap, slippage.

Extends scripts/phase1_consensus_pf.py with the costs the upper-bound
experiment omitted:
- exposure caps per direction (overlapping signals cannot stack infinitely)
- broker swap charged per rollover crossed (22:00 UTC boundary), signed:
  longs pay, shorts may earn depending on the broker spec
- entry slippage scenario grid per side (0 / 0.5 / 1.0 USD/oz); a matched
  re-measurement from MT5 deals was attempted 2026-12-12 but only 1/28
  opening deals fell inside the dataset window

Gate (unchanged): OOS PF >= 1.25 AND day-block PF-CI95 lower > 1.0 AND
n >= 200 at the primary realistic cost. Read-only on DuckDB.
"""
import duckdb
import numpy as np
import pandas as pd

DB = r"D:\Nexus-Trading-System-MT5_CLEAN\data\training_v3_ticks.duckdb"
DS = "ds_96988a771ed28e9e1a2d7a87"
OUT = r"C:\Users\rd66\AppData\Local\Temp\opencode\phase1_realistic.txt"

# Broker spec measured via MT5 (OneRoyal XAUUSDs, swap_mode=1 instrument ccy):
# swap_long=-66.8 USD/lot/day, swap_short=+27.9 USD/lot/day, contract 100 oz.
CONTRACT_OZ = 100.0
SWAP_LONG_PER_OZ = -66.8 / CONTRACT_OZ
SWAP_SHORT_PER_OZ = 27.9 / CONTRACT_OZ
ROLLOVER_HOUR_UTC = 22  # 00:00 broker (UTC+2) in UTC
SPREAD_RT = 0.2486      # measured median spread, USD/oz round trip
# Slippage scenarios (per side, USD/oz). Re-measurement from MT5 deals vs
# dataset bars was attempted 2026-12-12: only 1/28 opening deals fell inside
# the dataset window (deals postdate its 2026-11-20 end), so no honest
# matched median exists yet. Grid 0 / 0.5 / 1.0 with primary = 0.5.
SLIP_PRIMARY = 0.50
SLIP_GRID = (0.0, 0.50, 1.00)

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
}

opens = px["open"].to_numpy(dtype=float)
idx_index = px.index
days_all = idx_index.normalize()
is_oos_year = idx_index.year == 2026


def rollovers_between(entry_ts, exit_ts):
    """Weighted rollover count in (entry, exit] at 22:00 UTC daily.

    Broker spec measured 2026-12-12: swap_rollover3days=3, so the Wednesday
    boundary charges triple (approximated on the UTC weekday of the
    boundary; +/-1 day naming ambiguity is immaterial at portfolio scale).
    """
    e = pd.Timestamp(entry_ts); x = pd.Timestamp(exit_ts)
    if x <= e:
        return 0
    cand = e.normalize() + pd.Timedelta(hours=ROLLOVER_HOUR_UTC)
    if cand <= e:
        cand += pd.Timedelta(days=1)
    n = 0
    while cand <= x:
        n += 3 if cand.weekday() == 2 else 1  # Wednesday (weekday()==2)
        cand += pd.Timedelta(days=1)
    return n


def simulate(mask, horizon, cap_per_dir, slip_side, subset_year=None):
    """Chronological simulation with per-direction exposure caps.

    Entry at next bar open (i+1), exit at open of bar i+1+H (same convention
    as Phase-1 upper-bound script). Returns (pnl array, day array).
    """
    sig_idx = np.where(mask.to_numpy())[0]
    sigvals = sig.to_numpy()
    open_exits = {"BUY": [], "SELL": []}  # list of exit bar indices still open
    pnls, pndays = [], []
    for i in sig_idx:
        entry_idx = i + 1
        exit_idx = i + 1 + horizon
        if exit_idx >= len(opens):
            continue
        direction = sigvals[i]
        if direction not in ("BUY", "SELL"):
            continue
        # free slots whose exit bar has been reached
        open_exits[direction] = [e for e in open_exits[direction] if e > entry_idx]
        if cap_per_dir is not None and len(open_exits[direction]) >= cap_per_dir:
            continue
        if subset_year is not None and idx_index[i].year != subset_year:
            continue
        d = 1.0 if direction == "BUY" else -1.0
        gross = d * (opens[exit_idx] - opens[entry_idx])
        n_roll = rollovers_between(idx_index[entry_idx], idx_index[exit_idx])
        swap = (SWAP_LONG_PER_OZ if d > 0 else SWAP_SHORT_PER_OZ) * n_roll
        pnl = gross - SPREAD_RT - 2.0 * slip_side + swap
        open_exits[direction].append(exit_idx)
        pnls.append(pnl)
        pndays.append(days_all[i])
    return np.array(pnls), np.array(pndays, dtype=object)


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


say(f"swap long={SWAP_LONG_PER_OZ}/oz/day short={SWAP_SHORT_PER_OZ}/oz/day rollover={ROLLOVER_HOUR_UTC}:00UTC Wedx3 spread_rt={SPREAD_RT} slip_primary={SLIP_PRIMARY}")

for horizon, hname in ((72, "6h"), (144, "12h")):
    say(f"\n===== H={hname} OOS-2026 (realistic: spread+swap+slippage, caps) =====")
    for name, mask in masks.items():
        for cap in (1, 2, None):
            cap_s = "unlimited" if cap is None else f"cap{cap}/dir"
            for slip in SLIP_GRID:
                pnl, pndays = simulate(mask, horizon, cap, slip, subset_year=2026)
                if len(pnl) < 50:
                    say(f"{name} {cap_s} slip={slip}: n={len(pnl)} insufficient")
                    continue
                lo, hi = pf_ci_dayblock(pnl, pndays)
                say(f"{name} {cap_s} slip={slip}: n={len(pnl)} PF={pf(pnl):.3f} PF_CI95=[{lo:.3f},{hi:.3f}] mean={float(pnl.mean()):.3f}")

say("\nGATE (primary realistic = cap1/dir, slip=0.5/side + swap + spread): PF>=1.25 AND CI_lower>1.0 AND n>=200")
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("written")
