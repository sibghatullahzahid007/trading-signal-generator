"""Section 8 evaluation: tune on 2020-2023, then test once on unseen 2024 onwards.

Usage: python evaluate.py     (writes reports/)
"""
import itertools
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pandas as pd

from tsg.backtest import buy_and_hold, market_condition, metrics, simulate
from tsg.charts import equity_chart, price_chart
from tsg.config import BacktestConfig, StrategyConfig
from tsg.data import load_csv
from tsg.signals import analyse

ROOT = Path(__file__).parent
SPLIT = "2024-01-01"
MIN_TRADES = 30
GRID = [dict(zone_timeframe=z, reward_multiple=r, confirm_window=w)
        for z, r, w in itertools.product(("4h", "1D"), (2.0, 3.0), (12, 24, 48))]
PERIODS = {"tuning 2020-2023": (None, SPLIT), "unseen 2024 onwards": (SPLIT, None)}


def job(args):
    symbol, name, params = args
    df = load_csv(f"data/{symbol}_1h.csv")
    a = analyse(df, replace(StrategyConfig(), **params))
    rows, kept = [], {}
    for period, (start, end) in PERIODS.items():
        for costs in (True, False):
            bt = BacktestConfig() if costs else BacktestConfig(fee_rate=0, slippage_rate=0)
            trades, eq = simulate(a, bt, start, end)
            if costs:
                kept[period] = (trades, eq)
                if len(trades):
                    trades["condition"] = market_condition(df, trades["signal_time"])
            rows.append({"symbol": symbol, "settings": name, **params, "period": period,
                         "costs": costs, **metrics(trades, eq)})
    return rows, (symbol, name), kept


def main():
    jobs = [("BTCUSDT", "baseline", {})]
    jobs += [("BTCUSDT", f"grid{i}", p) for i, p in enumerate(GRID)]
    with ProcessPoolExecutor(4) as pool:
        done = list(pool.map(job, jobs))
        table = pd.DataFrame([r for d in done for r in d[0]])
        tune = table[table["costs"] & (table["period"] == "tuning 2020-2023")
                     & table["settings"].str.startswith("grid") & (table["trades"] >= MIN_TRADES)]
        best = tune.sort_values("avg_r", ascending=False).iloc[0]["settings"]  # tuning data only
        chosen = GRID[int(best[4:])]
        done += list(pool.map(job, [("ETHUSDT", "baseline", {}), ("ETHUSDT", best, chosen)]))
    table = pd.DataFrame([r for d in done for r in d[0]])
    table.to_csv(ROOT / "reports/all_results.csv", index=False)
    kept = {d[1]: d[2] for d in done}
    show = ["symbol", "settings", "period", "costs", "trades", "win_rate", "profit_factor", "avg_r",
            "avg_r_low", "avg_r_high", "max_drawdown", "max_consecutive_losses", "net_return"]
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print(f"Chosen on tuning data only: {best} {chosen}\n")
    print(table[table["settings"].isin(["baseline", best])][show].round(3).to_string(index=False))
    print("\nAll variations, tuning period, after costs")
    print(tune[["settings", "zone_timeframe", "reward_multiple", "confirm_window", "trades",
                "avg_r", "net_return"]].round(3).to_string(index=False))
    print("\nBuy and hold")
    for s in ("BTCUSDT", "ETHUSDT"):
        df = load_csv(f"data/{s}_1h.csv")
        for p, (a, b) in PERIODS.items():
            e = buy_and_hold(df, BacktestConfig(), a, b)
            print(s, p, f"{e.iloc[-1] / 10000 - 1:+.1%}, max drawdown {(e / e.cummax() - 1).min():.1%}")
    df = load_csv(ROOT / "data/BTCUSDT_1h.csv")
    a = analyse(df)
    price_chart(a, a.setups[-1]).write_html(ROOT / "reports/example_setup.html")
    trades, eq = simulate(a)
    equity_chart(eq, buy_and_hold(df, BacktestConfig())).write_html(ROOT / "reports/btc_account_value.html")
    parts = []
    for (s, name), periods in kept.items():
        if name in ("baseline", best):
            for p, (t, _) in periods.items():
                parts.append(t.assign(symbol=s, settings=name, period=p))
    trades = pd.concat(parts)
    trades.to_csv(ROOT / "reports/trades.csv", index=False)
    by = trades.groupby(["symbol", "settings", "condition"])["r"].agg(["count", "mean"])
    by.round(3).to_csv(ROOT / "reports/by_market_condition.csv")
    print("\nBy market condition (both periods)\n", by.round(3))


if __name__ == "__main__":
    main()
