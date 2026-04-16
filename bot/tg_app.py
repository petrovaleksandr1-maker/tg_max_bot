from __future__ import annotations

import asyncio

from aiogram import Bot, Dispatcher

from bot.handlers.tg.router import register_handlers
from core.logger import configure_logging
from core.settings import get_settings


def build_bot() -> Bot:
    settings = get_settings()
    return Bot(token=settings.tg_token.get_secret_value())


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    register_handlers(dp)
    return dp


async def main() -> None:
    configure_logging()
    bot = build_bot()
    dp = build_dispatcher()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
