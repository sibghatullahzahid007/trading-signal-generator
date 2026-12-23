"""Independent checks on the backtest (before costs).

1. Re-derives every exit directly from the candles and compares it with the simulator.
2. Compares the strategy with random entries that use the same stop sizes, targets and directions.
Usage: python audit.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

from tsg.backtest import simulate
from tsg.config import BacktestConfig
from tsg.data import load_csv
from tsg.signals import analyse

HORIZON = 3000  # candles a random trade may stay open
NEVER = pd.Timestamp.max.tz_localize("UTC")


def exit_mismatches(df, trades):
    bad = 0
    for r in trades.itertuples():
        w, buy = df.loc[r.entry_time:], r.side == "BUY"
        stop = w.index[(w.low <= r.stop) if buy else (w.high >= r.stop)]
        target = w.index[(w.high >= r.target) if buy else (w.low <= r.target)]
        s, g = (stop[0] if len(stop) else NEVER), (target[0] if len(target) else NEVER)
        expected = "Stop" if s <= g else "Target"
        bad += r.outcome != "End of data" and (expected != r.outcome or min(s, g) != r.exit_time)
    return bad


def random_entries(df, setups, rng, n=4000):
    o, h, l = (df[x].to_numpy() for x in ("open", "high", "low"))
    shapes = [(s.side, abs(s.entry - s.stop) / s.entry, s.reward) for s in setups]
    out = []
    for _ in range(n):
        side, k, rr = shapes[rng.integers(len(shapes))]
        i = rng.integers(1000, len(df) - HORIZON)
        stop, target = o[i] * (1 - side * k), o[i] * (1 + side * k * rr)
        hi, lo = h[i:i + HORIZON], l[i:i + HORIZON]
        x = (lo <= stop) if side > 0 else (hi >= stop)
        y = (hi >= target) if side > 0 else (lo <= target)
        p, q = (x.argmax() if x.any() else HORIZON * 9), (y.argmax() if y.any() else HORIZON * 9)
        out.append(rr if q < p else -1)
    return np.array(out)


if __name__ == "__main__":
    for symbol in ("BTCUSDT", "ETHUSDT"):
        df = load_csv(Path(__file__).parent / f"data/{symbol}_1h.csv")
        a = analyse(df)
        t, _ = simulate(a, BacktestConfig(fee_rate=0, slippage_rate=0))
        rng = np.random.default_rng(0)
        r = random_entries(df, a.setups, rng)
        runs = rng.choice(r, (20000, len(t))).mean(axis=1)
        print(f"{symbol}: {len(t)} trades, {exit_mismatches(df, t)} exit mismatches; strategy {t.r.mean():+.3f} R; "
              f"random entries {r.mean():+.3f} R, {(r > 0).mean():.1%} winners; "
              f"random runs as bad or worse: {(runs <= t.r.mean()).mean():.2%}")
