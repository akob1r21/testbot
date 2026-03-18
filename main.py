import asyncio
import logging
import os
from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand, BotCommandScopeDefault, BotCommandScopeChat
from dotenv import load_dotenv

from database.engine import init_db
import database.models  # Required for Base.metadata.create_all to know the schema

# Load env variables
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def setup_bot_commands(bot: Bot):
    # Default commands for everyone (students)
    student_commands = [
        BotCommand(command="start", description="Start or register"),
        BotCommand(command="hw", description="Check active homework"),
        BotCommand(command="cancel", description="Cancel current action"),
    ]
    await bot.set_my_commands(student_commands, scope=BotCommandScopeDefault())
    
    # Specific commands for the Admin
    admin_id = int(os.getenv("ADMIN_ID", 0))
    if admin_id:
        admin_commands = [
            BotCommand(command="start", description="Start or register as Admin"),
            BotCommand(command="new_hw", description="Create a new homework task"),
        ]
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception as e:
            logger.warning(f"Could not set admin commands: {e}")

async def main():
    logger.info("Initializing database...")
    await init_db()

    logger.info("Starting bot...")
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()

    # Include routers (handlers will be imported here)
    from handlers.admin import router as admin_router
    from handlers.student import router as student_router

    dp.include_router(admin_router)
    dp.include_router(student_router)

    # Setup menus
    await setup_bot_commands(bot)

    # Drop pending updates and start polling
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
