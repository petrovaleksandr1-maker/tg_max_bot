from __future__ import annotations

from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.models.user import User
from database.models.payment import Payment


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_max_id(self, max_id: str) -> Optional[User]:
        result = await self.session.execute(select(User).where(User.max_id == max_id))
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> Optional[User]:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_id_for_update(self, user_id: int) -> Optional[User]:
        result = await self.session.execute(select(User).where(User.id == user_id).with_for_update())
        return result.scalar_one_or_none()

    async def create(self, max_id: str, referred_by: int | None = None, tg_id: int | None = None) -> User:
        user = User(max_id=max_id, referred_by=referred_by, tg_id=tg_id)
        self.session.add(user)
        await self.session.flush()
        return user

    async def get_by_tg_id(self, tg_id: int) -> Optional[User]:
        result = await self.session.execute(select(User).where(User.tg_id == tg_id))
        return result.scalar_one_or_none()

    async def get_user_balance(self, max_id: str) -> Optional[tuple[int, bool]]:
        result = await self.session.execute(
            select(User.balance_shots, User.is_free_used).where(User.max_id == max_id)
        )
        return result.one_or_none()

    async def add_shots(self, user_id: int, shots: int) -> Optional[User]:
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(balance_shots=User.balance_shots + shots)
            .returning(User)
        )
        user = result.scalar_one_or_none()
        if user:
            await self.session.flush()
        return user

    async def increment_balance(self, user_id: int, shots: int) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(balance_shots=User.balance_shots + shots)
        )
        await self.session.commit()

    async def increment_balance_and_return(self, user_id: int, shots: int) -> Optional[User]:
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(balance_shots=User.balance_shots + shots)
            .returning(User)
        )
        user = result.scalar_one_or_none()
        if user:
            await self.session.commit()
        return user

    async def decrement_balance(self, user_id: int, shots: int = 1) -> User | None:
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id, User.balance_shots >= shots)
            .values(balance_shots=User.balance_shots - shots)
            .returning(User)
        )
        user = result.scalar_one_or_none()
        if user:
            await self.session.commit()
        return user

    async def mark_free_used(self, user_id: int) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(is_free_used=True)
        )
        await self.session.commit()

    async def increment_successful_payments(self, user_id: int) -> User:
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(successful_payments=User.successful_payments + 1)
            .returning(User)
        )
        user = result.scalar_one()
        await self.session.commit()
        return user

    async def process_successful_payment(
        self,
        *,
        user_id: int,
        external_payment_id: str,
        shots: int,
        provider_payment_id: str | None = None,
    ) -> tuple[User, Payment] | None:
        payment_result = await self.session.execute(
            update(Payment)
            .where(Payment.external_id == external_payment_id, Payment.status != "paid")
            .values(status="paid", provider_payment_id=provider_payment_id)
            .returning(Payment)
        )
        payment = payment_result.scalar_one_or_none()
        if not payment:
            return None

        user_result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                balance_shots=User.balance_shots + shots,
                successful_payments=User.successful_payments + 1,
            )
            .returning(User)
        )
        user = user_result.scalar_one()
        await self.session.flush()
        return user, payment

    async def increment_balance_returning(self, user_id: int, shots: int) -> Optional[User]:
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(balance_shots=User.balance_shots + shots)
            .returning(User)
        )
        user = result.scalar_one_or_none()
        if user:
            await self.session.commit()
        return user

    async def set_master_photo(self, user_id: int, url: str) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(master_photo_url=url)
        )
        await self.session.commit()

    async def update_referred_by(self, user_id: int, referred_by: int) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(referred_by=referred_by)
        )
        await self.session.commit()
