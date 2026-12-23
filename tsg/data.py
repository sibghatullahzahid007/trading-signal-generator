"""Load, download, clean and resample OHLCV candles. Index = candle OPEN time, UTC."""
import json
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["open", "high", "low", "close", "volume"]
BINANCE_URL = "https://api.binance.com/api/v3/klines"
HOUR_MS = 3_600_000


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Sort, de-duplicate and drop impossible candles. Gaps are left as gaps, never filled."""
    df = df.rename(columns=lambda c: str(c).strip().lower())
    missing = [c for c in COLUMNS[:4] if c not in df.columns]
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(missing)}")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    df = df[COLUMNS].apply(pd.to_numeric, errors="coerce")
    df.index = pd.to_datetime(df.index, utc=True).as_unit("ns")
    df.index.name = "time"
    df = df[df.index.notna()]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df["volume"] = df["volume"].fillna(0.0)
    df = df.dropna(subset=COLUMNS[:4])
    body = df[["open", "close"]]
    ok = (df["low"] > 0) & (df["low"] <= body.min(axis=1)) & (df["high"] >= body.max(axis=1))
    return df[ok].astype(float)


def base_step(df: pd.DataFrame) -> pd.Timedelta:
    """Candle length, taken as the most common gap between candles."""
    if len(df) < 2:
        raise ValueError("At least two candles are needed")
    return pd.Series(df.index[1:] - df.index[:-1]).mode().iloc[0]


def quality_report(df: pd.DataFrame) -> dict:
    step = base_step(df)
    expected = int((df.index[-1] - df.index[0]) / step) + 1
    return {"candles": len(df), "first": df.index[0], "last": df.index[-1],
            "step": step, "missing": expected - len(df)}


def load_csv(source) -> pd.DataFrame:
    """Read a CSV whose first column (or a time/date/datetime/timestamp column) is the open time."""
    raw = pd.read_csv(source)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    col = next((c for c in ("time", "datetime", "timestamp", "date", "open time", "open_time")
                if c in raw.columns), raw.columns[0])
    stamp = raw.pop(col)
    if pd.api.types.is_numeric_dtype(stamp):
        size = stamp.abs().median()
        unit = "s" if size < 1e11 else "ms" if size < 1e14 else "us" if size < 1e17 else "ns"
        raw.index = pd.to_datetime(stamp.to_numpy(), unit=unit, utc=True)
    else:
        raw.index = pd.DatetimeIndex(pd.to_datetime(stamp, utc=True, errors="coerce"))
    return clean(raw)


def _get_json(url: str):
    # Python's default context uses the Windows certificate store, so verification
    # still works behind antivirus or office HTTPS scanning.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 400:
                raise ValueError(f"Binance rejected the request: {e.read().decode()[:200]}") from e
            if attempt == 3:
                raise
        except OSError:
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)


def fetch_binance(symbol="BTCUSDT", start="2020-01-01", end=None) -> pd.DataFrame:
    """Closed 1-hour candles from Binance's public API (no account or key needed)."""
    now = int(time.time() * 1000)
    lo = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    hi = min(now, int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)) if end else now

    def page(t):
        q = urllib.parse.urlencode({"symbol": symbol.upper(), "interval": "1h", "startTime": t,
                                    "endTime": min(t + 1000 * HOUR_MS, hi) - 1, "limit": 1000})
        return _get_json(f"{BINANCE_URL}?{q}")

    with ThreadPoolExecutor(4) as pool:
        rows = [r for p in pool.map(page, range(lo, hi, 1000 * HOUR_MS)) for r in p]
    rows = [r for r in rows if r[6] < now]  # drop the candle still forming
    if not rows:
        raise ValueError(f"No data returned for {symbol}")
    df = pd.DataFrame([r[1:6] for r in rows], columns=COLUMNS,
                      index=pd.to_datetime([r[0] for r in rows], unit="ms", utc=True))
    return clean(df)


def _ca_bundle() -> str:
    """certifi's roots plus the ones Windows trusts, for libraries that ignore the Windows store."""
    import certifi
    pem = Path(certifi.where()).read_text(encoding="utf-8")
    for der in ssl.create_default_context().get_ca_certs(binary_form=True):
        pem += "\n" + ssl.DER_cert_to_PEM_cert(der)
    path = Path(tempfile.gettempdir()) / "tsg_ca_bundle.pem"
    path.write_text(pem, encoding="utf-8")
    return str(path)


def fetch_yfinance(symbol="GC=F", days=720) -> pd.DataFrame:
    """1-hour candles from Yahoo Finance. Yahoo keeps roughly the last 730 days of hourly data."""
    import yfinance as yf
    from curl_cffi import requests as creq
    session = creq.Session(impersonate="chrome", verify=_ca_bundle())
    df = yf.Ticker(symbol, session=session).history(period=f"{days}d", interval="1h",
                                                    auto_adjust=False)
    if df.empty:
        raise ValueError(f"No data returned for {symbol}")
    df = clean(df)
    return df[df.index + pd.Timedelta(hours=1) <= pd.Timestamp.now(tz="UTC")]


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Build higher-timeframe candles. `known_at` is when each candle has fully closed."""
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    out = out.dropna(subset=["open"])
    out["known_at"] = out.index + pd.Timedelta(rule)
    return out


def atr(df: pd.DataFrame, period: int) -> np.ndarray:
    """Average True Range: simple mean of the last `period` true ranges."""
    prev = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(),
                    (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean().to_numpy()
