"""
Indian Market Analysis Telegram Bot
Commands: /start /scan /top /watchlist /add /remove /status /help
"""

import logging
import asyncio
from datetime import datetime
import pytz
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes, MessageHandler, filters
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import TELEGRAM_BOT_TOKEN, CHAT_ID
from analyzer import MarketAnalyzer

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")
analyzer = MarketAnalyzer()
user_watchlists = {}  # chat_id -> set of symbols


# ─── Helpers ──────────────────────────────────────────────────────────────────

def ist_now():
    return datetime.now(IST)

def is_market_open():
    now = ist_now()
    # NSE: Mon-Fri 9:15 AM – 3:30 PM IST
    if now.weekday() >= 5:
        return False
    market_open  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close

def market_status_line():
    now = ist_now()
    if is_market_open():
        return "🟢 Market is OPEN"
    elif now.weekday() >= 5:
        return "🔴 Market CLOSED (Weekend)"
    else:
        return "🔴 Market CLOSED"

def signal_emoji(signal):
    return {"STRONG BUY": "🟢", "BUY": "🟡", "WATCH": "👀",
            "SELL": "🔴", "STRONG SELL": "🔴"}.get(signal, "⚪")

def format_pick(pick, index=None):
    e = signal_emoji(pick["signal"])
    prefix = f"*{index}. *" if index else ""
    pnl_pct = round(((pick["target"] - pick["entry"]) / pick["entry"]) * 100, 2)
    sl_pct   = round(((pick["entry"] - pick["stop_loss"]) / pick["entry"]) * 100, 2)

    lines = [
        f"{prefix}{e} *{pick['symbol']}* — {pick['name']}",
        f"📂 {pick['sector']} | ⏱ {pick['timeframe']}",
        f"",
        f"💰 *Current Price:* ₹{pick['current_price']:,.2f}",
        f"📥 *Entry:*     ₹{pick['entry']:,.2f}",
        f"🎯 *Target:*    ₹{pick['target']:,.2f}  *(+{pnl_pct}%)*",
        f"🛑 *Stop Loss:* ₹{pick['stop_loss']:,.2f}  *(-{sl_pct}%)*",
        f"⚖️ *Risk:Reward:* {pick['risk_reward']}",
        f"📊 *Confidence:* {'█' * pick['confidence']}{'░' * (10 - pick['confidence'])} {pick['confidence']}/10",
        f"",
        f"📈 *Technicals:*",
        f"  RSI: {pick['rsi']:.1f} | MACD: {pick['macd_signal']} | Trend: {pick['trend']}",
        f"  Vol: {pick['volume_signal']}",
        f"",
        f"💡 *Why:* {pick['reasoning']}",
    ]
    return "\n".join(lines)

def format_market_overview(overview):
    trend_emoji = "🟢" if "Bull" in overview["trend"] else ("🔴" if "Bear" in overview["trend"] else "🟡")
    lines = [
        f"🇮🇳 *Indian Market Overview*  —  {ist_now().strftime('%d %b %Y, %I:%M %p IST')}",
        f"{market_status_line()}",
        f"",
        f"📊 *Nifty 50:* ₹{overview['nifty']:,.2f}  {overview['nifty_change']}",
        f"📊 *Sensex:*   ₹{overview['sensex']:,.2f}  {overview['sensex_change']}",
        f"📊 *Bank Nifty:* ₹{overview['bank_nifty']:,.2f}  {overview['bank_nifty_change']}",
        f"😨 *India VIX:* {overview['vix']:.2f}  {overview['vix_signal']}",
        f"💹 *USD/INR:* ₹{overview['usdinr']:.2f}",
        f"{trend_emoji} *Market Mood:* {overview['trend']}",
    ]
    return "\n".join(lines)


# ─── Command Handlers ─────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    msg = (
        "🤖 *Indian Market Analysis Bot* — Active 24×7\n\n"
        "I scan NSE/BSE stocks using real-time data and give you:\n"
        "✅ Buy/Sell signals\n"
        "✅ Entry price, Target & Stop Loss\n"
        "✅ Technical analysis (RSI, MACD, EMA, Volume)\n"
        "✅ Scheduled alerts: Pre-market, Mid-day, EOD\n\n"
        "*Commands:*\n"
        "/scan — Scan top momentum picks NOW\n"
        "/top — Top 5 picks across all segments\n"
        "/watchlist — View your watchlist\n"
        "/add SYMBOL — Add stock to watchlist\n"
        "/remove SYMBOL — Remove from watchlist\n"
        "/status — Market status & indices\n"
        "/help — Full guide\n\n"
        "⚠️ _Educational use only. Not SEBI-registered advice._"
    )
    keyboard = [
        [InlineKeyboardButton("📊 Scan Now", callback_data="scan"),
         InlineKeyboardButton("📈 Market Status", callback_data="status")],
        [InlineKeyboardButton("⭐ My Watchlist", callback_data="watchlist"),
         InlineKeyboardButton("❓ Help", callback_data="help")],
    ]
    await update.message.reply_text(msg, parse_mode="Markdown",
                                    reply_markup=InlineKeyboardMarkup(keyboard))

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await (update.message or update.callback_query.message).reply_text(
        "⏳ Fetching live market data...", parse_mode="Markdown"
    )
    try:
        overview = analyzer.get_market_overview()
        text = format_market_overview(overview)
        keyboard = [[InlineKeyboardButton("🔄 Refresh", callback_data="status"),
                     InlineKeyboardButton("📊 Scan Picks", callback_data="scan")]]
        await msg.edit_text(text, parse_mode="Markdown",
                            reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as ex:
        await msg.edit_text(f"❌ Error fetching data: {ex}")

async def cmd_scan(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg_obj = update.message or update.callback_query.message
    msg = await msg_obj.reply_text("🔍 Scanning momentum stocks... please wait.", parse_mode="Markdown")
    try:
        overview = analyzer.get_market_overview()
        picks = analyzer.scan_momentum_picks(limit=3)
        if not picks:
            await msg.edit_text("⚠️ No strong signals found right now. Try again later.")
            return

        text = format_market_overview(overview) + "\n\n" + "─" * 35 + "\n\n"
        text += f"🎯 *Top {len(picks)} Momentum Picks*\n\n"
        for i, p in enumerate(picks, 1):
            text += format_pick(p, i) + "\n\n" + "─" * 35 + "\n\n"
        text += "⚠️ _Educational only. Apply strict stop losses._"

        keyboard = [[InlineKeyboardButton("🔄 Re-scan", callback_data="scan"),
                     InlineKeyboardButton("📈 Market Status", callback_data="status")]]
        await msg.edit_text(text, parse_mode="Markdown",
                            reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as ex:
        logger.exception(ex)
        await msg.edit_text(f"❌ Error during scan: {ex}")

async def cmd_top(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("🔍 Finding top picks across all segments...", parse_mode="Markdown")
    try:
        overview = analyzer.get_market_overview()
        picks = analyzer.scan_top_picks(limit=5)
        if not picks:
            await msg.edit_text("⚠️ No strong signals found right now.")
            return
        text = format_market_overview(overview) + "\n\n" + "─" * 35 + "\n\n"
        text += f"🏆 *Top {len(picks)} Picks — All Segments*\n\n"
        for i, p in enumerate(picks, 1):
            text += format_pick(p, i) + "\n\n" + "─" * 35 + "\n\n"
        text += "⚠️ _Educational only. Apply strict stop losses._"
        await msg.edit_text(text, parse_mode="Markdown")
    except Exception as ex:
        await msg.edit_text(f"❌ Error: {ex}")

async def cmd_watchlist(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    wl = user_watchlists.get(chat_id, set())
    if not wl:
        await update.message.reply_text(
            "⭐ Your watchlist is empty.\nUse `/add SYMBOL` to add stocks.\nExample: `/add RELIANCE`",
            parse_mode="Markdown"
        )
        return
    msg = await update.message.reply_text("⏳ Analysing your watchlist...", parse_mode="Markdown")
    picks = []
    for sym in wl:
        try:
            p = analyzer.analyze_single(sym)
            if p:
                picks.append(p)
        except Exception:
            pass
    if not picks:
        await msg.edit_text("⚠️ Could not fetch data for watchlist stocks. Try again.")
        return
    text = f"⭐ *Your Watchlist Analysis*\n_{ist_now().strftime('%d %b %Y, %I:%M %p IST')}_\n\n"
    for p in picks:
        text += format_pick(p) + "\n\n" + "─" * 35 + "\n\n"
    await msg.edit_text(text, parse_mode="Markdown")

async def cmd_add(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if not ctx.args:
        await update.message.reply_text("Usage: `/add SYMBOL`\nExample: `/add RELIANCE`", parse_mode="Markdown")
        return
    symbol = ctx.args[0].upper().strip()
    # Validate symbol exists
    try:
        data = analyzer.fetch_data(symbol + ".NS", period="5d")
        if data is None or data.empty:
            raise ValueError("No data")
    except Exception:
        await update.message.reply_text(f"❌ Could not find *{symbol}* on NSE. Check the symbol.", parse_mode="Markdown")
        return
    user_watchlists.setdefault(chat_id, set()).add(symbol)
    wl = user_watchlists[chat_id]
    await update.message.reply_text(
        f"✅ *{symbol}* added to your watchlist!\n📋 Current watchlist: {', '.join(sorted(wl))}",
        parse_mode="Markdown"
    )

async def cmd_remove(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if not ctx.args:
        await update.message.reply_text("Usage: `/remove SYMBOL`", parse_mode="Markdown")
        return
    symbol = ctx.args[0].upper().strip()
    wl = user_watchlists.get(chat_id, set())
    if symbol in wl:
        wl.discard(symbol)
        await update.message.reply_text(f"🗑 *{symbol}* removed from watchlist.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"⚠️ *{symbol}* not in your watchlist.", parse_mode="Markdown")

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *Bot Guide*\n\n"
        "*Commands:*\n"
        "`/scan` — Scan momentum picks right now\n"
        "`/top` — Best 5 picks across all segments\n"
        "`/watchlist` — Analyse your saved stocks\n"
        "`/add RELIANCE` — Add to watchlist\n"
        "`/remove RELIANCE` — Remove from watchlist\n"
        "`/status` — Live Nifty, Sensex, VIX, USD/INR\n\n"
        "*Scheduled Alerts (Auto-sent daily):*\n"
        "☀️ 8:45 AM — Pre-market picks\n"
        "🕛 12:30 PM — Midday update\n"
        "🌆 3:25 PM — End-of-day summary\n"
        "🌙 8:00 PM — After-hours global cues\n\n"
        "*How to read signals:*\n"
        "🟢 STRONG BUY — High conviction\n"
        "🟡 BUY — Moderate signal\n"
        "👀 WATCH — Wait for confirmation\n"
        "🔴 SELL/STRONG SELL — Exit signal\n\n"
        "*Indicators used:*\n"
        "RSI · MACD · EMA 9/21/50/200 · Bollinger Bands · Volume · ATR\n\n"
        "⚠️ _Not SEBI-registered. Educational use only. Always use stop losses._"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ─── Callback Query Handler ───────────────────────────────────────────────────

async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "scan":
        await cmd_scan(update, ctx)
    elif q.data == "status":
        await cmd_status(update, ctx)
    elif q.data == "watchlist":
        class FakeUpdate:
            message = q.message
            effective_chat = update.effective_chat
        await cmd_watchlist(FakeUpdate(), ctx)
    elif q.data == "help":
        class FakeUpdate:
            message = q.message
        await cmd_help(FakeUpdate(), ctx)


# ─── Scheduled Jobs ───────────────────────────────────────────────────────────

async def send_scheduled(app, label: str, limit: int = 3):
    if not CHAT_ID:
        logger.warning("CHAT_ID not set, skipping scheduled alert.")
        return
    try:
        overview = analyzer.get_market_overview()
        picks = analyzer.scan_top_picks(limit=limit)
        now_str = ist_now().strftime("%d %b %Y, %I:%M %p IST")
        text = f"⏰ *{label}*  —  {now_str}\n\n"
        text += format_market_overview(overview) + "\n\n" + "─" * 35 + "\n\n"
        if picks:
            text += f"🎯 *Picks for this session:*\n\n"
            for i, p in enumerate(picks, 1):
                text += format_pick(p, i) + "\n\n" + "─" * 35 + "\n\n"
        else:
            text += "⚠️ No strong signals at this time. Wait for better setups.\n\n"
        text += "⚠️ _Educational only. Apply strict stop losses._"
        await app.bot.send_message(chat_id=CHAT_ID, text=text, parse_mode="Markdown")
        logger.info(f"Sent scheduled alert: {label}")
    except Exception as ex:
        logger.exception(f"Scheduled alert failed: {ex}")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start",     cmd_start))
    app.add_handler(CommandHandler("scan",      cmd_scan))
    app.add_handler(CommandHandler("top",       cmd_top))
    app.add_handler(CommandHandler("watchlist", cmd_watchlist))
    app.add_handler(CommandHandler("add",       cmd_add))
    app.add_handler(CommandHandler("remove",    cmd_remove))
    app.add_handler(CommandHandler("status",    cmd_status))
    app.add_handler(CommandHandler("help",      cmd_help))
    app.add_handler(CallbackQueryHandler(handle_callback))

    scheduler = AsyncIOScheduler(timezone=IST)
    # Pre-market: 8:45 AM weekdays
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "☀️ Pre-Market Picks", 5)),
                      "cron", day_of_week="mon-fri", hour=8, minute=45)
    # Midday: 12:30 PM weekdays
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🕛 Midday Update", 3)),
                      "cron", day_of_week="mon-fri", hour=12, minute=30)
    # End of day: 3:25 PM weekdays
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🌆 End-of-Day Summary", 5)),
                      "cron", day_of_week="mon-fri", hour=15, minute=25)
    # After hours: 8:00 PM daily (global cues)
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🌙 After-Hours & Global Cues", 3)),
                      "cron", hour=20, minute=0)

    scheduler.start()
    logger.info("✅ Bot started. Scheduler running.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
