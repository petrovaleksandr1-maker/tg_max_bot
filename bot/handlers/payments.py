from __future__ import annotations

import uuid
from typing import Literal

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from core.logger import get_logger
from core.settings import get_settings
from database.repositories.payment_repo import PaymentRepository
from database.repositories.user_repo import UserRepository
from database.session import get_session
from services.payment_service import MaxPaymentService

router = Router()
settings = get_settings()
log = get_logger(__name__)

PlanName = Literal["essential", "pro"]

PLANS: dict[PlanName, dict[str, int | str]] = {
    "essential": {
        "shots": settings.essential_shots,
        "price": settings.essential_price_rub,
        "title": "Essential",
    },
    "pro": {
        "shots": settings.pro_shots,
        "price": settings.pro_price_rub,
        "title": "Pro",
    },
}


def plans_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=f"{plan['title']} — {plan['shots']} за {plan['price']}₽", callback_data=f"pay_plan:{name}")]
        for name, plan in PLANS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def topup_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Пополнить", callback_data="pay_menu")]]
    )


@router.message(Command("balance"))
async def cmd_balance(message: Message) -> None:
    async for session in get_session():
        user_repo = UserRepository(session)
        balance_row = await user_repo.get_user_balance(str(message.from_user.id))
        if not balance_row:
            await message.answer("Сначала пройдите онбординг: отправьте /start и загрузите селфи.")
            return
        balance, is_free_used = balance_row
        free_status = "использован" if is_free_used else "доступен"
        await message.answer(
            f"Баланс: {balance} шотов. Бесплатный кадр: {free_status}.",
            reply_markup=topup_keyboard(),
        )
        return


@router.message(Command("pay"))
async def cmd_pay(message: Message) -> None:
    parts = message.text.split(maxsplit=1)
    plan_key = parts[1].strip().lower() if len(parts) > 1 else None

    if plan_key not in PLANS:
        await message.answer("Выберите пакет:", reply_markup=plans_keyboard())
        return

    await start_invoice_flow(message, plan_key)  # type: ignore[arg-type]


@router.callback_query(lambda c: c.data == "pay_menu")
async def cb_pay_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Выберите пакет:", reply_markup=plans_keyboard())
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("pay_plan:"))
async def cb_pay_plan(callback: CallbackQuery) -> None:
    _, plan_key = callback.data.split(":", 1)
    if plan_key not in PLANS:
        await callback.answer("Неизвестный пакет", show_alert=True)
        return
    await start_invoice_flow(callback, plan_key)  # type: ignore[arg-type]


@router.callback_query(lambda c: c.data.startswith("pay_cancel:"))
async def cb_pay_cancel(callback: CallbackQuery) -> None:
    _, external_id = callback.data.split(":", 1)
    async for session in get_session():
        pay_repo = PaymentRepository(session)
        cancelled = await pay_repo.mark_cancelled(external_id)
        await session.commit()
        if cancelled:
            await callback.answer("Счёт отменён")
            await callback.message.edit_text("Счёт отменён")
        else:
            await callback.answer("Не удалось отменить (возможно, уже оплачен)", show_alert=True)
        return


async def start_invoice_flow(origin: Message | CallbackQuery, plan_key: PlanName) -> None:
    plan = PLANS[plan_key]
    shots = int(plan["shots"])
    amount = int(plan["price"])
    title = str(plan["title"])

    user_max_id = str(origin.from_user.id)

    async for session in get_session():
        user_repo = UserRepository(session)
        payment_repo = PaymentRepository(session)

        user = await user_repo.get_by_max_id(user_max_id)
        if not user:
            text = "Сначала пройдите онбординг: отправьте /start и загрузите селфи."
            await send_reply(origin, text)
            return

        external_id = str(uuid.uuid4())
        payment = await payment_repo.create(
            user_id=user.id,
            external_id=external_id,
            amount=amount,
            shots=shots,
            currency="RUB",
        )
        await session.commit()

        service = MaxPaymentService()
        try:
            invoice = await service.create_invoice(
                amount=amount,
                description=f"MAX AI Bot — {title} ({shots} шотов)",
                payer_max_id=user_max_id,
                external_id=payment.external_id,
            )
        except Exception as exc:  # noqa: PERF203
            log.error("create_invoice_failed", exc_info=exc)
            await payment_repo.mark_failed(payment.id, provider_payment_id=None)
            await session.commit()
            await send_reply(origin, "Не удалось создать счёт. Попробуйте позже.")
            return

        pay_url = invoice["pay_url"]
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Оплатить", url=pay_url)],
                [InlineKeyboardButton(text="Отменить", callback_data=f"pay_cancel:{payment.external_id}")],
            ]
        )
        await send_reply(
            origin,
            f"Счёт создан: {title} — {shots} шотов за {amount}₽\nID: {invoice['external_id']}",
            reply_markup=kb,
        )
        return


async def send_reply(target: Message | CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    if isinstance(target, CallbackQuery):
        await target.message.answer(text, reply_markup=reply_markup)
        await target.answer()
    else:
        await target.answer(text, reply_markup=reply_markup)
