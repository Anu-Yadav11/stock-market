"""
Market Analyzer — Real data from Yahoo Finance + Technical Analysis
Uses: RSI, MACD, EMA 9/21/50/200, Bollinger Bands, Volume, ATR
"""

import yfinance as yf
import pandas as pd
import numpy as np
import logging
from datetime import datetime, timedelta
import pytz

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")

# ─── Stock Universe ───────────────────────────────────────────────────────────

NIFTY50 = [
    "RELIANCE","TCS","HDFCBANK","BHARTIARTL","ICICIBANK","INFOSYS","SBIN","HINDUNILVR",
    "ITC","KOTAKBANK","LT","AXISBANK","MARUTI","TITAN","BAJFINANCE","HCLTECH","SUNPHARMA",
    "ULTRACEMCO","NESTLEIND","WIPRO","ONGC","NTPC","POWERGRID","TATAMOTORS","TATASTEEL",
    "JSWSTEEL","BAJAJFINSV","TECHM","INDUSINDBK","ASIANPAINT","DIVISLAB","CIPLA","DRREDDY",
    "BRITANNIA","GRASIM","M&M","EICHERMOT","APOLLOHOSP","COALINDIA","BPCL","HEROMOTOCO",
    "HINDALCO","ADANIENT","ADANIPORTS","BAJAJ-AUTO","LTIM","TRENT","SHRIRAMFIN","BEL","HDFCLIFE"
]

MIDCAP = [
    "ABCAPITAL","AUROPHARMA","BANDHANBNK","CANBK","CHOLAFIN","COFORGE","CROMPTON",
    "DELHIVERY","FEDERALBNK","GLENMARK","GODREJPROP","IDFCFIRSTB","INDUSTOWER",
    "JINDALSTEL","JUBLFOOD","LUPIN","MPHASIS","MUTHOOTFIN","NMDC","OBEROIRLTY",
    "PAGEIND","PERSISTENT","PIIND","PNB","RBLBANK","SYNGENE","TATACOMM","TVSMOTOR",
    "UBL","VOLTAS"
]

MOMENTUM_WATCHLIST = [
    "RELIANCE","TATASTEEL","TECHM","INFOSYS","HCLTECH","WIPRO","BAJFINANCE",
    "ICICIBANK","AXISBANK","SBIN","TATAMOTORS","MARUTI","M&M","TITAN","ITC",
    "JSWSTEEL","HINDALCO","ONGC","NTPC","POWERGRID","ADANIENT","TRENT","COFORGE",
    "PERSISTENT","MPHASIS","BEL","CHOLAFIN"
]

SECTOR_MAP = {
    "RELIANCE":"Energy/Conglomerate","TCS":"IT","HDFCBANK":"Banking","BHARTIARTL":"Telecom",
    "ICICIBANK":"Banking","INFOSYS":"IT","SBIN":"PSU Banking","HINDUNILVR":"FMCG",
    "ITC":"FMCG","KOTAKBANK":"Banking","LT":"Infra/Engineering","AXISBANK":"Banking",
    "MARUTI":"Automobiles","TITAN":"Consumer","BAJFINANCE":"NBFC","HCLTECH":"IT",
    "SUNPHARMA":"Pharma","TATAMOTORS":"Automobiles","TATASTEEL":"Metals","JSWSTEEL":"Metals",
    "TECHM":"IT","WIPRO":"IT","ONGC":"Energy","NTPC":"Power","POWERGRID":"Power",
    "ADANIENT":"Conglomerate","TRENT":"Retail","BEL":"Defence","CHOLAFIN":"NBFC",
    "PERSISTENT":"IT","MPHASIS":"IT","COFORGE":"IT","HINDALCO":"Metals",
    "M&M":"Automobiles","BAJAJFINSV":"NBFC"
}


# ─── Technical Indicators ─────────────────────────────────────────────────────

def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain  = delta.clip(lower=0).rolling(period).mean()
    loss  = (-delta.clip(upper=0)).rolling(period).mean()
    rs    = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def compute_macd(series: pd.Series, fast=12, slow=26, signal=9):
    ema_fast   = series.ewm(span=fast, adjust=False).mean()
    ema_slow   = series.ewm(span=slow, adjust=False).mean()
    macd_line  = ema_fast - ema_slow
    signal_line= macd_line.ewm(span=signal, adjust=False).mean()
    histogram  = macd_line - signal_line
    return macd_line, signal_line, histogram

def compute_bollinger(series: pd.Series, period=20, std_dev=2):
    sma    = series.rolling(period).mean()
    std    = series.rolling(period).std()
    upper  = sma + std_dev * std
    lower  = sma - std_dev * std
    return upper, sma, lower

def compute_atr(high, low, close, period=14):
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low  - close.shift()).abs()
    ], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"]
    h = df["High"]
    l = df["Low"]
    v = df["Volume"]

    df["EMA9"]  = c.ewm(span=9,   adjust=False).mean()
    df["EMA21"] = c.ewm(span=21,  adjust=False).mean()
    df["EMA50"] = c.ewm(span=50,  adjust=False).mean()
    df["EMA200"]= c.ewm(span=200, adjust=False).mean()
    df["RSI"]   = compute_rsi(c)
    df["MACD"], df["MACD_Signal"], df["MACD_Hist"] = compute_macd(c)
    df["BB_Upper"], df["BB_Mid"], df["BB_Lower"]   = compute_bollinger(c)
    df["ATR"]       = compute_atr(h, l, c)
    df["Vol_MA20"]  = v.rolling(20).mean()
    df["Vol_Ratio"] = v / df["Vol_MA20"]
    return df


# ─── Signal Scoring ───────────────────────────────────────────────────────────

def score_stock(df: pd.DataFrame) -> dict:
    """
    Returns a dict with signal, score (0-100), confidence (1-10),
    entry, target, stop_loss, reasoning, and other metadata.
    """
    if df is None or len(df) < 50:
        return None

    latest = df.iloc[-1]
    prev   = df.iloc[-2]

    close   = latest["Close"]
    rsi     = latest["RSI"]
    macd    = latest["MACD"]
    mac_sig = latest["MACD_Signal"]
    mac_hist= latest["MACD_Hist"]
    ema9    = latest["EMA9"]
    ema21   = latest["EMA21"]
    ema50   = latest["EMA50"]
    ema200  = latest["EMA200"]
    bb_up   = latest["BB_Upper"]
    bb_low  = latest["BB_Lower"]
    atr     = latest["ATR"]
    vol_r   = latest["Vol_Ratio"]

    score = 50
    reasons = []

    # RSI
    if rsi < 30:
        score += 15; reasons.append("RSI oversold (<30)")
    elif rsi < 40:
        score += 8;  reasons.append("RSI near oversold")
    elif rsi > 70:
        score -= 15; reasons.append("RSI overbought (>70)")
    elif rsi > 60:
        score -= 5;  reasons.append("RSI elevated")
    elif 45 <= rsi <= 60:
        score += 5;  reasons.append("RSI in bullish zone")

    # MACD crossover
    prev_hist = prev["MACD_Hist"]
    if mac_hist > 0 and prev_hist <= 0:
        score += 18; reasons.append("MACD bullish crossover")
    elif mac_hist > 0:
        score += 8;  reasons.append("MACD positive")
    elif mac_hist < 0 and prev_hist >= 0:
        score -= 18; reasons.append("MACD bearish crossover")
    elif mac_hist < 0:
        score -= 8;  reasons.append("MACD negative")

    # EMA trend
    if close > ema9 > ema21 > ema50:
        score += 15; reasons.append("Strong EMA alignment (bullish)")
    elif close > ema21 > ema50:
        score += 10; reasons.append("Above EMA21 & EMA50")
    elif close > ema200:
        score += 5;  reasons.append("Above EMA200 (long-term bullish)")
    elif close < ema9 < ema21 < ema50:
        score -= 15; reasons.append("EMA bearish alignment")

    # Bollinger Bands
    bb_pct = (close - bb_low) / (bb_up - bb_low) if (bb_up - bb_low) > 0 else 0.5
    if bb_pct < 0.1:
        score += 10; reasons.append("Near lower Bollinger Band (reversal zone)")
    elif bb_pct > 0.9:
        score -= 10; reasons.append("Near upper Bollinger Band (resistance)")

    # Volume confirmation
    if vol_r > 1.5:
        score += 8; reasons.append(f"High volume ({vol_r:.1f}x average)")
    elif vol_r > 1.2:
        score += 4; reasons.append("Above average volume")
    elif vol_r < 0.5:
        score -= 5; reasons.append("Low volume (weak signal)")

    # Price vs EMA200 for trend
    if close > ema200:
        score += 5
    else:
        score -= 5; reasons.append("Below EMA200 (long-term bearish)")

    score = max(0, min(100, score))

    # ATR-based targets
    atr_mult_target = 2.0
    atr_mult_sl     = 1.0
    entry      = round(close, 2)
    target     = round(close + atr * atr_mult_target, 2)
    stop_loss  = round(close - atr * atr_mult_sl, 2)

    # Risk:Reward
    reward = target - entry
    risk   = entry - stop_loss
    rr_ratio = round(reward / risk, 1) if risk > 0 else 1.0
    rr_str = f"1:{rr_ratio}"

    # Signal classification
    if score >= 75:
        signal = "STRONG BUY"
    elif score >= 60:
        signal = "BUY"
    elif score >= 45:
        signal = "WATCH"
    elif score >= 30:
        signal = "SELL"
    else:
        signal = "STRONG SELL"

    # Confidence 1-10
    confidence = min(10, max(1, int((score / 100) * 10)))

    # Trend
    if close > ema50 > ema200:
        trend = "Uptrend"
    elif close < ema50 < ema200:
        trend = "Downtrend"
    else:
        trend = "Sideways"

    # MACD signal label
    macd_label = "Bullish" if mac_hist > 0 else "Bearish"

    # Volume signal label
    if vol_r > 1.5:
        vol_label = f"High ({vol_r:.1f}x avg)"
    elif vol_r > 1.0:
        vol_label = f"Normal ({vol_r:.1f}x avg)"
    else:
        vol_label = f"Low ({vol_r:.1f}x avg)"

    # Timeframe
    timeframe = "Intraday" if atr / close < 0.02 else "Swing (2-5 days)"

    reasoning = ". ".join(reasons[:4]) + "." if reasons else "Mixed signals."

    return {
        "score":        score,
        "signal":       signal,
        "confidence":   confidence,
        "entry":        entry,
        "target":       target,
        "stop_loss":    stop_loss,
        "risk_reward":  rr_str,
        "rsi":          round(rsi, 1),
        "macd_signal":  macd_label,
        "trend":        trend,
        "volume_signal":vol_label,
        "timeframe":    timeframe,
        "reasoning":    reasoning,
    }


# ─── Main Analyzer Class ──────────────────────────────────────────────────────

class MarketAnalyzer:

    def fetch_data(self, ticker: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame:
        try:
            df = yf.download(ticker, period=period, interval=interval,
                             auto_adjust=True, progress=False, threads=False)
            if df.empty:
                return None
            # Flatten MultiIndex columns if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            return df
        except Exception as ex:
            logger.warning(f"Error fetching {ticker}: {ex}")
            return None

    def get_market_overview(self) -> dict:
        indices = {
            "nifty":      "^NSEI",
            "sensex":     "^BSESN",
            "bank_nifty": "^NSEBANK",
            "vix":        "^INDIAVIX",
            "usdinr":     "INR=X",
        }
        result = {}
        for key, ticker in indices.items():
            try:
                t = yf.Ticker(ticker)
                info = t.fast_info
                price = float(info.last_price)
                prev  = float(info.previous_close)
                chg_pct = ((price - prev) / prev) * 100
                chg_str = f"{'▲' if chg_pct >= 0 else '▼'} {abs(chg_pct):.2f}%"
                result[key] = price
                result[f"{key}_change"] = chg_str
            except Exception:
                result[key] = 0.0
                result[f"{key}_change"] = "N/A"

        # VIX signal
        vix = result.get("vix", 0)
        if vix < 12:
            result["vix_signal"] = "😴 Very Low (complacency)"
        elif vix < 16:
            result["vix_signal"] = "😌 Low (calm market)"
        elif vix < 20:
            result["vix_signal"] = "😐 Moderate"
        elif vix < 25:
            result["vix_signal"] = "😟 Elevated (caution)"
        else:
            result["vix_signal"] = "😱 High (fearful market)"

        # Overall market trend
        nifty_chg_str = result.get("nifty_change", "")
        try:
            nifty_chg_val = float(nifty_chg_str.replace("▲","").replace("▼","").replace("%","").strip())
            if "▲" in nifty_chg_str:
                result["trend"] = "Bullish" if nifty_chg_val > 0.5 else "Mildly Bullish"
            else:
                result["trend"] = "Bearish" if nifty_chg_val > 0.5 else "Mildly Bearish"
        except Exception:
            result["trend"] = "Neutral"

        return result

    def analyze_single(self, symbol: str) -> dict:
        ticker = symbol + ".NS"
        df = self.fetch_data(ticker, period="1y")
        if df is None or df.empty:
            return None
        df = compute_indicators(df)
        result = score_stock(df)
        if result is None:
            return None
        result["symbol"] = symbol
        result["name"]   = symbol  # simplified; full name needs extra call
        result["sector"] = SECTOR_MAP.get(symbol, "Equity")
        try:
            info = yf.Ticker(ticker).fast_info
            result["current_price"] = float(info.last_price)
            result["entry"] = result["current_price"]
            atr = df["ATR"].iloc[-1]
            result["target"]    = round(result["current_price"] + 2.0 * atr, 2)
            result["stop_loss"] = round(result["current_price"] - 1.0 * atr, 2)
        except Exception:
            result["current_price"] = result["entry"]
        return result

    def _scan_list(self, stock_list: list, limit: int = 5) -> list:
        results = []
        for sym in stock_list:
            try:
                pick = self.analyze_single(sym)
                if pick and pick["signal"] in ("STRONG BUY", "BUY"):
                    results.append(pick)
            except Exception as ex:
                logger.debug(f"Skip {sym}: {ex}")
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:limit]

    def scan_momentum_picks(self, limit: int = 3) -> list:
        return self._scan_list(MOMENTUM_WATCHLIST, limit)

    def scan_top_picks(self, limit: int = 5) -> list:
        full_list = list(set(NIFTY50 + MIDCAP + MOMENTUM_WATCHLIST))
        return self._scan_list(full_list, limit)
