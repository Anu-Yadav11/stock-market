# 🤖 Indian Market Analysis Telegram Bot

Real-time NSE/BSE stock analysis bot with Buy/Sell signals, entry price,
target, stop loss, RSI, MACD, EMA and more. Works 24×7.

---

## ⚡ Quick Setup (5 minutes)

### Step 1 — Get Your Telegram Bot Token
1. Open Telegram → search `@BotFather`
2. Send `/newbot`
3. Give it a name (e.g. "My Stock Bot")
4. Give it a username (e.g. "mystockanalysis_bot")
5. Copy the **token** it gives you (looks like `7123456789:AAHxxx...`)

### Step 2 — Get Your Chat ID
1. Open Telegram → search `@userinfobot`
2. Send `/start`
3. Copy your **Chat ID** (a number like `987654321`)

### Step 3 — Configure the Bot
Open `config.py` and paste your values:
```python
TELEGRAM_BOT_TOKEN = "7123456789:AAHxxx..."   # from BotFather
CHAT_ID            = "987654321"               # your chat ID
```

### Step 4 — Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 5 — Run the Bot
```bash
python bot.py
```

That's it! Open your bot in Telegram and send `/start`

---

## 🖥️ Run 24×7 on a Server (Recommended)

### Option A — Free: Railway.app
1. Push this folder to GitHub
2. Go to https://railway.app → New Project → Deploy from GitHub
3. Add environment variables: `TELEGRAM_BOT_TOKEN` and `CHAT_ID`
4. Done — runs 24×7 for free

### Option B — Free: Render.com
1. Push to GitHub
2. Go to https://render.com → New Web Service
3. Build command: `pip install -r requirements.txt`
4. Start command: `python bot.py`
5. Add env vars and deploy

### Option C — VPS (₹200/month)
Any cheap VPS (DigitalOcean, Hostinger, Linode):
```bash
# Install screen to keep running after logout
sudo apt install screen -y
screen -S stockbot
python bot.py
# Press Ctrl+A then D to detach
```

### Option D — Your Own PC (Windows)
Create `run.bat`:
```bat
python bot.py
pause
```
Double-click `run.bat` — keep the window open.

---

## 📱 Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Start the bot, show menu |
| `/scan` | Scan momentum stocks NOW |
| `/top` | Best 5 picks across all segments |
| `/watchlist` | Analyse your saved stocks |
| `/add SYMBOL` | Add stock (e.g. `/add RELIANCE`) |
| `/remove SYMBOL` | Remove from watchlist |
| `/status` | Live Nifty, Sensex, VIX, USD/INR |
| `/help` | Full guide |

---

## ⏰ Automatic Scheduled Alerts

The bot sends alerts to your Telegram automatically:

| Time (IST) | Alert |
|------------|-------|
| 8:45 AM (Mon-Fri) | ☀️ Pre-market picks — before market opens |
| 12:30 PM (Mon-Fri) | 🕛 Midday update — intraday opportunities |
| 3:25 PM (Mon-Fri) | 🌆 End-of-day summary — swing setups |
| 8:00 PM (daily) | 🌙 After-hours — global market cues |

---

## 📊 Technical Indicators Used

| Indicator | What it detects |
|-----------|----------------|
| RSI (14) | Overbought/oversold levels |
| MACD (12,26,9) | Momentum & crossovers |
| EMA 9/21/50/200 | Trend direction & strength |
| Bollinger Bands | Volatility & reversal zones |
| ATR (14) | Sets dynamic stop loss & target |
| Volume Ratio | Confirms signal strength |

**Scoring system:** Each stock gets a score 0-100.
- 75+ → STRONG BUY 🟢
- 60-74 → BUY 🟡
- 45-59 → WATCH 👀
- 30-44 → SELL 🔴
- <30 → STRONG SELL 🔴

---

## ⚠️ Important Disclaimer

- This bot is for **educational purposes only**
- It is **NOT SEBI-registered investment advice**
- **Always use stop losses** — never skip them
- **Never invest more than 2-5%** of capital in one trade
- Past signals do not guarantee future profits
- Always verify prices on your broker app before placing orders

---

## 🐛 Troubleshooting

**"No module named yfinance"** → Run `pip install -r requirements.txt`

**"Unauthorized" error** → Double-check your bot token in `config.py`

**No scheduled alerts** → Make sure `CHAT_ID` is set in `config.py`

**Stock not found** → Use NSE symbol without .NS (e.g. `RELIANCE` not `RELIANCE.NS`)
