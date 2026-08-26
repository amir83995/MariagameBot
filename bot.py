import os
import random
import asyncio
from flask import Flask, request
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

TOKEN = os.environ["BOT_TOKEN"]
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "maria-game-secret")
PORT = int(os.environ.get("PORT", "10000"))

app_flask = Flask(__name__)
tg_app = Application.builder().token(TOKEN).updater(None).build()

# Games are stored in memory. This is enough for a small two-person game.
games = {}

def game_for(chat_id):
    return games.setdefault(chat_id, {
        "players": {},          # telegram_user_id -> "یاسمن"/"امیرحسین"
        "turn": None,            # whose name is next
        "last_choice": {},       # name -> "جرئت"/"حقیقت"
        "waiting_for_text": None,# {"kind": ..., "target": ..., "author": ...}
        "started": False
    })

def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎡 چرخاندن گردونه", callback_data="spin")],
        [InlineKeyboardButton("👤 انتخاب نام من", callback_data="claim_menu")],
        [InlineKeyboardButton("🔄 شروع بازی از اول", callback_data="reset")]
    ])

def claim_keyboard(game):
    used = set(game["players"].values())
    rows=[]
    if "یاسمن" not in used:
        rows.append([InlineKeyboardButton("🌸 من یاسمن هستم", callback_data="claim:y")])
    if "امیرحسین" not in used:
        rows.append([InlineKeyboardButton("⭐ من امیرحسین هستم", callback_data="claim:a")])
    return InlineKeyboardMarkup(rows)

def choice_keyboard(name, game):
    last = game["last_choice"].get(name)
    buttons=[]
    if last != "جرئت":
        buttons.append(InlineKeyboardButton("🔥 جرئت", callback_data=f"choice:{name}:جرئت"))
    if last != "حقیقت":
        buttons.append(InlineKeyboardButton("🧠 حقیقت", callback_data=f"choice:{name}:حقیقت"))
    return InlineKeyboardMarkup([buttons])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id=update.effective_chat.id
    game=game_for(chat_id)
    await update.message.reply_text(
        "🎮 به بازی جرئت یا حقیقت خوش اومدین!\n\n"
        "اول هر نفر اسم خودش رو مشخص کنه. بازی رو داخل یک گروه دو نفره انجام بدین "
        "تا هر دو نفر یک چت مشترک داشته باشین.",
        reply_markup=claim_keyboard(game)
    )

async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id=update.effective_chat.id
    games[chat_id] = {
        "players": {}, "turn": None, "last_choice": {},
        "waiting_for_text": None, "started": False
    }
    await update.message.reply_text("🔄 بازی از اول شروع شد.", reply_markup=claim_keyboard(games[chat_id]))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    await q.answer()
    chat_id=q.message.chat.id
    game=game_for(chat_id)
    uid=q.from_user.id
    data=q.data

    if data=="reset":
        games[chat_id] = {"players": {}, "turn": None, "last_choice": {},
                          "waiting_for_text": None, "started": False}
        await q.edit_message_text("🔄 بازی از اول شروع شد.", reply_markup=claim_keyboard(games[chat_id]))
        return

    if data=="claim_menu":
        await q.edit_message_text("یکی از این دو اسم را برای خودت انتخاب کن:",
                                  reply_markup=claim_keyboard(game))
        return

    if data.startswith("claim:"):
        name = "یاسمن" if data=="claim:y" else "امیرحسین"
        if uid in game["players"]:
            await q.answer("تو قبلاً یک اسم انتخاب کردی.", show_alert=True)
            return
        if name in game["players"].values():
            await q.answer("این اسم قبلاً انتخاب شده.", show_alert=True)
            return
        game["players"][uid]=name
        names=list(game["players"].values())
        if len(names)<2:
            await q.edit_message_text(
                f"✅ {name} ثبت شد.\n\nحالا نفر دوم اسم خودش را انتخاب کند.",
                reply_markup=claim_keyboard(game))
        else:
            game["started"]=True
            await q.edit_message_text(
                "✅ هر دو بازیکن ثبت شدند!\n\n"
                "🎡 آماده‌اید؟ گردونه را بچرخانید.",
                reply_markup=main_keyboard())
        return

    if data=="spin":
        if len(game["players"])<2:
            await q.answer("اول باید هر دو نفر اسم خودشان را انتخاب کنند.", show_alert=True)
            return
        if game["waiting_for_text"]:
            await q.answer("اول چالش فعلی را کامل کنید.", show_alert=True)
            return

        names=["یاسمن","امیرحسین"]
        # Visual wheel-like animation by editing the same message.
        for i in range(8):
            shown=names[i%2]
            await q.edit_message_text(f"🎡 در حال چرخش...\n\n        ⭐ {shown} ⭐")
            await asyncio.sleep(0.18)
        winner=random.choice(names)
        game["turn"]=winner
        await q.edit_message_text(
            f"🎯 گردونه روی «{winner}» ایستاد!\n\n"
            f"نوبت {winner} است؛ یکی را انتخاب کن:",
            reply_markup=choice_keyboard(winner, game))
        return

    if data.startswith("choice:"):
        _, name, choice=data.split(":",2)
        if game.get("turn") != name:
            await q.answer("الان نوبت این بازیکن نیست.", show_alert=True)
            return
        # Check that the clicking user owns this name.
        if game["players"].get(uid) != name:
            await q.answer("فقط خودِ بازیکنی که اسمش انتخاب شده می‌تواند انتخاب کند.", show_alert=True)
            return
        game["last_choice"][name]=choice
        other = "امیرحسین" if name=="یاسمن" else "یاسمن"
        game["waiting_for_text"]={"kind":choice, "target":name, "author":other}
        await q.edit_message_text(
            f"✅ {name} «{choice}» را انتخاب کرد.\n\n"
            f"✍️ حالا نوبت {other} است.\n"
            f"{other} باید برای {name} یک {choice} بنویسد.\n\n"
            "پیامتان را همین‌جا بفرستید.")
        return

async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id=update.effective_chat.id
    game=game_for(chat_id)
    pending=game.get("waiting_for_text")
    if not pending:
        return
    uid=update.effective_user.id
    author_name=game["players"].get(uid)
    if author_name != pending["author"]:
        await update.message.reply_text(f"⏳ الان منتظریم {pending['author']} چالش را بنویسد.")
        return
    text=update.message.text.strip()
    if not text:
        return
    # Safe/appropriate guardrail for this small game.
    banned = ["مواد مخدر", "اسلحه", "قرص ناشناس", "خودآزاری"]
    if any(x in text.lower() for x in banned):
        await update.message.reply_text("این چالش مناسب بازی نیست؛ یک چالش بی‌خطر و سرگرم‌کننده بنویس.")
        return

    target=pending["target"]
    kind=pending["kind"]
    await update.message.reply_text(
        f"🎉 چالش ثبت شد!\n\n"
        f"👤 برای: {target}\n"
        f"{'🔥 جرئت' if kind=='جرئت' else '🧠 حقیقت'}:\n\n"
        f"{text}\n\n"
        "برای دور بعد، دوباره گردونه را بچرخانید.",
        reply_markup=main_keyboard())
    game["waiting_for_text"]=None
    game["turn"]=None

async def error_handler(update, context):
    print("ERROR:", context.error)

tg_app.add_handler(CommandHandler("start", start))
tg_app.add_handler(CommandHandler("reset", reset))
tg_app.add_handler(CallbackQueryHandler(button))
tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
tg_app.add_error_handler(error_handler)

@app_flask.get("/")
def health():
    return "Maria Game Bot is running."

@app_flask.post("/telegram")
def telegram_webhook():
    secret=request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if secret != WEBHOOK_SECRET:
        return "forbidden", 403
    update=Update.de_json(request.get_json(force=True), tg_app.bot)
    # Schedule processing on the bot's asyncio loop.
    future=asyncio.run_coroutine_threadsafe(tg_app.process_update(update), tg_app.loop)
    future.result(timeout=20)
    return "ok"

async def setup_bot():
    await tg_app.initialize()
    await tg_app.start()
    webhook_url=os.environ["WEBHOOK_URL"].rstrip("/") + "/telegram"
    await tg_app.bot.set_webhook(url=webhook_url, secret_token=WEBHOOK_SECRET)
    print("Webhook set:", webhook_url)

if __name__=="__main__":
    import threading
    loop=asyncio.new_event_loop()
    tg_app.loop=loop
    def runner():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(setup_bot())
        loop.run_forever()
    threading.Thread(target=runner, daemon=True).start()
    app_flask.run(host="0.0.0.0", port=PORT)
