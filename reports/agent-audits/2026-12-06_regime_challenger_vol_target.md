# Challenger retrain: LightGBM regime model on next-bar volatility

- **Date:** 2026-12-06
- **Scope:** challenger-only. Production model and ensemble consumption unchanged.
- **Dataset (gate-authorized):** `ds_aeac0989781c07b48734354a` (XAUUSD, M5, 45,420 rows, 42 model-input features)
- **Script:** `scripts/train_regime_challenger.py`
- **Challenger artifact:** `models_store/XAUUSD/challenger/lgbm_regime.txt`
- **Production artifact (untouched):** `models_store/XAUUSD/lgbm_regime.txt`

## Target

Point-in-time next-bar volatility, built only from OHLCV columns already in the bundle:

```
rng[i]   = o_high[i] - o_low[i]
trail[i] = median(rng[i-200:i])      # past 200 bars only
label[i] = 1 if rng[i+1] > trail[i] else 0
```

Rows whose next bar crosses a split boundary are dropped (no cross-split label leakage).

## Results (out-of-sample)

| Split | Rows | Base rate | Challenger AUC | Acc@0.5 | AUC thirds |
|---|---|---|---|---|---|
| val | 6,811 | 0.4894 | **0.7321** | 0.6630 | 0.7271 / 0.7287 / 0.7437 |
| test | 6,813 | 0.4960 | **0.7311** | 0.6631 | 0.7138 / 0.7260 / 0.7562 |

Baselines on the same rows:

| Split | Naive ratio AUC (`rng/trail`) | Naive rule accuracy |
|---|---|---|
| val | 0.7514 | 0.6832 |
| test | 0.7648 | 0.6931 |

Production `lgbm_regime` scored against the same next-bar-vol target (read-only):

| Split | AUC(P(HIGH)+P(EXTREME)) | AUC(1-P(LOW)) | AUC(expected regime) |
|---|---|---|---|
| val | 0.5343 | 0.5038 | 0.5477 |
| test | 0.5277 | 0.5359 | 0.5384 |

## Complementary-value check

Within naive-ratio quintiles the challenger still ranks at AUC 0.61–0.67, i.e. it adds
information beyond the naive rule. A logistic blend of `log(naive ratio)` + challenger
probability, fitted on val only:

| Split | Naive | Challenger | Blend |
|---|---|---|---|
| val | 0.7514 | 0.7321 | **0.7691** |
| test | 0.7648 | 0.7311 | **0.7784** |

Top split-importance features (challenger): `spread_real`, `bb_pct_b`, `adx`, `vwap`,
`di_plus`, `macd_signal`, `di_minus`, `tick_imbalance_5`, `atr`, `atr_normalized`.

## Findings

1. The volatility target is real and stable: challenger val/test AUC ≈ 0.73 across all
   chronological thirds.
2. The production regime model carries almost no next-bar-vol information (AUC ≈ 0.53),
   confirming its target (current regime) does not transfer to the next bar.
3. The naive trailing-median rule alone globally outranks the challenger (0.75/0.76),
   so the challenger must not be presented as the best standalone predictor.
4. The challenger is complementary to the naive rule: a 2-input blend reaches
   0.769/0.778 on val/test.

## Not done / requires authorization

- No promotion to production, no champion-gate evaluation of a trading objective,
  no ensemble consumption change (`services/nexus_ml/ensemble.py` regime vote, weight 0.15).
- No service restart (full stack was already down in this session).
- No git write operations.

## Follow-up (same day): real tick intensity + economic test

- Root cause of near-all-zero `tick_intensity`: the builder reads the live `ticks`
  table (2.2M live ticks, 19 days) instead of `spread_by_minute` (built from the
  90M-tick broker file: 266,287 minutes, 83.1M ticks). Dataset bars align with
  `spread_by_minute` at offset 0 (45,420/45,420).
- In-memory experiment (no dataset change): replace `tick_intensity` with
  `log1p(n_ticks)`. Challenger AUC rises 0.7321/0.7311 -> **0.7432/0.7448**
  (val/test); blend with the naive rule 0.7691/0.7784 -> 0.7728/**0.7839**.
  `tick_intensity` becomes the top split-importance feature.
- Economic test (`scripts/eval_vol_signal_economics.py`): 1-bar trades, entry at
  next open, exit at next close, real per-bar spread subtracted, plus a
  non-overlapping horizon sweep (1/3/6/12 bars). Median real spread 0.2486 USD/oz
  vs median |1-bar move| 1.53 USD/oz.
  - Every momentum/fade rule is net negative on test, e.g. momentum all bars
    -0.2656 USD/oz/trade (t=-7.08); random-direction control -0.2426.
  - Only positive cell: fade | high-vol, 1 bar: +0.0550 (n=682, t=0.28, PF 1.031),
    and it is negative on val (-0.1053) -> not stable.
  - Horizon sweep best cells (fade high-vol h=12: +1.73, n=52; h=3: +0.36, n=231)
    are small-sample and inconsistent with val.
- **Conclusion: no net trading edge after real spread costs.** The volatility
  signal is statistically real but does not convert to PnL with these rules.
  It remains a candidate for risk sizing, not for entries, and nothing was
  promoted or replaced.

## Follow-up 2: quote-based microstructure from the full tick file

- The 90M-tick file contains quotes only: flags are 6 (bid+ask), 2 (bid), 4 (ask);
  **zero ticks carry volume**, no last price, no buy/sell flags. No trade tape is
  available, so order-flow/aggressor features cannot be built from it.
- Built per-minute microstructure in a TEMP DuckDB (`tick_micro.duckdb`, never a
  production DB): tick count, spread mean/max/std, mid realized vol/range,
  quote imbalance (bid vs ask updates), mid drift, spread/vol ratio; aggregated
  to M5 and matched 45,420/45,420 bars.
- Direction target (next bar body sign), test split:
  - Univariate AUC: 0.497-0.512 across all microstructure features.
  - Direction model: base 42 features 0.5098; base + microstructure 0.5072
    (val 0.5149 -> 0.5105). No improvement.
- Economic test with the combined direction model on test: `sign(p)` all trades
  -0.2464 USD/oz/trade (t=-6.56, PF 0.793); best threshold cells +0.0587
  (n=162, t=0.26) and +0.0062 (n=465, t=0.05) are noise. Horizon sweep 3/6/12:
  all net negative (PF 0.92-0.99).
- **Conclusion: no directional edge from quote microstructure either.** With
  these data the direction question is closed: 42 features, LSTM and tick
  microstructure all land at AUC ~0.50-0.51.


