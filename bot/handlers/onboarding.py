from __future__ import annotations

import io
from typing import Optional

import aiohttp
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, URLInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from PIL import Image, ImageDraw, ImageFont

from core.logger import get_logger
from core.settings import get_settings
from database.repositories.user_repo import UserRepository
from services.ai_service import RouterAIClient
from services.s3_service import S3Service
from utils.states.onboarding import OnboardingState
from utils.validators.face import validate_face
from utils.watermark import add_watermark
from database.session import get_session

router = Router()
log = get_logger(__name__)
settings = get_settings()

FONT_PATH: Optional[str] = None  # optionally set a font path if needed


async def watermark_image(image_bytes: bytes, text: str) -> bytes:
    with Image.open(io.BytesIO(image_bytes)).convert("RGBA") as base:
        width, height = base.size
        drawable = Image.new("RGBA", base.size)
        draw = ImageDraw.Draw(drawable)

        font_size = max(24, width // 20)
        font = ImageFont.truetype(FONT_PATH, font_size) if FONT_PATH else ImageFont.load_default()
        text_width, text_height = draw.textsize(text, font=font)
        position = (width - text_width - 16, height - text_height - 16)

        draw.text(position, text, font=font, fill=(255, 255, 255, 160))
        watermarked = Image.alpha_composite(base, drawable)

        output = io.BytesIO()
        watermarked.convert("RGB").save(output, format="JPEG", quality=90)
        return output.getvalue()


def make_strength_keyboard() -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    kb.button(text="Мягко (0.6)", callback_data="strength:0.6")
    kb.button(text="Сбалансировано (0.75)", callback_data="strength:0.75")
    kb.button(text="Смело (0.9)", callback_data="strength:0.9")
    kb.adjust(1)
    return kb


@router.message(Command("reset"))
async def cmd_reset(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Сессия сброшена. Отправьте селфи заново.")


@router.message(OnboardingState.waiting_selfie, F.photo)
async def handle_selfie(message: Message, state: FSMContext) -> None:
    try:
        photo = message.photo[-1]
        file = await message.bot.get_file(photo.file_id)
        file_bytes = await message.bot.download_file(file.file_path)
        image_bytes = file_bytes.read()

        is_valid, reason = validate_face(image_bytes)
        if not is_valid:
            await message.answer(f"Лицо не прошло валидацию: {reason}")
            return

        s3 = S3Service()
        user = None
        async for session in get_session():
            repo = UserRepository(session)
            user = await repo.get_by_max_id(str(message.from_user.id))
            if not user:
                user = await repo.create(str(message.from_user.id))
                await session.commit()
            break

        if user is None:
            await message.answer("Не удалось получить пользователя, попробуйте позже")
            return

        master_key = f"master/{message.from_user.id}.jpg"
        master_url = await s3.upload_master(master_key, image_bytes)

        async for session in get_session():
            repo = UserRepository(session)
            await repo.set_master_photo(user.id, url=master_url)
            break

        # сохранить ref, если есть
        data = await state.get_data()
        referred_by = data.get("referred_by")
        if referred_by and referred_by != user.id:
            async for session in get_session():
                repo = UserRepository(session)
                await repo.update_referred_by(user.id, referred_by)
                break

        await state.update_data(master_key=master_key, master_url=master_url, user_id=user.id)
        await state.set_state(OnboardingState.awaiting_format)

        await message.answer(
            "Селфи получено. Выберите интенсивность изменения образа:",
            reply_markup=make_strength_keyboard().as_markup(),
        )
    except Exception as exc:  # noqa: PERF203
        log.error("onboarding_selfie_failed", exc_info=exc)
        await state.clear()
        await message.answer("Не удалось обработать фото, попробуйте позже.")


@router.callback_query(OnboardingState.awaiting_format, F.data.startswith("strength:"))
async def choose_strength(callback: CallbackQuery, state: FSMContext) -> None:
    _, value = callback.data.split(":", 1)
    strength = float(value)
    await state.update_data(strength=strength)
    await state.set_state(OnboardingState.generating)
    await callback.message.edit_text("Генерируем новый образ, это займёт до 2 минут...")

    data = await state.get_data()
    master_key = data.get("master_key")
    master_url = data.get("master_url")
    user_id = data.get("user_id")
    if not master_key or not master_url or not user_id:
        await callback.message.answer("Сессия устарела. Отправьте /start")
        await state.clear()
        return

    s3 = S3Service()

    free_shot = False
    spent_shot = False

    async for session in get_session():
        repo = UserRepository(session)
        user = await repo.get_by_max_id(str(callback.from_user.id))
        if not user:
            await callback.message.answer("Не найден пользователь, отправьте /start")
            await state.clear()
            return
        if not user.is_free_used:
            await repo.mark_free_used(user.id)
            free_shot = True
        elif user.balance_shots <= 0:
            await callback.message.answer("Баланс пуст. Пополните шоты.")
            await state.clear()
            return
        else:
            decremented = await repo.decrement_balance(user.id, 1)
            if not decremented:
                await callback.message.answer("Недостаточно шотов.")
                await state.clear()
                return
            spent_shot = True
        break

    try:
        ai = RouterAIClient()
        prompt_result = await ai.build_prompt("portrait photo, professional, cinematic light")
        gen = await ai.start_flux_task(prompt_result.prompt, master_photo_url=master_url, strength=strength)
        final = await ai.poll_flux_task(gen.task_id)

        if not final.image_url:
            raise RuntimeError("RouterAI вернул пустой image_url")

        timeout = aiohttp.ClientTimeout(total=120)
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.get(final.image_url) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"Ошибка загрузки результата: {resp.status}")
                final_bytes = await resp.read()

        result_bytes = await add_watermark(final_bytes, settings.free_shot_watermark_text) if free_shot else final_bytes

        temp_key = f"temp/{callback.from_user.id}_{gen.task_id}.jpg"
        await s3.upload_temp(temp_key, result_bytes, content_type="image/jpeg")

        caption = "Ваш кадр готов! Бесплатный первый кадр." if free_shot else "Ваш кадр готов! Списан 1 шот."
        photo = URLInputFile(url=f"{settings.s3_endpoint_url}/{settings.s3_temp_bucket}/{temp_key}")
        await callback.message.answer_photo(photo, caption=caption)

        # удалить временный объект после отправки
        await s3.delete_temp(temp_key)
    except Exception as exc:
        log.error("onboarding_generation_failed", exc_info=exc)
        if spent_shot:
            async for session in get_session():
                repo = UserRepository(session)
                await repo.increment_balance(user_id, 1)
                break
        await callback.message.answer("Не удалось сгенерировать изображение. Попробуйте позже.")
    finally:
        await state.clear()


@router.message(OnboardingState.waiting_selfie)
async def waiting_photo_prompt(message: Message) -> None:
    await message.answer("Пришлите фото в сообщении.")


@router.message()
async def start_on_any_text(message: Message, state: FSMContext) -> None:
    await state.set_state(OnboardingState.waiting_selfie)
    await message.answer("Отправьте селфи для онбординга.")
