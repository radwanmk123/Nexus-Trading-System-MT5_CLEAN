"""
Technical indicator calculations — fully vectorised with pandas / numpy.

Uses pandas_ta as the primary engine with manual fallbacks where needed.
Every function accepts a DataFrame with columns: open, high, low, close, volume
and returns the *same* DataFrame with new indicator columns appended.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from shared.pandas_ta_compat import ta

logger = logging.getLogger(__name__)


# ── EMA ──────────────────────────────────────────────────────────────────────

def calculate_ema(
    df: pd.DataFrame,
    periods: list[int] | None = None,
) -> pd.DataFrame:
    if periods is None:
        periods = [9, 21, 50, 200]
    for p in periods:
        df[f"ema_{p}"] = ta.ema(df["close"], length=p)
    return df


# ── RSI ──────────────────────────────────────────────────────────────────────

def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    df["rsi"] = ta.rsi(df["close"], length=period)
    return df


# ── MACD ─────────────────────────────────────────────────────────────────────

def calculate_macd(
    df: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    macd = ta.macd(df["close"], fast=fast, slow=slow, signal=signal)
    if macd is not None and not macd.empty:
        df["macd"] = macd.iloc[:, 0]
        df["macd_histogram"] = macd.iloc[:, 1]
        df["macd_signal"] = macd.iloc[:, 2]
    return df


# ── Bollinger Bands ──────────────────────────────────────────────────────────

def calculate_bollinger_bands(
    df: pd.DataFrame,
    period: int = 20,
    std: float = 2.0,
) -> pd.DataFrame:
    bb = ta.bbands(df["close"], length=period, std=std)
    if bb is not None and not bb.empty:
        df["bb_lower"] = bb.iloc[:, 0]
        df["bb_mid"] = bb.iloc[:, 1]
        df["bb_upper"] = bb.iloc[:, 2]
        df["bb_bandwidth"] = bb.iloc[:, 3]
        df["bb_pct_b"] = bb.iloc[:, 4]
    return df


# ── Stochastic Oscillator ───────────────────────────────────────────────────

def calculate_stochastic(
    df: pd.DataFrame,
    k: int = 14,
    d: int = 3,
) -> pd.DataFrame:
    stoch = ta.stoch(df["high"], df["low"], df["close"], k=k, d=d)
    if stoch is not None and not stoch.empty:
        df["stoch_k"] = stoch.iloc[:, 0]
        df["stoch_d"] = stoch.iloc[:, 1]
    return df


# ── VWAP ─────────────────────────────────────────────────────────────────────

def calculate_vwap(df: pd.DataFrame) -> pd.DataFrame:
    if "volume" not in df.columns or df["volume"].sum() == 0:
        df["vwap"] = np.nan
        return df
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    cum_tp_vol = (typical * df["volume"]).cumsum()
    cum_vol = df["volume"].cumsum()
    df["vwap"] = cum_tp_vol / cum_vol.replace(0, np.nan)
    return df


# ── ATR ──────────────────────────────────────────────────────────────────────

def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    df["atr"] = ta.atr(df["high"], df["low"], df["close"], length=period)
    return df


# ── ADX ──────────────────────────────────────────────────────────────────────

def calculate_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    adx = ta.adx(df["high"], df["low"], df["close"], length=period)
    if adx is not None and not adx.empty:
        df["adx"] = adx.iloc[:, 0]
        df["di_plus"] = adx.iloc[:, 1]
        df["di_minus"] = adx.iloc[:, 2]
    return df


# ── Ichimoku Cloud ───────────────────────────────────────────────────────────

def calculate_ichimoku(df: pd.DataFrame) -> pd.DataFrame:
    """يحسب سحابة Ichimoku بطريقة لا تعتمد على قيمة إرجاع ستُزال.

    F1937 (2026-12-04): ``ta.ichimoku`` كان يُستدعى بلا وسائط ويُتوقّع
    إرجاع **tuple** — وهو سلوك مُعلَن للإزالة في pandas-ta:
      - الإصدار القادم: الإرجاع يصبح DataFrame واحداً.
      - الإصدار الذي بعده: الـtuple يُحذف كلياً.
    أي أن الترقية كانت ستُوقف حساب Ichimoku **بصمت** (لا استثناء، فقط
    أعمدة مفقودة)، وهذا نفس نمط الخطر في F1937.

    الحل: طلب ``as_dataframe=True`` صريحاً (القيمة المستقبلية)، مع مسار
    احتياطي للنسخ القديمة التي لا تعرف الوسيط.
    """
    span = None
    try:
        result = ta.ichimoku(
            df["high"], df["low"], df["close"], as_dataframe=True,
        )
    except TypeError:
        # نسخة لا تعرف as_dataframe (مثل 0.4.47) — نستخدم الـtuple.
        result = ta.ichimoku(df["high"], df["low"], df["close"])

    if isinstance(result, tuple):
        # المسار الحالي: (span DataFrame, span projection) — أو None
        span = result[0] if len(result) >= 1 else None
    else:
        span = result

    if span is None:
        return df
    try:
        if not hasattr(span, "empty") or span.empty:
            return df
        cols = list(span.columns)
        if len(cols) < 4:
            logger.warning(
                "calculate_ichimoku: عدد أعمدة غير متوقع (%d): %s", len(cols), cols
            )
            return df
        # أسماء الأعمدة في pandas-ta: ISA_9 (span A)، ISB_26 (span B)،
        # ITS_9 (conversion)، IKS_26 (base)، ICS_26 (chikou). نُسند
        # بالمعنى الدلالي لا بالترتيب لأنه قد يتغيّر بين الإصدارات.
        semantic = {
            "ITS": "ichi_conversion",
            "IKS": "ichi_base",
            "ISA": "ichi_span_a",
            "ISB": "ichi_span_b",
        }
        assigned = 0
        for src in cols:
            key = src.split("_")[0].upper()
            dst = semantic.get(key)
            if dst:
                df[dst] = span[src].to_numpy()[: len(df)]
                assigned += 1
        if assigned < 3:
            # احتياط: إسناد بالترتيب إذا لم تُطابق الأسماء
            order = ["ichi_conversion", "ichi_base", "ichi_span_a", "ichi_span_b"]
            for idx, dst in enumerate(order[: len(cols)]):
                if dst not in df.columns:
                    df[dst] = span[cols[idx]].to_numpy()[: len(df)]
            logger.warning(
                "calculate_ichimoku: أسماء أعمدة غير معروفة %s — أُسندت بالترتيب",
                cols,
            )
    except Exception:
        logger.warning("calculate_ichimoku: تعذّر إسناد الأعمدة", exc_info=True)
    return df


# ── Master function ──────────────────────────────────────────────────────────

def calculate_all(df: pd.DataFrame) -> pd.DataFrame:
    """Run *every* indicator and return the enriched DataFrame."""
    df = df.copy()
    for col in ("open", "high", "low", "close"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "volume" in df.columns:
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)

    df = calculate_ema(df)
    df = calculate_rsi(df)
    df = calculate_macd(df)
    df = calculate_bollinger_bands(df)
    df = calculate_stochastic(df)
    df = calculate_vwap(df)
    df = calculate_atr(df)
    df = calculate_adx(df)
    df = calculate_ichimoku(df)
    return df
