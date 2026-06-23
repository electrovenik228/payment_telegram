import asyncio
import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import func, select

from bot.config import ADMIN_IDS
from bot.database import Payment, SessionLocal, Subscription, User
from bot.texts import ADMIN_ONLY_TEXT, BROADCAST_DONE_TEXT, BROADCAST_USAGE_TEXT

logger = logging.getLogger(__name__)
router = Router()

BROADCAST_BATCH_PAUSE_SECONDS = 1.0
BROADCAST_BATCH_SIZE = 20


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer(ADMIN_ONLY_TEXT)
        return

    if message.reply_to_message is None:
        await message.answer(BROADCAST_USAGE_TEXT)
        return

    async with SessionLocal() as session:
        result = await session.execute(select(User.tg_id))
        user_ids = [row[0] for row in result.all()]

    sent = failed = 0
    for i, user_id in enumerate(user_ids, start=1):
        try:
            await message.reply_to_message.copy_to(user_id)
            sent += 1
        except Exception:
            logger.exception("Broadcast failed for user %s", user_id)
            failed += 1

        if i % BROADCAST_BATCH_SIZE == 0:
            await asyncio.sleep(BROADCAST_BATCH_PAUSE_SECONDS)

    await message.answer(BROADCAST_DONE_TEXT.format(sent=sent, failed=failed))


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer(ADMIN_ONLY_TEXT)
        return

    async with SessionLocal() as session:
        active_count = (
            await session.execute(select(func.count()).select_from(Subscription).where(Subscription.status == "active"))
        ).scalar_one()
        total_revenue = (await session.execute(select(func.coalesce(func.sum(Payment.amount_stars), 0)))).scalar_one()
        total_users = (await session.execute(select(func.count()).select_from(User))).scalar_one()

    await message.answer(
        f"Пользователей: {total_users}\nАктивных подписок: {active_count}\nВсего собрано: {total_revenue} ⭐"
    )
