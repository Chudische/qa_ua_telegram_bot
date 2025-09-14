import os
import logging
import asyncio
import json
from datetime import datetime

from telegram import Chat, ChatMember, ChatMemberUpdated, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import database

# --- Environment Variables ---
TOKEN = os.getenv("TOKEN")
CHAT_ID = int(os.getenv("CHAT_ID"))

# --- Logging ---
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# --- Message Templates ---
WELCOME_MESSAGE = """
️Привіт {} ! Напиши кілька слів про себе.

Прошу ознайомитися із правилами спільноти:

<a href="https://telegra.ph/Code-of-Conduct-06-20">UA</a> | <a href="https://telegra.ph/QA-Code-of-Conduct-07-24">RU</a>

❗️Звертаю увагу на п.1 правил:

Як доєдналися, розкажіть трохи про себе і чому ви в цьому чаті. Якщо протягом трьох днів від дня доєднання до чату ви нічого про себе на напишете, ви будете видалені із чату. Дякуємо за розуміння!

👇👇👇
Якщо бажаєш отримувати розсилки та запрошення на онлайн-зустрічі, заповни, будь-ласка, <a href="https://forms.gle/VjSdLhHYqECCELFb8">анкету</a>.
"""

# --- Handler Functions ---

def extract_status_change(chat_member_update: ChatMemberUpdated):
    """Extracts member status change from a ChatMemberUpdated object."""
    status_change = chat_member_update.difference().get("status")
    old_is_member, new_is_member = chat_member_update.difference().get("is_member", (None, None))

    if status_change is None:
        return None

    old_status, new_status = status_change
    was_member = old_status in [ChatMember.MEMBER, ChatMember.OWNER, ChatMember.ADMINISTRATOR] or (old_status == ChatMember.RESTRICTED and old_is_member is True)
    is_member = new_status in [ChatMember.MEMBER, ChatMember.OWNER, ChatMember.ADMINISTRATOR] or (new_status == ChatMember.RESTRICTED and new_is_member is True)

    return was_member, is_member

async def greet_chat_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Greets new users and adds them to the database."""
    result = extract_status_change(update.chat_member)
    if result is None:
        return

    was_member, is_member = result
    new_member = update.chat_member.new_chat_member.user

    if not was_member and is_member:
        logger.info(f"{new_member.full_name} ({new_member.id}) joined the chat.")
        database.add_new_member(new_member.id, new_member.full_name, new_member.username)
        await update.effective_chat.send_message(
            WELCOME_MESSAGE.format(new_member.mention_html()),
            parse_mode=ParseMode.HTML,
        )

async def check_new_member_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Checks if a message is from a new member and updates their status."""
    user_id = update.effective_user.id
    if update.effective_chat.id != CHAT_ID:
        return

    member = database.get_member(user_id)
    if member and member.get("status") in ["NEW", "NOTIFIED", "KICK_LIST"]:
        logger.info(f"New member {user_id} sent their first message. Updating status to ACTIVE.")
        database.update_member_status(user_id, "ACTIVE")

async def show_kick_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Shows the list of members marked for kicking."""
    members = database.get_members_by_status("KICK_LIST")
    if not members:
        await update.effective_message.reply_text("Список штрафників наразі пустий...")
        return

    result = "<b>Список штрафників:</b>\n"
    for member in members:
        join_date = datetime.fromtimestamp(member['join_timestamp']).strftime('%Y-%m-%d')
        result += f"- {member['full_name']} (приєднався/лася {join_date})\n"
    await update.effective_message.reply_text(result, parse_mode=ParseMode.HTML)

async def show_new_members_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Shows members who haven't introduced themselves yet."""
    new_members = database.get_members_by_status("NEW")
    notified_members = database.get_members_by_status("NOTIFIED")
    all_new = new_members + notified_members

    if not all_new:
        await update.effective_message.reply_text("Я не маю інформації про нових членів групи.")
        return

    result = "<b>Нові члени групи, які ще не написали:</b>\n"
    for member in all_new:
        join_date = datetime.fromtimestamp(member['join_timestamp']).strftime('%Y-%m-%d')
        status = "(отримав нагадування)" if member['status'] == 'NOTIFIED' else ''
        result += f"- {member['full_name']} (приєднався/лася {join_date}) {status}\n"
    await update.effective_message.reply_text(result, parse_mode=ParseMode.HTML)

async def clean_new_members_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Removes all members with NEW or NOTIFIED status."""
    deleted_new = database.clear_members_by_status("NEW")
    deleted_notified = database.clear_members_by_status("NOTIFIED")
    total = deleted_new + deleted_notified
    await update.effective_message.reply_text(f"Список нових членів очищено. Видалено {total} записів.")

async def clean_kick_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Removes all members with KICK_LIST status."""
    total = database.clear_members_by_status("KICK_LIST")
    await update.effective_message.reply_text(f"Список штрафників очищено. Видалено {total} записів.")


# --- AWS Lambda Handler ---

# Initialize the bot application outside the handler for performance.
# This is a "cold start" optimization.
application = Application.builder().token(TOKEN).build()

# Add handlers to the application instance. This is done only once.
application.add_handler(ChatMemberHandler(greet_chat_members, ChatMemberHandler.CHAT_MEMBER))
application.add_handler(CommandHandler("show_kick_list", show_kick_list))
application.add_handler(CommandHandler("show_new_members", show_new_members_list))
application.add_handler(CommandHandler("clean_new_members_list", clean_new_members_list))
application.add_handler(CommandHandler("clean_kick_list", clean_kick_list))
application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, check_new_member_message))


async def process_update(update_json: dict, app: Application):
    """
    Initializes the application, processes a single update, and shuts down the application.
    This is the core logic for each serverless invocation.
    """
    await app.initialize()
    update = Update.de_json(update_json, app.bot)
    await app.process_update(update)
    await app.shutdown()


def lambda_handler(event, context):
    """AWS Lambda handler for processing Telegram updates via Webhook."""
    try:
        logger.info("Received event:")
        logger.info(event)

        update_json = json.loads(event["body"])
        
        # Pass the global application object to the async function
        asyncio.run(process_update(update_json, application))

        return {"statusCode": 200, "body": "OK"}
    except Exception as e:
        logger.error("Error processing update:")
        logger.error(e)
        return {"statusCode": 500, "body": "Error"}
