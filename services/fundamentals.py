# services/fundamentals.py
import pandas as pd
from typing import Dict, Any, Optional
from utils.calculations import safe_round

def _extract_yoy_growth(df: pd.DataFrame, row_names: list) -> Optional[float]:
    """Computes YoY growth comparing most recent quarter vs same quarter last year (col 0 vs col 4)."""
    if df is None or df.empty or df.shape[1] < 5:
        return None
    for name in row_names:
        if name in df.index:
            try:
                curr = float(df.loc[name].iloc[0])
                prev_yr = float(df.loc[name].iloc[4])
                if prev_yr and prev_yr != 0 and not pd.isna(curr) and not pd.isna(prev_yr):
                    return ((curr - prev_yr) / abs(prev_yr)) * 100
            except Exception:
                continue
    return None

def parse_fundamentals_and_valuation(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """Extracts fundamental metrics, valuation ratios, banking flags, and ownership."""
    if not raw_data.get("available"):
        return {"available": False, "error": raw_data.get("error", "Unavailable")}

    info = raw_data.get("info", {})
    q_inc = raw_data.get("quarterly_income")
    cf = raw_data.get("cashflow")

    sector = info.get("sector", "Unknown")
    industry = info.get("industry", "Unknown")
    is_bank_or_nbfc = any(
        kw in f"{sector} {industry}".lower()
        for kw in ["bank", "financial", "credit", "insurance", "lending"]
    )

    # YoY Growth from Quarterly Statements
    rev_yoy = _extract_yoy_growth(q_inc, ["Total Revenue", "Operating Revenue", "Interest Income"])
    pat_yoy = _extract_yoy_growth(q_inc, ["Net Income", "Net Income Common Stockholders"])
    ebitda_yoy = _extract_yoy_growth(q_inc, ["EBITDA", "Normalized EBITDA", "Operating Income"])

    # Fallback to Yahoo summary growth metrics if quarterly cols < 5
    if rev_yoy is None and info.get("revenueGrowth") is not None:
        rev_yoy = info.get("revenueGrowth") * 100
    if pat_yoy is None and info.get("earningsGrowth") is not None:
        pat_yoy = info.get("earningsGrowth") * 100

    # Operating Cash Flow check
    ocf = None
    if cf is not None and not cf.empty and "Operating Cash Flow" in cf.index:
        try:
            ocf = float(cf.loc["Operating Cash Flow"].iloc[0])
        except Exception:
            ocf = None

    # Ownership data available on Yahoo Finance
    insider_pct = info.get("heldPercentInsiders")
    inst_pct = info.get("heldPercentInstitutions")

    # Banking specific note (Yahoo Finance does not expose RBI-mandated GNPA/NNPA/CASA/NIM reliably)
    banking_note = (
        "Banking/Financial Stock: Free Yahoo Finance feed provides ROE, ROA, P/B, and Net Income growth, "
        "but NIM, GNPA, NNPA, and CASA ratio are NOT reliably available via free APIs and require quarterly BSE/NSE investor presentations."
        if is_bank_or_nbfc else None
    )

    return {
        "available": True,
        "name": info.get("longName") or info.get("shortName") or "Unknown",
        "sector": sector,
        "industry": industry,
        "is_bank_or_nbfc": is_bank_or_nbfc,
        "banking_note": banking_note,
        "market_cap_cr": safe_round(info.get("marketCap", 0) / 1e7) if info.get("marketCap") else None,
        # Fundamentals
        "revenue_yoy_pct": safe_round(rev_yoy),
        "pat_yoy_pct": safe_round(pat_yoy),
        "ebitda_yoy_pct": safe_round(ebitda_yoy),
        "ebitda_margin_pct": safe_round(info.get("ebitdaMargins", 0) * 100) if info.get("ebitdaMargins") else None,
        "operating_margin_pct": safe_round(info.get("operatingMargins", 0) * 100) if info.get("operatingMargins") else None,
        "roe_pct": safe_round(info.get("returnOnEquity", 0) * 100) if info.get("returnOnEquity") else None,
        "roa_pct": safe_round(info.get("returnOnAssets", 0) * 100) if info.get("returnOnAssets") else None,
        "debt_to_equity": safe_round(info.get("debtToEquity")),
        "operating_cash_flow_cr": safe_round(ocf / 1e7) if ocf is not None else None,
        # Valuation
        "pe_trailing": safe_round(info.get("trailingPE")),
        "pe_forward": safe_round(info.get("forwardPE")),
        "pb_ratio": safe_round(info.get("priceToBook")),
        "peg_ratio": safe_round(info.get("pegRatio")),
        "ev_to_ebitda": safe_round(info.get("enterpriseToEbitda")),
        "dividend_yield_pct": safe_round(info.get("dividendYield", 0) * 100) if info.get("dividendYield") else None,
        # Ownership
        "promoter_or_insider_pct": safe_round(insider_pct * 100) if insider_pct is not None else None,
        "institutional_pct": safe_round(inst_pct * 100) if inst_pct is not None else None,
        "fii_dii_split_available": False,  # Explicitly flagged as unavailable in free yfinance
        "promoter_pledge_available": False,
    }