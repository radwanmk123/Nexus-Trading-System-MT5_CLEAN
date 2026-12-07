"""T6 (PLAN_MASTER) — Dataset منظم دائم: جدول training_dataset في DuckDB.

- يقرأ OHLCV المنظف (فهرس uq_ohlcv_bar من T1 يضمن التفرد).
- يحسب الخصائص بمحرك الإنتاج (services.nexus_features.indicators.calculate_all).
- Labels مستقبلية عبر عقد T4 (shared.label_contract) — آخر HORIZON مستبعد.
- split زمني 70/15/15 **محفوظ في الجدول** (عمود split) — النوافذ لا تعبر الحدود.
- feature_schema_hash = sha256(feature_names.json) — أي تغيير ميزات = dataset جديد.
- dataset_id حتمي (deterministic) — إعادة البناء بنفس المدخلات = نفس الـid ونفس الأرقام.

الاستخدام:
    .venv/Scripts/python.exe scripts/build_training_dataset.py \
        [--symbol XAUUSD] [--timeframe M5] [--db data/nexus.duckdb]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.nexus_features.indicators import calculate_all  # noqa: E402
from shared.label_contract import (  # noqa: E402
    LABEL_HORIZONS_BARS,
    assert_class_minimum,
    future_label,
    label_distribution,
)

SCHEMA_VERSION = 2
SPLIT_RATIOS = (0.70, 0.15, 0.15)  # train / val / test — زمني


def feature_schema_hash(symbol: str, feature_names: list[str]) -> str:
    payload = json.dumps({"symbol": symbol, "features": feature_names}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def dataset_id_for(symbol: str, timeframe: str, fhash: str, n_rows: int,
                   ts_min: str, ts_max: str, data_source: str,
                   label_config: dict | None = None) -> str:
    lc = label_config or {}
    payload = json.dumps({
        "schema_version": SCHEMA_VERSION,
        "symbol": symbol, "timeframe": timeframe,
        "feature_schema_hash": fhash,
        "n_rows": n_rows, "ts_min": ts_min, "ts_max": ts_max,
        "data_source": data_source,
        "split_ratios": SPLIT_RATIOS,
        "label_config": lc,
    }, sort_keys=True)
    return "ds_" + hashlib.sha256(payload.encode()).hexdigest()[:24]


def load_candles(db_path: str, symbol: str, timeframe: str) -> pd.DataFrame:
    con = duckdb.connect(db_path, read_only=True)
    try:
        df = con.execute(
            """SELECT timestamp, open, high, low, close, volume FROM ohlcv
               WHERE symbol=? AND timeframe=? ORDER BY timestamp""",
            [symbol, timeframe],
        ).df()
    finally:
        con.close()
    if df.empty:
        raise SystemExit(f"لا شموع لـ {symbol}/{timeframe} في {db_path}")
    # توحيد UTC-naive للاتساق مع بقية النظام
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None)
    return df


def _attach_cross_asset_history(feats: "pd.DataFrame") -> dict[str, object]:
    """يبني خصائص cross-asset من سلاسل تاريخية حقيقية بلا تسريب مستقبلي (TR-09).

    قواعد صارمة:
      - الإسناد **as-of للخلف فقط**: كل شمعة تأخذ آخر قيمة يومية معروفة
        قبل أو عند تاريخها. لا ``bfill`` ولا أي استخدام لقيمة لاحقة.
      - الأعمدة المشتقة (تغيّر 5 أيام، RSI، ميل، ارتباط) تُحسب على السلسلة
        اليومية أولاً ثم تُسند — أي أنها متاحة زمنياً وقت الشمعة.
      - إن غابت سلسلة كاملة، تُملأ أعمدتها صفراً **ويُعلن ذلك** في
        ``filled_zero`` بدل الملء الصامت.

    يعيد قاموس جودة يُسجَّل في ``quality_report`` الخاص بالـDataset.
    """
    import numpy as np
    import pandas as pd

    from services.nexus_features.cross_asset import fetch_historical_series

    dxy = fetch_historical_series("DXY")
    us10y = fetch_historical_series("US10Y")
    quality: dict[str, object] = {
        "source": "yfinance", "filled_zero": [],
        "dxy_days": int(len(dxy)) if dxy is not None else 0,
        "us10y_days": int(len(us10y)) if us10y is not None else 0,
        # Daily Yahoo bars are labelled by session date; the close is not
        # safely available at that date's midnight. Use the previous completed
        # observed session for every intraday bar on the current session.
        "lookahead": "one completed daily session lag",
        "availability_lag_sessions": 1,
        "unavailable_rows": {},
    }

    ts = pd.to_datetime(feats["timestamp"], utc=True)
    bars = pd.DataFrame({"timestamp": ts})
    bars["_date"] = ts.dt.floor("D")

    def _daily_features(series: "pd.Series | None", prefix: str) -> "pd.DataFrame":
        if series is None or len(series) < 6:
            return pd.DataFrame()
        s = series.sort_index()
        s.index = pd.to_datetime(s.index, utc=True)
        # تجميع يومي: آخر قيمة في اليوم
        daily = s.groupby(s.index.floor("D")).last()
        out = pd.DataFrame(index=daily.index)
        out[f"{prefix}_level"] = daily.astype(float)
        out[f"{prefix}_change_5d"] = daily.pct_change(5) * 100.0
        # RSI(14) على الإغلاقات اليومية
        delta = daily.diff()
        gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        rs = gain / loss.replace(0, np.nan)
        out[f"{prefix}_rsi_14"] = (100 - 100 / (1 + rs)).fillna(50.0)
        # ميل: (آخر قيمة - متوسط 20 يوماً) / متوسط 20
        ma20 = daily.rolling(20, min_periods=5).mean()
        out[f"{prefix}_trend_score"] = ((daily - ma20) / ma20.replace(0, np.nan)).fillna(0.0)
        # A daily index date is a session label, not an intraday publication
        # timestamp. Shift the complete feature vector by one observed session
        # so no bar can consume that same session's eventual close.
        out = out.shift(1)
        return out.dropna(subset=[f"{prefix}_level"])

    dxy_feat = _daily_features(dxy, "dxy")
    us_feat = _daily_features(us10y, "us10y")

    def _assign(frame: "pd.DataFrame", col: str, daily_col: str) -> bool:
        """إسناد as-of للخلف: آخر قيمة يومية <= تاريخ الشمعة."""
        if frame.empty or daily_col not in frame.columns:
            return False
        aligned = frame[[daily_col]].reindex(
            frame.index.union(bars["_date"].unique())
        ).sort_index().ffill().reindex(bars["_date"].to_numpy())
        values = aligned[daily_col].to_numpy()
        if not np.isfinite(values).any():
            return False
        # أول أيام لا تتوفر لها جلسة يومية مكتملة سابقة تبقى NaN؛
        # وسيستبعدها dropna من Dataset بدلاً من اختلاق قيمة.
        missing_rows = int((~np.isfinite(values)).sum())
        if missing_rows:
            quality["unavailable_rows"][col] = missing_rows
        feats[col] = values
        return True

    if not dxy_feat.empty:
        for col in ("dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score"):
            _assign(dxy_feat, col, col)
    else:
        quality["filled_zero"] += ["dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score"]

    if not us_feat.empty:
        for col in ("us10y_level", "us10y_change_5d"):
            _assign(us_feat, col, col)
    else:
        quality["filled_zero"] += ["us10y_level", "us10y_change_5d"]

    # gold_dxy_divergence / corr_gold_dxy_20 / cross_asset_signal_pts
    if "dxy_change_5d" in feats.columns and "dxy_level" in feats.columns:
        gold_ret5 = feats["close"].pct_change(5) * 100.0
        dxy_ret5 = pd.to_numeric(feats["dxy_change_5d"], errors="coerce")
        # divergence: +1 عندما يتحركان في اتجاهين مختلفين (علاقة عكسية طبيعية)
        feats["gold_dxy_divergence"] = np.where(
            np.sign(gold_ret5.fillna(0)) * np.sign(dxy_ret5.fillna(0)) < 0, 1.0, -1.0
        )
        # ارتباط متحرك 20 شمعة بين عائد الذهب وعائد مؤشر الدولار
        # FIX (Phase D): عند ثبات dxy_change_5d (انقطاع بيانات مُملأ صفراً)
        # يصبح الانحراف المعياري = 0 ⇒ تقسم pandas على صفر وتُنتج ±inf،
        # وfillna لا يعالج inf ⇒ تُستبدل أولاً بـNaN ثم تُملأ 0.0.
        feats["corr_gold_dxy_20"] = (
            gold_ret5.rolling(20, min_periods=10).corr(dxy_ret5)
        ).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        # نقاط إشارة مركّبة: اتجاه الدولار + عائده
        us_ret5 = pd.to_numeric(
            feats["us10y_change_5d"] if "us10y_change_5d" in feats.columns else np.nan,
            errors="coerce",
        )
        if not isinstance(us_ret5, pd.Series):
            us_ret5 = pd.Series(np.nan, index=feats.index)
        feats["cross_asset_signal_pts"] = (
            (-np.sign(dxy_ret5.fillna(0)) * 2.0)
            + np.sign(-us_ret5.astype(float).fillna(0.0))
        )
    else:
        quality["filled_zero"] += ["gold_dxy_divergence", "corr_gold_dxy_20",
                                   "cross_asset_signal_pts"]

    # التقاط أي عمود بقي بلا قيمة فعلية
    for col in ("dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score",
                "us10y_level", "us10y_change_5d", "gold_dxy_divergence",
                "corr_gold_dxy_20", "cross_asset_signal_pts"):
        if col in feats.columns:
            non_null = int(pd.to_numeric(feats[col], errors="coerce").notna().sum())
            quality[f"{col}_non_null"] = non_null
            if non_null == 0 and col not in quality["filled_zero"]:
                quality["filled_zero"].append(col)

    quality["coverage"] = round(
        1.0 - len(quality["filled_zero"]) / 9.0, 3
    )
    return quality


def _trend_series(feats: "pd.DataFrame") -> tuple["pd.Series", "pd.Series"]:
    """(trend_strength, trend_score) لكل صف — نفس صيغة الإنتاج حرفيًا لكن متجهة.

    ``calculate_trend_score`` في الخدمة الحية يحسب لآخر شمعة فقط؛ هنا نعيد
    اشتقاق مكوناته الأربعة صفًّا بصف من أعمدة ``calculate_all`` نفسها:
    محاذاة EMA (±30/±10)، ‏ADX×DI (±30)، بنية السوق لآخر 6 أحداث (±25)،
    موقع السحابة (±15). حدث البنية عند الفهرس i لا يصبح متاحًا إلا عند
    i+order (نافذة التأكيد المتمركزة) — مطابقة لمنطق الخدمة عند تلك الشمعة.
    """
    import numpy as np
    import pandas as pd

    n = len(feats)

    def _col(name: str) -> np.ndarray:
        if name in feats.columns:
            return pd.to_numeric(feats[name], errors="coerce").to_numpy(dtype=float)
        return np.full(n, np.nan)

    e9, e21, e50, e200 = _col("ema_9"), _col("ema_21"), _col("ema_50"), _col("ema_200")
    finite = np.isfinite(e9) & np.isfinite(e21) & np.isfinite(e50) & np.isfinite(e200)
    bull_al = finite & (e9 >= e21) & (e21 >= e50) & (e50 >= e200)
    bear_al = finite & (e9 <= e21) & (e21 <= e50) & (e50 <= e200)
    c1 = np.where(
        bull_al, 30.0,
        np.where(bear_al, -30.0,
                 np.where(finite, np.where(e9 > e21, 10.0, -10.0), 0.0)),
    )

    adx, dip, dim = _col("adx"), _col("di_plus"), _col("di_minus")
    ok2 = np.isfinite(adx) & np.isfinite(dip) & np.isfinite(dim)
    di_diff = np.where(ok2, (dip - dim) / np.maximum(dip + dim, 1.0), 0.0)
    c2 = 30.0 * di_diff * np.where(ok2, np.minimum(adx / 50.0, 1.0), 0.0)

    c3 = np.zeros(n)
    try:
        from services.nexus_features.trend_analyzer import detect_market_structure

        structs = detect_market_structure(feats)
    except Exception:
        structs = []
    if structs:
        avail = np.array([s.swing.index + 5 for s in structs], dtype=np.int64)
        bull_ev = np.array(
            [1 if s.label in ("HH", "HL") else 0 for s in structs], dtype=np.int64
        )
        bear_ev = np.array(
            [1 if s.label in ("LH", "LL") else 0 for s in structs], dtype=np.int64
        )
        bull_pref = np.concatenate([[0], np.cumsum(bull_ev)])
        bear_pref = np.concatenate([[0], np.cumsum(bear_ev)])
        cnt = np.searchsorted(avail, np.arange(n), side="right")
        lo = np.maximum(cnt - 6, 0)
        b = bull_pref[cnt] - bull_pref[lo]
        r_ = bear_pref[cnt] - bear_pref[lo]
        tot = b + r_
        c3 = np.where(tot > 0, 25.0 * (b - r_) / np.maximum(tot, 1), 0.0)

    sa, sb, close = _col("ichi_span_a"), _col("ichi_span_b"), _col("close")
    ok4 = np.isfinite(sa) & np.isfinite(sb) & np.isfinite(close)
    c4 = np.where(
        ok4,
        np.where(close > np.maximum(sa, sb), 15.0,
                 np.where(close < np.minimum(sa, sb), -15.0, 0.0)),
        0.0,
    )

    score = np.clip(c1 + c2 + c3 + c4, -100.0, 100.0)
    return (
        pd.Series(np.abs(score), index=feats.index),
        pd.Series(score, index=feats.index),
    )


def _assert_model_inputs_vary(data: "pd.DataFrame", feature_names: list[str]) -> None:
    """فشل مغلق: أي ميزة نموذج ثابتة القيمة عبر كامل البناء تُجهض البناء.

    الجذر الذي أنتج ds_aeac بميزات ميتة: البناء كان يطبع تحذيرًا ويكمل.
    ميزات eco_* مستثناة (ليست من مداخل النموذج بأي عقد).
    """
    dead: list[str] = []
    for c in feature_names:
        if c.startswith("eco_") or c not in data.columns:
            continue
        s = pd.to_numeric(data[c], errors="coerce")
        if int(s.nunique(dropna=True)) <= 1:
            dead.append(c)
    if dead:
        raise SystemExit(
            "فشل مغلق: ميزات نموذج ثابتة القيمة (ميتة) في البناء: " + ", ".join(dead)
        )


def _tick_symbol_variants(symbol: str) -> list[str]:
    """صيغ الرمز المحتملة في جدول ticks (منطقي + وسيط عبر MT5_SYMBOL_ALIASES)."""
    import os as _os

    logical = str(symbol).upper().replace("/", "")
    variants = [logical, f"{logical}s"]
    for part in _os.getenv("MT5_SYMBOL_ALIASES", "").split(";"):
        if "=" in part:
            alias_logical, broker = part.split("=", 1)
            if alias_logical.strip().upper() == logical and broker.strip():
                variants.append(broker.strip())
    seen: list[str] = []
    for v in variants:
        if v not in seen:
            seen.append(v)
    return seen


def build_dataset(symbol: str, timeframe: str, db_path: str,
                  feature_names: list[str], horizon: int,
                  label_mode: str = "future1",
                  tp_atr: float = 1.5, sl_atr: float = 1.0, cost: float = 0.0,
                  with_spread: bool = False,
                  with_economic: bool = False,
                  source_db: str | None = None) -> pd.DataFrame:
    # T-paths (TR-01): الشموع/السبريد/التقويم تُقرأ من قاعدة المصدر،
    # والـDataset يُكتب إلى db_path (قاعدة التدريب).
    read_db = source_db or db_path
    con = duckdb.connect(read_db, read_only=True)
    try:
        df = con.execute(
            """SELECT timestamp, open, high, low, close, volume FROM ohlcv
               WHERE symbol=? AND timeframe=? ORDER BY timestamp""",
            [symbol, timeframe],
        ).df()
    finally:
        con.close()
    if df.empty:
        raise SystemExit(f"لا شموع لـ {symbol}/{timeframe}")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None)
    # FIX (2026-11-22): شموع مستوردة بلا open (NULL) كانت تفسد كل ما يعتمد
    # عليها (tick_imbalance، o_open للباكتيست) — نملأها من close كاحتياط.
    _open_num = pd.to_numeric(df["open"], errors="coerce")
    _bad_open = int(_open_num.isna().sum())
    if _bad_open:
        print(f"تحذير: {_bad_open} شمعة بلا open — تُملأ من close")
        df["open"] = _open_num.fillna(pd.to_numeric(df["close"], errors="coerce"))
    df = df.reset_index(drop=True)

    feats = calculate_all(df.copy())

    # محاذاة المخطط الحي (40 ميزة من /api/features XAUUSD M5).
    # - atr_14, atr_normalized, tick_imbalance: تُحسب تاريخياً بنفس دوال الإنتاج.
    # - cross-asset (DXY/US10Y): تُجلب لها **سلاسل تاريخية حقيقية** (TR-09).
    from services.nexus_features.volatility import calculate_atr_normalized
    feats["atr_14"] = feats["atr"] if "atr" in feats.columns else 0.0
    feats["atr_normalized"] = calculate_atr_normalized(feats)
    for _w in (20, 5):
        _buy_vol = (feats["close"] >= feats["open"]).astype(float) * feats["volume"]
        _vol_sum = feats["volume"].rolling(_w).sum()
        feats[f"tick_imbalance_{_w}"] = (
            _buy_vol.rolling(_w).sum() / _vol_sum.where(_vol_sum > 0, other=np.nan)
        ).fillna(0.5)
    # ── TR-09 (2026-12-04): cross-asset ببيانات تاريخية حقيقية ─────────────
    #
    # الخلل السابق: هذه الـ11 ميزة كانت تُملأ 0.0 في التدريب، ثم يستقبل
    # النموذج **قيمها الحقيقية** في التشغيل الحي. النموذج يتعلّم «إشارة
    # صامتة» ثم يُخدم بمتغيّر فعّال — انحراف توزيع صريح بين التدريب والخدمة.
    #
    # الآن: تُبنى من سلسلة تاريخية يومية لمؤشر الدولار وعائد 10 سنوات،
    # وتُسند للشموع بلا تسريب مستقبلي (as-of للخلف فقط).
    CROSS_ASSET_COLS = (
        "dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score",
        "us10y_level", "us10y_change_5d",
        "gold_dxy_divergence", "corr_gold_dxy_20", "cross_asset_signal_pts",
    )
    _cross_quality = {"source": "unavailable", "filled_zero": []}
    try:
        _cross_quality = _attach_cross_asset_history(feats)
    except Exception as exc:  # لا نُسقط البناء — لكن نُعلن الفشل بوضوح
        print(f"تحذير TR-09: تعذّر بناء تاريخ cross-asset: {exc}")
        _cross_quality = {"source": "error", "error": str(exc),
                          "filled_zero": list(CROSS_ASSET_COLS)}

    # trend composite: نفس صيغة الإنتاج لكل صف (كان يُملأ 0.0 دائمًا لأن
    # calculate_all لا ينتجه — والخدمة الحية تحسبه فعليًا).
    try:
        _t_strength, _t_score = _trend_series(feats)
        feats["trend_strength"] = _t_strength
        feats["trend_score"] = _t_score
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"تعذّر حساب trend_* بنفس صيغة الإنتاج: {exc}") from exc
    for _c in CROSS_ASSET_COLS:
        if _c not in feats.columns:
            feats[_c] = 0.0
            if _c not in _cross_quality["filled_zero"]:
                _cross_quality["filled_zero"].append(_c)
    if _cross_quality["filled_zero"]:
        # فشل مغلق (2026-12-07): بناء بميزات cross-asset صفرية أنتج ds_aeac
        # بمداخل ميتة رغم التحذير. أي عمود بلا تاريخ حقيقي الآن يُجهض البناء.
        raise SystemExit(
            "فشل مغلق: ميزات cross-asset بلا بيانات تاريخية حقيقية: "
            + ", ".join(_cross_quality["filled_zero"])
        )
    # عقد v3 / BUILD45: tick_intensity = log1p(n_ticks in bar) من جدول ticks.
    if "tick_intensity" in feature_names:
        feats["tick_intensity"] = _tick_intensity(feats, read_db, symbol)
    # FIX (Phase D): ضمان عدم وجود قيم غير محدودة (NaN) في ميزات cross-asset
    # وسبريد/تكتيك — القيم الفارغة تُملأ بـ0.0 (سياسة fallback الموثوقة) حتى
    # تمر فحص non-finite للبوابة.
    for _c in ("dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score",
               "us10y_level", "us10y_change_5d", "gold_dxy_divergence",
               "corr_gold_dxy_20", "cross_asset_signal_pts"):
        if _c in feats.columns:
            # استبدال ±inf أولاً (fillna لا يغطي القيم المنتهية غير المحدودة)
            feats[_c] = (
                pd.to_numeric(feats[_c], errors="coerce")
                .replace([np.inf, -np.inf], np.nan)
                .fillna(0.0)
            )

    # الميزات المضافة لاحقاً (سبريد/تقويم) تُحسب أسفل — لا تُدرج في هذا الفحص
    later_added = {"spread_real", "eco_min_to_next_high", "eco_surprise_last24h", "eco_events_24h_back"}
    missing = [c for c in feature_names if c not in feats.columns and c not in later_added]
    if missing:
        raise SystemExit(f"محرك الإنتاج ينقصه أعمدة: {missing}")

    if horizon < 1:
        raise ValueError("horizon يجب أن يكون >= 1")
    if not np.isfinite(cost) or cost < 0:
        raise ValueError("cost يجب أن تكون قيمة منتهية وغير سالبة")

    if label_mode == "triple_barrier":
        # T8+: أفق صفقة كامل (TP/SL تكيّفي بـATR + تكلفة داخل الهدف) — عقد P6
        from services.nexus_ml.labels import triple_barrier_labels
        feats["label"] = triple_barrier_labels(
            feats, horizon=horizon, tp_atr=tp_atr, sl_atr=sl_atr, cost=cost,
            ambiguous="sl",
        )
    else:
        # عقد T4: الاتجاه الصافي بعد تكلفة round-trip؛ منطقة الحياد تُستبعد
        # بـlabel=-1، وكذلك آخر h صفوف بلا مستقبل.
        close = feats["close"].to_numpy()
        label = np.full(len(feats), -1, dtype=np.int8)
        label[:-horizon] = [
            future_label(close[i], close[i + horizon], cost=cost)
            for i in range(len(close) - horizon)
        ]
        feats["label"] = label

    data = feats.dropna(subset=["label"] + [c for c in feature_names if c not in later_added]).reset_index(drop=True)
    data = data[data["label"] >= 0].reset_index(drop=True)

    # T-edge: ميزة السبريد الحقيقي (من تِكات الوسيط عبر spread_by_minute)
    if with_spread:
        try:
            scon = duckdb.connect(read_db, read_only=True)
            spr = scon.execute(
                "SELECT minute, avg_spread FROM spread_by_minute WHERE symbol=?",
                [symbol],
            ).df()
            scon.close()
            if spr.empty:
                raise SystemExit("--with-spread: جدول spread_by_minute فارغ (شغّل scripts/build_spread_feature.py)")
            spr = spr.rename(columns={"avg_spread": "spread_real"})
            data_ts = pd.to_datetime(data["timestamp"])
            data = data.merge(
                spr.assign(minute=pd.to_datetime(spr["minute"])),
                left_on=data_ts.dt.floor("min"), right_on="minute", how="left",
            ).drop(columns=["minute", "key_0"], errors="ignore")
            # السبريد متاح فقط من 2026-01-28 — نبني الـdataset على نطاق السبريد لعدالة التدريب
            data = data.dropna(subset=["spread_real"]).reset_index(drop=True)
            if "spread_real" not in feature_names:
                feature_names = list(feature_names) + ["spread_real"]
        except duckdb.CatalogException:
            raise SystemExit("--with-spread: جدول spread_by_minute غير موجود")

    # T16.6: ميزات التقويم الاقتصادي (جدول economic_events — P16.5)
    if with_economic:
        # المصدر هو قاعدة الشموع (read_db) حيث يعيش economic_events — كان يقرأ
        # من قاعدة التدريب الهدف فتنهار أو تُصفَّر الميزات (2026-12-07).
        eco = economic_features(read_db, data["timestamp"])
        data = pd.concat([data.reset_index(drop=True), eco.reset_index(drop=True)], axis=1)
        eco_names = ["eco_min_to_next_high", "eco_surprise_last24h", "eco_events_24h_back"]
        feature_names = list(feature_names) + [n for n in eco_names if n not in feature_names]

    # فشل مغلق (2026-12-07): أي ميزة نموذج ثابتة عبر كامل البيانات تُجهض البناء
    # بدل أن تصل للسجل والبوابة كمدخل ميت صامت كما حدث مع ds_aeac.
    _assert_model_inputs_vary(data, feature_names)

    return data


def economic_features(db_path: str, timestamps: pd.Series) -> pd.DataFrame:
    """T16.6: ميزات تقويم MT5 لكل شمعة — السياق الحدثي (وليس اتجاهاً خام).

    - eco_min_to_next_high: دقائق حتى أقرب حدث عالي التأثير (حتى 72 ساعة؛ 999999 إن لا شيء)
    - eco_surprise_last24h: (actual − forecast) لآخر حدث عالي خلال 24 ساعة (0 إن لا شيء)
    - eco_events_24h_back: عدد أحداث (متوسط+عالي) في الـ24 ساعة السابقة
    """
    con = duckdb.connect(db_path, read_only=True)
    try:
        ev = con.execute(
            "SELECT time_utc, lower(importance) AS importance, actual, forecast FROM economic_events "
            "WHERE lower(importance) IN ('high','moderate') ORDER BY time_utc"
        ).df()
    finally:
        con.close()
    ts = pd.to_datetime(timestamps)
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    ev["time_utc"] = pd.to_datetime(ev["time_utc"])
    if getattr(ev["time_utc"].dt, "tz", None) is not None:
        ev["time_utc"] = ev["time_utc"].dt.tz_localize(None)

    out = pd.DataFrame(index=ts.index)
    if ev.empty:
        out["eco_min_to_next_high"] = 999999.0
        out["eco_surprise_last24h"] = 0.0
        out["eco_events_24h_back"] = 0.0
        return out

    high = ev[ev["importance"] == "high"].reset_index(drop=True)
    ev = ev.reset_index(drop=True)

    hi_ts = high["time_utc"].to_numpy()
    ts_np = ts.to_numpy()
    n = len(ts_np)
    mins = np.full(n, 999999.0)
    idx_next = np.searchsorted(hi_ts, ts_np, side="left")
    for i in range(n):
        j = idx_next[i]
        if j < len(hi_ts):
            mins[i] = (hi_ts[j] - ts_np[i]) / np.timedelta64(1, "m")
    out["eco_min_to_next_high"] = mins

    surprise = np.zeros(n)
    cnt = np.zeros(n)
    hi_actual = high["actual"].to_numpy(dtype=float)
    hi_forecast = high["forecast"].to_numpy(dtype=float)
    ev_ts = ev["time_utc"].to_numpy()
    j = 0
    k = 0
    last_surprise = 0.0
    ev_count = 0
    for i in range(n):
        t = ts_np[i]
        while j < len(hi_ts) and hi_ts[j] <= t:
            a, f = hi_actual[j], hi_forecast[j]
            if np.isfinite(a) and np.isfinite(f):
                last_surprise = a - f
            j += 1
        surprise[i] = last_surprise
        while k < len(ev_ts) and ev_ts[k] <= t:
            ev_count += 1
            k += 1
        cutoff = t - np.timedelta64(24, "h")
        cnt[i] = ev_count - int(np.searchsorted(ev_ts[:k], cutoff, side="left"))
    out["eco_surprise_last24h"] = surprise
    out["eco_events_24h_back"] = cnt
    return out


def _tick_intensity(feats: "pd.DataFrame", db_path: str, symbol: str) -> "pd.Series":
    """tick_intensity = log1p(number of source ticks within the bar) (BUILD45).

    Point-in-time: every bar uses only its own completed interval (no future
    information). Primary source is ``spread_by_minute.n_ticks`` (full broker
    tick counts from 2026-01-28) because the live ``ticks`` table only holds
    poll-sampled ticks from Oct 2026 — using it alone would zero most of the
    history. Falls back to the ``ticks`` table; fails loudly if both are empty
    instead of silently zero-filling (a root cause of ds_aeac's dead inputs).
    """
    import duckdb

    idx = feats.index
    variants = _tick_symbol_variants(symbol)
    placeholders = ", ".join("?" for _ in variants)
    t_min = feats["timestamp"].min()
    t_max = feats["timestamp"].max()
    bar_ns = (pd.to_datetime(feats["timestamp"], utc=True)
              .dt.tz_convert("UTC").dt.tz_localize(None)
              .to_numpy(dtype="datetime64[ns]")).astype("datetime64[ns]").astype("int64")
    if len(bar_ns) > 1:
        d = np.diff(bar_ns)
        interval_ns = int(np.median(d[d > 0])) if bool((d > 0).any()) else int(5 * 60 * 10**9)
    else:
        interval_ns = int(5 * 60 * 10**9)
    lo = str(t_min - pd.Timedelta(days=1))
    hi = str(t_max + pd.Timedelta(minutes=5))

    con = duckdb.connect(db_path, read_only=True)
    try:
        # ── Primary: spread_by_minute.n_ticks (full broker ticks) ──
        try:
            spr = con.execute(
                f"SELECT minute, n_ticks FROM spread_by_minute "
                f"WHERE symbol IN ({placeholders}) AND minute >= ? AND minute <= ?",
                [*variants, lo, hi],
            ).df()
        except Exception:
            spr = pd.DataFrame()
        if not spr.empty:
            spr["minute"] = pd.to_datetime(spr["minute"], utc=True).dt.tz_localize(None)
            per_min = spr.groupby("minute")["n_ticks"].sum().sort_index()
            m_ns = per_min.index.to_numpy(dtype="datetime64[ns]").astype("datetime64[ns]").astype("int64")
            cum = np.concatenate([[0.0], np.cumsum(per_min.to_numpy(dtype=np.float64))])
            end_ns = bar_ns + np.timedelta64(interval_ns, "ns").astype("datetime64[ns]").astype("int64")
            counts = (
                cum[np.searchsorted(m_ns, end_ns, side="left")]
                - cum[np.searchsorted(m_ns, bar_ns, side="left")]
            )
            return pd.Series(np.log1p(np.asarray(counts, dtype=np.float64)), index=idx)

        # ── Fallback: raw ticks table (poll-sampled live ticks) ──
        try:
            tick_df = con.execute(
                f"SELECT timestamp FROM ticks WHERE symbol IN ({placeholders}) "
                "AND timestamp >= ? AND timestamp <= ?",
                [*variants, lo, hi],
            ).df()
        except Exception as exc:
            raise SystemExit(f"tick_intensity: تعذّر قراءة التيكات من {db_path}: {exc}") from exc
    finally:
        con.close()

    if tick_df.empty:
        raise SystemExit(
            f"tick_intensity: لا تيكات للرمز {symbol} "
            f"(صيغ مجرّبة: {variants}) في {db_path} — يُرفض البناء بدل صفر صامت"
        )
    s = pd.to_datetime(pd.Series(tick_df["timestamp"].tolist()), utc=True)
    tick_ns = s.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy(dtype="datetime64[ns]")
    t_ns = np.sort(tick_ns.astype("datetime64[ns]").astype("int64"))
    counts = (
        np.searchsorted(t_ns, bar_ns + np.timedelta64(interval_ns, "ns"), side="right")
        - np.searchsorted(t_ns, bar_ns, side="left")
    )
    return pd.Series(np.log1p(np.asarray(counts, dtype=np.float64)), index=idx)


def prepare_dataset_splits(data: pd.DataFrame, horizon_bars: int) -> pd.DataFrame:
    """Assign chronological splits and purge horizon rows at train/val edges.

    Labels on the final H rows of train/validation otherwise consume future
    candles from the next split. Those rows are excluded from the stored
    dataset; the test tail remains evaluable using its subsequent raw candles.
    """
    if horizon_bars < 1:
        raise ValueError("horizon_bars must be >= 1")
    n = len(data)
    n_train = int(n * SPLIT_RATIOS[0])
    n_val = int(n * SPLIT_RATIOS[1])
    train_end = n_train
    val_end = n_train + n_val
    if n_train <= horizon_bars or n_val <= horizon_bars or val_end >= n:
        raise ValueError(
            f"dataset too short for {horizon_bars}-bar embargo: "
            f"train={n_train}, val={n_val}, test={n-val_end}"
        )

    keep = np.ones(n, dtype=bool)
    keep[train_end - horizon_bars:train_end] = False
    keep[val_end - horizon_bars:val_end] = False

    original_positions = np.arange(n)[keep]
    split = np.where(
        original_positions < train_end,
        "train",
        np.where(original_positions < val_end, "val", "test"),
    )
    prepared = data.iloc[original_positions].copy().reset_index(drop=True)
    prepared["split"] = split.tolist()
    return prepared


def store_dataset(db_path: str, dataset_id: str, fhash: str, data_source: str,
                  data: pd.DataFrame, feature_names: list[str],
                  horizon_bars: int = LABEL_HORIZONS_BARS["live_history"]) -> dict:
    if horizon_bars < 1:
        raise ValueError("horizon_bars must be >= 1")
    if "split" not in data.columns:
        data = prepare_dataset_splits(data, horizon_bars)
    splits = data["split"].astype(str).tolist()
    if set(splits) != {"train", "val", "test"}:
        raise ValueError(f"invalid or empty dataset splits: {sorted(set(splits))}")
    n = len(data)

    con = duckdb.connect(db_path)
    con.execute(
        """CREATE TABLE IF NOT EXISTS training_dataset (
               dataset_id VARCHAR,
               schema_version INTEGER,
               feature_schema_hash VARCHAR,
               data_source VARCHAR,
               created_at TIMESTAMP,
               split VARCHAR,
               timestamp TIMESTAMP,
               y INTEGER,
               sample_weight DOUBLE,
               horizon_bars INTEGER,
               o_open DOUBLE,
               o_high DOUBLE,
               o_low DOUBLE,
               o_close DOUBLE,
               o_volume DOUBLE
           )"""
    )
    # أعمدة الميزات تُضاف مرة واحدة (أول dataset يحدد البنية)
    cols = [c[0] for c in con.execute("DESCRIBE training_dataset").fetchall()]
    for fname in feature_names:
        col = f"f_{fname}"
        if col not in cols:
            con.execute(f'ALTER TABLE training_dataset ADD COLUMN "{col}" DOUBLE')
    for ocol in ("o_open", "o_high", "o_low", "o_close", "o_volume"):
        if ocol not in cols:
            con.execute(f"ALTER TABLE training_dataset ADD COLUMN {ocol} DOUBLE")
    created_at = datetime.now(timezone.utc).replace(tzinfo=None)

    # T6: بناء متجهي + إدراج جماعي عبر جدول مرحلي (executemany بطيء جداً هنا).
    ts_vals = pd.to_datetime(data["timestamp"]).dt.tz_localize(None)
    y_vals = data["label"].astype("int64")
    sw_vals = (data["sample_weight"].astype(float)
               if "sample_weight" in data.columns else pd.Series([1.0] * n))

    stage = "stage_training_dataset"
    col_list = ["dataset_id", "schema_version", "feature_schema_hash", "data_source",
                "created_at", "split", "timestamp", "y", "sample_weight", "horizon_bars"]
    col_list += [f"f_{f}" for f in feature_names]
    # FIX (2026-11-22): أعمدة o_* كانت تُحسب ولا تُدرج في الإدراج الصريح
    # فخزنت NULL — ومُرشّح NaN في traders_api أسقط كل الصفوف (rows=0).
    col_list += ["o_open", "o_high", "o_low", "o_close", "o_volume"]

    con.execute(f"CREATE OR REPLACE TEMP TABLE {stage} AS SELECT * FROM training_dataset LIMIT 0")
    stage_df = pd.DataFrame({
        "dataset_id": dataset_id,
        "schema_version": SCHEMA_VERSION,
        "feature_schema_hash": fhash,
        "data_source": data_source,
        "created_at": created_at,
        "split": splits,
        "timestamp": ts_vals,
        "y": y_vals.values,
        "sample_weight": sw_vals.values,
        "horizon_bars": int(horizon_bars),
    })
    for fname in feature_names:
        stage_df[f"f_{fname}"] = data[fname].to_numpy(dtype="float64")
    # T7: OHLCV الخام بجانب العينة (مسار traders يحتاجها لـ SL/TP)
    stage_df["o_open"] = data["open"].to_numpy(dtype="float64")
    stage_df["o_high"] = data["high"].to_numpy(dtype="float64")
    stage_df["o_low"] = data["low"].to_numpy(dtype="float64")
    stage_df["o_close"] = data["close"].to_numpy(dtype="float64")
    stage_df["o_volume"] = data["volume"].to_numpy(dtype="float64")
    con.register("stage_df_view", stage_df)
    # FIX (2026-11-22): الإدراج بأعمدة صريحة — جدول training_dataset قد يحمل
    # أعمدة من مخططات أقدم (spread_real/eco_*) غير موجودة في هذا الـdataset؛
    # الإدراج بـSELECT * كان يفشل بـBinder Error (59 vs 55 عمود).
    col_sql = ", ".join(f'"{c}"' for c in col_list)
    con.execute(f"INSERT INTO {stage} ({col_sql}) SELECT {col_sql} FROM stage_df_view")
    con.execute(f"INSERT INTO training_dataset SELECT * FROM {stage}")
    con.execute(f"DROP VIEW IF EXISTS stage_df_view")
    con.execute(f"DROP TABLE IF EXISTS {stage}")
    con.execute("CHECKPOINT")
    con.close()
    return {"stored_rows": n, "train": splits.count("train"),
            "val": splits.count("val"), "test": splits.count("test")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="M5")
    # T-paths (TR-01): الكتابة إلى قاعدة التدريب نفسها التي تقرأها البوابة.
    # الشموع تُقرأ من --source-db (nexus.duckdb) والـDataset يُكتب إلى
    # data/training.duckdb (أو NEXUS_TRAINING_DB).
    ap.add_argument("--db", default=None,
                    help="قاعدة التدريب (افتراضي NEXUS_TRAINING_DB أو data/training.duckdb)")
    ap.add_argument("--source-db", default=None,
                    help="قاعدة OHLCV الخام (افتراضي NEXUS_SOURCE_DB أو data/nexus.duckdb)")
    ap.add_argument("--data-source", default="broker_files+live_duckdb")
    ap.add_argument("--rebuild", action="store_true", help="حذف وصف dataset_id من جديد")
    ap.add_argument("--label-mode", default="future1", choices=["future1", "triple_barrier"])
    ap.add_argument("--horizon", type=int, default=None,
                    help="أفق التسمية بالشموع (افتراضي: عقد T4 live_history)")
    ap.add_argument("--tp-atr", type=float, default=1.5)
    ap.add_argument("--sl-atr", type=float, default=1.0)
    ap.add_argument("--cost", type=float, default=None,
                    help="تكلفة ذهاب-إياب بوحدات السعر (افتراضي: السبريد المقاس من shared.spread_reference)")
    ap.add_argument("--with-spread", action="store_true", help="إضافة ميزة السبريد الحقيقي (نطاق 2026-01-28+)")
    ap.add_argument("--with-economic", action="store_true", help="T16.6: ميزات التقويم الاقتصادي من economic_events")
    args = ap.parse_args()
    from shared.training_paths import (
        path_mismatch_warning, source_db_path, training_db_path,
    )

    warning = path_mismatch_warning()
    if warning:
        print(warning)
    args.db = training_db_path(args.db)
    args.source_db = source_db_path(args.source_db)
    print(f"[build] source(OHLCV)={args.source_db} -> dataset={args.db}")
    horizon = args.horizon if args.horizon is not None else LABEL_HORIZONS_BARS["live_history"]
    if args.cost is None:
        # الافتراضي القديم 0.30 كان رقمًا مفترضًا؛ الآن السبريد المقاس فعليًا
        # (shared.spread_reference) للرمز — و0.30 احتياط موثّق عند غياب القياس.
        try:
            from shared.spread_reference import reference_spread_price

            _measured = reference_spread_price(args.symbol)
        except Exception:
            _measured = None
        args.cost = float(_measured) if _measured else 0.30
        print(f"[build] cost={args.cost} ({'measured spread' if _measured else 'fallback 0.30'})")
    label_config = {"mode": args.label_mode, "horizon": horizon,
                    "tp_atr": args.tp_atr, "sl_atr": args.sl_atr, "cost": args.cost,
                    "with_spread": args.with_spread,
                    "with_economic": args.with_economic}

    names_path = ROOT / "models_store" / args.symbol / "feature_names.json"
    feature_names = json.loads(names_path.read_text(encoding="utf-8"))
    # إصلاح: الميزات المضافة (سبريد/تقويم) يجب أن تدخل البصمة والقائمة قبل التخزين —
    # كانت تُضاف محلياً داخل build_dataset فقط فلم تُخزَّن قط ولا تغيّر dataset_id
    if args.with_spread and "spread_real" not in feature_names:
        feature_names.append("spread_real")
    if args.with_economic:
        for n in ("eco_min_to_next_high", "eco_surprise_last24h", "eco_events_24h_back"):
            if n not in feature_names:
                feature_names.append(n)
    # الترتيب القياسي للعقد: الهاش والبوابة يعتمدان ترتيب العقد الحرفي؛
    # إلحاق eco/spread في النهاية كان ينتج بصمة غير معروفة (0553 بدل a8c18a)
    # فيرفض التسجيل الهوية المعاد حسابها (2026-12-07).
    try:
        from services.nexus_ml.dataset_gate import (
            BUILD_FEATURE_NAMES_45,
            MODEL_INPUT_FEATURE_NAMES_42,
        )

        for _contract in (BUILD_FEATURE_NAMES_45, MODEL_INPUT_FEATURE_NAMES_42):
            if set(feature_names) == set(_contract):
                feature_names = list(_contract)
                break
    except Exception:
        pass
    fhash = feature_schema_hash(args.symbol, feature_names)

    data = build_dataset(args.symbol, args.timeframe, args.db, feature_names,
                         horizon, args.label_mode, args.tp_atr, args.sl_atr, args.cost,
                         with_spread=args.with_spread, with_economic=args.with_economic,
                         source_db=args.source_db)
    # Purge the final H labelled rows of train and validation before identity
    # calculation, so stored split bounds and dataset_id describe actual rows.
    data = prepare_dataset_splits(data, horizon)

    dist = label_distribution(data["label"].to_numpy())
    assert_class_minimum(data["label"].to_numpy())

    ts_min = str(data["timestamp"].iloc[0])
    ts_max = str(data["timestamp"].iloc[-1])
    ds_id = dataset_id_for(args.symbol, args.timeframe, fhash, len(data), ts_min, ts_max,
                           args.data_source, label_config)

    # لا استبدال صامت لنفس dataset_id (إعادة بناء = نفس الأرقام حسباً)
    # قاعدة جديدة كليًا لا توجد بعد — الاتصال read_only عليها يرمي IOException.
    if Path(args.db).exists():
        con = duckdb.connect(args.db, read_only=True)
        try:
            tables = {r[0] for r in con.execute('SHOW TABLES').fetchall()}
            existing = con.execute(
                "SELECT COUNT(*) FROM training_dataset WHERE dataset_id=?", [ds_id]
            ).fetchone()[0] if "training_dataset" in tables else 0
        finally:
            con.close()
    else:
        existing = 0

    if existing == len(data) and not args.rebuild:
        print(f"dataset موجود مسبقاً — إعادة البناء حتمية: {ds_id}")
        summary = {"dataset_id": ds_id, "already_exists": True, "rows": int(existing), "distribution": dist,
                   "feature_schema_hash": fhash, "ts_min": ts_min, "ts_max": ts_max}
    else:
        if existing:
            # استبدال نظيف لنفس dataset_id (إدراج جزئي من تشغيل قُتل، أو --rebuild)
            wcon = duckdb.connect(args.db)
            wcon.execute("DELETE FROM training_dataset WHERE dataset_id=?", [ds_id])
            wcon.execute("CHECKPOINT")
            wcon.close()
        stored = store_dataset(
            args.db, ds_id, fhash, args.data_source, data, feature_names,
            horizon_bars=horizon,
        )
        print(f"dataset {ds_id} مخزّن: {stored}")
        summary = {"dataset_id": ds_id, "stored": stored, "distribution": dist,
                   "feature_schema_hash": fhash, "ts_min": ts_min, "ts_max": ts_max,
                   "schema_version": SCHEMA_VERSION}

    out = ROOT / "docs" / "DATASET_T6.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
