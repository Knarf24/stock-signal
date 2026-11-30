"""Settings shared by the data download, the training run and the tests."""

# The stocks on the site: well-known US companies spread across sectors, plus SPY (an
# S&P 500 index fund) as the "whole market". To follow another stock, add a line here.
def _s(ticker, name, sector):
    return {"ticker": ticker, "name": name, "sector": sector}


WATCHLIST = [
    _s("SPY", "S&P 500 index fund", "Index fund"),
    _s("QQQ", "Nasdaq-100 index fund", "Index fund"),
    _s("AAPL", "Apple", "Technology"),
    _s("MSFT", "Microsoft", "Technology"),
    _s("NVDA", "Nvidia", "Technology"),
    _s("AMD", "AMD", "Technology"),
    _s("INTC", "Intel", "Technology"),
    _s("ADBE", "Adobe", "Technology"),
    _s("CRM", "Salesforce", "Technology"),
    _s("GOOGL", "Alphabet (Google)", "Communication"),
    _s("META", "Meta Platforms", "Communication"),
    _s("NFLX", "Netflix", "Communication"),
    _s("DIS", "Walt Disney", "Communication"),
    _s("VZ", "Verizon", "Communication"),
    _s("T", "AT&T", "Communication"),
    _s("AMZN", "Amazon", "Shopping & leisure"),
    _s("TSLA", "Tesla", "Shopping & leisure"),
    _s("HD", "Home Depot", "Shopping & leisure"),
    _s("NKE", "Nike", "Shopping & leisure"),
    _s("MCD", "McDonald's", "Shopping & leisure"),
    _s("SBUX", "Starbucks", "Shopping & leisure"),
    _s("F", "Ford", "Shopping & leisure"),
    _s("GM", "General Motors", "Shopping & leisure"),
    _s("WMT", "Walmart", "Everyday goods"),
    _s("COST", "Costco", "Everyday goods"),
    _s("TGT", "Target", "Everyday goods"),
    _s("KO", "Coca-Cola", "Everyday goods"),
    _s("PEP", "PepsiCo", "Everyday goods"),
    _s("PG", "Procter & Gamble", "Everyday goods"),
    _s("JNJ", "Johnson & Johnson", "Health"),
    _s("PFE", "Pfizer", "Health"),
    _s("UNH", "UnitedHealth", "Health"),
    _s("LLY", "Eli Lilly", "Health"),
    _s("MRK", "Merck", "Health"),
    _s("JPM", "JPMorgan Chase", "Finance"),
    _s("BAC", "Bank of America", "Finance"),
    _s("GS", "Goldman Sachs", "Finance"),
    _s("V", "Visa", "Finance"),
    _s("MA", "Mastercard", "Finance"),
    _s("XOM", "ExxonMobil", "Energy"),
    _s("CVX", "Chevron", "Energy"),
    _s("NEE", "NextEra Energy", "Energy"),
    _s("DUK", "Duke Energy", "Energy"),
    _s("BA", "Boeing", "Industry & travel"),
    _s("CAT", "Caterpillar", "Industry & travel"),
    _s("GE", "GE Aerospace", "Industry & travel"),
    _s("UPS", "UPS", "Industry & travel"),
    _s("AAL", "American Airlines", "Industry & travel"),
    _s("DAL", "Delta Air Lines", "Industry & travel"),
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
TRAIN_STRIDE = 2        # learn from every 2nd day's window (neighbours overlap 59 of 60 days)

CHART_DAYS = 250        # about a year of prices on each stock's chart

EXPLAIN_MAX_AGE_DAYS = 30   # rewrite each company's plain-English card about once a month
NEWS_PER_STOCK = 6          # newest headlines kept per stock
