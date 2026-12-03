import pandas as pd
import numpy as np
from typing import Dict, Any
from utils.calculations import safe_round

def compute_technicals(df: pd.DataFrame) -> Dict[str, Any]:
    """Computes DMAs, RSI(14), MACD, ATR, Volume trend, and 52-week stats."""
    if df is None or df.empty:
        return {"available": False, "error": "Insufficient historical price data"}

    df = df.dropna(subset=["Close"])
    if len(df) < 20 or pd.isna(df["Close"].iloc[-1]):
        return {"available": False, "error": "Insufficient valid closing prices"}

    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]

    cmp = float(close.iloc[-1])
    prev_close = float(close.iloc[-2]) if len(close) >= 2 else cmp
    day_change_pct = ((cmp - prev_close) / prev_close) * 100

    # 52-Week High / Low (up to last 252 trading days)
    df_52w = df.tail(252)
    high_52w = float(df_52w["High"].max())
    low_52w = float(df_52w["Low"].min())

    dist_from_52w_high = ((cmp - high_52w) / high_52w) * 100 if high_52w > 0 else 0
    dist_from_52w_low = ((cmp - low_52w) / low_52w) * 100 if low_52w > 0 else 0

    # Moving Averages
    dma_20 = float(close.tail(20).mean()) if len(close) >= 20 else None
    dma_50 = float(close.tail(50).mean()) if len(close) >= 50 else None
    dma_100 = float(close.tail(100).mean()) if len(close) >= 100 else None
    dma_200 = float(close.tail(200).mean()) if len(close) >= 200 else None

    # RSI (14-period Wilder's smoothing)
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi_series = 100 - (100 / (1 + rs))
    rsi_14 = float(rsi_series.iloc[-1]) if not pd.isna(rsi_series.iloc[-1]) else 50.0

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9, adjust=False).mean()
    macd_val = float(macd_line.iloc[-1])
    signal_val = float(signal_line.iloc[-1])
    macd_hist = macd_val - signal_val

    # ATR (14) for volatility/stop-loss sizing
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr_14 = float(tr.tail(14).mean())

    # Volume Trend (5-day avg vs 20-day avg)
    vol_5d = float(volume.tail(5).mean())
    vol_20d = float(volume.tail(20).mean())
    vol_ratio = vol_5d / vol_20d if vol_20d > 0 else 1.0
    if vol_ratio > 1.25:
        volume_trend = f"Accumulation / High Volume ({safe_round(vol_ratio)}x 20D avg)"
    elif vol_ratio < 0.75:
        volume_trend = f"Low / Drying Volume ({safe_round(vol_ratio)}x 20D avg)"
    else:
        volume_trend = f"Normal Volume ({safe_round(vol_ratio)}x 20D avg)"

    # Recent Pivot Support & Resistance (last 30 sessions)
    recent_30 = df.tail(30)
    support = float(recent_30["Low"].min())
    resistance = float(recent_30["High"].max())

    # Trend Classification
    bullish_signals = 0
    if dma_20 and cmp > dma_20: bullish_signals += 1
    if dma_50 and cmp > dma_50: bullish_signals += 1
    if dma_200 and cmp > dma_200: bullish_signals += 1
    if macd_val > signal_val: bullish_signals += 1

    if bullish_signals >= 3:
        trend = "Bullish"
    elif bullish_signals == 2:
        trend = "Neutral"
    else:
        trend = "Bearish"

    return {
        "available": True,
        "cmp": safe_round(cmp),
        "day_change_pct": safe_round(day_change_pct),
        "high_52w": safe_round(high_52w),
        "low_52w": safe_round(low_52w),
        "dist_from_52w_high_pct": safe_round(dist_from_52w_high),
        "dist_from_52w_low_pct": safe_round(dist_from_52w_low),
        "dma_20": safe_round(dma_20),
        "dma_50": safe_round(dma_50),
        "dma_100": safe_round(dma_100),
        "dma_200": safe_round(dma_200),
        "rsi_14": safe_round(rsi_14),
        "macd": safe_round(macd_val),
        "macd_signal": safe_round(signal_val),
        "macd_hist": safe_round(macd_hist),
        "atr_14": safe_round(atr_14),
        "volume_trend": volume_trend,
        "vol_ratio": safe_round(vol_ratio),
        "support": safe_round(support),
        "resistance": safe_round(resistance),
        "trend": trend,
    }