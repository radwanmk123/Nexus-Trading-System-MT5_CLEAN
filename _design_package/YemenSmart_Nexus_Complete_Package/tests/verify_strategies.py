import re, subprocess, tempfile, os

html = open("/home/user/Nexus_Overview_Workspace.html", encoding="utf-8").read()
plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))

strat_tokens = [
    "Strategy Research Lab",
    "AI proposes",
    "Run Research Cycle",
    "TOTAL STRATEGIES",
    "ACTIVE (LIVE)",
    "INVESTIGATING",
    "BEST P.FACTOR",
    "RESEARCH RUNS",
    "All (886)",
    "Active (0)",
    "Backtested (0)",
    "Investigating (830)",
    "Rejected (55)",
    "Promotion thresholds:",
    "MaxDD",
    "NetPnL",
    "Mean Reversion with Volume Confluence (opt M5) (opt M15) (opt M5) (opt M15) (opt",
    "RSI(14) > 50 and RSI(28) < 50, Volume > 1000, Price > 2000.",
    "Price > Entry Price * 1.1, Stop Loss = 2000, Take Profit = 2400.",
    "win_rate 0.44 < 0.52",
    "net_pnl 0.0% < 5.0%",
    "Research History",
    "15 runs",
    "2026/11/26 11:57:31 م",
    "86469",
    "2026/11/26 10:37:27 م",
    "241455",
    "Last updated: 2026/11/27 12:02:36 ص · auto-refresh every 15s",
    "RSI Divergence with ATR Confirmation",
    "Triple EMA Stack + AI Filter",
    "Session Open Momentum Breakout (opt M15)",
    "S/R Bounce + Volume Confluence (opt M5) (opt M15)",
]

missing = [t for t in strat_tokens if (t not in html and t not in plain)]
assert not missing, f"Missing strategy tokens: {missing}"
print(f"PASS: All {len(strat_tokens)} Strategies verbatim tokens verified")
