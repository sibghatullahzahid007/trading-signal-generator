# Rule specification

These rules and default values were fixed before the first backtest. All values are in `tsg/config.py`.
Times are UTC. Every decision is made at the close of a 1-hour candle, using only candles already closed.

| Step | Rule | Defaults |
|---|---|---|
| 1. Daily bias | A daily swing high is above the 2 candles before it and not below the 2 after it (reversed for lows), so it is known 2 days later. Bullish: the last two swing highs and the last two swing lows are both rising. Bearish: both falling. Anything else: neutral, NO TRADE. | `bias_swing` 2 |
| 2. Zones | Taken from 4-hour swing points (3 candles each side). Demand runs from the swing low up to the candle body; supply from the swing high down to the body. Height is held between 0.25 and 1 ATR(14). Price must move at least 1 ATR away within the next 3 candles. | `zone_*`, `departure_atr` 1 |
| Zone ends | After 30 days, after a 1-hour close beyond its far edge, after 2 visits, or once it has produced a setup. | `zone_expiry_days`, `max_visits` |
| 3. Zone reached | A 1-hour candle trades into a zone that matches the bias. | |
| 4. Confirmation | Within 24 candles of the touch, a 1-hour candle closes across the latest confirmed local swing (2 candles each side) in the direction of the bias. | `confirm_window` 24, `confirm_swing` 2 |
| 5. Entry | Close of the confirmation candle. The backtest fills at the next candle's open. | |
| 6. Stop loss | Beyond the zone or the furthest price of the visit, whichever is further, plus 0.25 hourly ATR. | `sl_buffer_atr` |
| 7. Take profit | 2 x the risk. If an opposing zone is nearer, its near edge becomes the target. If that leaves under 1.5 x the risk, the setup is rejected. | `reward_multiple`, `min_reward` |
| 8. Risk check | Rejected if the stop distance is zero, invalid, or above 3 zone-timeframe ATRs. | `max_stop_atr` |

If several zones qualify, the most recently formed one is used.

## Backtest assumptions

- One position at a time; 1% of equity risked per trade; no borrowing (position value is capped at equity).
- 0.10% fee and 0.02% slippage/spread on each side.
- If the stop and target fall in the same candle, the stop is assumed to come first. A gap through the stop fills at the open.
- SELL trades are hypothetical shorts; borrowing and funding costs are not included.
- Missing candles are left missing, never invented.
