from typing import List, Dict, Any
from database.database import get_portfolio_items
from services.market_data import fetch_price_history
from services.technical_analysis import compute_technicals
from utils.calculations import safe_round

def evaluate_portfolio() -> Dict[str, Any]:
    """Evaluates current holdings, P&L, sector concentration, and rule-based action hints."""
    items = get_portfolio_items()
    if not items:
        return {"has_holdings": False, "holdings": [], "total_invested": 0, "current_value": 0}

    enriched = []
    total_invested = 0.0
    total_current = 0.0
    sector_exposure = {}

    for item in items:
        sym = item["symbol"]
        qty = float(item["quantity"])
        avg_p = float(item["avg_price"])
        invested = qty * avg_p

        df = fetch_price_history(sym, period="6mo")
        tech = compute_technicals(df)
        raw_cmp = tech.get("cmp") if tech.get("available") else None
        cmp = float(raw_cmp) if raw_cmp is not None else avg_p

        curr_val = qty * cmp
        pnl_abs = curr_val - invested
        pnl_pct = ((cmp - avg_p) / avg_p) * 100 if avg_p > 0 else 0

        # Preliminary rule-based signal
        trend = tech.get("trend", "Neutral")
        rsi = tech.get("rsi_14")
        rsi = float(rsi) if rsi is not None else 50.0
        if pnl_pct < -12 and trend == "Bearish":
            action_hint = "EXIT / REVIEW STOP LOSS"
        elif pnl_pct > 25 and rsi > 72:
            action_hint = "PARTIAL PROFIT"
        elif trend == "Bearish" and pnl_pct < 0:
            action_hint = "DO NOT AVERAGE"
        elif trend == "Bullish" and 45 <= rsi <= 65:
            action_hint = "HOLD / BUY MORE ON DIPS"
        else:
            action_hint = "HOLD / WATCH"

        sec = item.get("sector") or "Unknown"
        sector_exposure[sec] = sector_exposure.get(sec, 0.0) + curr_val

        total_invested += invested
        total_current += curr_val

        enriched.append({
            "symbol": sym,
            "stock_name": item["stock_name"],
            "sector": sec,
            "quantity": qty,
            "avg_price": safe_round(avg_p),
            "cmp": safe_round(cmp),
            "invested": safe_round(invested),
            "current_value": safe_round(curr_val),
            "pnl_abs": safe_round(pnl_abs),
            "pnl_pct": safe_round(pnl_pct),
            "trend": trend,
            "rsi": rsi,
            "action_hint": action_hint,
        })

    # Convert sector exposure to percentages
    sector_pct = {
        k: safe_round((v / total_current) * 100, 1)
        for k, v in sector_exposure.items()
    } if total_current > 0 else {}

    return {
        "has_holdings": True,
        "holdings": enriched,
        "total_invested": safe_round(total_invested),
        "current_value": safe_round(total_current),
        "total_pnl_abs": safe_round(total_current - total_invested),
        "total_pnl_pct": safe_round(((total_current - total_invested) / total_invested) * 100) if total_invested > 0 else 0,
        "sector_allocation_pct": sector_pct,
        "position_count": len(enriched),
    }