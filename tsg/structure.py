"""Swing points and daily bias."""
import numpy as np
import pandas as pd

BULLISH, NEUTRAL, BEARISH = 1, 0, -1
BIAS_NAMES = {BULLISH: "Bullish", NEUTRAL: "Neutral", BEARISH: "Bearish"}


def swing_points(high, low, k: int):
    """Boolean arrays marking swing highs and lows.

    A swing high is above the k candles before it and not below the k after it.
    It can only be recognised k candles LATER; callers must respect that delay.
    """
    h, l = pd.Series(np.asarray(high, float)), pd.Series(np.asarray(low, float))
    is_high = (h > h.shift(1).rolling(k).max()) & (h >= h.shift(-k).rolling(k).max())
    is_low = (l < l.shift(1).rolling(k).min()) & (l <= l.shift(-k).rolling(k).min())
    return is_high.to_numpy(), is_low.to_numpy()


def last_confirmed(values, marks, k: int) -> np.ndarray:
    """At each candle, the price of the latest swing already confirmed at that candle's close."""
    s = pd.Series(np.where(marks, np.asarray(values, float), np.nan))
    return s.shift(k).ffill().to_numpy()


def daily_bias(daily: pd.DataFrame, k: int) -> np.ndarray:
    """Bias known at each daily close, from the last two confirmed swing highs and lows."""
    highs, lows = daily["high"].to_numpy(), daily["low"].to_numpy()
    is_h, is_l = swing_points(highs, lows, k)
    sh, sl = [], []
    out = np.zeros(len(daily), dtype=int)
    for i in range(len(daily)):
        j = i - k  # the swing that this close confirms
        if j >= 0:
            if is_h[j]:
                sh.append(highs[j])
            if is_l[j]:
                sl.append(lows[j])
        if len(sh) > 1 and len(sl) > 1:
            if sh[-1] > sh[-2] and sl[-1] > sl[-2]:
                out[i] = BULLISH
            elif sh[-1] < sh[-2] and sl[-1] < sl[-2]:
                out[i] = BEARISH
    return out
