import numpy as np
import pandas as pd


def random_market(n=6000, seed=1, freq="1h"):
    """Deterministic made-up candles with alternating trends (tests only)."""
    rng = np.random.default_rng(seed)
    drift = 0.0006 * np.sign(np.sin(np.arange(n) / 350))
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.006, n)))
    open_ = np.r_[100, close[:-1]]
    wick = np.abs(rng.normal(0, 0.003, (2, n)))
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * (1 + wick[0]),
                         "low": np.minimum(open_, close) * (1 - wick[1]), "close": close,
                         "volume": 1.0}, index=pd.date_range("2022-01-01", periods=n, freq=freq, tz="UTC"))


def candles(rows, start="2022-01-01"):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], dtype=float,
                        index=pd.date_range(start, periods=len(rows), freq="1h", tz="UTC")).assign(volume=1.0)
