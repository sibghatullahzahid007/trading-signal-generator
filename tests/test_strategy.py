import io

import numpy as np
import pandas as pd
import pytest

from tests.helpers import candles, random_market
from tsg.config import StrategyConfig
from tsg.data import clean, load_csv, resample
from tsg.signals import analyse, plan_trade
from tsg.structure import daily_bias, last_confirmed, swing_points
from tsg.zones import Zone

T0 = pd.Timestamp("2022-01-01", tz="UTC")


def test_swing_is_only_visible_after_k_more_candles():
    high = [1, 2, 5, 3, 2, 1]
    marks, _ = swing_points(high, high, 2)
    assert list(np.flatnonzero(marks)) == [2]
    seen = last_confirmed(high, marks, 2)
    assert np.isnan(seen[:4]).all() and seen[4] == 5


def zigzag(points):
    p = np.concatenate([np.linspace(a, b, 5)[:-1] for a, b in zip(points, points[1:])] + [[points[-1]]])
    return pd.DataFrame({"high": p + 0.1, "low": p - 0.1})


def test_daily_bias():
    assert daily_bias(zigzag([10, 20, 15, 25, 18, 30, 24]), 2)[-1] == 1
    assert daily_bias(zigzag([30, 20, 25, 15, 22, 10, 16]), 2)[-1] == -1
    assert daily_bias(zigzag([10, 20, 15, 25, 12, 30, 20]), 2)[-1] == 0  # higher high, lower low


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("timeframe", ["4h", "1D"])
def test_no_future_data(seed, timeframe):
    """Cutting off the future must not change any earlier bias, status or setup."""
    df = random_market(seed=seed)
    cfg = StrategyConfig(zone_timeframe=timeframe)
    full = analyse(df, cfg)
    if timeframe == "4h":
        assert len(full.setups) >= 3  # otherwise the check proves little
    cuts = list(np.random.default_rng(seed).integers(1500, 5999, 8))
    cuts += [s.index + 1 for s in full.setups[:6]]  # cut right after a signal: hardest case
    for n in cuts:
        part = analyse(df.iloc[:n], cfg)
        assert part.setups == [s for s in full.setups if s.index < n]
        assert (part.bias == full.bias[:n]).all()
        assert part.status == full.status[:n]


def test_setups_obey_the_rules():
    cfg = StrategyConfig()
    df = random_market(seed=4, n=9000)
    a = analyse(df, cfg)
    assert {s.side for s in a.setups} == {1, -1}
    for s in a.setups:
        assert a.bias[s.index] == s.side
        assert s.zone_formed < s.touch_time < s.time
        assert s.side * (s.entry - s.stop) > 0
        assert s.side * (s.stop - (s.zone_low if s.side > 0 else s.zone_high)) <= 0
        assert s.target == pytest.approx(s.entry + s.reward * (s.entry - s.stop))
        assert cfg.min_reward <= s.reward <= cfg.reward_multiple
        assert s.side * (df["close"].iloc[s.index] - s.broken_level) > 0


def zone(side, lo, hi, atr=2.0):
    return Zone(side, lo, hi, T0, T0, atr)


def test_proposal_example_and_risk_checks():
    cfg = StrategyConfig(sl_buffer_atr=0)
    z = zone(1, 98, 99)
    assert plan_trade(1, 100, 98.5, z, [], 1, cfg) == (98, 104, 2.0, None)
    assert plan_trade(-1, 100, 101, zone(-1, 101, 102), [], 1, cfg) == (102, 96, 2.0, None)
    # a nearer opposing zone pulls the target in, or rejects the trade
    assert plan_trade(1, 100, 98.5, z, [zone(-1, 103.5, 105)], 1, cfg)[1] == 103.5
    assert "opposing" in plan_trade(1, 100, 98.5, z, [zone(-1, 101, 105)], 1, cfg)[3]
    assert "maximum" in plan_trade(1, 100, 98.5, zone(1, 98, 99, 0.5), [], 1, cfg)[3]
    assert "invalid" in plan_trade(1, 97, 98.5, z, [], 1, cfg)[3]


def test_latest_signal_and_no_trade():
    df = random_market()
    s = analyse(df).setups[0]
    live = analyse(df.iloc[:s.index + 1]).latest()
    assert live["signal"] in ("BUY", "SELL") and live["stop"] == s.stop
    later = analyse(df.iloc[:s.index + 2]).latest()
    assert later["signal"] == "NO TRADE" and later["entry"] is None and later["reason"]


def test_cleaning_and_csv():
    df = candles([[10, 11, 9, 10], [10, 9, 11, 10], [10, 12, 9, 11]])
    messy = pd.concat([df.iloc[::-1], df.iloc[[0]]])
    assert len(clean(messy)) == 2  # duplicate and impossible (high < low) candles removed
    text = "Date,Open,High,Low,Close\n1640995200000,1,2,0.5,1.5\n1640998800000,1.5,2,1,1.2\n"
    got = load_csv(io.StringIO(text))
    assert got.index[0] == T0 and list(got["volume"]) == [0, 0]
    with pytest.raises(ValueError, match="close"):
        load_csv(io.StringIO("time,open,high,low\n2022-01-01,1,2,0.5\n"))


def test_resample_knows_close_time():
    r = resample(random_market(n=10), "4h")
    assert r["known_at"].iloc[0] == T0 + pd.Timedelta("4h")


def test_bad_inputs():
    with pytest.raises(ValueError):
        StrategyConfig(min_reward=3)
    with pytest.raises(ValueError, match="too coarse"):
        analyse(random_market(n=100, freq="1D"))
