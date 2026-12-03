# services/financial_data.py
import yfinance as yf
from typing import Dict, Any

def fetch_raw_financials(symbol: str) -> Dict[str, Any]:
    """Fetches company info, income statement, balance sheet, cashflow & ownership from Yahoo Finance."""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info or {}
        if not info or ("regularMarketPrice" not in info and "currentPrice" not in info and "shortName" not in info):
            return {"available": False, "error": "Ticker metadata unavailable"}

        return {
            "available": True,
            "info": info,
            "quarterly_income": ticker.quarterly_income_stmt,
            "annual_income": ticker.income_stmt,
            "balance_sheet": ticker.balance_sheet,
            "cashflow": ticker.cashflow,
            "major_holders": ticker.major_holders,
        }
    except Exception as e:
        return {"available": False, "error": str(e)}