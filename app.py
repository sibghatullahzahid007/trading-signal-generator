"""Dashboard. Start with: streamlit run app.py"""
from pathlib import Path

import pandas as pd
import streamlit as st

from tsg.backtest import buy_and_hold, market_condition, metrics, simulate
from tsg.charts import equity_chart, price_chart
from tsg.config import BacktestConfig, StrategyConfig
from tsg.data import fetch_binance, fetch_yfinance, load_csv, quality_report
from tsg.signals import SIDE_NAMES, analyse

ROOT = Path(__file__).parent
st.set_page_config(page_title="Trading Signal Generator", layout="wide")


@st.cache_data(show_spinner="Loading candles...", ttl=600)
def get_data(source, symbol, start):
    if source == "Sample data":
        return load_csv(ROOT / f"data/{symbol}_1h.csv")
    if source == "Binance (live)":
        return fetch_binance(symbol, start)
    return fetch_yfinance(symbol)


@st.cache_data(show_spinner="Reading file...")
def read_upload(file):
    return load_csv(file)


@st.cache_resource(show_spinner="Applying the strategy...", max_entries=8)
def run(df, cfg):
    return analyse(df, cfg)


with st.sidebar:
    st.header("Market")
    source = st.selectbox("Data source", ["Sample data", "Binance (live)", "Yahoo Finance", "CSV file"])
    symbol, start, upload = None, None, None
    if source == "Sample data":
        symbol = st.selectbox("Symbol", ["BTCUSDT", "ETHUSDT"])
    elif source == "Binance (live)":
        symbol = st.text_input("Symbol", "BTCUSDT").strip().upper()
        start = str(st.date_input("From", pd.Timestamp.now() - pd.Timedelta(days=365)))
    elif source == "Yahoo Finance":
        symbol = st.text_input("Symbol", "GC=F", help="Gold GC=F, EUR/USD EURUSD=X, Apple AAPL").strip()
    else:
        upload = st.file_uploader("1-hour candles: time, open, high, low, close, volume", type="csv")
    st.header("Strategy rules")
    d = StrategyConfig()
    zone_tf = st.selectbox("Zone timeframe", ["4h", "1D"])
    reward = st.number_input("Reward multiple (R)", 1.5, 5.0, d.reward_multiple, 0.5)
    window = st.number_input("Candles allowed for confirmation", 1, 200, d.confirm_window)
    buffer = st.number_input("Stop buffer (ATR)", 0.0, 3.0, d.sl_buffer_atr, 0.05)
    max_stop = st.number_input("Maximum stop distance (ATR)", 0.5, 10.0, d.max_stop_atr, 0.5)
    st.header("Costs and risk")
    fee = st.number_input("Fee per side (%)", 0.0, 2.0, 0.10, 0.01)
    slip = st.number_input("Slippage and spread per side (%)", 0.0, 2.0, 0.02, 0.01)
    risk = st.number_input("Risk per trade (%)", 0.1, 5.0, 1.0, 0.1)

st.html("<style>[data-testid=stMetricValue]{font-size:1.6rem}</style>")
st.title("Trading Signal Generator")
st.caption("Research and education only. Hypothetical setups, not financial advice. No orders are placed.")

if source == "CSV file" and upload is None:
    st.info("Upload a CSV file in the sidebar to begin.")
    st.stop()
try:
    df = read_upload(upload) if upload is not None else get_data(source, symbol, start)
    quality = quality_report(df)
    a = run(df, StrategyConfig(zone_timeframe=zone_tf, reward_multiple=reward, confirm_window=window,
                               sl_buffer_atr=buffer, max_stop_atr=max_stop))
except Exception as e:  # show data and settings problems on the page
    st.error(f"Could not run the analysis: {e}")
    st.stop()

fmt = lambda v: "-" if v is None else f"{v:,.6g}" if abs(v) < 1000 else f"{v:,.2f}"
now = a.latest()
signal_tab, history_tab, test_tab = st.tabs(["Latest signal", "Past setups", "Backtest"])

with signal_tab:
    for col, (k, v) in zip(st.columns([1.5, 1.2, 1, 1, 1, 1]), {
            "Signal": now["signal"], "Daily bias": now["bias"], "Entry": fmt(now["entry"]),
            "Stop loss": fmt(now["stop"]), "Take profit": fmt(now["target"]),
            "Risk to reward": f"1 : {now['reward']:.2f}" if now["reward"] else "-"}.items()):
        col.metric(k, v)
    st.write(f"**Reason:** {now['reason']}")
    st.caption(f"Candle closed {now['time']:%d %b %Y %H:%M} UTC at {fmt(now['price'])}. "
               f"{quality['candles']:,} candles from {quality['first']:%d %b %Y}; {quality['missing']:,} missing "
               "(includes hours when the market is closed).")
    live = a.setups[-1] if now["signal"] != "NO TRADE" else None
    st.plotly_chart(price_chart(a, live), width="stretch", key="latest")

with history_tab:
    if not a.setups:
        st.info("No setups met all the rules in this data.")
    else:
        options = list(reversed(range(len(a.setups))))
        pick = st.selectbox(f"{len(a.setups)} setups", options, format_func=lambda i:
                            f"{a.setups[i].time:%d %b %Y %H:%M}  {SIDE_NAMES[a.setups[i].side]}")
        s = a.setups[pick]
        st.write(f"**Reason:** {s.reason}")
        st.plotly_chart(price_chart(a, s), width="stretch", key="history")
        table = a.setups_frame().drop(columns=["index"]).iloc[::-1]
        st.dataframe(table, hide_index=True, width="stretch")
        st.download_button("Download setups (CSV)", table.to_csv(index=False), "setups.csv")

with test_tab:
    first, last = df.index[0].date(), df.index[-1].date()
    left, right = st.columns(2)
    begin = left.date_input("Test from", first, min_value=first, max_value=last)
    finish = right.date_input("Test to", last, min_value=first, max_value=last)
    if begin >= finish:
        st.error("The start date must be before the end date.")
        st.stop()
    bt = BacktestConfig(fee_rate=fee / 100, slippage_rate=slip / 100, risk_per_trade=risk / 100)
    end = str(finish + pd.Timedelta(days=1))
    trades, equity = simulate(a, bt, str(begin), end)
    m = metrics(trades, equity)
    hold = buy_and_hold(df, bt, str(begin), end)
    num = lambda v, spec: "-" if pd.isna(v) else format(v, spec)
    cells = {"Trades": str(m["trades"]), "Winning trades": num(m["win_rate"], ".0%"),
             "Profit factor": num(m["profit_factor"], ".2f"), "Average result": num(m["avg_r"], "+.2f") + " R",
             "Net return": num(m["net_return"], "+.1%"), "Buy and hold": f"{hold.iloc[-1] / bt.initial_equity - 1:+.1%}",
             "Maximum drawdown": num(m["max_drawdown"], ".1%"), "Longest losing run": str(m["max_consecutive_losses"])}
    items = list(cells.items())
    for row in (items[:4], items[4:]):
        for col, (k, v) in zip(st.columns(4), row):
            col.metric(k, v)
    if trades.empty:
        st.info("No trades in this period.")
    else:
        lo, hi = m["avg_r_low"], m["avg_r_high"]
        verdict = ("The range includes zero, so this result could be chance." if lo <= 0 <= hi else
                   "The whole range is below zero." if hi < 0 else "The whole range is above zero.")
        st.write(f"The true average is plausibly between {lo:+.2f} R and {hi:+.2f} R (95% range, {len(trades)} trades). "
                 f"{verdict} R is the amount risked per trade.")
        st.plotly_chart(equity_chart(equity, hold), width="stretch")
        trades["condition"] = market_condition(df, trades["signal_time"])
        by = trades.groupby("condition")["r"].agg(["count", "mean"]).reset_index()
        by.columns = ["Market condition (prior 90 days)", "Trades", "Average R"]
        st.dataframe(by.round(2), hide_index=True)
        st.dataframe(trades.iloc[::-1], hide_index=True, width="stretch")
        st.download_button("Download trades (CSV)", trades.to_csv(index=False), "trades.csv")
