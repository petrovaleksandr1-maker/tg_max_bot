from __future__ import annotations

import hashlib
import hmac
import ujson
from fastapi import FastAPI, HTTPException, Request
from aiogram import Bot

from core.settings import get_settings
from core.logger import get_logger
from database.session import async_session_factory
from database.repositories.payment_repo import PaymentRepository
from database.repositories.user_repo import UserRepository

settings = get_settings()
logger = get_logger(__name__)
app = FastAPI(title="MAX AI Ozon Gateway")
bot = Bot(token=settings.tg_token.get_secret_value())


@app.post("/payments/ozon/webhook")
async def ozon_webhook(request: Request) -> dict[str, str]:
    signature = request.headers.get("X-Ozon-Signature")
    body = await request.body()

    if not signature:
        logger.error("ozon_webhook_missing_signature")
        raise HTTPException(status_code=403)

    expected_sig = hmac.new(
        settings.ozon_notification_key.get_secret_value().encode(), body, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(signature, expected_sig):
        logger.error("ozon_signature_mismatch", expected=expected_sig, got=signature)
        raise HTTPException(status_code=403)

    data = ujson.loads(body)
    ozon_order_id = data.get("order_id") or data.get("id")
    status = data.get("status")

    if not ozon_order_id:
        logger.error("ozon_webhook_no_order_id", payload=data)
        raise HTTPException(status_code=400)

    async with async_session_factory() as session:
        async with session.begin():
            pay_repo = PaymentRepository(session)
            user_repo = UserRepository(session)

            payment = await pay_repo.get_by_ozon_order_id_for_update(ozon_order_id)
            if not payment:
                return {"status": "ignored"}
            if payment.status == "paid":
                return {"status": "ignored"}

            provider_payment_id = data.get("id") or data.get("payment_id")

            if status == "success":
                await pay_repo.mark_paid(payment.id, provider_payment_id)
                user = await user_repo.increment_balance_and_return(payment.user_id, payment.shots)

                # Реферальный бонус: только на первую успешную оплату друга
                if user and user.referred_by:
                    # считаем успешные оплаты по пользователю
                    # здесь можно оптимизировать через PaymentRepo, но используем поле successful_payments
                    await user_repo.increment_successful_payments(user.id)
                    if user.successful_payments == 0:
                        # только первая
                        await user_repo.increment_balance(user.referred_by, settings.referral_bonus_shots)
                        try:
                            ref_user = await user_repo.get_by_id(user.referred_by)
                            if ref_user and ref_user.tg_id:
                                await bot.send_message(
                                    ref_user.tg_id,
                                    f"🎉 Ваш друг совершил первую оплату, начислено {settings.referral_bonus_shots} шотов",
                                )
                        except Exception:
                            logger.exception("referral_notify_failed")

                # Нотификация плательщику в TG
                try:
                    if user and user.tg_id:
                        await bot.send_message(
                            user.tg_id,
                            f"✅ Оплата подтверждена! Начислено {payment.shots} шотов.",
                        )
                except Exception:
                    logger.exception("notify_payer_failed")

            elif status in {"canceled", "failed"}:
                await pay_repo.mark_failed(payment.id, provider_payment_id)
            else:
                # неизвестный статус — игнорируем
                logger.warning("ozon_unknown_status", status=status)
                return {"status": "ignored"}

    return {"status": "accepted"}
