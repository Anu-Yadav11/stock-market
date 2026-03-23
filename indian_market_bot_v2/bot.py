"""
Indian Market Analysis Telegram Bot — v2 (fixed yfinance fetching)
"""

import logging
import asyncio
from datetime import datetime
import pytz
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import TELEGRAM_BOT_TOKEN, CHAT_ID
from analyzer import MarketAnalyzer

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")
analyzer = MarketAnalyzer()
user_watchlists = {}


def ist_now():
    return datetime.now(IST)

def is_market_open():
    now = ist_now()
    if now.weekday() >= 5:
        return False
    o = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    c = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return o <= now <= c

def market_status_line():
    now = ist_now()
    if is_market_open():
        return "🟢 Market is OPEN"
    elif now.weekday() >= 5:
        return "🔴 Market CLOSED (Weekend — showing last close)"
    else:
        return "🔴 Market CLOSED (showing last close)"

def signal_emoji(signal):
    return {"STRONG BUY": "🟢", "BUY": "🟡", "WATCH": "👀",
            "SELL": "🔴", "STRONG SELL": "🔴"}.get(signal, "⚪")

def format_pick(pick, index=None):
    e = signal_emoji(pick["signal"])
    prefix = f"*{index}.* " if index else ""
    pnl_pct = round(((pick["target"] - pick["entry"]) / pick["entry"]) * 100, 2)
    sl_pct  = round(((pick["entry"] - pick["stop_loss"]) / pick["entry"]) * 100, 2)
    return "\n".join([
        f"{prefix}{e} *{pick['symbol']}* — {pick['name']}",
        f"📂 {pick['sector']} | ⏱ {pick['timeframe']}",
        f"",
        f"💰 *LTP:*       ₹{pick['current_price']:,.2f}",
        f"📥 *Entry:*     ₹{pick['entry']:,.2f}",
        f"🎯 *Target:*    ₹{pick['target']:,.2f}  _(+{pnl_pct}%)_",
        f"🛑 *Stop Loss:* ₹{pick['stop_loss']:,.2f}  _(-{sl_pct}%)_",
        f"⚖️ *Risk:Reward:* {pick['risk_reward']}",
        f"📊 *Confidence:* {'█' * pick['confidence']}{'░' * (10 - pick['confidence'])} {pick['confidence']}/10",
        f"",
        f"📈 RSI: {pick['rsi']} | MACD: {pick['macd_signal']} | {pick['trend']}",
        f"🔊 Volume: {pick['volume_signal']}",
        f"",
        f"💡 {pick['reasoning']}",
    ])

def format_overview(ov):
    te = "🟢" if "Bull" in ov["trend"] else ("🔴" if "Bear" in ov["trend"] else "🟡")
    return "\n".join([
        f"🇮🇳 *Indian Market Overview*",
        f"_{ist_now().strftime('%d %b %Y, %I:%M %p IST')}_",
        f"{market_status_line()}",
        f"",
        f"📊 *Nifty 50:*   ₹{ov['nifty']:,.2f}  {ov['nifty_change']}",
        f"📊 *Sensex:*     ₹{ov['sensex']:,.2f}  {ov['sensex_change']}",
        f"📊 *Bank Nifty:* ₹{ov['bank_nifty']:,.2f}  {ov['bank_nifty_change']}",
        f"😨 *India VIX:*  {ov['vix']:.2f}  {ov['vix_signal']}",
        f"💹 *USD/INR:*    ₹{ov['usdinr']:.2f}",
        f"{te} *Market Mood:* {ov['trend']}",
    ])

# ─── Commands ─────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "🤖 *Indian Market Analysis Bot* — Active 24×7\n\n"
        "I scan NSE/BSE stocks using *real-time data* and give you:\n"
        "✅ Buy/Sell signals with Entry, Target & Stop Loss\n"
        "✅ RSI, MACD, EMA, Volume analysis\n"
        "✅ Auto alerts: Pre-market, Midday, EOD, After-hours\n\n"
        "*Commands:*\n"
        "/scan — Momentum picks NOW\n"
        "/top — Best 5 picks (all segments)\n"
        "/status — Live Nifty, Sensex, VIX\n"
        "/watchlist — Your saved stocks\n"
        "/add SYMBOL — Add to watchlist\n"
        "/remove SYMBOL — Remove from watchlist\n"
        "/help — Full guide\n\n"
        "⚠️ _Educational use only. Not SEBI-registered advice._"
    )
    kb = [
        [InlineKeyboardButton("📊 Scan Now", callback_data="scan"),
         InlineKeyboardButton("📈 Market Status", callback_data="status")],
        [InlineKeyboardButton("⭐ My Watchlist", callback_data="watchlist"),
         InlineKeyboardButton("❓ Help", callback_data="help")],
    ]
    await update.message.reply_text(msg, parse_mode="Markdown",
                                    reply_markup=InlineKeyboardMarkup(kb))

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    m = update.message or update.callback_query.message
    msg = await m.reply_text("⏳ Fetching live market data...")
    try:
        ov = analyzer.get_market_overview()
        text = format_overview(ov)
        if ov["nifty"] == 0:
            text += "\n\n⚠️ _Some data unavailable — Yahoo Finance may be rate-limiting. Try again in a minute._"
        kb = [[InlineKeyboardButton("🔄 Refresh", callback_data="status"),
               InlineKeyboardButton("📊 Scan Picks", callback_data="scan")]]
        await msg.edit_text(text, parse_mode="Markdown",
                            reply_markup=InlineKeyboardMarkup(kb))
    except Exception as ex:
        await msg.edit_text(f"❌ Error: {ex}")

async def cmd_scan(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    m = update.message or update.callback_query.message
    msg = await m.reply_text("🔍 Scanning momentum stocks... this takes 30-60 seconds.")
    try:
        ov  = analyzer.get_market_overview()
        picks = analyzer.scan_momentum_picks(limit=3)
        text = format_overview(ov) + "\n\n" + "─" * 30 + "\n\n"
        if picks:
            text += f"🎯 *Top {len(picks)} Momentum Picks*\n\n"
            for i, p in enumerate(picks, 1):
                text += format_pick(p, i) + "\n\n" + "─" * 30 + "\n\n"
        else:
            text += (
                "⚠️ *No strong BUY/WATCH signals right now.*\n\n"
                "This is normal — it means the market is in a weak or mixed phase. "
                "Better to stay in cash than force a bad trade.\n\n"
                "Try `/scan` again after 30 minutes."
            )
        text += "\n⚠️ _Educational only. Use strict stop losses._"
        kb = [[InlineKeyboardButton("🔄 Re-scan", callback_data="scan"),
               InlineKeyboardButton("📈 Status", callback_data="status")]]
        await msg.edit_text(text, parse_mode="Markdown",
                            reply_markup=InlineKeyboardMarkup(kb))
    except Exception as ex:
        logger.exception(ex)
        await msg.edit_text(f"❌ Scan error: {ex}\n\nTry again in a minute.")

async def cmd_top(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("🔍 Scanning all segments... this takes 1-2 minutes.")
    try:
        ov    = analyzer.get_market_overview()
        picks = analyzer.scan_top_picks(limit=5)
        text  = format_overview(ov) + "\n\n" + "─" * 30 + "\n\n"
        if picks:
            text += f"🏆 *Top {len(picks)} Picks — All Segments*\n\n"
            for i, p in enumerate(picks, 1):
                text += format_pick(p, i) + "\n\n" + "─" * 30 + "\n\n"
        else:
            text += "⚠️ No strong signals found. Market may be in consolidation. Try again later."
        text += "\n⚠️ _Educational only. Use strict stop losses._"
        await msg.edit_text(text, parse_mode="Markdown")
    except Exception as ex:
        await msg.edit_text(f"❌ Error: {ex}")

async def cmd_watchlist(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    wl = user_watchlists.get(chat_id, set())
    if not wl:
        await update.message.reply_text(
            "⭐ Watchlist is empty.\nAdd stocks with `/add SYMBOL`\nExample: `/add RELIANCE`",
            parse_mode="Markdown")
        return
    msg = await update.message.reply_text("⏳ Analysing your watchlist...")
    picks = []
    for sym in wl:
        try:
            p = analyzer.analyze_single(sym)
            if p:
                picks.append(p)
        except Exception:
            pass
    if not picks:
        await msg.edit_text("⚠️ Could not fetch data. Try again.")
        return
    text = f"⭐ *Watchlist Analysis*\n_{ist_now().strftime('%d %b %Y, %I:%M %p IST')}_\n\n"
    for p in picks:
        text += format_pick(p) + "\n\n" + "─" * 30 + "\n\n"
    await msg.edit_text(text, parse_mode="Markdown")

async def cmd_add(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if not ctx.args:
        await update.message.reply_text("Usage: `/add SYMBOL`\nExample: `/add RELIANCE`", parse_mode="Markdown")
        return
    symbol = ctx.args[0].upper().strip()
    price, _ = analyzer.get_current_price(symbol + ".NS")
    if not price:
        await update.message.reply_text(
            f"❌ Could not find *{symbol}* on NSE.\nCheck the symbol and try again.", parse_mode="Markdown")
        return
    user_watchlists.setdefault(chat_id, set()).add(symbol)
    wl = user_watchlists[chat_id]
    await update.message.reply_text(
        f"✅ *{symbol}* added! Current price: ₹{price:,.2f}\n"
        f"📋 Watchlist: {', '.join(sorted(wl))}", parse_mode="Markdown")

async def cmd_remove(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if not ctx.args:
        await update.message.reply_text("Usage: `/remove SYMBOL`", parse_mode="Markdown")
        return
    symbol = ctx.args[0].upper().strip()
    wl = user_watchlists.get(chat_id, set())
    if symbol in wl:
        wl.discard(symbol)
        await update.message.reply_text(f"🗑 *{symbol}* removed.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"⚠️ *{symbol}* not in watchlist.", parse_mode="Markdown")

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *Bot Guide*\n\n"
        "*Commands:*\n"
        "`/scan` — Momentum picks (30-60 sec)\n"
        "`/top` — All segments best picks (1-2 min)\n"
        "`/status` — Live indices & mood\n"
        "`/watchlist` — Analyse saved stocks\n"
        "`/add SYMBOL` — Add to watchlist\n"
        "`/remove SYMBOL` — Remove from watchlist\n\n"
        "*Auto alerts daily (IST):*\n"
        "☀️ 8:45 AM — Pre-market\n"
        "🕛 12:30 PM — Midday update\n"
        "🌆 3:25 PM — End of day\n"
        "🌙 8:00 PM — After hours & global cues\n\n"
        "*Signal guide:*\n"
        "🟢 STRONG BUY · 🟡 BUY · 👀 WATCH · 🔴 SELL\n\n"
        "*Indicators:* RSI · MACD · EMA 9/21/50/200 · Bollinger Bands · ATR · Volume\n\n"
        "⚠️ _Not SEBI advice. Always use stop losses._"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data == "scan":     await cmd_scan(update, ctx)
    elif data == "status": await cmd_status(update, ctx)
    elif data == "help":
        class FU:
            message = q.message
        await cmd_help(FU(), ctx)
    elif data == "watchlist":
        class FU:
            message = q.message
            effective_chat = update.effective_chat
        await cmd_watchlist(FU(), ctx)

async def send_scheduled(app, label, limit=3):
    if not CHAT_ID:
        return
    try:
        ov    = analyzer.get_market_overview()
        picks = analyzer.scan_top_picks(limit=limit)
        text  = f"⏰ *{label}*  —  {ist_now().strftime('%d %b %Y, %I:%M %p IST')}\n\n"
        text += format_overview(ov) + "\n\n" + "─" * 30 + "\n\n"
        if picks:
            for i, p in enumerate(picks, 1):
                text += format_pick(p, i) + "\n\n" + "─" * 30 + "\n\n"
        else:
            text += "⚠️ No strong signals at this time. Better to wait for a clean setup.\n\n"
        text += "⚠️ _Educational only. Apply strict stop losses._"
        await app.bot.send_message(chat_id=CHAT_ID, text=text, parse_mode="Markdown")
    except Exception as ex:
        logger.exception(f"Scheduled alert failed: {ex}")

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
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "☀️ Pre-Market Picks", 5)),
                      "cron", day_of_week="mon-fri", hour=8, minute=45)
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🕛 Midday Update", 3)),
                      "cron", day_of_week="mon-fri", hour=12, minute=30)
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🌆 End-of-Day Summary", 5)),
                      "cron", day_of_week="mon-fri", hour=15, minute=25)
    scheduler.add_job(lambda: asyncio.ensure_future(send_scheduled(app, "🌙 After-Hours Cues", 3)),
                      "cron", hour=20, minute=0)
    scheduler.start()
    logger.info("✅ Bot v2 started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
