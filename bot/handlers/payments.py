import datetime as dt
import logging

from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy import select

from bot.config import FREEDOMPAY_PROVIDER_TOKEN, SUBSCRIPTION_PERIOD_DAYS, Plan, get_plan
from bot.database import Payment, SessionLocal, Subscription
from bot.services.channel import create_single_use_invite
from bot.texts import PAYMENT_SUCCESS_TEXT, RENEWAL_SUCCESS_TEXT

logger = logging.getLogger(__name__)
router = Router()

# KGS, как и большинство валют, имеет 2 знака после запятой —
# Bot API ждёт сумму в минимальных единицах (тыйынах), т.е. сомы * 100.
KGS_MINOR_UNITS = 100


def _payload(plan_code: str, user_id: int) -> str:
    return f"sub:{plan_code}:{user_id}"


def _parse_payload(payload: str) -> tuple[str, int]:
    _, plan_code, user_id = payload.split(":")
    return plan_code, int(user_id)


def _pay_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Оплатить картой", pay=True)]])


async def send_plan_invoice(bot: Bot, chat_id: int, plan: Plan, description: str | None = None) -> None:
    await bot.send_invoice(
        chat_id=chat_id,
        title=plan.title,
        description=description or plan.description,
        payload=_payload(plan.code, chat_id),
        provider_token=FREEDOMPAY_PROVIDER_TOKEN,
        currency="KGS",
        prices=[LabeledPrice(label=plan.title, amount=plan.price_kgs * KGS_MINOR_UNITS)],
        reply_markup=_pay_keyboard(),
    )


@router.callback_query(F.data.startswith("plan:"))
async def cb_choose_plan(callback: CallbackQuery) -> None:
    plan_code = callback.data.split(":", 1)[1]
    plan = get_plan(plan_code)
    if plan is None:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    await send_plan_invoice(callback.bot, callback.from_user.id, plan)
    await callback.answer()


@router.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: Message) -> None:
    payment = message.successful_payment
    plan_code, user_id = _parse_payload(payment.invoice_payload)
    plan = get_plan(plan_code)
    if plan is None:
        logger.error("Unknown plan_code %s in payload", plan_code)
        return

    expires_at = dt.datetime.utcnow() + dt.timedelta(days=SUBSCRIPTION_PERIOD_DAYS)

    async with SessionLocal() as session:
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.plan_code == plan_code,
                Subscription.status == "active",
            )
        )
        subscription = result.scalars().first()
        is_first = subscription is None

        if subscription is None:
            subscription = Subscription(
                user_id=user_id,
                plan_code=plan_code,
                status="active",
                expires_at=expires_at,
                recurring_profile_id="",
            )
            session.add(subscription)
        else:
            subscription.expires_at = expires_at
            subscription.auto_renew_canceled = False

        await session.flush()
        session.add(
            Payment(
                subscription_id=subscription.id,
                order_id="",
                provider_payment_id=payment.telegram_payment_charge_id,
                amount_kgs=plan.price_kgs,
                is_first=is_first,
            )
        )
        await session.commit()

    if is_first:
        invite_link = await create_single_use_invite(message.bot)
        await message.answer(
            PAYMENT_SUCCESS_TEXT.format(plan_title=plan.title, expires_at=expires_at, invite_link=invite_link)
        )
    else:
        await message.answer(RENEWAL_SUCCESS_TEXT.format(plan_title=plan.title, expires_at=expires_at))
