# Trading Signal Generator

Applies a fixed daily-bias, supply and demand strategy to 1-hour candles and outputs BUY, SELL or NO TRADE
with entry, stop loss, take profit and the reason. Research and education only: it places no orders and is
not financial advice.

## Run it

Double-click `run_dashboard.bat`. The first run needs Python 3.12 and internet access, and installs the
packages into `%LOCALAPPDATA%\tsg-venv`. From a terminal, using that environment's Python:

    python main.py                              latest BTCUSDT signal (Binance)
    python main.py --source yahoo --symbol GC=F latest gold signal (Yahoo)
    python evaluate.py                          repeat the evaluation, writes reports/
    python audit.py                             independent trade check and random-entry comparison
    python -m pytest                            run the tests

CSV files need 1-hour candles with columns: time, open, high, low, close, volume (UTC).

## Contents

| Path | Purpose |
|---|---|
| `docs/RULES.md` | Exact rules, default values and backtest assumptions |
| `tsg/data.py` | Import, download, cleaning, resampling |
| `tsg/structure.py`, `tsg/zones.py` | Swings and daily bias; supply and demand zones |
| `tsg/signals.py` | Confirmation, entry, stop, target, risk check |
| `tsg/backtest.py` | Trade simulation and metrics |
| `app.py`, `main.py`, `evaluate.py`, `audit.py` | Dashboard, command line, evaluation, independent checks |
| `data/` | BTCUSDT and ETHUSDT 1-hour candles from Binance, Jan 2020 to Nov 2026 |

## Results (default rules, after costs)

R is the amount risked per trade. Buy and hold is shown for comparison.

| Market | Period | Trades | Winners | Average R (95% range) | Return | Buy and hold |
|---|---|---|---|---|---|---|
| BTC | 2020-2023 | 38 | 21% | -0.51 (-0.82 to -0.13) | -17.7% | +487.0% |
| BTC | 2024 onwards | 33 | 21% | -0.52 (-0.88 to -0.07) | -15.4% | +40.8% |
| ETH | 2020-2023 | 32 | 41% | +0.09 (-0.38 to +0.57) | +2.6% | +1664.6% |
| ETH | 2024 onwards | 26 | 42% | +0.13 (-0.41 to +0.69) | +3.3% | -27.1% |

**The strategy has not shown an edge.** It lost on BTC in both periods, even before costs. ETH made a small
gain, but the ranges include zero, so it may be chance.

Twelve parameter variations were compared on BTC 2020-2023. The best with at least 30 trades (12-candle
confirmation window) still lost there, and lost again on 2024 onwards (-0.52 R). The six daily-zone
variations had only 8 to 14 tuning trades each, too few to choose from. Full figures are in `reports/`.

## Limits

- Few trades (about 8 to 10 a year per market), so the averages are uncertain.
- BTC and ETH move together, so they are not independent confirmation. No other market was backtested.
- 2024 onwards has now been looked at. Any new rule needs fresh data for a fair test.
