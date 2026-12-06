"""Train, test honestly, and write the JSON files the web page reads."""
import json
import math
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import torch

from . import ai, company as C, config, features as F, model as M

WEB_DATA = os.path.join(os.path.dirname(__file__), "..", "web", "data")


def _r(x, n=4):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


def _day(d):
    return pd.Timestamp(d).strftime("%Y-%m-%d")


def hit_rate(calls, truth):
    calls = np.asarray(calls, bool)
    truth = np.asarray(truth, bool)
    n = len(truth)
    if n == 0:
        return {"acc": None, "n": 0}
    return {"acc": _r((calls == truth).mean()), "n": int(n)}


def margin(n):
    """95% margin of error on a hit rate. Week-long labels overlap day to day, so only
    about one day in HORIZON is a fresh, independent test."""
    n_eff = max(n / config.HORIZON, 1)
    return _r(1.96 * math.sqrt(0.25 / n_eff))


def baseline_calls(fr, rows):
    sub = fr.iloc[rows]
    c = sub["Close"].to_numpy()
    return {
        "always_up": np.ones(len(rows), bool),
        "momentum": (sub["ret5"].to_numpy() > 0),
        "sma": (sub["sma20"].to_numpy() > c),
        "ema": (sub["ema_tut"].to_numpy() > c),
    }


def price_errors(fr, rows):
    """The tutorial's one-step-ahead test: guess tomorrow's price. Mean % miss."""
    sub = fr.iloc[rows]
    actual = sub["Close"].to_numpy()

    def miss(guess):
        return _r(np.nanmean(np.abs(guess - actual) / actual) * 100, 2)

    return {
        "yesterday": miss(sub["prev_close"].to_numpy()),
        "sma": miss(sub["sma20_prev"].to_numpy()),
        "ema": miss(sub["ema_tut_prev"].to_numpy()),
    }


def lean(p, usual):
    """Compare today's chance of 'up' with how often this stock usually rises in a week."""
    if p - usual >= 0.02:
        return "upbeat"
    if p - usual <= -0.02:
        return "cautious"
    return "usual"


def thirds(p, fwd):
    """Average next-week move (%) when the model was most upbeat vs. most cautious."""
    if len(p) < 30:
        return {"top": None, "bottom": None}
    lo, hi = np.quantile(p, [1 / 3, 2 / 3])
    return {"top": _r(np.mean(np.expm1(fwd[p >= hi])) * 100, 2),
            "bottom": _r(np.mean(np.expm1(fwd[p <= lo])) * 100, 2)}


def _mood(news):
    tags = [n["tag"] for n in news or []]
    return {"good": tags.count("good"), "bad": tags.count("bad"), "n": len(tags)}


def train_ensemble(X, y, Xv=None, yv=None, epochs=None):
    nets, best = [], []
    for k in range(config.SEEDS):
        net, ep, hist = M.fit(X, y, config.SEED + k, Xv, yv, epochs)
        nets.append(net)
        best.append(ep)
        print("    net %d: %d epochs%s" % (k + 1, ep, (", val loss %s" % min(hist)) if hist else ""))
    return nets, best


def _honest_test(frames, watch, split):
    """Learn on train, stop on validation, score on the untouched test.
    Returns (train windows, validation windows, best epochs, per-stock results, pooled results)."""
    (tr0, tr1), (va0, va1), (te0, te1) = split["train"], split["val"], split["test"]
    mean, std = F.norm_stats(frames.values(), tr1)
    parts = {"train": ([], []), "val": ([], [])}
    for fr in frames.values():
        for name, (a, b) in (("train", (None, tr1)), ("val", (va0, va1))):
            X, y, _ = F.windows(fr, mean, std, a, b, stride=config.TRAIN_STRIDE if name == "train" else 1)
            parts[name][0].append(X)
            parts[name][1].append(y)
    Xtr, ytr = np.concatenate(parts["train"][0]), np.concatenate(parts["train"][1])
    Xva, yva = np.concatenate(parts["val"][0]), np.concatenate(parts["val"][1])
    print("Training windows: %d, validation windows: %d" % (len(Xtr), len(Xva)))
    print("  Test model:")
    test_nets, best_epochs = train_ensemble(Xtr, ytr, Xva, yva)

    per, pooled = {}, {"truth": [], "lstm": [], "conf_truth": [], "conf_lstm": [], "rank": [], "fwd": [],
                       **{k: [] for k in ("always_up", "momentum", "sma", "ema")}}
    for w in watch:
        t = w["ticker"]
        fr = frames[t]
        X, y, rows = F.windows(fr, mean, std, te0, te1)
        p = M.predict(test_nets, X)
        truth = y > 0.5
        calls = p > 0.5
        base = baseline_calls(fr, rows)
        conf = np.abs(p - 0.5) >= 0.05
        metrics = {"lstm": hit_rate(calls, truth)}
        for k, v in base.items():
            metrics[k] = hit_rate(v, truth)
        metrics["lstm_confident"] = hit_rate(calls[conf], truth[conf])
        metrics["confident_share"] = _r(conf.mean() if len(conf) else 0)
        metrics["up_call_share"] = _r(calls.mean() if len(calls) else 0)
        metrics["margin"] = margin(len(truth))
        fwd = fr["fwd"].to_numpy()[rows]
        metrics["thirds"] = thirds(p, fwd)
        pre = fr[fr["Date"] < te0]["up"].dropna()
        metrics["usual_up"] = _r(pre.mean())
        # rank within this stock so stocks that rise more often don't dominate the pooled split
        pooled["rank"].append(pd.Series(p).rank(pct=True).to_numpy())
        pooled["fwd"].append(fwd)
        per[t] = {"metrics": metrics, "price_error": price_errors(fr, rows),
                  "test_calls": {_day(fr["Date"].iloc[i]): (_r(pp, 3), int(tt)) for i, pp, tt in zip(rows, p, truth)}}
        pooled["truth"].append(truth)
        pooled["lstm"].append(calls)
        pooled["conf_truth"].append(truth[conf])
        pooled["conf_lstm"].append(calls[conf])
        for k, v in base.items():
            pooled[k].append(v)
        print("  %-5s LSTM %.3f  always-up %.3f  momentum %.3f  top/bottom third %s  n=%d" % (
            t, metrics["lstm"]["acc"] or 0, metrics["always_up"]["acc"] or 0, metrics["momentum"]["acc"] or 0,
            metrics["thirds"], len(truth)))

    truth_all = np.concatenate(pooled["truth"])
    overall = {"lstm": hit_rate(np.concatenate(pooled["lstm"]), truth_all)}
    for k in ("always_up", "momentum", "sma", "ema"):
        overall[k] = hit_rate(np.concatenate(pooled[k]), truth_all)
    overall["lstm_confident"] = hit_rate(np.concatenate(pooled["conf_lstm"]), np.concatenate(pooled["conf_truth"]))
    overall["margin"] = margin(len(truth_all) / max(len(watch), 1))  # stocks move together
    overall["up_call_share"] = _r(np.concatenate(pooled["lstm"]).mean())
    overall["thirds"] = thirds(np.concatenate(pooled["rank"]), np.concatenate(pooled["fwd"]))
    return Xtr, Xva, best_epochs, per, overall


def _train_live(frames, market, best_epochs):
    """Same recipe, retrained on everything up to the latest labelled day.
    Returns (mean, std, nets, epochs)."""
    last_labeled = pd.Timestamp(sorted(market["Date"])[-(config.HORIZON + 1)])
    mean2, std2 = F.norm_stats(frames.values(), last_labeled)
    Xs, ys = [], []
    for fr in frames.values():
        X, y, _ = F.windows(fr, mean2, std2, stride=config.TRAIN_STRIDE)
        Xs.append(X)
        ys.append(y)
    live_epochs = int(np.median(best_epochs))
    print("  Live model (%d epochs on %d windows):" % (live_epochs, sum(len(x) for x in Xs)))
    live_nets, _ = train_ensemble(np.concatenate(Xs), np.concatenate(ys), epochs=live_epochs)
    return mean2, std2, live_nets, live_epochs


def _load_history(out_dir):
    """The saved live calls, so each call is logged once and scored when its week has passed."""
    os.makedirs(out_dir, exist_ok=True)
    hist_path = os.path.join(out_dir, "history.json")
    history = []
    if os.path.exists(hist_path):
        with open(hist_path) as f:
            history = json.load(f)

    return hist_path, history


def _score_history(history, t, fr):
    """Score live calls whose week has passed."""
    dates = list(fr["Date"].map(_day))
    pos = {d: k for k, d in enumerate(dates)}
    for h in history:
        if h["ticker"] != t or h["outcome"] is not None or h["date"] not in pos:
            continue
        k = pos[h["date"]] + config.HORIZON
        if k < len(dates):
            went_up = fr["Close"].iloc[k] > fr["Close"].iloc[pos[h["date"]]]
            h["end_date"] = dates[k]
            h["end_close"] = _r(fr["Close"].iloc[k], 2)
            h["outcome"] = int((h["p"] > 0.5) == bool(went_up))


def _company(t, w, prices, companies, save_companies):
    """Company profile, stats, plain-language card and news for one stock.
    Returns (stats, card text, news, the "company" block of the stock's JSON)."""
    comp = companies.get(t) or {}
    st = C.stats(prices[t], comp)
    card_text = ai.explain(w, comp)
    comp["explain"] = card_text
    overview, news = ai.summarize_news(w, comp)
    if save_companies:
        C.save(t, comp)
    prof = comp.get("profile") or {}
    company_block = {
        "profile": {k: prof.get(k) for k in ("long_name", "industry", "summary", "website", "city", "state",
                                              "country", "employees", "quote_type", "expense_ratio") if prof.get(k)},
        "explain": card_text, "stats": st,
        "news_overview": overview, "news": news, "news_date": comp.get("news_fetched"),
    }
    return st, card_text, news, company_block


def _stock_files(w, frames, prices, companies, save_companies, mean2, std2, live_nets, history, per, sources,
                 out_dir):
    """Today's call for one stock: logs it, scores old calls, writes <ticker>.json and returns its card."""
    t = w["ticker"]
    fr = frames[t]
    X, _, rows = F.windows(fr, mean2, std2, need_label=False)
    p_all = M.predict(live_nets, X[-1:])
    p_now = float(p_all[-1])
    i_now = int(rows[-1])
    asof = _day(fr["Date"].iloc[i_now])
    close = float(fr["Close"].iloc[i_now])

    if not any(h["ticker"] == t and h["date"] == asof for h in history):
        history.append({"ticker": t, "date": asof, "p": _r(p_now, 3), "close": _r(close, 2), "outcome": None})

    _score_history(history, t, fr)

    live = [h for h in history if h["ticker"] == t and h["outcome"] is not None]
    tail = fr.iloc[-config.CHART_DAYS:]
    ema20 = fr["Close"].ewm(span=20, adjust=False).mean().iloc[-config.CHART_DAYS:]
    test_calls = per[t]["test_calls"]
    chart_calls = [[d, *test_calls[d]] for d in tail["Date"].map(_day) if d in test_calls]
    usual = float(fr["up"].dropna().mean())
    prev_close = float(fr["Close"].iloc[i_now - 1])
    week_ago = float(fr["Close"].iloc[i_now - config.HORIZON])

    st, card_text, news, company_block = _company(t, w, prices, companies, save_companies)

    detail = {
        "ticker": t, "name": w["name"], "sector": w["sector"], "asof": asof,
        "close": _r(close, 2), "p_up": _r(p_now, 3), "usual_up": _r(usual, 3), "lean": lean(p_now, usual),
        "chart": {"dates": list(tail["Date"].map(_day)),
                  "close": [_r(x, 2) for x in tail["Close"]],
                  "ema20": [_r(x, 2) for x in ema20]},
        "past_calls": chart_calls,  # [date, chance of up, went up?] from the untouched test
        "live_calls": [h for h in history if h["ticker"] == t][-60:],
        "metrics": per[t]["metrics"], "price_error": per[t]["price_error"],
        "source": sources.get(t, "saved copy"),
        "company": company_block,
    }
    with open(os.path.join(out_dir, "%s.json" % t), "w") as f:
        json.dump(detail, f, separators=(",", ":"))

    return {
        "ticker": t, "name": w["name"], "sector": w["sector"], "asof": asof,
        "close": _r(close, 2), "day_change": _r(close / prev_close - 1, 4),
        "week_change": _r(close / week_ago - 1, 4),
        "p_up": _r(p_now, 3), "usual_up": _r(usual, 3), "lean": lean(p_now, usual),
        "spark": [_r(x, 2) for x in fr["Close"].iloc[-60:]],
        "test_acc": per[t]["metrics"]["lstm"]["acc"], "always_up_acc": per[t]["metrics"]["always_up"]["acc"],
        "live_right": sum(h["outcome"] for h in live), "live_n": len(live),
        "price_error": per[t]["price_error"],
        "one_liner": card_text.get("one_liner"),
        "stats": {k: st.get(k) for k in ("change_1m", "change_ytd", "change_1y", "change_5y", "dividend_yield",
                                         "swing", "volatility", "market_cap", "revenue_growth", "pe")},
        "news_mood": _mood(news),
    }


def _summary(now, cards, split, Xtr, Xva, best_epochs, live_epochs, overall, history):
    """The site-wide summary.json: splits, training sizes, pooled test results, live record and cards."""
    scored = [h for h in history if h["outcome"] is not None]
    summary = {
        "updated": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%MZ"),
        "asof": max(c["asof"] for c in cards),
        "horizon": config.HORIZON, "window": config.WINDOW,
        "splits": {k: [_day(a), _day(b)] for k, (a, b) in split.items()},
        "train_windows": int(len(Xtr)), "val_windows": int(len(Xva)),
        "epochs": best_epochs, "live_epochs": live_epochs, "ensemble": config.SEEDS,
        "features": [{"key": k, "help": F.FEATURE_HELP[k]} for k in F.FEATURES],
        "overall": overall,
        "live": {"right": sum(h["outcome"] for h in scored), "n": len(scored),
                 "since": min((h["date"] for h in history), default=None)},
        "cards": cards,
    }
    return summary


def run(prices, sources=None, out_dir=WEB_DATA, now=None, companies=None, save_companies=False):
    """prices: {ticker: DataFrame of Date/Open/High/Low/Close/Volume}.
    companies: {ticker: dict from company.fetch()} (profile, dividends, news)."""
    companies = companies or {}
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    sources = sources or {}
    watch = [w for w in config.WATCHLIST if w["ticker"] in prices]
    market = prices[config.MARKET]
    frames = {w["ticker"]: F.build(prices[w["ticker"]], market) for w in watch}
    split = F.split_dates(market["Date"])
    (tr0, tr1), (va0, va1), (te0, te1) = split["train"], split["val"], split["test"]
    print("Train %s..%s  Validation %s..%s  Test %s..%s" % tuple(_day(x) for x in (tr0, tr1, va0, va1, te0, te1)))

    # ---- 1. Honest test: learn on train, stop on validation, score on untouched test ----
    Xtr, Xva, best_epochs, per, overall = _honest_test(frames, watch, split)

    # ---- 2. Live model: same recipe, retrained on everything up to the latest labelled day ----
    mean2, std2, live_nets, live_epochs = _train_live(frames, market, best_epochs)

    hist_path, history = _load_history(out_dir)
    cards = [_stock_files(w, frames, prices, companies, save_companies, mean2, std2, live_nets, history, per,
                          sources, out_dir) for w in watch]

    with open(hist_path, "w") as f:
        json.dump(history, f, separators=(",", ":"))

    summary = _summary(now, cards, split, Xtr, Xva, best_epochs, live_epochs, overall, history)
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, separators=(",", ":"))
    return summary
