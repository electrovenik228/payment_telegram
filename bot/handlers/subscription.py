from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from bot.config import get_plan
from bot.database import SessionLocal, Subscription
from bot.keyboards import cancel_keyboard
from bot.texts import (
    CANCEL_CONFIRMED_TEXT,
    MY_SUBSCRIPTION_TEXT,
    NO_ACTIVE_SUBSCRIPTION_TEXT,
)

router = Router()


async def _get_active_subscription(user_id: int) -> Subscription | None:
    async with SessionLocal() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")
        )
        return result.scalars().first()


@router.message(Command("my"))
async def cmd_my_subscription(message: Message) -> None:
    subscription = await _get_active_subscription(message.from_user.id)
    if subscription is None:
        await message.answer(NO_ACTIVE_SUBSCRIPTION_TEXT)
        return

    plan = get_plan(subscription.plan_code)
    await message.answer(
        MY_SUBSCRIPTION_TEXT.format(
            plan_title=plan.title if plan else subscription.plan_code,
            status=subscription.status,
            expires_at=subscription.expires_at,
            auto_renew="выключено" if subscription.auto_renew_canceled else "включено",
        ),
        reply_markup=None if subscription.auto_renew_canceled else cancel_keyboard(),
    )


@router.callback_query(F.data == "cancel_renew")
async def cb_cancel_renew(callback: CallbackQuery) -> None:
    subscription = await _get_active_subscription(callback.from_user.id)
    if subscription is None:
        await callback.answer("Активная подписка не найдена", show_alert=True)
        return

    async with SessionLocal() as session:
        db_sub = await session.get(Subscription, subscription.id)
        db_sub.auto_renew_canceled = True
        await session.commit()

    await callback.message.edit_text(CANCEL_CONFIRMED_TEXT.format(expires_at=subscription.expires_at))
    await callback.answer()
