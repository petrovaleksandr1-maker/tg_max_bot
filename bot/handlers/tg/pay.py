from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from core.settings import get_settings
from database.repositories.user_repo import UserRepository
from services.payment_service import OzonPaymentService
from database.session import async_session_factory

settings = get_settings()
router = Router()
ozon_service = OzonPaymentService()


PLANS: dict[str, dict[str, int]] = {
    "essential": {"shots": settings.essential_shots, "amount": settings.essential_price_rub},
    "pro": {"shots": settings.pro_shots, "amount": 799},  # fallback цена, можно заменить settings.pro_price_rub
    "mega": {"shots": 100, "amount": 999},
}


def shop_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=f"📦 Essential ({PLANS['essential']['shots']} шт.)", callback_data="buy:essential")],
        [InlineKeyboardButton(text=f"🚀 Pro ({PLANS['pro']['shots']} шт.)", callback_data="buy:pro")],
        [InlineKeyboardButton(text=f"💎 Mega ({PLANS['mega']['shots']} шт.)", callback_data="buy:mega")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(F.text == "💎 Магазин")
async def show_shop(message: Message) -> None:
    await message.answer("Выберите пакет генераций для пополнения баланса:", reply_markup=shop_keyboard())


@router.callback_query(F.data.startswith("buy:"))
async def handle_purchase(callback: CallbackQuery) -> None:
    plan_key = callback.data.split(":", 1)[1]
    plan = PLANS.get(plan_key)
    if not plan:
        await callback.answer("Неизвестный пакет", show_alert=True)
        return

    shots = int(plan["shots"])
    amount = int(plan["amount"])

    async with async_session_factory() as session:
        async with session.begin():
            user_repo = UserRepository(session)
            user = await user_repo.get_by_tg_id(callback.from_user.id)
            if not user:
                # Telegram пользователь должен быть создан в старте/онбординге
                await callback.answer("Сначала пройдите онбординг", show_alert=True)
                return

            ozon_resp = await ozon_service.create_ozon_order(
                user_id=user.id,
                amount=amount,
                shots=shots,
                description=f"Пакет {plan_key}",
            )

    pay_url = ozon_resp.get("pay_url") or ozon_resp.get("payment_url")
    if not pay_url:
        await callback.answer("Не удалось создать ссылку", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатить", url=pay_url)]])
    await callback.message.edit_text(
        f"Вы выбрали пакет {plan_key.upper()}\nСумма: {amount} руб.\nШоты: {shots}\n\nНажмите кнопку ниже для оплаты:",
        reply_markup=kb,
    )
    await callback.answer()
