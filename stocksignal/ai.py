"""Plain-English company cards and news summaries.

Written by Google Gemini's free tier when the GEMINI_API_KEY secret is set (no billing, so
nothing to pay), and by simple built-in rules otherwise. Results are cached in
data/company/<TICKER>.json so the free quota is barely touched: company cards are rewritten
about once a month, news summaries only when the headlines change.

The AI is told to explain, never to advise: no buy/sell/hold opinions, no price predictions.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date, datetime

from . import config

MAIN_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
LITE_MODEL = os.environ.get("GEMINI_LITE_MODEL", "gemini-flash-lite-latest")
PAUSE = float(os.environ.get("GEMINI_PAUSE", "4.5"))  # stay under the free per-minute limit
_last_call = [0.0]
_disabled = [False]

RULES = """Rules:
- Write for someone who has never invested. Short sentences, everyday words. Explain any money word you use.
- Use only the facts given. Never invent numbers, products, dates or events.
- Explain, never advise: no buy, sell or hold opinions, no "good investment", no price targets or predictions.
- No em dashes. Return JSON only."""

EXPLAIN_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "one_liner": {"type": "STRING", "description": "What the company does, in one sentence a 12-year-old would get (under 20 words)."},
        "what_it_does": {"type": "STRING", "description": "2 or 3 short sentences on the business."},
        "sells": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "3 to 5 main products or services, a few words each."},
        "makes_money": {"type": "STRING", "description": "How the money comes in, 1 or 2 sentences."},
        "customers": {"type": "STRING", "description": "Who pays them, 1 sentence."},
        "things_to_know": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "2 or 3 neutral things a beginner should know (competition, what the business depends on, risks). No advice."},
    },
    "required": ["one_liner", "what_it_does", "sells", "makes_money", "customers", "things_to_know"],
}

NEWS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "overview": {"type": "STRING", "description": "1 or 2 sentences: what the news says about the company lately, in plain words."},
        "items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "n": {"type": "INTEGER", "description": "the headline number"},
            "plain": {"type": "STRING", "description": "the story in plain words, under 25 words"},
            "tag": {"type": "STRING", "enum": ["good", "bad", "mixed", "neutral"], "description": "is this news good or bad for the company's business"},
            "why": {"type": "STRING", "description": "why it is good or bad for the business, under 14 words"},
        }, "required": ["n", "plain", "tag", "why"]}},
    },
    "required": ["overview", "items"],
}


def gemini(prompt, schema, model=MAIN_MODEL, backup=LITE_MODEL):
    """Call Gemini with a JSON schema. Returns a dict, or None when there is no key or no answer."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key or _disabled[0]:
        return None
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema, "temperature": 0.3},
    }).encode()
    for m in (model, backup):
        wait = PAUSE - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % m
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except urllib.error.HTTPError as e:
            print("    Gemini %s: HTTP %s" % (m, e.code))
            if e.code in (400, 401, 403):  # bad or missing key: stop trying this run
                _disabled[0] = True
                return None
        except Exception as e:
            print("    Gemini %s: %s" % (m, e))
    return None


# ---------- company card ----------

def _first_sentences(text, n=2, limit=320):
    # split into sentences, but not after "Inc." "Corp." "Co." "U.S." and the like
    parts = re.split(r"(?<!\bInc)(?<!\bCorp)(?<!\bCo)(?<!\bLtd)(?<!\bU\.S)(?<!\bNo)(?<!\bSt)(?<=[.!?])\s+(?=[A-Z])",
                     (text or "").strip())
    out = " ".join(parts[:n])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "…"


def template_explain(item, profile):
    s = profile.get("summary") or ""
    if item["sector"] == "Index fund":
        return {
            "one_liner": "A fund that buys a slice of many big companies at once, so one share spreads your money widely.",
            "what_it_does": _first_sentences(s) or "It follows a stock market index by owning the companies in it.",
            "sells": ["One share = a small piece of every company in the index"],
            "makes_money": "It charges a small yearly fee, taken out of the fund automatically.",
            "customers": "Everyday savers, retirement accounts and big investors.",
            "things_to_know": ["It rises and falls with the whole market, not one company.",
                               "Spreading money across many companies lowers the risk of one company doing badly."],
        }
    return {
        "one_liner": _first_sentences(s, 1, 160) or "%s is a company in the %s sector." % (item["name"], item["sector"]),
        "what_it_does": _first_sentences(s, 3, 420),
        "sells": [],
        "makes_money": "",
        "customers": "",
        "things_to_know": [],
    }


def explain(item, company, today=None):
    """Return the cached or a fresh plain-English card for one company."""
    today = today or date.today()
    profile = company.get("profile") or {}
    old = company.get("explain")
    if old:
        age = (today - datetime.strptime(old.get("date", "2000-01-01"), "%Y-%m-%d").date()).days
        fresh = age < config.EXPLAIN_MAX_AGE_DAYS
        if fresh and (old.get("by") == "gemini" or not os.environ.get("GEMINI_API_KEY")):
            return old
    facts = {k: profile.get(k) for k in ("long_name", "industry", "summary", "employees", "revenue",
                                         "revenue_growth", "profit_margin", "city", "state", "country") if profile.get(k)}
    if facts.get("summary"):
        prompt = ("Explain this company for a complete beginner, using the facts below.\n%s\n\nCompany: %s (%s), "
                  "sector: %s.\nFacts (JSON):\n%s" % (RULES, item["name"], item["ticker"], item["sector"],
                                                    json.dumps(facts)[:4000]))
        got = gemini(prompt, EXPLAIN_SCHEMA)
        if got and got.get("one_liner"):
            got = {k: got.get(k) for k in EXPLAIN_SCHEMA["properties"]}
            got.update(by="gemini", date=today.strftime("%Y-%m-%d"))
            return got
    if old and old.get("by") == "gemini":
        return old  # keep the last AI card rather than downgrade
    card = template_explain(item, profile)
    card.update(by="template", date=today.strftime("%Y-%m-%d"))
    return card


# ---------- news ----------

GOOD = ("beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "record", "upgrade", "upgraded",
        "raises", "raised", "growth", "grows", "rally", "rallies", "wins", "win", "approval", "approved", "strong",
        "boost", "boosts", "gain", "gains", "rise", "rises", "outperform", "expands", "launch", "launches",
        "partnership", "buyback", "tops")
BAD = ("miss", "misses", "fall", "falls", "drop", "drops", "plunge", "plunges", "sink", "sinks", "slump", "cut",
       "cuts", "downgrade", "downgraded", "lawsuit", "sued", "probe", "investigation", "recall", "layoff", "layoffs",
       "weak", "warning", "warns", "loss", "losses", "decline", "declines", "fined", "slows", "delay",
       "delays", "tumble", "tumbles", "strike", "ban", "tariff", "tariffs")


def rule_tag(text):
    words = re.findall(r"[a-z]+", (text or "").lower())
    joined = " ".join(words)
    g = sum(1 for w in GOOD if (" " in w and w in joined) or w in words)
    b = sum(1 for w in BAD if (" " in w and w in joined) or w in words)
    if g and b:
        return "mixed"
    return "good" if g else "bad" if b else "neutral"


def summarize_news(item, company):
    """Return (overview, items) with a plain summary and a good/bad tag on each headline."""
    news = company.get("news") or []
    if not news:
        return None, []
    digest = hashlib.sha1(json.dumps([n["title"] for n in news]).encode()).hexdigest()[:12]
    cached = company.get("news_ai")
    if cached and cached.get("digest") == digest and (cached.get("by") == "gemini" or not os.environ.get("GEMINI_API_KEY")):
        return cached.get("overview"), cached.get("items", [])

    listing = "\n".join("%d. %s (%s, %s)\n   %s" % (i + 1, n["title"], n["source"], n["date"], n["summary"][:400])
                        for i, n in enumerate(news))
    prompt = ("These are the latest news headlines about %s (%s). For each, say in plain words what happened and "
              "whether it is good, bad, mixed or neutral news for the company's business (not for the stock price), "
              "and give a short overview.\n%s\n\nHeadlines:\n%s" % (item["name"], item["ticker"], RULES, listing))
    got = gemini(prompt, NEWS_SCHEMA, model=LITE_MODEL, backup=MAIN_MODEL)
    items = []
    if got and isinstance(got.get("items"), list):
        by_n = {int(x.get("n", 0)): x for x in got["items"] if isinstance(x, dict)}
        for i, n in enumerate(news):
            x = by_n.get(i + 1) or {}
            tag = x.get("tag") if x.get("tag") in ("good", "bad", "mixed", "neutral") else rule_tag(n["title"])
            items.append({**n, "plain": x.get("plain") or "", "tag": tag, "why": x.get("why") or ""})
        overview, by = got.get("overview") or None, "gemini"
    else:
        for n in news:
            items.append({**n, "plain": "", "tag": rule_tag(n["title"] + " " + n["summary"][:200]), "why": ""})
        overview, by = None, "rules"
    company["news_ai"] = {"digest": digest, "overview": overview, "items": items, "by": by}
    return overview, items
