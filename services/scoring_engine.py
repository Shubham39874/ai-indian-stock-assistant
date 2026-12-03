from typing import Dict, Any, List
from utils.calculations import safe_round, calculate_risk_reward

def score_candidate(
    symbol: str,
    fundamentals: Dict[str, Any],
    technicals: Dict[str, Any],
    news: List[Dict[str, Any]],
    macro: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Deterministic 100-point scoring engine:
    Fundamentals (25) + Valuation (15) + Technicals (15) +
    Catalysts (15) + Ownership (10) + Market/Sector (10) + Risk (10) = 100.
    Penalizes missing data rather than fabricating scores.
    """
    missing_penalties = []

    # 1. FUNDAMENTALS (Max 25)
    f_score = 0.0
    if fundamentals.get("available"):
        rev_g = fundamentals.get("revenue_yoy_pct")
        pat_g = fundamentals.get("pat_yoy_pct")
        roe = fundamentals.get("roe_pct")
        dte = fundamentals.get("debt_to_equity")

        if rev_g is not None:
            f_score += 7.0 if rev_g >= 15 else (5.0 if rev_g >= 8 else (2.5 if rev_g > 0 else 0))
        else:
            missing_penalties.append("Revenue YoY unavailable")

        if pat_g is not None:
            f_score += 7.0 if pat_g >= 18 else (5.0 if pat_g >= 10 else (2.5 if pat_g > 0 else 0))
        else:
            missing_penalties.append("PAT YoY unavailable")

        if roe is not None:
            f_score += 6.0 if roe >= 16 else (4.0 if roe >= 12 else (2.0 if roe > 6 else 0))
        else:
            missing_penalties.append("ROE unavailable")

        if fundamentals.get("is_bank_or_nbfc"):
            # Banks inherently carry leverage; evaluate ROA instead of D/E
            roa = fundamentals.get("roa_pct")
            if roa is not None:
                f_score += 5.0 if roa >= 1.2 else (3.0 if roa >= 0.8 else 1.0)
            missing_penalties.append("Bank GNPA/NNPA/NIM/CASA not in free feed")
        else:
            if dte is not None:
                f_score += 5.0 if dte < 50 else (3.0 if dte < 100 else 1.0)
            else:
                f_score += 2.5
    else:
        missing_penalties.append("Fundamental statements unavailable")

    # 2. VALUATION (Max 15)
    v_score = 0.0
    if fundamentals.get("available"):
        pe = fundamentals.get("pe_trailing")
        pb = fundamentals.get("pb_ratio")
        peg = fundamentals.get("peg_ratio")

        if fundamentals.get("is_bank_or_nbfc") and pb is not None:
            v_score += 10.0 if pb < 2.2 else (7.0 if pb < 3.5 else 3.0)
            if pe and pe < 20:
                v_score += 5.0
        elif pe is not None and pe > 0:
            v_score += 9.0 if pe < 25 else (6.5 if pe < 40 else (3.5 if pe < 60 else 1.5))
            if peg and 0 < peg < 1.5:
                v_score += 6.0
            elif pb and pb < 5:
                v_score += 4.0
            else:
                v_score += 2.0
        else:
            missing_penalties.append("P/E ratio unavailable or negative")

    # 3. TECHNICALS & PRICE POSITION (Max 15)
    t_score = 0.0
    cmp = technicals.get("cmp")
    if technicals.get("available") and cmp is not None:
        dma50 = technicals.get("dma_50")
        dma200 = technicals.get("dma_200")
        rsi = technicals.get("rsi_14")
        macd = technicals.get("macd")
        sig = technicals.get("macd_signal")

        if dma200 is not None and cmp > dma200:
            t_score += 5.0
        if dma50 is not None and cmp > dma50:
            t_score += 3.0
        if rsi is not None:
            if 45 <= rsi <= 68:
                t_score += 4.0  # Sweet spot: healthy momentum without extreme overbought
            elif 35 <= rsi < 45:
                t_score += 2.5
        if macd is not None and sig is not None and macd > sig:
            t_score += 3.0
    else:
        missing_penalties.append("Technical history unavailable")

    # 4. CATALYSTS (Max 15)
    c_score = 5.0  # Base neutral score
    pos_news = sum(1 for n in news if "Positive" in n.get("classification", ""))
    neg_news = sum(1 for n in news if "Negative" in n.get("classification", ""))
    c_score += min(10.0, pos_news * 3.0)
    c_score -= min(5.0, neg_news * 2.5)
    c_score = max(0.0, min(15.0, c_score))
    if not news:
        c_score = 4.0
        missing_penalties.append("Recent news feed empty")

    # 5. OWNERSHIP / INSTITUTIONAL ACTIVITY (Max 10)
    o_score = 3.0  # Conservative base since quarterly FII/DII QoQ delta isn't in free yfinance
    if fundamentals.get("available"):
        prom = fundamentals.get("promoter_or_insider_pct")
        inst = fundamentals.get("institutional_pct")
        if prom and prom >= 45:
            o_score += 2.5
        elif prom and prom >= 25:
            o_score += 1.5
        if inst and inst >= 20:
            o_score += 2.5
        elif inst and inst >= 10:
            o_score += 1.5
    missing_penalties.append("Quarterly FII/DII QoQ change & pledge data require NSE/BSE filings")

    # 6. SECTOR & MARKET CONDITIONS (Max 10)
    m_score = 5.0
    nifty = macro.get("Nifty 50", {})
    if "Bullish" in nifty.get("trend", ""):
        m_score += 3.5
    elif "Bearish" in nifty.get("trend", ""):
        m_score -= 2.0
    vix = macro.get("India VIX", {}).get("price")
    if vix and vix < 16:
        m_score += 1.5
    elif vix and vix > 22:
        m_score -= 1.5
    m_score = max(0.0, min(10.0, m_score))

    # 7. RISK ASSESSMENT (Max 10 - Higher score means better risk profile)
    r_score = 8.0
    if technicals.get("available") and cmp is not None:
        rsi = technicals.get("rsi_14")
        dist_high = technicals.get("dist_from_52w_high_pct")
        if rsi is not None and rsi > 75:
            r_score -= 2.5  # Overbought risk
        if dist_high is not None and abs(dist_high) < 1.5:
            r_score -= 1.0  # Chasing right at resistance
    if neg_news > 0:
        r_score -= min(3.0, neg_news * 1.5)
    if fundamentals.get("available") and not fundamentals.get("is_bank_or_nbfc"):
        dte = fundamentals.get("debt_to_equity")
        if dte and dte > 150:
            r_score -= 2.5
    r_score = max(0.0, min(10.0, r_score))

    total_score = safe_round(f_score + v_score + t_score + c_score + o_score + m_score + r_score, 1)

    if total_score >= 80:
        tier = "Strong candidate"
    elif total_score >= 70:
        tier = "Good candidate"
    elif total_score >= 60:
        tier = "Watch / conditional buy"
    else:
        tier = "Avoid for now"

    rr_plan = calculate_risk_reward(
        cmp=technicals.get("cmp"),
        support=technicals.get("support"),
        resistance=technicals.get("resistance"),
        atr=technicals.get("atr_14")
    )

    return {
        "symbol": symbol,
        "total_score": total_score,
        "tier": tier,
        "breakdown": {
            "Fundamentals (25)": safe_round(f_score, 1),
            "Valuation (15)": safe_round(v_score, 1),
            "Technicals (15)": safe_round(t_score, 1),
            "Catalysts (15)": safe_round(c_score, 1),
            "Ownership (10)": safe_round(o_score, 1),
            "Market/Sector (10)": safe_round(m_score, 1),
            "Risk (10)": safe_round(r_score, 1),
        },
        "risk_reward": rr_plan,
        "missing_data_notes": missing_penalties,
    }