from typing import Dict, Any, Optional

def safe_round(val: Optional[float], digits: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        if val != val:  # NaN check
            return None
        return round(float(val), digits)
    except (TypeError, ValueError):
        return None

def calculate_risk_reward(
    cmp: Optional[float],
    support: Optional[float],
    resistance: Optional[float],
    atr: Optional[float] = None
) -> Dict[str, Any]:
    """Calculates structured entry zone, stop loss, targets, and R:R ratio."""
    if not cmp or cmp <= 0:
        return {
            "entry_low": None,
            "entry_high": None,
            "stop_loss": None,
            "target1": None,
            "target2": None,
            "rr_1": None,
            "rr_2": None,
            "chase_warning": False,
        }

    # Establish reasonable stop loss using support or ATR fallback
    buffer = atr if (atr and atr > 0) else cmp * 0.03
    if support and 0 < support < cmp:
        stop_loss = min(support * 0.985, cmp - buffer * 1.2)
    else:
        stop_loss = cmp * 0.94  # Default 6% structural SL

    # Entry zone around current price / immediate minor dip
    entry_low = max(stop_loss * 1.02, cmp * 0.985)
    entry_high = cmp * 1.01
    mid_entry = (entry_low + entry_high) / 2.0

    risk = max(mid_entry - stop_loss, mid_entry * 0.01)

    # Targets based on minimum 1.5x and 2.5x R:R, adjusted with resistance
    raw_t1 = mid_entry + (risk * 1.6)
    if resistance and resistance > mid_entry * 1.03:
        target1 = max(raw_t1, resistance)
    else:
        target1 = raw_t1

    target2 = mid_entry + (risk * 2.6)

    reward1 = target1 - mid_entry
    reward2 = target2 - mid_entry

    rr_1 = reward1 / risk if risk > 0 else 0
    rr_2 = reward2 / risk if risk > 0 else 0

    chase_warning = cmp > (entry_high * 1.03)

    return {
        "entry_low": safe_round(entry_low),
        "entry_high": safe_round(entry_high),
        "entry_zone_str": f"₹{safe_round(entry_low)} - ₹{safe_round(entry_high)}",
        "stop_loss": safe_round(stop_loss),
        "target1": safe_round(target1),
        "target2": safe_round(target2),
        "rr_1": safe_round(rr_1),
        "rr_2": safe_round(rr_2),
        "chase_warning": chase_warning,
    }