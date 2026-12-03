# -*- coding: utf-8 -*-
"""
Diagnose empty MT5 deal history (D-01 backfill blocked).

Reads MT5_* credentials from the repo root .env, connects to the terminal
directly, and prints: account, symbol name variants, and deal history
counts (with and without a symbol filter) + the last deals raw.

Run on the project machine (from the project root):
    .venv\\Scripts\\python.exe ops\\agent\\tools\\diag_history.py
Prints diagnostics ONLY — never writes or modifies anything.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)

# ── parse .env ────────────────────────────────────────────────────────────────
env = {}
with open(os.path.join(ROOT, ".env"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")

MT5_LOGIN = int(env.get("MT5_LOGIN", "0"))
MT5_PASSWORD = env.get("MT5_PASSWORD", "")
MT5_SERVER = env.get("MT5_SERVER", "")
MT5_PATH = env.get("MT5_PATH", "")

print("login      :", MT5_LOGIN)
print("server     :", MT5_SERVER)
print("path       :", MT5_PATH)

import MetaTrader5 as mt5  # noqa: E402

ok = mt5.initialize(path=MT5_PATH, login=MT5_LOGIN, password=MT5_PASSWORD, server=MT5_SERVER)
print("initialize :", ok, mt5.last_error() if not ok else "")
if not ok:
    sys.exit(1)

acc = mt5.account_info()
print("account    :", acc.login if acc else None, "| balance:", acc.balance if acc else None)

# ── symbol name variants ─────────────────────────────────────────────────────
for name in ("XAUUSDs", "XAUUSDS", "XAUUSD"):
    info = mt5.symbol_info(name)
    print(f"symbol_info({name!r}) :", "FOUND" if info else "None")

# ── deal history: no symbol filter, wide range ───────────────────────────────
now = datetime.now(timezone.utc)
wide_from = datetime(2025, 1, 1, tzinfo=timezone.utc)

all_deals = mt5.history_deals_get(wide_from, now)
print("deals 2025-01-01..now (no filter):", 0 if all_deals is None else len(all_deals))

xau_deals = mt5.history_deals_get(wide_from, now, group="*XAU*")
print("deals 2025-01-01..now group=*XAU*:", 0 if xau_deals is None else len(xau_deals))

for days in (90, 30, 7):
    d = mt5.history_deals_get(now - timedelta(days=days), now, group="*XAU*")
    print(f"deals last {days}d group=*XAU*:", 0 if d is None else len(d))

# ── raw dump of the most recent deals ────────────────────────────────────────
pool = xau_deals or all_deals or []
print("\nlast 10 deals (raw):")
for d in list(pool)[-10:]:
    row = d._asdict() if hasattr(d, "_asdict") else dict(d)
    print({k: row.get(k) for k in (
        "ticket", "order", "position_id", "symbol", "type", "entry",
        "volume", "price", "profit", "time")})

mt5.shutdown()
print("\ndone — diagnostics only, nothing modified.")
