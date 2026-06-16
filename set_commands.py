import os
from dotenv import load_dotenv
from telegram import Bot, BotCommand

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")


async def main():
    bot = Bot(token=TELEGRAM_BOT_TOKEN)

    commands = [
        BotCommand("start", "Start the bot"),
        BotCommand("help", "Show command guide"),
        BotCommand("log", "Log food manually"),
        BotCommand("today", "Show today's progress"),
        BotCommand("setgoal", "Set daily macro goals"),
        BotCommand("delete", "Delete 1 of today's logged food"),
        BotCommand("savefood", "Save reusable food"),
        BotCommand("foods", "Log from saved foods"),
        BotCommand("deletefood", "Delete saved food"),
        BotCommand("estimate", "Search estimated food macros then log"),
    ]

    await bot.set_my_commands(commands)
    print("Bot command menu updated.")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())