from aiogram import Bot

from bot.config import CHANNEL_ID


async def create_single_use_invite(bot: Bot) -> str:
    link = await bot.create_chat_invite_link(chat_id=CHANNEL_ID, member_limit=1)
    return link.invite_link


async def kick_from_channel(bot: Bot, user_id: int) -> None:
    await bot.ban_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
    await bot.unban_chat_member(chat_id=CHANNEL_ID, user_id=user_id, only_if_banned=True)
