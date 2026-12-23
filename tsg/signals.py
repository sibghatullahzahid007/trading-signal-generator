"""Signal engine: walks through candles in time order and applies Steps 1-8 of the proposal."""
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .config import StrategyConfig
from .data import atr, base_step, resample
from .structure import BIAS_NAMES, daily_bias, last_confirmed, swing_points
from .zones import Zone, detect_zones

SIDE_NAMES = {1: "BUY", -1: "SELL"}


@dataclass(frozen=True)
class Setup:
    index: int                 # confirmation candle
    time: pd.Timestamp         # its close: the moment the signal exists
    side: int
    entry: float
    stop: float
    target: float
    reward: float              # reward-to-risk multiple
    zone_low: float
    zone_high: float
    zone_formed: pd.Timestamp
    touch_time: pd.Timestamp
    broken_level: float
    reason: str


@dataclass
class Analysis:
    candles: pd.DataFrame
    step: pd.Timedelta
    bias: np.ndarray           # daily bias known at each candle's close
    status: list               # reason text for every candle
    setups: list = field(default_factory=list)
    zones: list = field(default_factory=list)

    def latest(self) -> dict:
        """The Section 5 output for the most recent closed candle."""
        i = len(self.candles) - 1
        out = {"signal": "NO TRADE", "time": self.candles.index[i] + self.step,
               "price": float(self.candles["close"].iloc[i]),
               "bias": BIAS_NAMES[int(self.bias[i])], "entry": None, "stop": None,
               "target": None, "reward": None, "reason": self.status[i]}
        if self.setups and self.setups[-1].index == i:
            s = self.setups[-1]
            out.update(signal=SIDE_NAMES[s.side], entry=s.entry, stop=s.stop,
                       target=s.target, reward=s.reward)
        return out

    def setups_frame(self) -> pd.DataFrame:
        df = pd.DataFrame([asdict(s) for s in self.setups])
        if not df.empty:
            df["side"] = df["side"].map(SIDE_NAMES)
        return df


def plan_trade(side, entry, extreme, zone, opposing, base_atr, cfg):
    """Steps 6-8. Returns (stop, target, reward, None) or (None, None, None, why rejected)."""
    far = min(zone.low, extreme) if side > 0 else max(zone.high, extreme)
    stop = far - side * cfg.sl_buffer_atr * base_atr
    risk = side * (entry - stop)
    if not np.isfinite(risk) or risk <= 0 or stop <= 0:
        return None, None, None, "invalid stop distance"
    if risk > cfg.max_stop_atr * zone.atr:
        return None, None, None, "stop distance above the maximum"
    reward = cfg.reward_multiple
    room = [side * (z.near - entry) / risk for z in opposing if side * (z.far - entry) > 0]
    if room:
        reward = min(reward, min(room))
    if reward < cfg.min_reward:
        return None, None, None, "opposing zone too close to the entry"
    target = entry + side * reward * risk
    if target <= 0:
        return None, None, None, "invalid target"
    return stop, target, reward, None


def analyse(df: pd.DataFrame, cfg: StrategyConfig = StrategyConfig()) -> Analysis:
    """Run the strategy over cleaned base-timeframe candles.

    Each decision at candle t uses only information available at the close of t.
    """
    step = base_step(df)
    if step > pd.Timedelta(cfg.zone_timeframe) / 2:
        raise ValueError(f"Candles of {step} are too coarse for {cfg.zone_timeframe} zones; use 1-hour data")
    n = len(df)
    opens = df.index
    closes_at = opens + step
    h, l, c = (df[x].to_numpy() for x in ("high", "low", "close"))
    base_atr = atr(df, cfg.atr_period)

    # Step 1: at each candle, the bias from the last daily candle that has closed
    daily = resample(df, "1D")
    known = daily_bias(daily, cfg.bias_swing)
    pos = np.searchsorted(daily["known_at"].to_numpy(), closes_at.to_numpy(), side="right") - 1
    bias = np.where(pos >= 0, known[np.maximum(pos, 0)], 0)

    # Step 2: candidate zones, released to the loop only once known
    pending = detect_zones(resample(df, cfg.zone_timeframe), cfg)

    is_h, is_l = swing_points(h, l, cfg.confirm_swing)
    swing_high = last_confirmed(h, is_h, cfg.confirm_swing)
    swing_low = last_confirmed(l, is_l, cfg.confirm_swing)

    expiry = pd.Timedelta(days=cfg.zone_expiry_days)
    active: dict[int, list[Zone]] = {1: [], -1: []}
    setups, status, nxt = [], [], 0

    for t in range(n):
        while nxt < len(pending) and pending[nxt].known_at <= opens[t]:
            active[pending[nxt].side].append(pending[nxt])
            nxt += 1

        # Step 3: update visits, expiry and invalidation for every live zone
        for side in (1, -1):
            keep = []
            for z in active[side]:
                in_visit = z.touch >= 0 and t - z.touch <= cfg.confirm_window
                price = l[t] if side > 0 else h[t]
                if opens[t] - z.known_at > expiry:
                    z.ended, z.end_reason = opens[t], "expired"
                elif side * (c[t] - z.far) < 0:
                    z.ended, z.end_reason = closes_at[t], "broken"
                elif not in_visit and z.visits >= cfg.max_visits:
                    z.ended, z.end_reason = opens[t], "used up"
                else:
                    if in_visit:
                        z.extreme = min(z.extreme, price) if side > 0 else max(z.extreme, price)
                    elif side * (z.near - price) >= 0:
                        z.touch, z.extreme, z.visits = t, price, z.visits + 1
                    keep.append(z)
            active[side] = keep

        side = int(bias[t])
        if side == 0:
            status.append("Daily bias is neutral or unclear")
            continue
        name = "demand" if side > 0 else "supply"
        lead = f"{BIAS_NAMES[side]} daily bias"
        if not active[side]:
            status.append(f"{lead}, but no valid {name} zone")
            continue
        visited = [z for z in active[side] if z.touch >= 0 and t - z.touch <= cfg.confirm_window]
        if not visited:
            status.append(f"{lead}; waiting for price to reach a {name} zone")
            continue

        # Step 4: this candle must close across the latest confirmed local swing
        level = swing_high[t] if side > 0 else swing_low[t]
        crossed = (t > 0 and np.isfinite(level)
                   and side * (c[t] - level) > 0 and side * (c[t - 1] - level) <= 0)
        if not crossed:
            status.append(f"{lead}; price reached a {name} zone, waiting for confirmation")
            continue

        # Steps 5-8, using the most recently formed of the visited zones
        z = max(visited, key=lambda q: q.formed)
        stop, target, reward, why = plan_trade(side, c[t], z.extreme, z, active[-side], base_atr[t], cfg)
        if why:
            status.append(f"{lead}, {name} zone touched and confirmed, but rejected: {why}")
            continue
        reason = (f"{lead}; {name} zone {z.low:,.6g}-{z.high:,.6g} touched; "
                  f"candle closed {'above' if side > 0 else 'below'} local swing {level:,.6g}")
        setups.append(Setup(t, closes_at[t], side, float(c[t]), float(stop), float(target),
                            float(reward), float(z.low), float(z.high), z.formed,
                            opens[z.touch], float(level), reason))
        status.append(reason)
        z.ended, z.end_reason = closes_at[t], "traded"
        active[side].remove(z)

    return Analysis(df, step, bias, status, setups, pending[:nxt])
