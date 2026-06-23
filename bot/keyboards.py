from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.config import PLANS


def tariffs_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{p.title} — {p.price_kgs} сом/мес", callback_data=f"plan:{p.code}")]
        for p in PLANS
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Отключить автопродление", callback_data="cancel_renew")]]
    )


def resubscribe_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Оформить снова", callback_data="show_tariffs")]]
    )
