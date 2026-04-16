from __future__ import annotations

from aiogram import Dispatcher

from bot.handlers.tg.start import router as tg_start_router
from bot.handlers.tg.onboarding import router as tg_onboarding_router


def register_handlers(dp: Dispatcher) -> None:
    dp.include_router(tg_start_router)
    dp.include_router(tg_onboarding_router)
