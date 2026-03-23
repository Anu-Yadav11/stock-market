"""
Market Analyzer — Fixed version
Uses history() instead of fast_info (more reliable on EC2)
"""

import yfinance as yf
import pandas as pd
import numpy as np
import logging
import time
from datetime import datetime
import pytz

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")

# ─── Stock Universe ───────────────────────────────────────────────────────────

NIFTY50 = [
    "RELIANCE","TCS","HDFCBANK","BHARTIARTL","ICICIBANK","INFOSYS","SBIN",
    "ITC","KOTAKBANK","LT","AXISBANK","MARUTI","TITAN","BAJFINANCE","HCLTECH",
    "SUNPHARMA","WIPRO","ONGC","NTPC","POWERGRID","TATAMOTORS","TATASTEEL",
    "JSWSTEEL","BAJAJFINSV","TECHM","INDUSINDBK","ASIANPAINT","DIVISLAB",
    "CIPLA","DRREDDY","BRITANNIA","GRASIM","M&M","EICHERMOT","HINDALCO",
    "ADANIENT","ADANIPORTS","COALINDIA","BPCL","HEROMOTOCO","TRENT","BEL"
]

MOMENTUM_WATCHLIST = [
    "RELIANCE","TATASTEEL","TECHM","INFOSYS","HCLTECH","WIPRO","BAJFINANCE",
    "ICICIBANK","AXISBANK","SBIN","TATAMOTORS","MARUTI","TITAN","ITC",
    "JSWSTEEL","HINDALCO","ONGC","NTPC","TRENT","BEL","COFORGE","PERSISTENT"
]

SECTOR_MAP = {
    "RELIANCE":"Energy/Conglomerate","TCS":"IT","HDFCBANK":"Banking",
    "BHARTIARTL":"Telecom","ICICIBANK":"Banking","INFOSYS":"IT","SBIN":"PSU Banking",
    "ITC":"FMCG","KOTAKBANK":"Banking","LT":"Infra","AXISBANK":"Banking",
    "MARUTI":"Automobiles","TITAN":"Consumer","BAJFINANCE":"NBFC","HCLTECH":"IT",
    "SUNPHARMA":"Pharma","TATAMOTORS":"Automobiles","TATASTEEL":"Metals",
    "JSWSTEEL":"Metals","TECHM":"IT","WIPRO":"IT","ONGC":"Energy","NTPC":"Power",
    "POWERGRID":"Power","ADANIENT":"Conglomerate","TRENT":"Retail","BEL":"Defence",
    "PERSISTENT":"IT","HINDALCO":"Metals","M&M":"Automobiles","COFORGE":"IT",
    "BAJAJFINSV":"NBFC","DIVISLAB":"Pharma","CIPLA":"Pharma","DRREDDY":"Pharma"
}

# ─── Technical Indicators ─────────────────────────────────────────────────────

def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def compute_macd(series, fast=12, slow=26, signal=9):
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    signal_line = macd.ewm(span=signal, adjust=False).mean()
    return macd, signal_line, macd - signal_line

def compute_indicators(df):
    c = df["Close"]
    h = df["High"]
    l = df["Low"]
    v = df["Volume"]
    df["EMA9"]   = c.ewm(span=9,   adjust=False).mean()
    df["EMA21"]  = c.ewm(span=21,  adjust=False).mean()
    df["EMA50"]  = c.ewm(span=50,  adjust=False).mean()
    df["EMA200"] = c.ewm(span=200, adjust=False).mean()
    df["RSI"]    = compute_rsi(c)
    df["MACD"], df["MACD_Signal"], df["MACD_Hist"] = compute_macd(c)
    sma20 = c.rolling(20).mean()
    std20 = c.rolling(20).std()
    df["BB_Upper"] = sma20 + 2 * std20
    df["BB_Lower"] = sma20 - 2 * std20
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()
    df["Vol_MA20"]  = v.rolling(20).mean()
    df["Vol_Ratio"] = v / df["Vol_MA20"].replace(0, np.nan)
    return df

def score_stock(df):
    if df is None or len(df) < 50:
        return None
    latest = df.iloc[-1]
    prev   = df.iloc[-2]
    close  = float(latest["Close"])
    if close <= 0:
        return None

    rsi      = float(latest["RSI"])
    mac_hist = float(latest["MACD_Hist"])
    prev_hist= float(prev["MACD_Hist"])
    ema9     = float(latest["EMA9"])
    ema21    = float(latest["EMA21"])
    ema50    = float(latest["EMA50"])
    ema200   = float(latest["EMA200"])
    bb_up    = float(latest["BB_Upper"])
    bb_low   = float(latest["BB_Lower"])
    atr      = float(latest["ATR"])
    vol_r    = float(latest["Vol_Ratio"]) if not np.isnan(latest["Vol_Ratio"]) else 1.0

    score = 50
    reasons = []

    # RSI
    if rsi < 30:
        score += 15; reasons.append("RSI oversold (<30) — reversal likely")
    elif rsi < 40:
        score += 8;  reasons.append("RSI near oversold zone")
    elif rsi > 70:
        score -= 15; reasons.append("RSI overbought (>70)")
    elif rsi > 60:
        score -= 5
    elif 45 <= rsi <= 60:
        score += 5;  reasons.append("RSI in healthy bullish zone")

    # MACD
    if mac_hist > 0 and prev_hist <= 0:
        score += 18; reasons.append("Fresh MACD bullish crossover")
    elif mac_hist > 0:
        score += 8;  reasons.append("MACD positive momentum")
    elif mac_hist < 0 and prev_hist >= 0:
        score -= 18; reasons.append("MACD bearish crossover")
    elif mac_hist < 0:
        score -= 8

    # EMA alignment
    if close > ema9 > ema21 > ema50:
        score += 15; reasons.append("Strong bullish EMA alignment")
    elif close > ema21 > ema50:
        score += 10; reasons.append("Above EMA21 & EMA50")
    elif close > ema200:
        score += 5;  reasons.append("Above long-term EMA200")
    elif close < ema9 < ema21 < ema50:
        score -= 15; reasons.append("Bearish EMA alignment")

    # Bollinger Bands
    bb_range = bb_up - bb_low
    if bb_range > 0:
        bb_pct = (close - bb_low) / bb_range
        if bb_pct < 0.1:
            score += 10; reasons.append("Near lower Bollinger Band — reversal zone")
        elif bb_pct > 0.9:
            score -= 10; reasons.append("Near upper Bollinger Band — resistance")

    # Volume
    if vol_r > 1.5:
        score += 8; reasons.append(f"High volume confirmation ({vol_r:.1f}x avg)")
    elif vol_r > 1.2:
        score += 4; reasons.append("Above average volume")
    elif vol_r < 0.5:
        score -= 5

    # Long-term trend
    if close > ema200:
        score += 5
    else:
        score -= 5; reasons.append("Below EMA200 — long-term bearish")

    score = max(0, min(100, score))

    # ATR-based levels
    atr = max(atr, close * 0.005)  # minimum 0.5% ATR
    entry     = round(close, 2)
    target    = round(close + atr * 2.0, 2)
    stop_loss = round(close - atr * 1.0, 2)
    reward = target - entry
    risk   = entry - stop_loss
    rr_ratio = round(reward / risk, 1) if risk > 0 else 1.0

    if score >= 75:   signal = "STRONG BUY"
    elif score >= 60: signal = "BUY"
    elif score >= 45: signal = "WATCH"
    elif score >= 30: signal = "SELL"
    else:             signal = "STRONG SELL"

    trend = ("Uptrend" if close > ema50 > ema200
             else "Downtrend" if close < ema50 < ema200
             else "Sideways")

    return {
        "score":         score,
        "signal":        signal,
        "confidence":    min(10, max(1, int((score / 100) * 10))),
        "entry":         entry,
        "target":        target,
        "stop_loss":     stop_loss,
        "risk_reward":   f"1:{rr_ratio}",
        "rsi":           round(rsi, 1),
        "macd_signal":   "Bullish" if mac_hist > 0 else "Bearish",
        "trend":         trend,
        "volume_signal": f"High ({vol_r:.1f}x)" if vol_r > 1.5 else f"Normal ({vol_r:.1f}x)",
        "timeframe":     "Intraday" if atr / close < 0.015 else "Swing (2-5 days)",
        "reasoning":     ". ".join(reasons[:3]) + "." if reasons else "Mixed signals.",
        "current_price": entry,
    }


# ─── Main Analyzer Class ──────────────────────────────────────────────────────

class MarketAnalyzer:

    def fetch_data(self, ticker, period="1y", interval="1d"):
        """Robust fetch using history() — more reliable than download()"""
        for attempt in range(3):
            try:
                t = yf.Ticker(ticker)
                df = t.history(period=period, interval=interval, auto_adjust=True)
                if df is not None and not df.empty and len(df) > 10:
                    # Flatten MultiIndex if present
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    df = df.dropna(subset=["Close"])
                    return df
            except Exception as ex:
                logger.warning(f"Attempt {attempt+1} failed for {ticker}: {ex}")
                time.sleep(1)
        return None

    def get_current_price(self, ticker):
        """Get latest close price reliably"""
        try:
            df = self.fetch_data(ticker, period="5d", interval="1d")
            if df is not None and not df.empty:
                price = float(df["Close"].iloc[-1])
                prev  = float(df["Close"].iloc[-2]) if len(df) > 1 else price
                return price, prev
        except Exception as ex:
            logger.warning(f"Price fetch failed for {ticker}: {ex}")
        return None, None

    def get_market_overview(self):
        indices = {
            "nifty":      ("^NSEI",    "Nifty 50"),
            "sensex":     ("^BSESN",   "Sensex"),
            "bank_nifty": ("^NSEBANK", "Bank Nifty"),
            "vix":        ("^INDIAVIX","India VIX"),
            "usdinr":     ("INR=X",    "USD/INR"),
        }
        result = {}
        total_chg = 0.0
        count = 0

        for key, (ticker, _label) in indices.items():
            price, prev = self.get_current_price(ticker)
            if price and price > 0:
                chg_pct = ((price - prev) / prev * 100) if prev and prev > 0 else 0.0
                arrow = "▲" if chg_pct >= 0 else "▼"
                result[key] = round(price, 2)
                result[f"{key}_change"] = f"{arrow} {abs(chg_pct):.2f}%"
                if key not in ("vix", "usdinr"):
                    total_chg += chg_pct
                    count += 1
            else:
                result[key] = 0.0
                result[f"{key}_change"] = "N/A"

        # VIX interpretation
        vix = result.get("vix", 0)
        if vix == 0:
            result["vix_signal"] = "⚠️ Data unavailable"
        elif vix < 12:
            result["vix_signal"] = "😴 Very Low"
        elif vix < 16:
            result["vix_signal"] = "😌 Low (calm)"
        elif vix < 20:
            result["vix_signal"] = "😐 Moderate"
        elif vix < 25:
            result["vix_signal"] = "😟 Elevated (caution)"
        else:
            result["vix_signal"] = "😱 High (fear)"

        # Market mood
        if count > 0:
            avg_chg = total_chg / count
            if avg_chg > 0.5:   result["trend"] = "Bullish"
            elif avg_chg > 0:   result["trend"] = "Mildly Bullish"
            elif avg_chg > -0.5:result["trend"] = "Mildly Bearish"
            else:                result["trend"] = "Bearish"
        else:
            result["trend"] = "Neutral"

        return result

    def analyze_single(self, symbol):
        ticker = symbol + ".NS"
        df = self.fetch_data(ticker, period="1y")
        if df is None or df.empty:
            logger.warning(f"No data for {symbol}")
            return None
        df = compute_indicators(df)
        result = score_stock(df)
        if result is None:
            return None
        result["symbol"]  = symbol
        result["name"]    = symbol
        result["sector"]  = SECTOR_MAP.get(symbol, "Equity")
        return result

    def _scan_list(self, stock_list, limit=5, min_signal="BUY"):
        results = []
        valid_signals = {"STRONG BUY", "BUY"} if min_signal == "BUY" else {"STRONG BUY", "BUY", "WATCH"}
        for sym in stock_list:
            try:
                pick = self.analyze_single(sym)
                if pick and pick["signal"] in valid_signals:
                    results.append(pick)
                    logger.info(f"✅ {sym}: {pick['signal']} score={pick['score']}")
                else:
                    logger.info(f"⬜ {sym}: {'No pick' if not pick else pick['signal']}")
            except Exception as ex:
                logger.warning(f"Error analysing {sym}: {ex}")
            time.sleep(0.3)  # avoid rate limiting

        results.sort(key=lambda x: x["score"], reverse=True)

        # If no BUY signals, fall back to WATCH signals
        if not results and min_signal == "BUY":
            logger.info("No BUY signals found, trying WATCH signals...")
            return self._scan_list(stock_list, limit, min_signal="WATCH")

        return results[:limit]

    def scan_momentum_picks(self, limit=3):
        return self._scan_list(MOMENTUM_WATCHLIST, limit)

    def scan_top_picks(self, limit=5):
        full = list(set(NIFTY50 + MOMENTUM_WATCHLIST))
        return self._scan_list(full, limit)
