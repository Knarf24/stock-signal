"""Settings shared by the data download, the training run and the tests."""

# The watchlist: well-known stocks across sectors, plus SPY (an S&P 500 index fund)
# as the "whole market". To follow another stock, add a line here.
WATCHLIST = [
    {"ticker": "SPY", "name": "S&P 500 index fund", "sector": "Whole market"},
    {"ticker": "AAPL", "name": "Apple", "sector": "Tech"},
    {"ticker": "MSFT", "name": "Microsoft", "sector": "Tech"},
    {"ticker": "NVDA", "name": "Nvidia", "sector": "Tech"},
    {"ticker": "GOOGL", "name": "Alphabet (Google)", "sector": "Tech"},
    {"ticker": "AMZN", "name": "Amazon", "sector": "Shopping & cloud"},
    {"ticker": "TSLA", "name": "Tesla", "sector": "Cars"},
    {"ticker": "JPM", "name": "JPMorgan Chase", "sector": "Banking"},
    {"ticker": "KO", "name": "Coca-Cola", "sector": "Food & drink"},
    {"ticker": "WMT", "name": "Walmart", "sector": "Shopping"},
    {"ticker": "AAL", "name": "American Airlines", "sector": "Airlines"},
]

MARKET = "SPY"          # used as an extra input for every stock
START = "2006-01-01"    # about 20 years of daily prices, like the tutorial

HORIZON = 5             # predict up or down over the next 5 trading days (one week)
WINDOW = 60             # the LSTM reads the last 60 trading days (about 3 months)
TEST_DAYS = 504         # last ~2 years are the final, untouched test
VAL_DAYS = 504          # the ~2 years before that pick the stopping point

SEED = 7
SEEDS = 3               # average 3 LSTMs trained from different random starts
HIDDEN = 32
MAX_EPOCHS = 40
PATIENCE = 6
BATCH = 256
LR = 1e-3

CHART_DAYS = 250        # about a year of prices on each stock's chart
