import urllib.parse
import feedparser
from typing import List, Dict, Any
from database.database import save_news_batch

POSITIVE_KEYWORDS = [
    "order win", "contract", "approval", "usfda", "expansion", "profit jumps",
    "profit rises", "beats estimates", "dividend", "buyback", "upgrade", "partnership",
    "mou", "margin expansion", "record revenue", "commission", "launches"
]

NEGATIVE_KEYWORDS = [
    "penalty", "sebi", "raid", "fraud", "loss", "profit falls", "profit drops",
    "downgrade", "resigns", "default", "probe", "investigation", "litigation",
    "strike", "fire", "shutdown", "pledge", "delay"
]

PRIMARY_SOURCES = ["nse", "bse", "sebi", "rbi", "pib", "economic times", "livemint", "business standard", "moneycontrol"]

def classify_headline(headline: str) -> str:
    h = headline.lower()
    if any(k in h for k in NEGATIVE_KEYWORDS):
        return "Negative Catalyst / Potential Risk"
    if any(k in h for k in POSITIVE_KEYWORDS):
        return "Positive Catalyst"
    return "Neutral"

def fetch_stock_news(symbol: str, company_name: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Fetches recent Indian financial news via Google News RSS & classifies items."""
    clean_sym = symbol.replace(".NS", "").replace(".BO", "")
    query = urllib.parse.quote(f"{company_name} OR {clean_sym} NSE India stock")
    rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        feed = feedparser.parse(rss_url)
        results = []
        for entry in feed.entries[:limit]:
            title = entry.get("title", "")
            source = entry.get("source", {}).get("title", "News Feed")
            pub_date = entry.get("published", "Unknown")
            link = entry.get("link", "")

            classification = classify_headline(title)
            is_credible = any(p in source.lower() for p in PRIMARY_SOURCES)

            results.append({
                "headline": title,
                "source": source,
                "published_at": pub_date,
                "url": link,
                "classification": classification,
                "credibility": "Tier-1 Financial/Exchange Media" if is_credible else "General Media",
            })

        save_news_batch(symbol, results)
        return results
    except Exception:
        return []

def fetch_indian_macro_news(limit: int = 8) -> List[Dict[str, Any]]:
    """Fetches live RBI Monetary Policy, repo rate, inflation, and NSE/BSE macro headlines."""
    query = urllib.parse.quote("RBI monetary policy OR repo rate OR Nifty NSE BSE Indian market")
    rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        feed = feedparser.parse(rss_url)
        return [
            {
                "headline": entry.get("title", ""),
                "source": entry.get("source", {}).get("title", "Financial News"),
                "published_at": entry.get("published", ""),
                "url": entry.get("link", ""),
            }
            for entry in feed.entries[:limit]
        ]
    except Exception:
        return []