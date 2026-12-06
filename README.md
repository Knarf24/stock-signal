# 📈 Stock Signal

**Live demo:** https://knarf24.github.io/stock-signal/

**The problem:** stock prediction tutorials show a neural network's price line hugging the real price and call it a
success. But guessing "tomorrow = today" hugs the price just as well, and many tutorials accidentally tune on their
test data. People are left with no honest idea of what these models can and can't do.

**The app:** a free place to learn investing, no experience or signup needed:

- **🔎 Discover:** 49 well-known companies and index funds by sector, with filters (pays dividends, growing sales,
  calm price, up this year, good news lately) and sorting.
- **🏢 Company pages:** what the business does in plain English (written by Google Gemini's free tier from the public
  company profile, refreshed monthly), key numbers each with a one-line explanation, a year of prices.
- **📰 News:** the latest headlines per company, summarized and tagged good/bad for the business (Gemini, or simple
  word rules when no key is set). Refreshed every weekday.
- **💼 Practice:** a $10,000 pretend-money portfolio at real closing prices, saved only in your browser, compared with
  simply buying the S&P 500.
- **🎓 Learn:** investing basics and a glossary.

The AI is told to explain, never to recommend: no buy/sell opinions or price targets.

**Predictions:** an LSTM neural network makes an **up-or-down call for the next week** on 11 well-known stocks and the
S&P 500, retrained every weekday on free market data. Every call comes with an honest scorecard: how often the same
method was right on two years of data it never saw while learning, next to simple guesses like "always up".
**Not financial advice.**

- **📈 This week:** each stock's chance of closing higher 5 trading days from now, whether that is more upbeat or
  more cautious than usual for that stock, a 3-month sparkline, and its test hit rate.
- **🔎 Stock detail:** a year of prices with the 20-day average, and a strip showing each day's call coloured right
  or wrong. Hover or tap any day to see the call and what happened.
- **🎯 Scorecard:** LSTM vs. *always up*, *momentum*, and the tutorial's *standard average* and *EMA*, with the 95%
  margin of error and a plain-English verdict. Also: how the stock moved in the weeks the model was most upbeat vs.
  most cautious.
- **🧾 Live record:** every weekday's call is saved in `web/data/history.json` and checked a week later.
- **🔍 Exact prices?** The tutorial's one-day-ahead price test, showing that the averages are no better than
  repeating today's price.

Watchlist: SPY (S&P 500), Apple, Microsoft, Nvidia, Alphabet, Amazon, Tesla, JPMorgan, Coca-Cola, Walmart,
American Airlines. Add a stock with one line in `stocksignal/config.py`.

## How it works

| Step | What happens |
|---|---|
| Data | `stocksignal/data.py` downloads ~20 years of daily prices from Yahoo Finance (`yfinance`), with Stooq as a backup and the last saved copy (`data/prices/`) as a fallback. No API keys. |
| Inputs | `stocksignal/features.py`: for each of the last 60 days, the % change, 5-day change, high-low range, open-to-close move, volume vs. its 20-day average, price vs. its 20-day average, and the S&P 500's move. Scaled with statistics from the training years only. |
| Label | Is the close 5 trading days later higher than today's? |
| Model | `stocksignal/model.py`: PyTorch LSTM (32 units, dropout, one output). One network learns from all stocks at once; 3 copies from different random starts are averaged. |
| Fair test | Split by date into train / validation (~2 years, picks the stopping epoch) / test (last ~2 years, used once). A 5-day gap between parts stops week-long labels leaking across. |
| Today's call | The same recipe is retrained on everything up to today, then asked about the coming week. |
| Daily job | `.github/workflows/update-and-deploy.yml` runs `update.py` every weekday after the close, commits the new JSON, and redeploys GitHub Pages. |

The web page (`web/`) is plain HTML, CSS and JavaScript reading `web/data/*.json`, so it opens instantly.

### What changed from the tutorial

Based on DataCamp's [Stock Market Predictions with LSTM in Python](https://www.datacamp.com/tutorial/lstm-python-stock-market)
(Thushan Ganegedara):

- **Direction, not price.** The scorecard shows why: a price line that hugs reality is easy to get without skill.
- **No test leakage.** The tutorial picks its settings while looking at its test data. Here a separate validation
  period decides the stopping point; the test period is only scored.
- **Baselines.** The tutorial's standard and exponential averages are kept as baselines, plus "always up" (stocks
  rise more often than they fall) and momentum.
- **PyTorch instead of TensorFlow 1.x**, % changes instead of raw prices, and many stocks trained together.

## How it fits together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/architecture/architecture-dark.svg">
  <img src="docs/architecture/architecture-light.svg" alt="Stock Signal architecture: a GitHub Action runs update.py every weekday after the close. It downloads prices, company profiles and news from Yahoo Finance or Stooq, falling back to saved copies, then the LSTM pipeline retrains a PyTorch ensemble and writes the site's JSON files; plain-English company cards use Google Gemini when a key is set. GitHub Pages serves those files to the web page, which keeps the practice portfolio in localStorage." width="640">
</picture>

All the heavy work happens once a weekday in GitHub Actions. The page only reads ready-made JSON, so it opens instantly and needs no server.
Every box is linked to the code it describes in the [interactive version](https://frank-ncube-portfolio.vercel.app/architecture/stock-signal.html).
The diagram was made with [Archify](https://github.com/tt-a1i/archify) from `docs/architecture/architecture.archify.json`, checked against commit `60749cf`.

## Optional: AI summaries (free)

Create a free key at https://aistudio.google.com (Get API key, no billing) and add it as a repository secret named
`GEMINI_API_KEY` (Settings → Secrets and variables → Actions). Without it the site still works, using the company's own
profile text and word-rule news tags.

## Run it yourself

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python -m pytest tests -q   # fast checks on made-up prices
python update.py            # download prices, train (~2-5 min on a laptop), write web/data/
sh build_site.sh && python -m http.server -d _site 8000
```

## Disclaimer

For learning only. Not financial advice. Past hit rates do not promise future ones.
