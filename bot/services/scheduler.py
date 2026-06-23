import datetime as dt
import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from bot.config import BILLING_INTERVAL_HOURS, CHECK_INTERVAL_MINUTES, get_plan
from bot.database import SessionLocal, Subscription
from bot.handlers.payments import send_plan_invoice
from bot.keyboards import resubscribe_keyboard
from bot.services.channel import kick_from_channel
from bot.texts import RENEWAL_REMINDER_TEXT, SUBSCRIPTION_EXPIRED_TEXT

logger = logging.getLogger(__name__)


async def send_renewal_reminders(bot: Bot) -> None:
    """Раз в BILLING_INTERVAL_HOURS напоминаем об оплате подпискам, которые истекают в ближайшие сутки.

    Telegram Bot Payments через provider_token (не Stars) не поддерживает тихое автосписание —
    пользователь должен сам подтвердить оплату по новому инвойсу (быстро, если включено Save Card).
    """
    deadline = dt.datetime.utcnow() + dt.timedelta(days=1)
    async with SessionLocal() as session:
        result = await session.execute(
            select(Subscription).where(
                Subscription.status == "active",
                Subscription.auto_renew_canceled.is_(False),
                Subscription.expires_at < deadline,
            )
        )
        due = result.scalars().all()

    for sub in due:
        plan = get_plan(sub.plan_code)
        if plan is None:
            continue
        try:
            await bot.send_message(sub.user_id, RENEWAL_REMINDER_TEXT.format(plan_title=plan.title))
            await send_plan_invoice(bot, sub.user_id, plan, description=f"Продление подписки «{plan.title}»")
        except Exception:
            logger.exception("Failed to send renewal invoice to user %s", sub.user_id)


async def check_expired_subscriptions(bot: Bot) -> None:
    now = dt.datetime.utcnow()
    async with SessionLocal() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.status == "active", Subscription.expires_at < now)
        )
        expired = result.scalars().all()

        for sub in expired:
            try:
                await kick_from_channel(bot, sub.user_id)
            except Exception:
                logger.exception("Failed to kick user %s from channel", sub.user_id)

            sub.status = "expired"

            plan = get_plan(sub.plan_code)
            plan_title = plan.title if plan else sub.plan_code
            try:
                await bot.send_message(
                    sub.user_id,
                    SUBSCRIPTION_EXPIRED_TEXT.format(plan_title=plan_title),
                    reply_markup=resubscribe_keyboard(),
                )
            except Exception:
                logger.exception("Failed to notify user %s about expiration", sub.user_id)

        await session.commit()


def start_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        send_renewal_reminders,
        "interval",
        hours=BILLING_INTERVAL_HOURS,
        args=[bot],
        next_run_time=dt.datetime.utcnow(),
    )
    scheduler.add_job(
        check_expired_subscriptions,
        "interval",
        minutes=CHECK_INTERVAL_MINUTES,
        args=[bot],
        next_run_time=dt.datetime.utcnow() + dt.timedelta(minutes=5),
    )
    scheduler.start()
    return scheduler
