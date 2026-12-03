import os
import random
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

def get_gemini_api_key() -> str:
    """Safely fetch Gemini API key from environment or Streamlit secrets."""
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if env_key and env_key != "your_gemini_api_key_here":
        return env_key
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return str(st.secrets["GEMINI_API_KEY"]).strip()
    except Exception:
        pass
    return ""

def get_gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

# Curated liquid Indian Stock Universe (Nifty 50 & Select Liquid Large/Midcaps)
# Using NSE (.NS) suffix for Yahoo Finance
LIQUID_UNIVERSE = [
    # Banking & Financials
    {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "sector": "Banking"},
    {"symbol": "ICICIBANK.NS", "name": "ICICI Bank", "sector": "Banking"},
    {"symbol": "AXISBANK.NS", "name": "Axis Bank", "sector": "Banking"},
    {"symbol": "SBIN.NS", "name": "State Bank of India", "sector": "Banking"},
    {"symbol": "BAJFINANCE.NS", "name": "Bajaj Finance", "sector": "NBFC"},
    {"symbol": "SHRIRAMFIN.NS", "name": "Shriram Finance", "sector": "NBFC"},
    # Pharma & Healthcare
    {"symbol": "SUNPHARMA.NS", "name": "Sun Pharmaceutical", "sector": "Pharma"},
    {"symbol": "CIPLA.NS", "name": "Cipla", "sector": "Pharma"},
    {"symbol": "APOLLOHOSP.NS", "name": "Apollo Hospitals", "sector": "Healthcare"},
    {"symbol": "DIVISLAB.NS", "name": "Divi's Laboratories", "sector": "Pharma"},
    # Defence, Power & Capital Goods
    {"symbol": "BEL.NS", "name": "Bharat Electronics", "sector": "Defence"},
    {"symbol": "HAL.NS", "name": "Hindustan Aeronautics", "sector": "Defence"},
    {"symbol": "NTPC.NS", "name": "NTPC Limited", "sector": "Power"},
    {"symbol": "TATAPOWER.NS", "name": "Tata Power", "sector": "Power"},
    {"symbol": "LT.NS", "name": "Larsen & Toubro", "sector": "Infrastructure"},
    {"symbol": "SIEMENS.NS", "name": "Siemens India", "sector": "Capital Goods"},
    # Auto & Consumer
    {"symbol": "M&M.NS", "name": "Mahindra & Mahindra", "sector": "Automobiles"},
    {"symbol": "MARUTI.NS", "name": "Maruti Suzuki", "sector": "Automobiles"},
    {"symbol": "TRENT.NS", "name": "Trent Limited", "sector": "Retail"},
    {"symbol": "TITAN.NS", "name": "Titan Company", "sector": "Consumer"},
    {"symbol": "HINDUNILVR.NS", "name": "Hindustan Unilever", "sector": "FMCG"},
    {"symbol": "ITC.NS", "name": "ITC Limited", "sector": "FMCG"},
    # Energy, Telecom & IT
    {"symbol": "RELIANCE.NS", "name": "Reliance Industries", "sector": "Energy & Telecom"},
    {"symbol": "BHARTIARTL.NS", "name": "Bharti Airtel", "sector": "Telecom"},
    {"symbol": "TCS.NS", "name": "Tata Consultancy Services", "sector": "IT"},
    {"symbol": "INFY.NS", "name": "Infosys", "sector": "IT"},
    {"symbol": "HCLTECH.NS", "name": "HCL Technologies", "sector": "IT"},
]
def get_dynamic_universe(sample_size: int = 12, exclude_symbols: list = None) -> list:
    """Picks a balanced cross-sector subset of liquid NSE stocks while skipping recently recommended ones."""
    exclude = set(exclude_symbols or [])
    pool = [s for s in LIQUID_UNIVERSE if s["symbol"] not in exclude]
    if len(pool) < sample_size:
        pool = LIQUID_UNIVERSE[:]

    by_sector = {}
    for item in pool:
        by_sector.setdefault(item["sector"], []).append(item)

    selected = []
    sectors = list(by_sector.keys())
    random.shuffle(sectors)

    while len(selected) < sample_size and sectors:
        for sec in list(sectors):
            if by_sector[sec]:
                pick = random.choice(by_sector[sec])
                by_sector[sec].remove(pick)
                selected.append(pick)
                if len(selected) >= sample_size:
                    break
            else:
                sectors.remove(sec)
    return selected

# Common aliases & unlisted entities mapping
SYMBOL_ALIASES = {
    "SBI": "SBIN.NS",
    "STATE BANK": "SBIN.NS",
    "TATA POWER": "TATAPOWER.NS",
    "RELIANCE": "RELIANCE.NS",
    "RIL": "RELIANCE.NS",
    "HDFC": "HDFCBANK.NS",
    "HDFC BANK": "HDFCBANK.NS",
    "ICICI": "ICICIBANK.NS",
    "ICICI BANK": "ICICIBANK.NS",
    "INFOSYS": "INFY.NS",
    "AIRTEL": "BHARTIARTL.NS",
    "L&T": "LT.NS",
    "LARSEN": "LT.NS",
    "MAHINDRA": "M&M.NS",
    "BAJAJ FINANCE": "BAJFINANCE.NS",
    "SUN PHARMA": "SUNPHARMA.NS",
    "APOLLO": "APOLLOHOSP.NS",
    "JIO": "RELIANCE.NS",  # Jio Platforms is an unlisted subsidiary of Reliance Industries
    "JIO PLATFORMS": "RELIANCE.NS",
}

UNLISTED_NOTES = {
    "JIO": "Note: Jio Platforms is an unlisted subsidiary of Reliance Industries Ltd (RELIANCE.NS). Financial/market data below reflects parent entity Reliance Industries.",
    "JIO PLATFORMS": "Note: Jio Platforms is an unlisted subsidiary of Reliance Industries Ltd (RELIANCE.NS). Financial/market data below reflects parent entity Reliance Industries.",
}

SECTOR_INDICES = {
    "Nifty 50": "^NSEI",
    "Bank Nifty": "^NSEBANK",
    "Nifty IT": "^CNXIT",
    "India VIX": "^INDIAVIX",
    "USD/INR": "INR=X",
    "Brent Crude": "BZ=F",
}