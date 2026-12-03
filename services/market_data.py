import yfinance as yf
import pandas as pd
from typing import Dict, Any, Tuple, Optional
from utils.config import SYMBOL_ALIASES, UNLISTED_NOTES, SECTOR_INDICES
from utils.calculations import safe_round

def resolve_ticker(user_input: str) -> Tuple[str, Optional[str]]:
    """Resolves user stock name/ticker into a valid NSE ticker (.NS)."""
    cleaned = user_input.strip().upper()
    note = UNLISTED_NOTES.get(cleaned)

    if cleaned in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[cleaned], note

    if cleaned.endswith(".NS") or cleaned.endswith(".BO"):
        return cleaned, note

    # Default to NSE suffix
    return f"{cleaned}.NS", note

def fetch_price_history(symbol: str, period: str = "1y") -> pd.DataFrame:
    """Fetches daily OHLCV history from Yahoo Finance."""
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval="1d", auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df
    except Exception:
        return pd.DataFrame()

def fetch_macro_context() -> Dict[str, Any]:
    """Fetches Indian market indices & macro indicators."""
    macro_data = {}
    for label, ticker_sym in SECTOR_INDICES.items():
        try:
            df = yf.Ticker(ticker_sym).history(period="1mo", interval="1d")
            if not df.empty and len(df) >= 2:
                curr = float(df["Close"].iloc[-1])
                prev = float(df["Close"].iloc[-2])
                pct_1d = ((curr - prev) / prev) * 100
                sma20 = float(df["Close"].tail(20).mean())
                trend = "Bullish (Above 20D)" if curr > sma20 else "Bearish (Below 20D)"
                macro_data[label] = {
                    "price": safe_round(curr),
                    "change_1d_pct": safe_round(pct_1d),
                    "trend": trend,
                }
            else:
                macro_data[label] = {"status": "Data unavailable"}
        except Exception:
            macro_data[label] = {"status": "Data unavailable"}
    return macro_data