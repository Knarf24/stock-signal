"""Turn daily prices into model inputs, labels and the averaging baselines.

Everything on day t uses only prices known at the close of day t. The label looks
HORIZON days ahead, so the splits leave a gap of HORIZON days between them: no training
label ever peeks into the validation or test period (the leak in the original tutorial,
which tuned on its test data).
"""
import numpy as np
import pandas as pd

from . import config

FEATURES = ["ret1", "ret5", "range", "body", "volume", "ema_gap", "market"]
FEATURE_HELP = {
    "ret1": "today's % change",
    "ret5": "change over the last 5 days",
    "range": "today's high-to-low spread",
    "body": "open-to-close move",
    "volume": "volume vs. its 20-day average",
    "ema_gap": "price vs. its 20-day moving average",
    "market": "the S&P 500's move today",
}


def ema(values, decay):
    """The tutorial's exponential moving average: avg = decay*avg + (1-decay)*x."""
    out = np.empty(len(values))
    run = values[0]
    for i, v in enumerate(values):
        run = decay * run + (1 - decay) * v
        out[i] = run
    return out


def build(df, market):
    """One row per trading day with features, label and baseline forecasts."""
    m = market[["Date", "Close"]].rename(columns={"Close": "MktClose"})
    d = df.merge(m, on="Date", how="inner").sort_values("Date").reset_index(drop=True)
    c = d["Close"].to_numpy(float)
    logc = np.log(c)
    out = pd.DataFrame({"Date": d["Date"], "Close": c})
    out["ret1"] = np.r_[np.nan, np.diff(logc)]
    out["ret5"] = pd.Series(logc).diff(5).to_numpy()
    out["range"] = np.log(d["High"] / d["Low"]).to_numpy()
    out["body"] = np.log(d["Close"] / d["Open"]).to_numpy()
    vol = np.log(d["Volume"].to_numpy(float) + 1.0)
    out["volume"] = vol - pd.Series(vol).shift(1).rolling(20).mean().to_numpy()
    ema20 = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy()
    out["ema_gap"] = logc - np.log(ema20)
    out["market"] = np.r_[np.nan, np.diff(np.log(d["MktClose"].to_numpy(float)))]

    # Label: did the close HORIZON trading days later end higher than today's?
    fut = pd.Series(c).shift(-config.HORIZON).to_numpy()
    out["fwd"] = np.log(fut / c)
    out["up"] = np.where(np.isnan(fut), np.nan, (fut > c).astype(float))

    # The tutorial's averaging methods, used as direction calls: the forecast is the
    # average, so "up" means the average sits above today's price.
    out["sma20"] = pd.Series(c).rolling(20).mean().to_numpy()
    out["ema_tut"] = ema(c, 0.5)
    out["prev_close"] = np.r_[np.nan, c[:-1]]
    out["sma20_prev"] = np.r_[np.nan, out["sma20"].to_numpy()[:-1]]
    out["ema_tut_prev"] = np.r_[np.nan, out["ema_tut"].to_numpy()[:-1]]
    return out


def split_dates(calendar):
    """Train / validation / test date ranges on the shared trading calendar."""
    cal = pd.Series(sorted(pd.to_datetime(calendar).unique()))
    labeled = cal.iloc[: len(cal) - config.HORIZON]
    h = config.HORIZON
    test = labeled.iloc[-config.TEST_DAYS:]
    val = labeled.iloc[-(config.TEST_DAYS + h + config.VAL_DAYS): -(config.TEST_DAYS + h)]
    train_end = labeled.iloc[-(config.TEST_DAYS + 2 * h + config.VAL_DAYS) - 1]
    return {
        "train": (cal.iloc[0], train_end),
        "val": (val.iloc[0], val.iloc[-1]),
        "test": (test.iloc[0], test.iloc[-1]),
    }


def windows(frame, mean, std, dates_from=None, dates_to=None, need_label=True, stride=1):
    """Slide a WINDOW-day window over one stock. Returns X, y, row indexes."""
    f = ((frame[FEATURES].to_numpy(float) - mean) / std).astype(np.float32)
    f = np.clip(f, -6, 6)
    ok = ~np.isnan(f).any(axis=1)
    dates = frame["Date"].to_numpy()
    up = frame["up"].to_numpy()
    xs, ys, idx = [], [], []
    w = config.WINDOW
    good_run = np.convolve(ok.astype(int), np.ones(w, int), "valid") == w  # window fully valid
    for i in range(len(frame) - 1, w - 2, -stride):  # count back from the newest day
        if not good_run[i - w + 1]:
            continue
        if dates_from is not None and dates[i] < np.datetime64(dates_from):
            continue
        if dates_to is not None and dates[i] > np.datetime64(dates_to):
            continue
        if need_label and np.isnan(up[i]):
            continue
        xs.append(f[i - w + 1: i + 1])
        ys.append(0.0 if np.isnan(up[i]) else up[i])
        idx.append(i)
    if not xs:
        return np.zeros((0, w, len(FEATURES)), np.float32), np.zeros(0, np.float32), np.zeros(0, int)
    xs.reverse(); ys.reverse(); idx.reverse()
    return np.stack(xs), np.asarray(ys, np.float32), np.asarray(idx)


def norm_stats(frames, until):
    rows = pd.concat([fr[fr["Date"] <= until][FEATURES] for fr in frames])
    mean = rows.mean().to_numpy(float, copy=True)
    std = rows.std().to_numpy(float, copy=True)
    std[std == 0] = 1.0
    return mean, std
