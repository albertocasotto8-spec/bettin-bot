import os
import json
import logging
import asyncio
from datetime import datetime, date
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)

import scraper

# ── Eplay24 link builder ──────────────────────────────────────────────────────
EPLAY24_WC_URL = (
    "https://eplay24.it/scommesse/prematch/calcio/1/palinsesto"
    "/calcio-mondiali-mondiale-2026/-965/false"
)
EPLAY24_LIVE_URL = "https://eplay24.it/scommesse/live"

def eplay24_link(match: str = "", live: bool = False) -> str:
    """
    Restituisce il link più diretto possibile su Eplay24.
    - Se live=True → pagina live
    - Altrimenti → palinsesto Mondiali 2026
    I link a singola partita richiederebbero l'ID interno di Eplay24
    (non pubblicamente stabile), quindi il link porta alla sezione torneo
    dove la partita è già filtrata.
    """
    if live:
        return EPLAY24_LIVE_URL
    return EPLAY24_WC_URL

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────
TOKEN        = os.environ["TELEGRAM_TOKEN"]
CHAT_ID      = os.environ.get("CHAT_ID", "")   # owner chat id (optional lock)
DATA_FILE    = Path("data.json")

# ── ConversationHandler states ────────────────────────────────────────────────
WAIT_STAKE, WAIT_RESULT, WAIT_ODDS = range(3)

# ── Persistence helpers ───────────────────────────────────────────────────────
def load_data() -> dict:
    if DATA_FILE.exists():
        with open(DATA_FILE) as f:
            return json.load(f)
    return {"budget": 100.0, "bets": []}

def save_data(d: dict):
    with open(DATA_FILE, "w") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)

# ── Keyboards ─────────────────────────────────────────────────────────────────
def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔍 Cerca segnali oggi",   callback_data="signals")],
        [InlineKeyboardButton("➕ Aggiungi scommessa",   callback_data="add_bet"),
         InlineKeyboardButton("📊 Statistiche",          callback_data="stats")],
        [InlineKeyboardButton("📋 Ultime scommesse",     callback_data="history"),
         InlineKeyboardButton("💰 Budget",               callback_data="budget")],
    ])

# ── /start ────────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    d = load_data()
    await update.message.reply_text(
        f"👋 *Ciao! Sono il tuo bot segnali Mondiali 2026* ⚽\n\n"
        f"💰 Budget attuale: *€{d['budget']:.2f}*\n\n"
        f"Cosa vuoi fare?",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

# ── /segnali — cerca partite oggi ─────────────────────────────────────────────
async def cmd_signals(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    await msg.reply_text("🔍 Cerco segnali per oggi...")

    try:
        signals = await asyncio.get_event_loop().run_in_executor(
            None, scraper.get_signals
        )
    except Exception as e:
        await msg.reply_text(f"❌ Errore nel recupero segnali: {e}")
        return

    if not signals:
        await msg.reply_text(
            "😕 Nessun segnale trovato per oggi.\nRiprova più tardi o aggiungi una scommessa manualmente.",
            reply_markup=main_keyboard()
        )
        return

    d = load_data()
    budget = d["budget"]

    for i, s in enumerate(signals, 1):
        stake = round(budget * s.get("stake_pct", 0.15), 2)
        link  = eplay24_link(s["match"])
        text  = (
            f"📡 *SEGNALE #{i} — Mondiali 2026*\n\n"
            f"⚽ *{s['match']}*\n"
            f"🕐 {s['time']} | {s['tournament']}\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📌 Selezione: `{s['pick']}`\n"
            f"📈 Quota: *{s['odds']}*\n"
            f"💵 Puntata consigliata: *€{stake}*\n"
            f"💡 _{s.get('reason','')}_\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"💰 Budget: *€{budget:.2f}*"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎰 Vai su Eplay24", url=link)],
            [InlineKeyboardButton("✅ Registra questa scommessa", callback_data=f"quickbet_{i-1}")],
        ])
        await msg.reply_text(text, parse_mode="Markdown", reply_markup=kb)

    await msg.reply_text("📋 Menu principale:", reply_markup=main_keyboard())

    # Salva segnali in ctx per quickbet
    ctx.user_data["last_signals"] = signals
    ctx.user_data["last_budget"]  = budget

# ── /aggiungi — registra una scommessa ───────────────────────────────────────
async def cmd_add_bet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    await msg.reply_text(
        "➕ *Nuova scommessa*\n\n"
        "Scrivi la scommessa nel formato:\n"
        "`PARTITA | SELEZIONE | QUOTA | PUNTATA`\n\n"
        "Esempio:\n"
        "`Germania-Curacao | Over 3.5 | 1.80 | 3.00`\n\n"
        "Oppure scrivi /annulla per uscire.",
        parse_mode="Markdown"
    )
    return WAIT_STAKE

async def receive_bet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text.lower() == "/annulla":
        await update.message.reply_text("❌ Annullato.", reply_markup=main_keyboard())
        return ConversationHandler.END

    parts = [p.strip() for p in text.split("|")]
    if len(parts) != 4:
        await update.message.reply_text(
            "⚠️ Formato non valido. Usa:\n`PARTITA | SELEZIONE | QUOTA | PUNTATA`",
            parse_mode="Markdown"
        )
        return WAIT_STAKE

    try:
        match, pick, odds, stake = parts
        odds  = float(odds.replace(",", "."))
        stake = float(stake.replace(",", "."))
    except ValueError:
        await update.message.reply_text("⚠️ Quota e puntata devono essere numeri.")
        return WAIT_STAKE

    d = load_data()
    if stake > d["budget"]:
        await update.message.reply_text(
            f"⚠️ Puntata (€{stake}) superiore al budget disponibile (€{d['budget']:.2f})!"
        )
        return WAIT_STAKE

    bet = {
        "id":         len(d["bets"]) + 1,
        "date":       str(date.today()),
        "match":      match,
        "pick":       pick,
        "odds":       odds,
        "stake":      stake,
        "status":     "pending",
        "profit":     0.0
    }
    d["bets"].append(bet)
    d["budget"] = round(d["budget"] - stake, 2)
    save_data(d)

    win = round(stake * odds, 2)
    ctx.user_data["last_bet_id"] = bet["id"]

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Vinta",   callback_data=f"result_win_{bet['id']}"),
         InlineKeyboardButton("❌ Persa",   callback_data=f"result_lose_{bet['id']}"),
         InlineKeyboardButton("⏳ In corso", callback_data=f"result_pending_{bet['id']}")],
    ])

    await update.message.reply_text(
        f"✅ *Scommessa registrata!*\n\n"
        f"⚽ {match}\n"
        f"📌 {pick} @ *{odds}*\n"
        f"💵 Puntata: €{stake} | Potenziale vincita: €{win}\n"
        f"💰 Budget rimasto: *€{d['budget']:.2f}*\n\n"
        f"Inserisci il risultato quando conosci l'esito:",
        parse_mode="Markdown",
        reply_markup=kb
    )
    return ConversationHandler.END

# ── Callback: risultato scommessa ─────────────────────────────────────────────
async def cb_result(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, result, bet_id = query.data.split("_", 2)
    bet_id = int(bet_id)

    d = load_data()
    bet = next((b for b in d["bets"] if b["id"] == bet_id), None)
    if not bet:
        await query.edit_message_text("❌ Scommessa non trovata.")
        return

    if result == "win":
        profit         = round(bet["stake"] * bet["odds"] - bet["stake"], 2)
        bet["status"]  = "won"
        bet["profit"]  = profit
        d["budget"]    = round(d["budget"] + bet["stake"] * bet["odds"], 2)
        emoji, msg     = "🎉", f"Vincita: +€{profit}"
    elif result == "lose":
        bet["status"]  = "lost"
        bet["profit"]  = -bet["stake"]
        emoji, msg     = "😞", f"Persa: -€{bet['stake']}"
    else:
        bet["status"]  = "pending"
        emoji, msg     = "⏳", "Ancora in corso"

    save_data(d)
    await query.edit_message_text(
        f"{emoji} *Risultato aggiornato*\n\n"
        f"⚽ {bet['match']} — {bet['pick']}\n"
        f"{msg}\n"
        f"💰 Budget: *€{d['budget']:.2f}*",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

# ── /statistiche ──────────────────────────────────────────────────────────────
async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    d = load_data()
    bets = d["bets"]

    won   = [b for b in bets if b["status"] == "won"]
    lost  = [b for b in bets if b["status"] == "lost"]
    pend  = [b for b in bets if b["status"] == "pending"]

    total_profit = sum(b["profit"] for b in bets)
    total_staked = sum(b["stake"] for b in bets if b["status"] != "pending")
    roi = (total_profit / total_staked * 100) if total_staked > 0 else 0
    wr  = (len(won) / (len(won) + len(lost)) * 100) if (won or lost) else 0

    text = (
        f"📊 *LE TUE STATISTICHE*\n\n"
        f"💰 Budget attuale: *€{d['budget']:.2f}*\n"
        f"📈 Profitto totale: *{'+'if total_profit>=0 else ''}€{total_profit:.2f}*\n"
        f"📉 ROI: *{roi:.1f}%*\n\n"
        f"✅ Vinte:      *{len(won)}*\n"
        f"❌ Perse:      *{len(lost)}*\n"
        f"⏳ In corso:  *{len(pend)}*\n"
        f"🎯 Win rate:  *{wr:.1f}%*\n"
        f"📦 Totale:    *{len(bets)}*\n"
    )

    await msg.reply_text(text, parse_mode="Markdown", reply_markup=main_keyboard())

# ── /storico ─────────────────────────────────────────────────────────────────
async def cmd_history(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    d = load_data()
    bets = d["bets"][-10:][::-1]  # ultime 10

    if not bets:
        await msg.reply_text("📋 Nessuna scommessa registrata.", reply_markup=main_keyboard())
        return

    text = "📋 *ULTIME SCOMMESSE*\n\n"
    icons = {"won": "✅", "lost": "❌", "pending": "⏳"}
    for b in bets:
        icon   = icons.get(b["status"], "❓")
        profit = f"+€{b['profit']:.2f}" if b["profit"] >= 0 else f"-€{abs(b['profit']):.2f}"
        text  += (
            f"{icon} *{b['match']}*\n"
            f"   {b['pick']} @ {b['odds']} | €{b['stake']} "
            f"{'| ' + profit if b['status'] != 'pending' else '| in corso'}\n"
            f"   📅 {b['date']}\n\n"
        )

    await msg.reply_text(text, parse_mode="Markdown", reply_markup=main_keyboard())

# ── /budget — imposta budget ──────────────────────────────────────────────────
async def cmd_budget(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    d   = load_data()
    await msg.reply_text(
        f"💰 Budget attuale: *€{d['budget']:.2f}*\n\n"
        f"Per cambiare il budget scrivi:\n`/setbudget 50`",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def cmd_set_budget(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        amount = float(ctx.args[0].replace(",", "."))
        if amount <= 0:
            raise ValueError
    except (IndexError, ValueError):
        await update.message.reply_text("⚠️ Uso: /setbudget 50")
        return

    d = load_data()
    d["budget"] = round(amount, 2)
    save_data(d)
    await update.message.reply_text(
        f"✅ Budget impostato a *€{amount:.2f}*",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

# ── Callback: quickbet da segnale ────────────────────────────────────────────
async def cb_quickbet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    idx      = int(query.data.split("_")[1])
    signals  = ctx.user_data.get("last_signals", [])
    if idx >= len(signals):
        await query.edit_message_text("⚠️ Segnale non più disponibile. Ricarica i segnali.")
        return

    s      = signals[idx]
    d      = load_data()
    stake  = round(d["budget"] * s.get("stake_pct", 0.15), 2)

    if stake > d["budget"]:
        await query.edit_message_text(
            f"⚠️ Budget insufficiente (€{d['budget']:.2f}) per questa puntata (€{stake})."
        )
        return

    bet = {
        "id":     len(d["bets"]) + 1,
        "date":   str(date.today()),
        "match":  s["match"],
        "pick":   s["pick"],
        "odds":   s["odds"],
        "stake":  stake,
        "status": "pending",
        "profit": 0.0,
    }
    d["bets"].append(bet)
    d["budget"] = round(d["budget"] - stake, 2)
    save_data(d)

    win = round(stake * s["odds"], 2)
    kb  = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Vinta",    callback_data=f"result_win_{bet['id']}"),
         InlineKeyboardButton("❌ Persa",    callback_data=f"result_lose_{bet['id']}"),
         InlineKeyboardButton("⏳ In corso", callback_data=f"result_pending_{bet['id']}")],
        [InlineKeyboardButton("🎰 Vai su Eplay24", url=eplay24_link(s["match"]))],
    ])
    await query.edit_message_text(
        f"✅ *Scommessa registrata!*\n\n"
        f"⚽ {s['match']}\n"
        f"📌 {s['pick']} @ *{s['odds']}*\n"
        f"💵 Puntata: €{stake} | Potenziale: €{win}\n"
        f"💰 Budget rimasto: *€{d['budget']:.2f}*\n\n"
        f"Aggiorna il risultato quando la partita finisce:",
        parse_mode="Markdown",
        reply_markup=kb,
    )

# ── Callback router ───────────────────────────────────────────────────────────
async def cb_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "signals":
        await cmd_signals(update, ctx)
    elif data == "add_bet":
        await cmd_add_bet(update, ctx)
    elif data == "stats":
        await cmd_stats(update, ctx)
    elif data == "history":
        await cmd_history(update, ctx)
    elif data == "budget":
        await cmd_budget(update, ctx)
    elif data.startswith("quickbet_"):
        await cb_quickbet(update, ctx)
    elif data.startswith("result_"):
        await cb_result(update, ctx)

# ── Job: segnali automatici ogni mattina alle 9 ───────────────────────────────
async def daily_signals(ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = ctx.job.data
    try:
        signals = await asyncio.get_event_loop().run_in_executor(
            None, scraper.get_signals
        )
    except Exception as e:
        await ctx.bot.send_message(chat_id, f"⚠️ Errore segnali: {e}")
        return

    if not signals:
        return

    d      = load_data()
    budget = d["budget"]
    for i, s in enumerate(signals, 1):
        stake = round(budget * s.get("stake_pct", 0.15), 2)
        link  = eplay24_link(s["match"])
        text  = (
            f"🌅 *SEGNALE #{i} — Mondiali 2026*\n\n"
            f"⚽ *{s['match']}*\n"
            f"🕐 {s['time']} | {s['tournament']}\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📌 Selezione: `{s['pick']}`\n"
            f"📈 Quota: *{s['odds']}*\n"
            f"💵 Puntata consigliata: *€{stake}*\n"
            f"💡 _{s.get('reason','')}_\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"💰 Budget: *€{budget:.2f}*"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎰 Vai su Eplay24", url=link)],
        ])
        await ctx.bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=kb)

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(TOKEN).build()

    # ConversationHandler per aggiunta scommessa manuale
    conv = ConversationHandler(
        entry_points=[
            CommandHandler("aggiungi", cmd_add_bet),
        ],
        states={
            WAIT_STAKE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_bet)],
        },
        fallbacks=[CommandHandler("annulla", lambda u, c: ConversationHandler.END)],
    )

    app.add_handler(CommandHandler("start",     cmd_start))
    app.add_handler(CommandHandler("segnali",   cmd_signals))
    app.add_handler(CommandHandler("stats",     cmd_stats))
    app.add_handler(CommandHandler("storico",   cmd_history))
    app.add_handler(CommandHandler("budget",    cmd_budget))
    app.add_handler(CommandHandler("setbudget", cmd_set_budget))
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(cb_router))

    # Segnali automatici ogni giorno alle 9:00
    owner_chat = CHAT_ID or None
    if owner_chat:
        app.job_queue.run_daily(
            daily_signals,
            time=datetime.strptime("09:00", "%H:%M").time(),
            data=int(owner_chat)
        )

    logger.info("🤖 Bot avviato!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
