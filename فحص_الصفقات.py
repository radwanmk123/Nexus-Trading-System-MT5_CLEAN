"""فحص الصفقات الحقيقية — استنتاج حدود SL/TP الفعلية (قرار «ج»).

يقرأ آخر صفقات مغلقة من خدمة البيانات (وهي مالك قاعدة DuckDB)، ويحسب:
  • المسافة الفعلية بين الدخول والخروج بالنقاط
  • أي صفقة ضُرب فيها وقف الخسارة (خسارة كاملة) مقابل ربح
  • توزيع RR الفعلي مقابل rr_ratio المتوقع
  • هل حجم الوقف 25 دولار هو ما يُستخدم فعلاً، أم أن الحد الأقصى لا يُلامَس

يفشل بهدوء إن لم تكن الخدمات تعمل، ويطبع سبباً واضحاً.

الاستخدام:
    python فحص_الصفقات.py
    python فحص_الصفقات.py --url http://127.0.0.1:9001 --limit 200
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import urllib.error
import urllib.request
from datetime import datetime

DEFAULT_URLS = [
    "http://127.0.0.1:9001",   # nexus-data (المالك المباشر)
    "http://127.0.0.1:9000",   # البوابة
]

PIP = {"XAUUSD": 0.01, "EURUSD": 0.0001, "GBPUSD": 0.0001, "USDJPY": 0.01}
DEFAULT_PIP = 0.01


def _get(url: str, timeout: float = 15.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        return None


def fetch_trades(base: str, limit: int) -> tuple[list[dict], str]:
    path = f"/api/data/trades?page=1&page_size={limit}"
    payload = _get(base + path)
    if payload is None:
        return [], f"لا استجابة من {base}{path}"
    trades = payload.get("trades") or payload.get("data") or []
    if not isinstance(trades, list):
        return [], "شكل الاستجابة غير متوقع"
    return trades, ""


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def analyse(trades: list[dict]) -> dict:
    rows = []
    for t in trades:
        sym = str(t.get("symbol", "XAUUSD")).upper()
        pip = PIP.get(sym, DEFAULT_PIP)
        entry = _f(t.get("entry_price"))
        exit_ = _f(t.get("exit_price"))
        pnl_usd = _f(t.get("pnl_usd"), 0.0) or 0.0
        pnl_pips = _f(t.get("pnl_pips"))
        rr = _f(t.get("rr_ratio"))
        dur = _f(t.get("duration_s"))

        # المسافة الفعلية بالدولار ثم بالنقاط
        dist_usd = None
        dist_pips = None
        if entry and exit_ and entry > 0:
            dist_usd = abs(exit_ - entry)
            dist_pips = dist_usd / pip

        rows.append({
            "symbol": sym,
            "side": t.get("side"),
            "strategy": t.get("strategy"),
            "entry": entry,
            "exit": exit_,
            "dist_usd": dist_usd,
            "dist_pips": dist_pips,
            "pnl_usd": pnl_usd,
            "pnl_pips": pnl_pips,
            "rr": rr,
            "duration_s": dur,
            "opened_at": t.get("opened_at"),
            "closed_at": t.get("closed_at"),
            "conviction": _f(t.get("conviction")),
            "win": pnl_usd > 0,
        })

    valid = [r for r in rows if r["dist_usd"] is not None]
    dists = [r["dist_usd"] for r in valid]
    wins = [r for r in rows if r["win"]]
    losses = [r for r in rows if not r["win"]]

    def _pct(vals, p):
        if not vals:
            return None
        s = sorted(vals)
        k = max(0, min(len(s) - 1, int(round((p / 100) * (len(s) - 1)))))
        return s[k]

    # صفقات وصلت للحد الأقصى suspected: dist_usd >= 0.9 * 25
    near_cap = [r for r in valid if r["dist_usd"] >= 22.5]
    # خسائر كاملة (وقف مضروب) = أكبر 30% من الخسائر مسافةً
    loss_dists = [r["dist_usd"] for r in losses if r["dist_usd"] is not None]
    stop_like = [r for r in losses
                 if r["dist_usd"] is not None and loss_dists
                 and r["dist_usd"] >= 0.8 * max(loss_dists)]

    return {
        "rows": rows,
        "n": len(rows),
        "n_valid": len(valid),
        "n_wins": len(wins),
        "n_losses": len(losses),
        "dist_usd_stats": {
            "min": min(dists) if dists else None,
            "p25": _pct(dists, 25),
            "median": statistics.median(dists) if dists else None,
            "p75": _pct(dists, 75),
            "p95": _pct(dists, 95),
            "max": max(dists) if dists else None,
            "mean": statistics.fmean(dists) if dists else None,
        },
        "near_cap_count": len(near_cap),
        "near_cap_ratio": (len(near_cap) / len(valid)) if valid else None,
        "stop_like_count": len(stop_like),
        "stop_like_usd": [r["dist_usd"] for r in stop_like],
        "win_dists": [r["dist_usd"] for r in wins if r["dist_usd"] is not None],
        "loss_dists": loss_dists,
    }


def report(a: dict, trades: list[dict]) -> int:
    print("=" * 70)
    print("  فحص الصفقات الحقيقية — هل سقف SL/TP عندك يُلامَس فعلاً؟")
    print("=" * 70)
    print(f"  عدد الصفقات المقروءة : {a['n']}")
    print(f"  منها بأسعار صالحة     : {a['n_valid']}")
    print(f"  رابحة / خاسرة         : {a['n_wins']} / {a['n_losses']}")
    if a["n"] == 0:
        print("\n  لا صفقات. تحقّق أن nexus-data (9001) يعمل،")
        print("  أو أن جدول trades غير فارغ.")
        return 2

    st = a["dist_usd_stats"]
    print("\n  المسافة الفعلية بين الدخول والخروج (بالدولار على XAUUSD):")
    for k, label in (("min", "أصغر"), ("p25", "الربع الأول"),
                     ("median", "الوسيط"), ("p75", "الربع الثالث"),
                     ("p95", "الـ95%"), ("max", "أكبر"), ("mean", "المتوسط")):
        v = st[k]
        print(f"    {label:12} {('—' if v is None else f'${v:,.2f}'):>12}")

    print("\n  السقف المضبوط حالياً في SCALPING: sl_max = 2500 pip = $25.00")
    cap = a["near_cap_ratio"]
    print(f"  صفقات وصلت ≥ $22.50 (90% من السقف): {a['near_cap_count']}"
          f" ({'—' if cap is None else f'{cap*100:.0f}%'})")

    print(f"\n  خسائر بمسافة قريبة من أكبر خسارة (مرشحة لضرب الوقف): "
          f"{a['stop_like_count']}")
    if a["stop_like_usd"]:
        vals = ", ".join(f"${v:.2f}" for v in sorted(a["stop_like_usd"])[:8])
        print(f"    المسافات: {vals}")

    def _stat(vals, name):
        if not vals:
            print(f"    {name:14} — (لا بيانات)")
            return
        print(f"    {name:14} وسيط ${statistics.median(vals):,.2f}"
              f"  |  متوسط ${statistics.fmean(vals):,.2f}"
              f"  |  أكبر ${max(vals):,.2f}")

    print("\n  مقارنة مسافات الربح مقابل الخسارة:")
    _stat(a["win_dists"], "الرابحة")
    _stat(a["loss_dists"], "الخاسرة")

    # ── الحكم ──
    print("\n" + "=" * 70)
    print("  الحكم")
    print("=" * 70)
    med = st["median"]
    if med is None:
        print("  لا توجد مسافات صالحة للحكم.")
        return 2

    if a["near_cap_count"] > 0:
        print(f"  ⚠️  {a['near_cap_count']} صفقة لامست 90% من سقف $25.")
        print("     السقف **يُلامَس فعلاً** => يُقيّد الصفقات.")
        verdict_cap = True
    else:
        print(f"  ✅ لا صفقة واحدة وصلت 90% من سقف $25.")
        print(f"     الوسيط ${med:,.2f} — أي أن القصّ **لا يصل إليه** عملياً.")
        verdict_cap = False

    if a["loss_dists"]:
        mx_loss = max(a["loss_dists"])
        print(f"\n  أكبر خسارة: ${mx_loss:,.2f}"
              f"  ({mx_loss / DEFAULT_PIP:,.0f} pip على XAUUSD)")
        if mx_loss >= 15:
            print("  ⚠️  الخسارة تتجاوز $15 => الوقف واسع جداً على M5.")
            print("     نطاق شمعة M5 الذهبية عادة $1–4.")
        elif mx_loss >= 8:
            print("  🟡 الوقف واسع نسبياً على M5 ($8+).")
        else:
            print("  ✅ الوقف في نطاق معقول لإطار M5.")

    print("\n" + "-" * 70)
    if verdict_cap:
        print("  الخلاصة: إصلاح السقف **مطلوب** — يُقيّد صفقات فعلية.")
    else:
        print("  الخلاصة: لا تُعجّل بتغيير السقف؛ البيانات لا تُظهر ضغطاً عليه.")
        print("           لكن راجع توزيع الخسائر أعلاه قبل القرار.")
    print("-" * 70)

    # ── آخر 10 صفقات ──
    print("\n  آخر 10 صفقات:")
    print(f"    {'رمز':8} {'جانب':6} {'دخول':>10} {'خروج':>10} "
          f"{'مسافة$':>9} {'PnL$':>9} {'RR':>6}")
    for r in a["rows"][:10]:
        def fmt(v, spec="{:,.2f}"):
            return "—" if v is None else spec.format(v)
        print(f"    {str(r['symbol'])[:8]:8} {str(r['side'])[:6]:6} "
              f"{fmt(r['entry'], '{:,.2f}'):>10} {fmt(r['exit'], '{:,.2f}'):>10} "
              f"{fmt(r['dist_usd'], '{:,.2f}'):>9} "
              f"{r['pnl_usd']:>9,.2f} {fmt(r['rr'], '{:.2f}'):>6}")

    print("\n  لحفظ النتيجة للمشاركة:")
    print("    python فحص_الصفقات.py > reports/outbox/فحص_الصفقات.txt 2>&1")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="فحص الصفقات الحقيقية")
    ap.add_argument("--url", default=None, help="عنوان خدمة البيانات")
    ap.add_argument("--limit", type=int, default=500, help="أقصى عدد صفقات")
    args = ap.parse_args()

    urls = [args.url] if args.url else DEFAULT_URLS
    for base in urls:
        print(f"محاولة الاتصال: {base} ...")
        trades, err = fetch_trades(base, args.limit)
        if trades or not err:
            print(f"  ✓ نجح — {len(trades)} صفقة\n")
            return report(analyse(trades), trades)
        print(f"  ✗ {err}")
    print("\nتعذّر الاتصال بأي عنوان. تأكد أن الخدمات تعمل:")
    print("  START-NEXUS.ps1  ثم  curl http://127.0.0.1:9001/api/data/trades")
    return 1


if __name__ == "__main__":
    sys.exit(main())
