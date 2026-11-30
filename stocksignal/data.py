"""Download daily prices for free (no API key) and keep a local copy.

Yahoo Finance (through the yfinance package) is tried first and Stooq second. If both
fail for a stock, the copy saved by the last successful run is used, so one bad day at a
data provider never takes the site down.
"""
import io
import os
import time
import urllib.request

import pandas as pd

from . import config

COLUMNS = ["Date", "Open", "High", "Low", "Close", "Volume"]
PRICE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "prices")


def _clean(df):
    df = df[COLUMNS].copy()
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.normalize()
    df = df.dropna().drop_duplicates("Date").sort_values("Date")
    df = df[(df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]
    return df.reset_index(drop=True)


def from_yahoo(ticker, start=config.START):
    import yfinance as yf

    raw = yf.Ticker(ticker).history(start=start, auto_adjust=True, actions=False)
    if raw is None or raw.empty:
        raise RuntimeError("Yahoo returned no rows")
    return _clean(raw.reset_index())


def from_stooq(ticker, start=config.START):
    url = "https://stooq.com/q/d/l/?s=%s.us&i=d&d1=%s" % (ticker.lower(), start.replace("-", ""))
    req = urllib.request.Request(url, headers={"User-Agent": "stock-signal/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode()
    df = pd.read_csv(io.StringIO(text))
    if "Close" not in df.columns or df.empty:
        raise RuntimeError("Stooq returned no rows")
    return _clean(df)


def path_for(ticker):
    return os.path.join(PRICE_DIR, "%s.csv" % ticker)


def load_saved(ticker):
    p = path_for(ticker)
    if not os.path.exists(p):
        return None
    return _clean(pd.read_csv(p))


def refresh(ticker):
    """Fetch fresh prices, save them, and return (DataFrame, source name)."""
    errors = []
    for name, fn in (("Yahoo Finance", from_yahoo), ("Stooq", from_stooq)):
        for attempt in range(3):
            try:
                df = fn(ticker)
                if len(df) < 500:
                    raise RuntimeError("only %d rows" % len(df))
                os.makedirs(PRICE_DIR, exist_ok=True)
                out = df.copy()
                out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
                out.to_csv(path_for(ticker), index=False, float_format="%.4f")
                return df, name
            except Exception as e:  # network trouble, rate limits, empty answers
                errors.append("%s: %s" % (name, e))
                time.sleep(2 * (attempt + 1))
    saved = load_saved(ticker)
    if saved is not None:
        print("  %s: download failed (%s); using the saved copy" % (ticker, errors[-1]))
        return saved, "saved copy"
    raise RuntimeError("No prices for %s: %s" % (ticker, "; ".join(errors)))
