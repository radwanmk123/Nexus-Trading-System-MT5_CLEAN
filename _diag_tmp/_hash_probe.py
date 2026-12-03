import json, hashlib

cands = {
    'twentyfour': ["ema_9","ema_21","ema_50","ema_200","rsi","macd","macd_histogram","macd_signal","bb_lower","bb_mid","bb_upper","bb_bandwidth","bb_pct_b","stoch_k","stoch_d","vwap","atr","adx","di_plus","di_minus","ichi_conversion","ichi_base","ichi_span_a","ichi_span_b"],
    'current41': ["ema_9", "ema_21", "ema_50", "ema_200", "rsi", "macd", "macd_histogram", "macd_signal", "bb_lower", "bb_mid", "bb_upper", "bb_bandwidth", "bb_pct_b", "stoch_k", "stoch_d", "vwap", "atr", "adx", "di_plus", "di_minus", "ichi_conversion", "ichi_base", "ichi_span_a", "ichi_span_b", "trend_strength", "trend_score", "atr_normalized", "session_overlap", "close", "atr_14", "tick_imbalance_20", "tick_imbalance_5", "dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score", "us10y_level", "us10y_change_5d", "gold_dxy_divergence", "corr_gold_dxy_20", "cross_asset_signal_pts"],
    'eco43': ["ema_9", "ema_21", "ema_50", "ema_200", "rsi", "macd", "macd_histogram", "macd_signal", "bb_lower", "bb_mid", "bb_upper", "bb_bandwidth", "bb_pct_b", "stoch_k", "stoch_d", "vwap", "atr", "adx", "di_plus", "di_minus", "ichi_conversion", "ichi_base", "ichi_span_a", "ichi_span_b", "trend_strength", "trend_score", "atr_normalized", "session_overlap", "close", "atr_14", "tick_imbalance_20", "tick_imbalance_5", "dxy_level", "dxy_change_5d", "dxy_rsi_14", "dxy_trend_score", "us10y_level", "us10y_change_5d", "gold_dxy_divergence", "corr_gold_dxy_20", "cross_asset_signal_pts", "spread_real", "eco_min_to_next_high", "eco_surprise_last24h", "eco_events_24h_back"],
}
for k, v in cands.items():
    payload = json.dumps({"symbol": "XAUUSD", "features": v}, sort_keys=True)
    h = hashlib.sha256(payload.encode()).hexdigest()[:16]
    print(k, len(v), h)
print("target 5787defa98ed99e0")
