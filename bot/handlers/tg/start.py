from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from core.settings import get_settings
from database.repositories.user_repo import UserRepository
from database.session import get_session
from utils.states.onboarding import OnboardingState

router = Router()
settings = get_settings()


def _parse_ref_payload(text: str | None, self_id: int) -> int | None:
    if not text or " " not in text:
        return None
    payload = text.split(maxsplit=1)[1]
    if not payload.isdigit():
        return None
    referred = int(payload)
    if referred == self_id:
        return None
    return referred


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    referred_by = _parse_ref_payload(message.text, message.from_user.id)
    await state.clear()

    async for session in get_session():
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(message.from_user.id)
        if not user:
            user = await repo.create(max_id=str(message.from_user.id), tg_id=message.from_user.id, referred_by=referred_by)
            await session.commit()
        elif referred_by and not user.referred_by and referred_by != user.id:
            await repo.update_referred_by(user.id, referred_by)
            await session.commit()
        break

    await state.set_state(OnboardingState.waiting_selfie)
    await state.update_data(referred_by=referred_by)
    await message.answer("Привет! Отправь селфи для онбординга.")


@router.message()
async def fallback(message: Message, state: FSMContext) -> None:
    await state.set_state(OnboardingState.waiting_selfie)
    await message.answer("Отправь селфи для онбординга или /start")
