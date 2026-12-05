# Execution Cost Contract v1

**Status:** Shared calculation contract added; consumers not yet migrated.  
**Version:** `1`  
**Initial validation target:** XAUUSD  
**Implementation:** `shared/execution_costs.py`

## 1. Meaning

The canonical cost is the adverse round-trip cost expressed in the instrument's quoted price units, with an equivalent cash value for the requested lot size:

`total_round_trip_price = spread_component + entry_slippage + exit_slippage + commission_price_equivalent`

Commission is the actual combined opening+closing commission for one standard lot. It is converted using the symbol's configured `pip_size` and `pip_value_per_lot`; lot size is applied when producing cash cost.

## 2. Price-basis rule

The caller must explicitly declare the OHLC price basis:

- **Bid candles:** BUY pays the entry spread; SELL pays the exit spread. This matches the repository's documented MT5 bid-candle execution convention.
- **Mid candles:** half of the entry spread plus half of the exit spread is charged; equivalently, the average of the two full quoted spreads.

Entry and exit spreads are separate inputs because the market spread may change between fills.

## 3. Inputs and provenance

Every call must explicitly supply:
- symbol and side (BUY/SELL);
- price basis (bid/mid);
- entry and exit spread in price units;
- adverse entry and exit slippage in price units;
- round-trip commission per standard lot and its currency;
- PnL currency and lot size;
- separate provenance labels for spread, slippage and commission.

No numeric defaults are invented. Negative, non-finite, missing, or unsupported inputs are rejected. Current `AssetSpec.pip_value_per_lot` is documented as USD-denominated, so v1 rejects non-USD PnL currencies and currency-mismatched commissions rather than silently applying a wrong conversion. Supporting other account/profit currencies requires an explicit, timestamp-aligned FX conversion contract.

## 4. Important non-equivalence

This contract does not mean that every historical candle already has observed spread, slippage or commission:
- observed tick spread is preferred where the historical feed contains it;
- broker-spec spread may be used only as a clearly labelled fallback/scenario, not represented as observed history;
- realized slippage and commission should come from broker deal records when available;
- a scenario estimate must be labelled as a scenario and kept distinct from measured execution costs.

Missing historical components must remain missing or be handled by an explicitly named scenario. Do not silently substitute zero.

## 5. Integration gates

The v1 helper is pure calculation infrastructure; existing consumers have not yet been changed. Before migration:
1. Add bid/mid parity fixtures for each supported symbol and verify pip-value/currency metadata.
2. Add a timestamp-aligned historical spread adapter.
3. Add broker-deal adapters for realized slippage and commission, including open/close commission aggregation.
4. Adapt Triple Barrier labels to evaluate BUY and SELL with the same side-aware cost contract; preserve old label versions for reproducibility.
5. Adapt both backtest engines and record component costs separately, ensuring no double subtraction where fills already embed spread/slippage.
6. Update dataset identity to include cost-contract version and source provenance.
7. Run XAUUSD M5 replay, compare old/new economics, and test before any rollout.

## 6. Safety

- No existing spread, slippage, commission, SL/TP or risk default was changed by adding v1.
- No live execution path consumes this helper yet.
- No model training or backtest was run as part of this commit.
