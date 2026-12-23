"""Every number the strategy uses. docs/RULES.md explains each one."""
from dataclasses import dataclass


@dataclass(frozen=True)
class StrategyConfig:
    # Step 1 - daily bias
    bias_swing: int = 2            # candles each side of a daily swing point
    # Step 2 - zones
    zone_timeframe: str = "4h"     # "4h" or "1D"
    zone_swing: int = 3            # candles each side of a zone swing point
    atr_period: int = 14
    zone_min_atr: float = 0.25     # zone height limits, in zone-timeframe ATRs
    zone_max_atr: float = 1.0
    departure_atr: float = 1.0     # price must leave the zone by this many ATRs
    zone_expiry_days: float = 30.0
    max_visits: int = 2            # visits allowed before a zone counts as used up
    # Step 4 - confirmation
    confirm_swing: int = 2         # candles each side of a local (base timeframe) swing
    confirm_window: int = 24       # base candles allowed between zone touch and confirmation
    # Steps 6-8 - stop, target, risk check
    sl_buffer_atr: float = 0.25    # extra stop room, in base-timeframe ATRs
    reward_multiple: float = 2.0
    min_reward: float = 1.5        # reject if an opposing zone leaves less than this (in R)
    max_stop_atr: float = 3.0      # reject stops wider than this many zone-timeframe ATRs

    def __post_init__(self):
        if self.zone_timeframe not in ("4h", "1D"):
            raise ValueError("zone_timeframe must be '4h' or '1D'")
        for name in ("bias_swing", "zone_swing", "atr_period", "max_visits",
                     "confirm_swing", "confirm_window"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1")
        if not 0 < self.zone_min_atr <= self.zone_max_atr:
            raise ValueError("zone_min_atr must be positive and not above zone_max_atr")
        if self.sl_buffer_atr < 0 or self.max_stop_atr <= 0:
            raise ValueError("sl_buffer_atr must be >= 0 and max_stop_atr > 0")
        if not 0 < self.min_reward <= self.reward_multiple:
            raise ValueError("min_reward must be positive and not above reward_multiple")


@dataclass(frozen=True)
class BacktestConfig:
    initial_equity: float = 10_000.0
    risk_per_trade: float = 0.01   # fraction of equity lost if the stop is hit (before costs)
    max_leverage: float = 1.0      # position value may not exceed equity x this
    fee_rate: float = 0.001        # per side (0.10%)
    slippage_rate: float = 0.0002  # per side (0.02%), covers spread as well
