"""Company facts, simple stats and news, all from free Yahoo Finance data (via yfinance).

Every fetch is best-effort: if Yahoo refuses, the last saved copy in data/company/ is used,
and the page simply shows less.
"""
import json
import math
import os
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config

COMPANY_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "company")

PROFILE_KEYS = {
    "longName": "long_name", "sector": "yahoo_sector", "industry": "industry",
    "longBusinessSummary": "summary", "website": "website", "city": "city", "state": "state",
    "country": "country", "fullTimeEmployees": "employees", "marketCap": "market_cap",
    "totalRevenue": "revenue", "revenueGrowth": "revenue_growth", "profitMargins": "profit_margin",
    "trailingPE": "pe", "forwardPE": "forward_pe", "beta": "beta",
    "fiftyTwoWeekHigh": "high_52w", "fiftyTwoWeekLow": "low_52w", "quoteType": "quote_type",
    "totalAssets": "fund_assets", "netExpenseRatio": "expense_ratio",
}


def _num(v):
    try:
        v = float(v)
        return None if math.isnan(v) or math.isinf(v) else v
    except (TypeError, ValueError):
        return None


def _path(ticker):
    return os.path.join(COMPANY_DIR, "%s.json" % ticker)


def load_saved(ticker):
    try:
        with open(_path(ticker)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(ticker, data):
    os.makedirs(COMPANY_DIR, exist_ok=True)
    with open(_path(ticker), "w") as f:
        json.dump(data, f, indent=1, sort_keys=True)


def _news_item(n):
    """yfinance has used two shapes for news; accept both."""
    c = n.get("content") if isinstance(n.get("content"), dict) else n
    title = c.get("title")
    if not title:
        return None
    link = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or c.get("link")
    provider = (c.get("provider") or {}).get("displayName") or c.get("publisher") or ""
    when = c.get("pubDate") or c.get("displayTime")
    if not when and c.get("providerPublishTime"):
        when = datetime.fromtimestamp(c["providerPublishTime"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not link or not str(link).startswith("http"):
        return None
    return {"title": str(title).strip(), "summary": str(c.get("summary") or c.get("description") or "").strip()[:600],
            "link": link, "source": provider, "date": (when or "")[:10]}


def fetch(ticker):
    """Profile, trailing-year dividends and news from Yahoo, merged over the saved copy."""
    saved = load_saved(ticker)
    out = dict(saved)
    try:
        import yfinance as yf

        t = yf.Ticker(ticker)
        try:
            info = t.info or {}
            prof = {}
            for k, name in PROFILE_KEYS.items():
                v = info.get(k)
                if v is None:
                    continue
                prof[name] = v if isinstance(v, str) else _num(v)
            if prof:
                out["profile"] = prof
        except Exception as e:
            print("  %s: no profile (%s)" % (ticker, e))
        try:
            div = t.dividends
            if div is not None and len(div):
                div.index = pd.to_datetime(div.index).tz_localize(None)
                out["dividends"] = [[d.strftime("%Y-%m-%d"), round(float(v), 4)]
                                    for d, v in div[div.index >= pd.Timestamp.now() - pd.Timedelta(days=5 * 366)].items()]
            else:
                out.setdefault("dividends", [])
        except Exception as e:
            print("  %s: no dividends (%s)" % (ticker, e))
        try:
            items = [x for x in (_news_item(n) for n in (t.news or [])) if x]
            if items:
                items.sort(key=lambda x: x["date"], reverse=True)
                out["news"] = items[: config.NEWS_PER_STOCK]
                out["news_fetched"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        except Exception as e:
            print("  %s: no news (%s)" % (ticker, e))
        time.sleep(0.4)
    except Exception as e:
        print("  %s: Yahoo company data failed (%s)" % (ticker, e))
    save(ticker, out)
    return out


def stats(prices, company):
    """Simple, beginner-friendly numbers computed from the price history."""
    df = prices.sort_values("Date")
    c = df["Close"].to_numpy(float)
    dates = pd.to_datetime(df["Date"]).to_numpy()
    last = c[-1]

    def back(days):
        cutoff = dates[-1] - np.timedelta64(days, "D")
        i = np.searchsorted(dates, cutoff)
        return None if i <= 0 else c[i]

    def change(days):
        b = back(days)
        return None if b is None else round(float(last / b - 1), 4)

    rets = np.diff(np.log(c[-253:]))
    vol = float(np.std(rets) * math.sqrt(252)) if len(rets) > 20 else None
    peak = np.maximum.accumulate(c[-253:])
    drawdown = float((c[-253:] / peak - 1).min()) if len(c) > 20 else None
    year_start = np.searchsorted(dates, np.datetime64(str(pd.Timestamp(dates[-1]).year) + "-01-01"))
    ytd = round(float(last / c[year_start - 1] - 1), 4) if year_start > 0 else None

    divs = company.get("dividends") or []
    cutoff = (pd.Timestamp(dates[-1]) - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
    paid = sum(v for d, v in divs if d > cutoff)
    dy = round(paid / last, 4) if paid > 0 else 0.0

    p = company.get("profile") or {}
    return {
        "change_1m": change(30), "change_ytd": ytd, "change_1y": change(365), "change_5y": change(5 * 365),
        "volatility": None if vol is None else round(vol, 3),
        "swing": None if vol is None else ("calm" if vol < 0.22 else "bumpy" if vol < 0.38 else "wild"),
        "worst_drop_1y": None if drawdown is None else round(drawdown, 4),
        "dividend_yield": dy, "dividend_per_year": round(paid, 4),
        "high_52w": round(float(c[-253:].max()), 2), "low_52w": round(float(c[-253:].min()), 2),
        "market_cap": p.get("market_cap") or p.get("fund_assets"),
        "pe": p.get("pe"), "revenue": p.get("revenue"), "revenue_growth": p.get("revenue_growth"),
        "profit_margin": p.get("profit_margin"), "employees": p.get("employees"),
    }
