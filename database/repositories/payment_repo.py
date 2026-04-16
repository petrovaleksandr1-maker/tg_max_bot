from __future__ import annotations

from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.models.payment import Payment


class PaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        user_id: int,
        external_id: str,
        amount: int,
        shots: int,
        currency: str = "RUB",
        ozon_order_id: str | None = None,
    ) -> Payment:
        payment = Payment(
            user_id=user_id,
            external_id=external_id,
            amount=amount,
            currency=currency,
            shots=shots,
            status="pending",
            ozon_order_id=ozon_order_id,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_external_id(self, external_id: str) -> Optional[Payment]:
        result = await self.session.execute(select(Payment).where(Payment.external_id == external_id))
        return result.scalar_one_or_none()

    async def get_payment_by_external_id(self, external_id: str) -> Optional[Payment]:
        return await self.get_by_external_id(external_id)

    async def mark_processing(self, external_id: str) -> Optional[Payment]:
        result = await self.session.execute(
            update(Payment)
            .where(Payment.external_id == external_id, Payment.status == "pending")
            .values(status="processing")
            .returning(Payment)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await self.session.flush()
        return payment

    async def get_by_ozon_order_id(self, ozon_order_id: str) -> Optional[Payment]:
        result = await self.session.execute(select(Payment).where(Payment.ozon_order_id == ozon_order_id))
        return result.scalar_one_or_none()

    async def get_by_ozon_order_id_for_update(self, ozon_order_id: str) -> Optional[Payment]:
        result = await self.session.execute(
            select(Payment).where(Payment.ozon_order_id == ozon_order_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def mark_cancelled(self, external_id: str, provider_payment_id: str | None = None) -> Optional[Payment]:
        result = await self.session.execute(
            update(Payment)
            .where(Payment.external_id == external_id, Payment.status.in_(["pending", "processing"]))
            .values(status="cancelled", provider_payment_id=provider_payment_id)
            .returning(Payment)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await self.session.flush()
        return payment

    async def get_by_external_id_for_update(self, external_id: str) -> Optional[Payment]:
        result = await self.session.execute(
            select(Payment).where(Payment.external_id == external_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def mark_paid(self, payment_id: int, provider_payment_id: str | None = None) -> Optional[Payment]:
        result = await self.session.execute(
            update(Payment)
            .where(Payment.id == payment_id, Payment.status != "paid")
            .values(status="paid", provider_payment_id=provider_payment_id)
            .returning(Payment)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await self.session.flush()
        return payment

    async def mark_paid_by_order(self, ozon_order_id: str, provider_payment_id: str | None = None) -> Optional[Payment]:
        result = await self.session.execute(
            update(Payment)
            .where(Payment.ozon_order_id == ozon_order_id)
            .values(status="paid", provider_payment_id=provider_payment_id)
            .returning(Payment)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await self.session.flush()
        return payment

    async def mark_failed(self, payment_id: int, provider_payment_id: str | None = None) -> Optional[Payment]:
        result = await self.session.execute(
            update(Payment)
            .where(Payment.id == payment_id, Payment.status.in_(["pending", "processing"]))
            .values(status="failed", provider_payment_id=provider_payment_id)
            .returning(Payment)
        )
        payment = result.scalar_one_or_none()
        if payment:
            await self.session.flush()
        return payment
