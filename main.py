"""Print the latest signal. Examples:
    python main.py                                  (live BTCUSDT from Binance)
    python main.py --source yahoo --symbol GC=F
    python main.py --source csv --file data/BTCUSDT_1h.csv
"""
import argparse

import pandas as pd

from tsg.data import fetch_binance, fetch_yfinance, load_csv
from tsg.signals import analyse


def main():
    p = argparse.ArgumentParser(description="Trading signal generator (research only)")
    p.add_argument("--source", choices=["binance", "yahoo", "csv"], default="binance")
    p.add_argument("--symbol")
    p.add_argument("--file")
    args = p.parse_args()
    if args.source == "csv":
        if not args.file:
            p.error("--file is required with --source csv")
        df = load_csv(args.file)
    elif args.source == "yahoo":
        df = fetch_yfinance(args.symbol or "GC=F")
    else:
        df = fetch_binance(args.symbol or "BTCUSDT", str((pd.Timestamp.now() - pd.Timedelta(days=365)).date()))
    for k, v in analyse(df).latest().items():
        print(f"{k:<8} {'-' if v is None else round(v, 6) if isinstance(v, float) else v}")
    print("\nResearch and education only. Not financial advice.")


if __name__ == "__main__":
    main()
