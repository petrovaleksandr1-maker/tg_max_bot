from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiohttp import web

from core.logger import configure_logging, get_logger
from core.settings import get_settings
from bot.handlers.router import register_handlers
from bot.payment_webhook import create_payment_webhook_app
from services.s3_service import S3Service

log = get_logger(__name__)
settings = get_settings()


def build_bot() -> Bot:
    return Bot(
        token=settings.max_api_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    register_handlers(dp)
    return dp


async def cleanup_temp_bucket(stop_event: asyncio.Event) -> None:
    s3 = S3Service()
    ttl = timedelta(hours=24)
    interval = 12 * 60 * 60  # 12h seconds
    while not stop_event.is_set():
        try:
            now = datetime.utcnow()
            objects = await s3.list_temp_objects()
            for key, lm in objects:
                if isinstance(lm, datetime):
                    age = now - lm.replace(tzinfo=None)
                    if age > ttl:
                        await s3.delete_temp(key)
            log.info("s3_temp_cleanup_run", removed=len([1 for key, lm in objects if isinstance(lm, datetime) and (now - lm.replace(tzinfo=None)) > ttl]))
        except Exception as exc:  # noqa: PERF203
            log.error("s3_temp_cleanup_failed", exc_info=exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


async def main() -> None:
    configure_logging()
    bot = build_bot()
    dp = build_dispatcher()

    webhook_url = f"{settings.max_bot_public_url}/webhook"
    secret_token = settings.max_payment_webhook_secret.get_secret_value()

    log.info("bot_webhook_set", url=webhook_url)
    await bot.set_webhook(url=webhook_url, secret_token=secret_token)

    payment_app = create_payment_webhook_app()
    runner = web.AppRunner(payment_app)
    await runner.setup()
    site = web.TCPSite(
        runner,
        host=settings.payment_webhook_host,
        port=settings.payment_webhook_port,
    )
    await site.start()
    log.info(
        "payment_webhook_started",
        host=settings.payment_webhook_host,
        port=settings.payment_webhook_port,
    )

    stop_event = asyncio.Event()
    cleanup_task = asyncio.create_task(cleanup_temp_bucket(stop_event))

    log.info("bot_starting_webhook")
    try:
        await dp.start_polling(bot)
    finally:
        stop_event.set()
        cleanup_task.cancel()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
