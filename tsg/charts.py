"""Plotly charts. Blue = up / demand / target, red = down / supply / stop."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

BLUE, RED, INK, MUTED, GRID = "#257de0", "#ec4647", "#191919", "#666666", "#e7e7e7"


def _style(fig, height, title):
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK)), height=height,
                      template="plotly_white", hovermode="x unified", showlegend=False,
                      margin=dict(l=10, r=90, t=45, b=10), paper_bgcolor="#ffffff",
                      font=dict(family="system-ui, Segoe UI, sans-serif", color=MUTED))
    fig.update_xaxes(gridcolor=GRID, rangeslider_visible=False)
    fig.update_yaxes(gridcolor=GRID, tickformat=",")
    return fig


def price_chart(a, setup=None, before=240, after=120, max_zones=4):
    """Candles with nearby zones; draws entry, stop and target when a setup is given."""
    n = len(a.candles)
    centre = setup.index if setup else n - 1
    lo, hi = max(0, centre - before), min(n, centre + (after if setup else 0) + 1)
    df = a.candles.iloc[lo:hi]
    x0, x1 = df.index[0], df.index[-1] + a.step
    now = setup.time if setup else x1
    fig = go.Figure(go.Candlestick(x=df.index, open=df["open"], high=df["high"], low=df["low"],
                                   close=df["close"], name="Price",
                                   increasing=dict(line=dict(color=BLUE, width=1), fillcolor=BLUE),
                                   decreasing=dict(line=dict(color=RED, width=1), fillcolor=RED)))
    price = a.candles["close"].iloc[centre]
    for side, label, colour in ((1, "Demand", BLUE), (-1, "Supply", RED)):
        if setup and setup.side == side:
            chosen = [z for z in a.zones if z.side == side and z.formed == setup.zone_formed]
        else:  # zones usable at that moment, nearest first
            live = [z for z in a.zones if z.side == side and z.known_at < now
                    and (z.ended is None or z.ended >= now)]
            chosen = sorted(live, key=lambda z: abs(z.near - price))[:1 if setup else max_zones // 2]
        for z in chosen:
            fig.add_shape(type="rect", x0=max(z.formed, x0), x1=min(z.ended or x1, x1), y0=z.low,
                          y1=z.high, fillcolor=colour, opacity=0.18, line_width=0, layer="below")
            fig.add_annotation(x=max(z.formed, x0), y=z.high, text=label, showarrow=False,
                               xanchor="left", yanchor="bottom", font=dict(size=11, color=INK))
    if setup:
        for y, label, colour, dash in ((setup.target, "Target", BLUE, "dash"),
                                       (setup.entry, "Entry", INK, "solid"),
                                       (setup.stop, "Stop", RED, "dash")):
            fig.add_shape(type="line", x0=setup.time, x1=x1, y0=y, y1=y,
                          line=dict(color=colour, width=2, dash=dash))
            fig.add_annotation(x=1, xref="paper", y=y, text=f"{label} {y:,.6g}", showarrow=False,
                               xanchor="left", font=dict(size=12, color=INK))
    title = f"{'BUY' if setup.side > 0 else 'SELL'} setup, {setup.time:%d %b %Y %H:%M} UTC" if setup \
        else "Latest candles and nearest valid zones"
    return _style(fig, 520, title)


def equity_chart(equity: pd.Series, hold: pd.Series):
    """Strategy against buy and hold, both starting from the same amount."""
    fig = go.Figure()
    ends = []
    for s, name, colour in ((hold, "Buy and hold", "#f47230"), (equity, "Strategy", BLUE)):
        d = s.resample("1D").last().dropna()
        fig.add_trace(go.Scatter(x=d.index, y=d, name=name, mode="lines", line=dict(color=colour, width=2),
                                 hovertemplate="%{y:,.0f}"))
        ends.append((d.iloc[-1], name))
        fig.add_annotation(x=d.index[-1], y=np.log10(d.iloc[-1]), text=name, showarrow=False, xanchor="left",
                           xshift=5, font=dict(size=12, color=INK))
    top_v, low_v = max(hold.max(), equity.max()), min(hold.min(), equity.min())
    if abs(np.log(ends[0][0] / ends[1][0])) < 0.07 * np.log(top_v / low_v):  # keep the two end labels apart
        top = 0 if ends[0][0] > ends[1][0] else 1
        fig.layout.annotations[top].yshift, fig.layout.annotations[1 - top].yshift = 9, -9
    _style(fig, 360, "Account value (starting at 10,000, log scale)")
    fig.update_yaxes(type="log", dtick="D2")
    return fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right"))
