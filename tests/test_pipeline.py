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
