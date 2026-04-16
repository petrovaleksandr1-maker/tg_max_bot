from __future__ import annotations

import hmac
import json
from hashlib import sha256
from typing import Any

from aiohttp import web

from core.logger import get_logger
from core.settings import get_settings
from database.repositories.payment_repo import PaymentRepository
from database.repositories.user_repo import UserRepository
from database.session import get_session

log = get_logger(__name__)
settings = get_settings()

SIGNATURE_HEADER = "X-Signature"


def verify_signature(body: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    secret = settings.max_payment_webhook_secret.get_secret_value().encode()
    expected = hmac.new(secret, body, sha256).hexdigest()
    # поддержка возможного префикса типа "sha256=..."
    signature = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, signature)


async def handle_payment_webhook(request: web.Request) -> web.Response:
    raw_body = await request.read()
    if not verify_signature(raw_body, request.headers.get(SIGNATURE_HEADER)):
        log.warning("payment_webhook_invalid_signature")
        return web.Response(status=401, text="unauthorized")

    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:  # noqa: PERF203
        log.error("payment_webhook_bad_json", exc_info=exc)
        return web.Response(status=400, text="bad json")

    external_id = payload.get("external_id") or payload.get("invoice_id")
    status = str(payload.get("status", "")).lower()
    provider_payment_id = payload.get("payment_id") or payload.get("provider_payment_id")
    amount = payload.get("amount")
    shots = payload.get("shots")

    if not external_id:
        return web.Response(status=400, text="missing external_id")

    if status not in {"success", "failed", "cancelled"}:
        return web.Response(status=200, text="ignored")

    async for session in get_session():
        async with session.begin():
            pay_repo = PaymentRepository(session)
            user_repo = UserRepository(session)

            payment = await pay_repo.get_by_external_id_for_update(external_id)
            if not payment:
                return web.Response(status=404, text="not found")

            # идемпотентность
            if payment.status == "paid" and status == "success":
                return web.Response(status=200, text="already processed")
            if payment.status in {"cancelled", "failed"} and status != "success":
                return web.Response(status=200, text="already terminal")

            if status == "cancelled":
                await pay_repo.mark_cancelled(external_id, provider_payment_id)
                return web.Response(status=200, text="cancelled")

            if status == "failed":
                await pay_repo.mark_failed(payment.id, provider_payment_id)
                return web.Response(status=200, text="failed")

            # success
            result = await user_repo.process_successful_payment(
                user_id=payment.user_id,
                external_payment_id=external_id,
                shots=payment.shots,
                provider_payment_id=provider_payment_id,
            )
            if not result:
                return web.Response(status=200, text="already processed")

            user, updated_payment = result

            # реферальный бонус за первую оплату
            bonus_given = False
            if user.referred_by and user.successful_payments == 1:
                referrer = await user_repo.get_by_id_for_update(user.referred_by)
                if referrer:
                    await user_repo.add_shots(referrer.id, settings.referral_bonus_shots)
                    bonus_given = True

        # уведомление пользователя после коммита
        try:
            from bot.app import build_bot  # lazy import to avoid circular at import time

            bot = build_bot()
            await bot.send_message(
                chat_id=user.max_id,
                text=f"Оплата успешна! Начислено {payment.shots} шотов." + (" Бонус рефереру начислен." if bonus_given else ""),
            )
        except Exception as exc:  # noqa: PERF203
            log.error("payment_notify_failed", exc_info=exc)

        log.info("payment_processed", external_id=external_id, status=status)
        return web.Response(status=200, text="ok")


def create_payment_webhook_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/payment/webhook", handle_payment_webhook)
    return app
