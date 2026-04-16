from __future__ import annotations

import uuid
from typing import Any, Optional

import aiohttp
from aiohttp import ClientTimeout
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import get_logger
from core.settings import get_settings
from database.repositories.payment_repo import PaymentRepository
from database.session import async_session_factory

settings = get_settings()
log = get_logger(__name__)


class MaxPaymentService:
    def __init__(self) -> None:
        self.base_url = str(settings.max_payment_base_url).rstrip("/")
        self.api_key = settings.max_payment_api_key.get_secret_value()
        self._session: Optional[aiohttp.ClientSession] = None

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session and not self._session.closed:
            return self._session
        timeout = ClientTimeout(total=30)
        self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def create_invoice(
        self,
        *,
        amount: int,
        description: str,
        payer_max_id: str,
        external_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Создаёт инвойс в MAX SBP API.
        Возвращает словарь с external_id (совпадает с переданным или сгенерированным) и pay_url.
        """
        session = await self._ensure_session()
        ext_id = external_id or str(uuid.uuid4())
        payload = {
            "external_id": ext_id,
            "amount": amount,
            "description": description,
            "payer": {"max_id": payer_max_id},
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        url = f"{self.base_url}/invoices"
        try:
            async with session.post(url, json=payload, headers=headers) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(f"Payment API error {resp.status}: {body}")
                data = await resp.json()
        except Exception as exc:  # noqa: PERF203
            log.error("payment_create_invoice_failed", exc_info=exc)
            raise

        pay_url = data.get("pay_url") or f"{self.base_url}/pay/{ext_id}"
        return {"external_id": ext_id, "pay_url": pay_url, "raw": data}


class OzonPaymentService:
    def __init__(self) -> None:
        self.base_url = str(settings.ozon_base_url).rstrip("/")
        self.token = settings.ozon_token.get_secret_value()
        self.secret_key = settings.ozon_secret_key.get_secret_value()
        self._session: Optional[aiohttp.ClientSession] = None

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session and not self._session.closed:
            return self._session
        timeout = ClientTimeout(total=30)
        self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def create_payment_link(
        self,
        *,
        amount: int,
        currency: str = "RUB",
        description: str,
        shots: int,
        external_id: Optional[str] = None,
    ) -> dict[str, Any]:
        session = await self._ensure_session()
        ext_id = external_id or str(uuid.uuid4())
        payload = {
            "external_id": ext_id,
            "amount": amount,
            "currency": currency,
            "description": description,
            "metadata": {"shots": shots},
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "X-Api-Key": self.secret_key,
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/orders"
        try:
            async with session.post(url, json=payload, headers=headers) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(f"Ozon API error {resp.status}: {body}")
                data = await resp.json()
        except Exception as exc:  # noqa: PERF203
            log.error("ozon_create_payment_failed", exc_info=exc)
            raise

        order_id = data.get("order_id") or data.get("id") or ext_id
        pay_url = data.get("pay_url") or data.get("payment_url")
        if not pay_url:
            pay_url = f"{self.base_url}/pay/{order_id}"
        return {"external_id": ext_id, "order_id": order_id, "pay_url": pay_url, "raw": data}

    async def create_ozon_order(
        self,
        *,
        user_id: int,
        amount: int,
        currency: str = "RUB",
        description: str,
        shots: int,
        external_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Создает запись Payment и заказ в Ozon, возвращает данные ссылки."""
        ext_id = external_id or str(uuid.uuid4())
        # 1) Создаем платеж в БД
        async with async_session_factory() as session:  # type: AsyncSession
            async with session.begin():
                payment_repo = PaymentRepository(session)
                await payment_repo.create(
                    user_id=user_id,
                    external_id=ext_id,
                    amount=amount,
                    currency=currency,
                    shots=shots,
                    ozon_order_id=ext_id,
                )
        # 2) Дергаем Ozon за ссылкой
        ozon_resp = await self.create_payment_link(
            amount=amount,
            currency=currency,
            description=description,
            shots=shots,
            external_id=ext_id,
        )
        ozon_resp["ozon_order_id"] = ozon_resp.get("order_id") or ext_id
        return ozon_resp
