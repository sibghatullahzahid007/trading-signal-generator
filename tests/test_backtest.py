import numpy as np
import pandas as pd
import pytest

from tests.helpers import candles, random_market
from tsg.backtest import buy_and_hold, market_condition, metrics, simulate
from tsg.config import BacktestConfig
from tsg.signals import Analysis, Setup, analyse

FREE = BacktestConfig(fee_rate=0, slippage_rate=0, max_leverage=100)


def run(rows, side=1, stop=98, target=104, cfg=FREE, at=(0,)):
    df = candles(rows)
    sets = [Setup(i, df.index[i] + pd.Timedelta("1h"), side, 100, stop, target, 2, 0, 0,
                  df.index[0], df.index[0], 0, "") for i in at]
    return simulate(Analysis(df, pd.Timedelta("1h"), np.zeros(len(df)), [], sets), cfg)


FLAT = [100, 101, 99, 100]


def test_target_and_stop_results():
    t, eq = run([FLAT, FLAT, [100, 105, 99, 104]])
    assert t.outcome[0] == "Target" and t.r[0] == pytest.approx(2) and eq.iloc[-1] == pytest.approx(10200)
    t, _ = run([FLAT, FLAT, [100, 101, 97, 98]])
    assert t.outcome[0] == "Stop" and t.r[0] == pytest.approx(-1)
    t, _ = run([FLAT, [100, 101, 95, 96]], side=-1, stop=102, target=96)
    assert t.outcome[0] == "Target" and t.r[0] == pytest.approx(2)


def test_stop_first_when_both_hit_and_gap_fill():
    t, _ = run([FLAT, [100, 105, 97, 100]])
    assert t.outcome[0] == "Stop"
    t, _ = run([FLAT, FLAT, [95, 96, 94, 95]])  # gaps through the stop
    assert t.exit[0] == 95 and t.r[0] == pytest.approx(-2.5)


def test_fills_at_next_open_and_skips_invalid():
    t, _ = run([FLAT, [101, 102, 100, 101], [101, 105, 100, 104]])
    assert t.entry[0] == 101
    t, _ = run([FLAT, [97, 98, 96, 97]])
    assert t.empty


def test_one_position_at_a_time():
    t, _ = run([FLAT] * 6, at=(0, 1, 2))
    assert len(t) == 1 and t.outcome[0] == "End of data"


def test_costs_and_leverage_cap():
    cfg = BacktestConfig(fee_rate=0.001, slippage_rate=0, max_leverage=1)
    t, eq = run([FLAT, FLAT, [100, 105, 99, 104]], cfg=cfg)
    # 1% risk over a 2-point stop wants 50 units (half of equity)
    assert t.fees[0] == pytest.approx(50 * 100 * .001 + 50 * 104 * .001)
    assert eq.iloc[-1] == pytest.approx(10000 + 200 - t.fees[0])
    t, _ = run([FLAT, FLAT, [100, 105, 99, 104]], stop=99.9, target=104, cfg=cfg)
    assert t.outcome[0] == "Stop" and abs(t.pnl[0]) < 100  # capped at 100 units


def test_metrics():
    eq = pd.Series([100, 110, 99, 120.0])
    tr = pd.DataFrame({"pnl": [10, -11, -1, 22.0], "r": [1, -1, -.1, 2.0], "fees": 0.0})
    m = metrics(tr, eq)
    assert m["win_rate"] == .5 and m["profit_factor"] == pytest.approx(32 / 12)
    assert m["max_drawdown"] == pytest.approx(-.1) and m["max_consecutive_losses"] == 2


def test_period_and_equity_consistency():
    a = analyse(random_market(seed=4, n=9000))
    t, eq = simulate(a, start="2022-04-01", end="2022-10-01")
    assert t.entry_time.min() >= pd.Timestamp("2022-04-01", tz="UTC")
    assert t.exit_time.max() < pd.Timestamp("2022-10-01", tz="UTC")
    assert eq.iloc[-1] == pytest.approx(10000 + t.pnl.sum())


def test_market_condition_ignores_future():
    df = random_market(n=5000)
    when = [df.index[4000]]
    changed = df.copy()
    changed.iloc[4000:] *= 10
    assert market_condition(df, when) == market_condition(changed, when)


def test_buy_and_hold_period():
    df = random_market(n=2000)
    e = buy_and_hold(df, FREE, "2022-01-10", "2022-02-01")
    assert e.index[0] == pd.Timestamp("2022-01-10", tz="UTC") and e.index[-1] < pd.Timestamp("2022-02-01", tz="UTC")
    assert e.iloc[-1] == pytest.approx(10000 * df.close[e.index[-1]] / df.open[e.index[0]])
