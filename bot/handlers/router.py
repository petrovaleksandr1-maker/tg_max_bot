from __future__ import annotations

from aiogram import Dispatcher

from bot.handlers.start import router as start_router
from bot.handlers.onboarding import router as onboarding_router
from bot.handlers.payments import router as payments_router


def register_handlers(dp: Dispatcher) -> None:
    dp.include_router(start_router)
    dp.include_router(onboarding_router)
    dp.include_router(payments_router)
