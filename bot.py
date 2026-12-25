"""
Telegram Demo Record Generator with Owner Panel
Creates clearly labeled TEST records only. It does NOT create real game accounts.

Install:
  pip install -r requirements.txt

Environment:
  BOT_TOKEN=your_telegram_bot_token

Run:
  python bot.py
"""

import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ConversationHandler,
    MessageHandler, ContextTypes, filters,
)

OWNER_ID = 7360994054
MAX_LIMIT = 100
DEFAULT_LIMIT = 25
DATA_FILE = Path("bot_data.json")
OUT_DIR = Path("generated")
OUT_DIR.mkdir(exist_ok=True)

ASK_REGION, ASK_COUNT, ASK_PREFIX = range(3)


def load_data():
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    else:
        data = {}
    data.setdefault("admins", [])
    data.setdefault("enabled", True)
    data.setdefault("limit", DEFAULT_LIMIT)
    data.setdefault("total_batches", 0)
    data.setdefault("total_records", 0)
    data.setdefault("users", [])
    return data


def save_data(data):
    DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def is_admin(user_id, data=None):
    data = data or load_data()
    return user_id == OWNER_ID or user_id in data["admins"]


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🧪 Generate demo records", callback_data="generate")],
        [InlineKeyboardButton("ℹ️ Help", callback_data="help")],
    ])


def admin_menu(data):
    status = "ON" if data["enabled"] else "OFF"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Statistics", callback_data="adm_stats")],
        [InlineKeyboardButton(f"⚙️ Generation: {status}", callback_data="adm_toggle")],
        [InlineKeyboardButton("👥 Admin list", callback_data="adm_list")],
        [InlineKeyboardButton("📖 Admin commands", callback_data="adm_help")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = load_data()
    uid = update.effective_user.id
    if uid not in data["users"]:
        data["users"].append(uid)
        save_data(data)
    await update.message.reply_text(
        "Demo Record Generator\n\n"
        "This bot creates sample/test records only. It does not create or activate real game accounts.",
        reply_markup=main_menu(),
    )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = load_data()
    if not is_admin(update.effective_user.id, data):
        await update.message.reply_text("⛔ Owner/admin access only.")
        return
    await update.message.reply_text("🛠 Owner/Admin Panel", reply_markup=admin_menu(data))


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = load_data()
    if not is_admin(query.from_user.id, data):
        await query.message.reply_text("⛔ Owner/admin access only.")
        return

    if query.data == "adm_stats":
        await query.message.reply_text(
            "📊 Bot Statistics\n"
            f"Users: {len(data['users'])}\n"
            f"Completed batches: {data['total_batches']}\n"
            f"Demo records created: {data['total_records']}\n"
            f"Per-request limit: {data['limit']}\n"
            f"Generation: {'ON' if data['enabled'] else 'OFF'}"
        )
    elif query.data == "adm_toggle":
        data["enabled"] = not data["enabled"]
        save_data(data)
        await query.message.reply_text(
            f"Demo generation is now {'ON' if data['enabled'] else 'OFF'}.",
            reply_markup=admin_menu(data),
        )
    elif query.data == "adm_list":
        ids = [str(OWNER_ID)] + [str(x) for x in data["admins"]]
        await query.message.reply_text("Owner/admin IDs:\n" + "\n".join(ids))
    elif query.data == "adm_help":
        await query.message.reply_text(
            "Owner commands:\n"
            "/setlimit 50 — set max demo records per request (1–100)\n"
            "/addadmin 123456789 — add an admin (owner only)\n"
            "/removeadmin 123456789 — remove an admin (owner only)\n"
            "/broadcast Your message — send announcement to users (owner only)\n"
            "/admin — reopen this panel\n"
            "/cancel — cancel current generation"
        )


async def setlimit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Owner only.")
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /setlimit 50")
        return
    value = int(context.args[0])
    if not 1 <= value <= MAX_LIMIT:
        await update.message.reply_text(f"Limit must be between 1 and {MAX_LIMIT}.")
        return
    data = load_data()
    data["limit"] = value
    save_data(data)
    await update.message.reply_text(f"✅ Per-request limit set to {value}.")


async def addadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Owner only.")
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /addadmin 123456789")
        return
    uid = int(context.args[0])
    data = load_data()
    if uid == OWNER_ID:
        await update.message.reply_text("That user is already the owner.")
        return
    if uid not in data["admins"]:
        data["admins"].append(uid)
        save_data(data)
    await update.message.reply_text(f"✅ Admin added: {uid}")


async def removeadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Owner only.")
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /removeadmin 123456789")
        return
    uid = int(context.args[0])
    data = load_data()
    if uid in data["admins"]:
        data["admins"].remove(uid)
        save_data(data)
        await update.message.reply_text(f"✅ Admin removed: {uid}")
    else:
        await update.message.reply_text("That ID is not in the admin list.")


async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ Owner only.")
        return
    message = " ".join(context.args).strip()
    if not message:
        await update.message.reply_text("Usage: /broadcast Your announcement")
        return
    data = load_data()
    sent = 0
    failed = 0
    for uid in data["users"]:
        try:
            await context.bot.send_message(chat_id=uid, text=message)
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"Broadcast finished. Sent: {sent}; failed: {failed}.")


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "help":
        data = load_data()
        await query.message.reply_text(
            f"Choose a region, quantity and prefix. Maximum per request: {data['limit']}.\n"
            "The bot sends JSON and TXT demo files in this chat."
        )
        return ConversationHandler.END

    data = load_data()
    if not data["enabled"]:
        await query.message.reply_text("Demo generation is currently disabled by the owner.")
        return ConversationHandler.END

    await query.message.reply_text("Enter a region code (example: IND, BD, BR, US):")
    return ASK_REGION


async def get_region(update: Update, context: ContextTypes.DEFAULT_TYPE):
    region = update.message.text.strip().upper()
    if not region.isalnum() or not 2 <= len(region) <= 5:
        await update.message.reply_text("Enter a valid short region code, e.g. IND.")
        return ASK_REGION
    context.user_data["region"] = region
    data = load_data()
    await update.message.reply_text(f"Region: {region}\nHow many demo records? (1–{data['limit']})")
    return ASK_COUNT


async def get_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    raw = update.message.text.strip()
    data = load_data()
    if not raw.isdigit() or not 1 <= int(raw) <= data["limit"]:
        await update.message.reply_text(f"Enter a number from 1 to {data['limit']}.")
        return ASK_COUNT
    context.user_data["count"] = int(raw)
    await update.message.reply_text("Enter a name prefix (example: NIHAL):")
    return ASK_PREFIX


async def get_prefix(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prefix = update.message.text.strip()
    if not prefix or len(prefix) > 16 or not prefix.replace("_", "").isalnum():
        await update.message.reply_text("Use 1–16 letters, numbers or underscores.")
        return ASK_PREFIX

    data = load_data()
    if not data["enabled"]:
        await update.message.reply_text("Generation has been disabled by the owner.")
        return ConversationHandler.END

    region = context.user_data["region"]
    count = context.user_data["count"]
    prefix = prefix.upper()
    await update.message.reply_text("Preparing demo files…")

    records = []
    for index in range(1, count + 1):
        records.append({
            "name": f"{prefix}_{index:03d}",
            "demo_id": "TEST-" + secrets.token_hex(6).upper(),
            "region": region,
            "record_type": "DEMO_ONLY",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"demo_accounts_{stamp}.json"
    txt_path = OUT_DIR / f"demo_accounts_{stamp}.txt"

    json_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    txt_path.write_text(
        "\n".join(
            f'{r["name"]} | {r["demo_id"]} | {r["region"]} | DEMO ONLY'
            for r in records
        ) + "\n",
        encoding="utf-8",
    )

    data["total_batches"] += 1
    data["total_records"] += count
    save_data(data)

    await update.message.reply_text(
        f"Completed: {count} demo records\nRegion: {region}\nPrefix: {prefix}\nSending files:"
    )
    with json_path.open("rb") as f:
        await update.message.reply_document(f, filename="accounts.json")
    with txt_path.open("rb") as f:
        await update.message.reply_document(f, filename="accounts.txt")

    context.user_data.clear()
    await update.message.reply_text("Done. Use /start to create another demo batch.")
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Cancelled. Use /start to begin again.")
    return ConversationHandler.END


def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit('Missing BOT_TOKEN environment variable.')

    app = Application.builder().token(token).build()
    generation = ConversationHandler(
        entry_points=[CallbackQueryHandler(menu_callback, pattern="^(generate|help)$")],
        states={
            ASK_REGION: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_region)],
            ASK_COUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_count)],
            ASK_PREFIX: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_prefix)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("setlimit", setlimit))
    app.add_handler(CommandHandler("addadmin", addadmin))
    app.add_handler(CommandHandler("removeadmin", removeadmin))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))
    app.add_handler(generation)
    app.add_handler(CommandHandler("cancel", cancel))

    print(f"Bot running. Owner ID configured: {OWNER_ID}")
    app.run_polling()


if __name__ == "__main__":
    main()
