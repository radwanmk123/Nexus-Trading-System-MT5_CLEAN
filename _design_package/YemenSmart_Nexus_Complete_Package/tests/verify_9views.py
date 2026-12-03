import re, subprocess, tempfile, os

with open("/home/user/Nexus_Overview_Workspace.html", "r", encoding="utf-8") as f:
    html = f.read()

plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))

ext = re.findall(r'''(?:src|href)\s*=\s*["'](https?://[^"']+)["']''', html, re.I)
css_ext = re.findall(r'''url\(\s*["']?(https?://[^"')]+)["']?\s*\)''', html, re.I)
assert not ext and not css_ext, f"Found external URLs: {ext} {css_ext}"
assert "TRADING DESKS" not in html, "Found prohibited TRADING DESKS rail"

m = re.search(r"<script>(.*)</script>", html, re.S)
assert m, "No <script> found"
js_code = m.group(1)
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
    tf.write(js_code)
    js_path = tf.name
try:
    res = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
    assert res.returncode == 0, f"node --check failed:\n{res.stderr}"
finally:
    os.unlink(js_path)

tokens = [
    # Overview
    "3,568.655", "0.246", "-1.139", "-1.385", "100666.77", "81 events",
    # Positions
    "2026-11-26T20:58:53.966326+00:00", "#44741876", "-33.82", "#44749780", "+95.38", "#45582425",
    # Risk
    "TRADE SETTINGS", "DAILY LOSS", "WEEKLY DD", "CORRELATION", "0.95", "35ms", "304ms", "53ms", "371ms", "20:59:26 UTC",
    # News
    "ECONOMIC CALENDAR", "Retail Sales q/q", "Retail Sales Core q/q", "Retail Sales y/y", "-242m", "-182m", "-2m", "87m",
    # Agents (aligned with image-22..27 + Arabic localization)
    "AGENT PIPELINE", "EVALUANDO MERCADO", "دورات نشطة: 1", "Powered by DeepSeek", "Bull Researcher", "Bear Researcher", "Arbitrator",
    # Intelligence
    "TRENDING_UP", "60/100", "INTELIGENCIA ERGÓDICA INSTITUCIONAL", "3W / 5L", "37.5%", "1.43",
    # Journal
    "TRADE JOURNAL", "+72.4p", "3779.870", "+666.52", "3768.730", "+497.80", "3753.440", "-13.30",
    "3787.070", "+863.45", "3669.090", "-787.71", "3634.030", "-1086.0 pips", "-130.32",
    "3618.760", "-192.50", "3551.900", "-1001.0 pips", "-291.93", "RANGING", "BREAKOUT",
    # Backtest (Arabic localized + bilingual EN toggle)
    "BACKTESTING", "2026-10-27", "2026-11-26", "أقل قناعة (CONVICCIÓN)", "رأس المال الابتدائي $", "50000",
    "اضبط المعاملات واضغط تشغيل الاختبار الخلفي", "سيتم تصفية صفقات النظام التاريخية الحقيقية فوراً",
    "+$666.77", "2026-11-26T21:00:52.675742+00:00",
    # Console (Arabic localized + 11 messages from image-23..27)
    "AGENT CONSOLE", "Analysis", "Debate", "Decision", "Management",
    "بانتظار نشاط الوكلاء (Esperando actividad)", "متصل — ستظهر الرسائل الحية عند تقييم XAUUSD",
    "Session Governor", "Regime Analyst", "News Sentinel", "Order Flow Specialist", "Market Analyst", "Intermarket Analyst"
]
missing = [t for t in tokens if (t not in html and t not in plain)]
assert not missing, f"Missing verbatim tokens: {missing}"
print(f"PASS: All {len(tokens)} verbatim tokens across ALL 9 VIEWS verified; 0 external URLs; node --check passed")

i18n_keys = sorted(set(re.findall(r'data-i18n="([^"]+)"', html)))
ar_blk = re.search(r"ar:\s*\{(.*?)\n\s*\},\s*\n\s*en:\s*\{(.*?)\n\s*\}", js_code, re.S)
missing_i18n = [k for k in i18n_keys if k not in ar_blk.group(1) or k not in ar_blk.group(2)]
assert not missing_i18n, f"Missing i18n keys: {missing_i18n}"
print(f"PASS: All {len(i18n_keys)} data-i18n keys present in BOTH I18N.ar and I18N.en")
