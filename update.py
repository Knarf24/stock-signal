"""Daily job: download prices, retrain the LSTM, and refresh web/data/*.json.

    python update.py              # download fresh prices (Yahoo, then Stooq), then train
    python update.py --offline    # train on the saved copies in data/prices/
"""
import sys
import time

from stocksignal import config, data, pipeline


def main():
    offline = "--offline" in sys.argv
    prices, sources = {}, {}
    for w in config.WATCHLIST:
        t = w["ticker"]
        if offline:
            df, src = data.load_saved(t), "saved copy"
        else:
            df, src = data.refresh(t)
            time.sleep(1)
        if df is None:
            print("  %s: no data, skipped" % t)
            continue
        prices[t], sources[t] = df, src
        print("  %-5s %d days, last %s (%s)" % (t, len(df), df["Date"].iloc[-1].date(), src))
    if config.MARKET not in prices:
        sys.exit("No prices for %s; cannot continue." % config.MARKET)
    started = time.time()
    s = pipeline.run(prices, sources)
    o = s["overall"]
    print("Done in %.0fs. Test hit rate: LSTM %.3f vs always-up %.3f (±%.3f)"
          % (time.time() - started, o["lstm"]["acc"], o["always_up"]["acc"], o["margin"]))


if __name__ == "__main__":
    main()
