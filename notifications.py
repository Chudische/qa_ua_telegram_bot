
import os
import asyncio
import logging
from telegram import Bot
from telegram.constants import ParseMode

import database

# --- Environment Variables ---
TOKEN = os.getenv("TOKEN")
CHAT_ID = int(os.getenv("CHAT_ID"))

# --- Logging ---
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- Message Templates ---
NOTIFICATION_MESSAGE = "❗️❗️❗️ {} Напишіть кілька слів про себе, бо ви будете видалені із чату"


async def main():
    """Main logic for the notification job."""
    bot = Bot(TOKEN)

    # 1. Find new members who need a notification
    members_to_notify = database.get_new_members_for_notification()
    if members_to_notify:
        logger.info(f"Found {len(members_to_notify)} members to notify.")
        user_mentions = ""
        for member in members_to_notify:
            user_mentions += f'<a href="tg://user?id={member["user_id"]}">{member["full_name"]}</a>, '
            # Update their status so they aren't notified again
            database.update_member_status(member["user_id"], "NOTIFIED")
        
        if user_mentions:
            await bot.send_message(
                chat_id=CHAT_ID,
                text=NOTIFICATION_MESSAGE.format(user_mentions.strip(", ")),
                parse_mode=ParseMode.HTML,
            )
    else:
        logger.info("No new members to notify.")

    # 2. Find notified members who need to be moved to the kick list
    members_to_kick = database.get_notified_members_for_kick()
    if members_to_kick:
        logger.info(f"Found {len(members_to_kick)} members to move to the kick list.")
        for member in members_to_kick:
            database.update_member_status(member["user_id"], "KICK_LIST")
    else:
        logger.info("No notified members to move to the kick list.")


def notification_handler(event, context):
    """AWS Lambda handler for the scheduled notification job."""
    logger.info("--- Starting Daily Notification Job ---")
    asyncio.run(main())
    logger.info("--- Finished Daily Notification Job ---")
    return {"status": "OK"}

