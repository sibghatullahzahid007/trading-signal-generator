"""Chronological trade simulation and performance metrics."""
import numpy as np
import pandas as pd

from .config import BacktestConfig
from .signals import SIDE_NAMES, Analysis


def simulate(a: Analysis, cfg: BacktestConfig = BacktestConfig(), start=None, end=None):
    """Trade the setups one at a time. Returns (trades, equity by candle).

    Conservative choices: fill at the NEXT candle's open; if stop and target fall inside
    one candle the stop is assumed first; a gap through the stop fills at the open.
    """
    df = a.candles
    idx = df.index
    o, h, l, c = (df[x].to_numpy() for x in ("open", "high", "low", "close"))
    first = idx.searchsorted(pd.Timestamp(start, tz="UTC")) if start else 0
    last = (idx.searchsorted(pd.Timestamp(end, tz="UTC")) if end else len(df)) - 1
    if last <= first:
        raise ValueError("No candles in the selected period")
    cash = cfg.initial_equity
    curve = np.full(len(df), np.nan)
    curve[first] = cash
    trades, free_from = [], first
    for s in a.setups:
        e = s.index + 1
        if s.index < free_from or e > last:
            continue
        side = s.side
        if side * (o[e] - s.stop) <= 0 or side * (s.target - o[e]) <= 0:
            continue  # opened beyond the stop or target: setup no longer valid
        fill = o[e] * (1 + side * cfg.slippage_rate)
        risk = side * (fill - s.stop)
        qty = min(cash * cfg.risk_per_trade / risk, cash * cfg.max_leverage / fill)
        fee_in = qty * fill * cfg.fee_rate
        for x in range(e, last + 1):
            hit_stop = side * ((l[x] if side > 0 else h[x]) - s.stop) <= 0
            hit_target = side * ((h[x] if side > 0 else l[x]) - s.target) >= 0
            if hit_stop:
                raw = min(o[x], s.stop) if side > 0 else max(o[x], s.stop)
                outcome = "Stop"
                break
            if hit_target:
                raw, outcome = s.target, "Target"
                break
            curve[x] = cash - fee_in + side * qty * (c[x] - fill)
        else:
            raw, outcome = c[last], "End of data"
        exit_price = raw * (1 - side * cfg.slippage_rate)
        fees = fee_in + qty * exit_price * cfg.fee_rate
        pnl = side * qty * (exit_price - fill) - fees
        cash += pnl
        curve[x] = cash
        trades.append({"side": SIDE_NAMES[side], "signal_time": s.time, "entry_time": idx[e],
                       "exit_time": idx[x], "entry": fill, "stop": s.stop, "target": s.target,
                       "exit": exit_price, "outcome": outcome, "planned_rr": s.reward,
                       "pnl": pnl, "fees": fees, "r": pnl / (qty * risk), "equity": cash,
                       "reason": s.reason})
        free_from = x
    equity = pd.Series(curve, index=idx).iloc[first:last + 1].ffill()
    return pd.DataFrame(trades), equity


def metrics(trades: pd.DataFrame, equity: pd.Series) -> dict:
    """Section 8 metrics. R = result divided by the amount risked, after costs."""
    peak = equity.cummax().clip(lower=equity.iloc[0])
    m = {"trades": len(trades), "win_rate": np.nan, "profit_factor": np.nan, "avg_r": np.nan,
         "avg_r_low": np.nan, "avg_r_high": np.nan, "max_consecutive_losses": 0,
         "net_return": equity.iloc[-1] / equity.iloc[0] - 1,
         "max_drawdown": float((equity / peak - 1).min()), "fees": 0.0}
    if trades.empty:
        return m
    pnl, r = trades["pnl"].to_numpy(), trades["r"].to_numpy()
    losses = -pnl[pnl < 0].sum()
    run = longest = 0
    for p in pnl:
        run = run + 1 if p <= 0 else 0
        longest = max(longest, run)
    # 95% bootstrap interval: could the average plausibly be zero?
    means = np.random.default_rng(0).choice(r, (5000, len(r))).mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    m.update(win_rate=float((pnl > 0).mean()), avg_r=float(r.mean()),
             avg_r_low=float(lo), avg_r_high=float(hi), max_consecutive_losses=longest,
             profit_factor=float(pnl[pnl > 0].sum() / losses) if losses else np.inf,
             fees=float(trades["fees"].sum()))
    return m


def buy_and_hold(df: pd.DataFrame, cfg: BacktestConfig, start=None, end=None) -> pd.Series:
    utc = lambda d: pd.Timestamp(d, tz="UTC") if d else None
    part = df.loc[utc(start):utc(end) - pd.Timedelta(1) if end else None]
    cost = 1 - cfg.fee_rate - cfg.slippage_rate
    return cfg.initial_equity * cost * part["close"] / part["open"].iloc[0]


def market_condition(df: pd.DataFrame, times, days=90, threshold=0.20) -> list:
    """Label each time Rising/Falling/Sideways by the preceding `days` return (no future data)."""
    closed = df["close"]
    now = closed.index.searchsorted(pd.DatetimeIndex(times)) - 1
    then = closed.index.searchsorted(pd.DatetimeIndex(times) - pd.Timedelta(days=days)) - 1
    p = closed.to_numpy()
    out = []
    for a, b in zip(now, then):
        if b < 0:
            out.append("Unknown")
            continue
        g = p[a] / p[b] - 1
        out.append("Rising" if g > threshold else "Falling" if g < -threshold else "Sideways")
    return out
