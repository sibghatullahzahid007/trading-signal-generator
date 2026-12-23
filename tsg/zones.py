"""Supply and demand zones built from higher-timeframe swing points."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import StrategyConfig
from .data import atr
from .structure import swing_points


@dataclass
class Zone:
    side: int                 # +1 demand (buy area), -1 supply (sell area)
    low: float
    high: float
    formed: pd.Timestamp      # open time of the swing candle
    known_at: pd.Timestamp    # first moment the zone could have been drawn
    atr: float
    # live state, updated by the signal engine
    visits: int = 0
    touch: int = -1           # candle index at which the current visit began
    extreme: float = np.nan   # furthest price reached during the current visit
    ended: pd.Timestamp | None = None
    end_reason: str = ""

    @property
    def near(self):
        """Edge price reaches first."""
        return self.high if self.side > 0 else self.low

    @property
    def far(self):
        """Edge whose break invalidates the zone."""
        return self.low if self.side > 0 else self.high


def detect_zones(htf: pd.DataFrame, cfg: StrategyConfig) -> list[Zone]:
    """Zones ordered by the time they became known."""
    k = cfg.zone_swing
    o, h, l, c = (htf[x].to_numpy() for x in ("open", "high", "low", "close"))
    a = atr(htf, cfg.atr_period)
    is_h, is_l = swing_points(h, l, k)
    zones = []
    for i in range(len(htf) - k):
        if not (is_h[i] or is_l[i]) or not np.isfinite(a[i + k]):
            continue
        unit = a[i + k]
        after = slice(i + 1, i + k + 1)
        if is_l[i]:
            height = np.clip(min(o[i], c[i]) - l[i], cfg.zone_min_atr * unit, cfg.zone_max_atr * unit)
            top = l[i] + height
            if h[after].max() - top >= cfg.departure_atr * unit:
                zones.append(Zone(1, l[i], top, htf.index[i], htf["known_at"].iloc[i + k], unit))
        if is_h[i]:
            height = np.clip(h[i] - max(o[i], c[i]), cfg.zone_min_atr * unit, cfg.zone_max_atr * unit)
            bottom = h[i] - height
            if bottom - l[after].min() >= cfg.departure_atr * unit:
                zones.append(Zone(-1, bottom, h[i], htf.index[i], htf["known_at"].iloc[i + k], unit))
    return zones
