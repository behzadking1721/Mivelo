"""Mivelo Telegram bot entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.config import load_settings
from app.database.db import initialize_database
from app.handlers.start import router as start_router
from app.handlers.commands import router as commands_router
from app.handlers.chat import router as chat_router
from app.handlers.admin import router as admin_router


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    settings = load_settings()
    await initialize_database(settings.database_path)

    bot = Bot(token=settings.bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(start_router)
    dispatcher.include_router(commands_router)
    dispatcher.include_router(admin_router)
    dispatcher.include_router(chat_router)

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
