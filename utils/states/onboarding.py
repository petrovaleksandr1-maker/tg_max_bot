from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class OnboardingState(StatesGroup):
    waiting_selfie = State()
    validating_selfie = State()
    awaiting_location = State()
    awaiting_lighting = State()
    awaiting_format = State()
    awaiting_payment = State()
    generating = State()
    delivering = State()
