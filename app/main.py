"""Entry point — init DB, register handlers, start scheduler, run polling."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher

from app.config import settings
from app.database import init_db
from app.handlers import router
from app.scheduler import create_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


async def main() -> None:
    logger.info("Starting tasks.devflux bot …")

    # 1. Database
    await init_db()

    # 2. Bot & Dispatcher
    bot = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher()
    dp.include_router(router)

    # 3. Scheduler
    scheduler = create_scheduler(bot)
    scheduler.start()
    logger.info("Scheduler started")

    # 4. Polling
    logger.info("Bot polling started")
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        logger.info("Bot stopped")


if __name__ == "__main__":
    asyncio.run(main())
