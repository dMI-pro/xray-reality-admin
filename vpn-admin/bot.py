#!/usr/bin/env python3
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from admin.config import load_env_file, telegram_admin_ids, telegram_token
from admin.service import (
    UserExistsError,
    UserNotFoundError,
    create_user,
    dashboard_data,
    disable_user,
    enable_user,
    get_user_link,
    remove_user,
)
from admin.stats import get_server_status
from admin.users import init_db
from admin.xray import build_vless_link, import_existing_clients

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def is_admin(update: Update) -> bool:
    user = update.effective_user
    if not user:
        return False
    admins = telegram_admin_ids()
    return not admins or user.id in admins


async def deny(update: Update) -> None:
    if update.message:
        await update.message.reply_text("Access denied.")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    text = (
        "<b>VPN Admin Bot</b>\n\n"
        "/status — server health\n"
        "/users — all users\n"
        "/active — enabled users only\n"
        "/add name — create user and get link\n"
        "/link name — show link again\n"
        "/disable name — deactivate user\n"
        "/enable name — activate user\n"
        "/delete name — remove user permanently\n"
        "/help — this message"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_start(update, context)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    data = dashboard_data()
    server = data["server"]
    status_icon = "OK" if server["xray_active"] else "FAIL"
    text = (
        f"<b>Server status: {status_icon}</b>\n"
        f"IP: <code>{server['server_ip']}</code>\n"
        f"Xray: <b>{server['xray_state']}</b>\n"
        f"Port {server['port']}: {'open' if server['port_open'] else 'closed'}\n"
        f"BBR: <code>{server['bbr']}</code>\n"
        f"SNI: <code>{server['sni']}</code>\n"
        f"Uptime: {server['uptime']}\n"
        f"RAM: {server['memory']}\n"
        f"Disk: {server['disk']}\n"
        f"Traffic quota ({server['traffic']['billing_label']}): {server['traffic_quota_short']} ({server['traffic']['used_percent']}%)\n"
        f"Since reboot: {server['traffic']['since_boot_detail']}\n\n"
        f"Users: {data['active_count']} active / {data['disabled_count']} disabled / {data['total_count']} total"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


def format_users(users: list[dict]) -> str:
    if not users:
        return "No users found."
    lines = []
    for user in users:
        state = "active" if user["enabled"] else "disabled"
        traffic = user.get("traffic_human", "0 B")
        lines.append(
            f"• <b>{user['name']}</b> [{state}] — {traffic}/month\n"
            f"  <code>{user['uuid']}</code>"
        )
    return "\n\n".join(lines)


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    data = dashboard_data()
    await update.message.reply_text(format_users(data["users"]), parse_mode=ParseMode.HTML)


async def cmd_active(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    data = dashboard_data()
    users = [user for user in data["users"] if user["enabled"]]
    await update.message.reply_text(format_users(users), parse_mode=ParseMode.HTML)


async def send_user_link(update: Update, user: dict) -> None:
    from admin.stats import make_qr_png

    link = build_vless_link(user)
    caption = (
        f"<b>{user['name']}</b>\n"
        f"Status: {'active' if user['enabled'] else 'disabled'}\n"
        f"UUID: <code>{user['uuid']}</code>\n\n"
        f"<code>{link}</code>"
    )
    await update.message.reply_text(caption, parse_mode=ParseMode.HTML)
    qr = make_qr_png(link)
    await update.message.reply_photo(qr, caption=f"QR for {user['name']}")


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    if not context.args:
        await update.message.reply_text("Usage: /add colleague-name")
        return
    name = " ".join(context.args).strip()
    try:
        user = create_user(name)
    except UserExistsError as exc:
        await update.message.reply_text(str(exc))
        return
    await send_user_link(update, user)


async def cmd_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    if not context.args:
        await update.message.reply_text("Usage: /link user-name")
        return
    identifier = " ".join(context.args).strip()
    user = get_user_link(identifier)
    if not user:
        await update.message.reply_text("User not found.")
        return
    await send_user_link(update, user)


async def cmd_disable(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    if not context.args:
        await update.message.reply_text("Usage: /disable user-name")
        return
    identifier = " ".join(context.args).strip()
    try:
        user = disable_user(identifier)
    except UserNotFoundError:
        await update.message.reply_text("User not found.")
        return
    await update.message.reply_text(f"User <b>{user['name']}</b> disabled.", parse_mode=ParseMode.HTML)


async def cmd_enable(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    if not context.args:
        await update.message.reply_text("Usage: /enable user-name")
        return
    identifier = " ".join(context.args).strip()
    try:
        user = enable_user(identifier)
    except UserNotFoundError:
        await update.message.reply_text("User not found.")
        return
    await send_user_link(update, user)


async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await deny(update)
        return
    if not context.args:
        await update.message.reply_text("Usage: /delete user-name")
        return
    identifier = " ".join(context.args).strip()
    try:
        result = remove_user(identifier)
    except UserNotFoundError:
        await update.message.reply_text("User not found.")
        return
    user = result["deleted"]
    await update.message.reply_text(f"User <b>{user['name']}</b> deleted.", parse_mode=ParseMode.HTML)


def main() -> None:
    load_env_file()
    token = telegram_token()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set in /opt/vpn-admin/.env")

    init_db()
    imported = import_existing_clients()
    if imported:
        logger.info("Imported %s existing Xray users", imported)

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("users", cmd_users))
    app.add_handler(CommandHandler("active", cmd_active))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("link", cmd_link))
    app.add_handler(CommandHandler("disable", cmd_disable))
    app.add_handler(CommandHandler("enable", cmd_enable))
    app.add_handler(CommandHandler("delete", cmd_delete))
    app.add_handler(MessageHandler(filters.ALL, cmd_help))

    logger.info("Bot started")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
