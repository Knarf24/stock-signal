"""Fast checks on made-up prices (no internet needed): python -m pytest tests -q"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from stocksignal import config, features as F, pipeline  # noqa: E402


def fake_prices(seed, days=1800):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2019-01-01", periods=days)
    r = rng.normal(0.0004, 0.015, days)
    close = 100 * np.exp(np.cumsum(r))
    open_ = close * np.exp(rng.normal(0, 0.004, days))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, days)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, days)))
    vol = rng.integers(1_000_000, 5_000_000, days)
    return pd.DataFrame({"Date": dates, "Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol})


def small_config():
    config.TEST_DAYS, config.VAL_DAYS = 200, 200
    config.SEEDS, config.MAX_EPOCHS, config.PATIENCE = 1, 3, 2


def test_splits_leave_a_gap_so_labels_never_peek_ahead():
    small_config()
    cal = fake_prices(0)["Date"]
    s = F.split_dates(cal)
    days = list(pd.to_datetime(cal))
    gap_train = days.index(s["val"][0]) - days.index(s["train"][1])
    gap_val = days.index(s["test"][0]) - days.index(s["val"][1])
    assert gap_train > config.HORIZON and gap_val > config.HORIZON
    # the last test day still has a known outcome
    assert days.index(s["test"][1]) == len(days) - 1 - config.HORIZON


def test_features_use_only_the_past():
    df = fake_prices(1)
    full = F.build(df, df)
    cut = F.build(df.iloc[:1000], df.iloc[:1000])
    cols = F.FEATURES + ["sma20", "ema_tut"]
    assert np.allclose(full[cols].iloc[:1000].to_numpy(), cut[cols].to_numpy(), equal_nan=True)


def test_pipeline_writes_the_site_data():
    small_config()
    prices = {w["ticker"]: fake_prices(i) for i, w in enumerate(config.WATCHLIST[:3])}
    with tempfile.TemporaryDirectory() as d:
        s = pipeline.run(prices, out_dir=d)
        assert len(s["cards"]) == 3
        assert 0 <= s["cards"][0]["p_up"] <= 1
        detail = json.load(open(os.path.join(d, "SPY.json")))
        assert len(detail["chart"]["close"]) == config.CHART_DAYS
        assert detail["past_calls"]
        hist = json.load(open(os.path.join(d, "history.json")))
        assert len(hist) == 3
        # a second run on the same day does not log the same call twice
        pipeline.run(prices, out_dir=d)
        assert len(json.load(open(os.path.join(d, "history.json")))) == 3


def fake_company(i):
    return {
        "profile": {"long_name": "Fake Co %d" % i, "summary": "Fake Co makes widgets. It sells them online. It was founded in 1990.",
                    "market_cap": 1e11, "pe": 20.0, "revenue_growth": 0.05},
        "dividends": [["2025-03-01", 0.5], ["2025-06-01", 0.5], ["2025-09-01", 0.5]],
        "news": [{"title": "Fake Co beats forecasts and raises outlook", "summary": "", "link": "https://example.com/1",
                  "source": "Wire", "date": "2025-11-20"},
                 {"title": "Fake Co faces lawsuit over widgets", "summary": "", "link": "https://example.com/2",
                  "source": "Wire", "date": "2025-11-19"}],
    }


def test_company_cards_work_without_an_ai_key(monkeypatch):
    from stocksignal import ai
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    small_config()
    prices = {w["ticker"]: fake_prices(i) for i, w in enumerate(config.WATCHLIST[:3])}
    comps = {t: fake_company(i) for i, t in enumerate(prices)}
    with tempfile.TemporaryDirectory() as d:
        s = pipeline.run(prices, out_dir=d, companies=comps)
        card = s["cards"][2]  # AAPL (index funds get a fixed fund card)
        assert s["cards"][1]["one_liner"].startswith("A fund")
        assert card["one_liner"] == "Fake Co makes widgets."
        assert card["stats"]["dividend_yield"] > 0
        assert card["news_mood"] == {"good": 1, "bad": 1, "n": 2}
        detail = json.load(open(os.path.join(d, "%s.json" % card["ticker"])))
        assert detail["company"]["news"][0]["tag"] == "good"
        assert detail["company"]["explain"]["by"] == "template"
    assert ai.rule_tag("Shares plunge after recall") == "bad"
    assert ai.rule_tag("Company names new board member") == "neutral"


def test_both_yahoo_news_shapes_are_read():
    from stocksignal.company import _news_item
    old = {"title": "A", "link": "https://x.com/a", "publisher": "P", "providerPublishTime": 1764000000}
    new = {"content": {"title": "B", "summary": "s", "pubDate": "2025-11-24T10:00:00Z",
                       "provider": {"displayName": "Q"}, "canonicalUrl": {"url": "https://x.com/b"}}}
    assert _news_item(old)["source"] == "P" and _news_item(old)["date"].startswith("2025")
    assert _news_item(new) == {"title": "B", "summary": "s", "link": "https://x.com/b", "source": "Q", "date": "2025-11-24"}


def test_live_calls_are_scored_once_their_week_has_passed():
    dates = pd.bdate_range("2026-01-05", periods=config.HORIZON + 3)
    close = [100.0] * len(dates)
    close[config.HORIZON] = 110.0  # up a week after day 0
    fr = pd.DataFrame({"Date": dates, "Close": close})
    day = lambda i: dates[i].strftime("%Y-%m-%d")
    history = [
        {"ticker": "AAA", "date": day(0), "p": 0.7, "close": 100.0, "outcome": None},  # said up, went up
        {"ticker": "AAA", "date": day(1), "p": 0.7, "close": 100.0, "outcome": None},  # said up, stayed flat
        {"ticker": "AAA", "date": day(len(dates) - 1), "p": 0.4, "close": 100.0, "outcome": None},  # week not over
        {"ticker": "BBB", "date": day(0), "p": 0.7, "close": 100.0, "outcome": None},  # another stock
    ]
    pipeline._score_history(history, "AAA", fr)
    assert [h["outcome"] for h in history] == [1, 0, None, None]
    assert history[0]["end_date"] == day(config.HORIZON) and history[0]["end_close"] == 110.0
