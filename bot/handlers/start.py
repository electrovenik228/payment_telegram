from pathlib import Path

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, FSInputFile, InputMediaPhoto, Message

from bot.database import SessionLocal, User
from bot.keyboards import tariffs_keyboard
from bot.texts import ABOUT_TEXT, NO_REVIEWS_TEXT, TARIFFS_INTRO, WELCOME_TEXT

router = Router()

MEDIA_DIR = Path(__file__).resolve().parent.parent.parent / "media"
WELCOME_VIDEO_NOTE = MEDIA_DIR / "welcome_circle.mp4"
REVIEWS_DIR = MEDIA_DIR / "reviews"


async def _upsert_user(message: Message) -> None:
    async with SessionLocal() as session:
        user = await session.get(User, message.from_user.id)
        if user is None:
            session.add(
                User(
                    tg_id=message.from_user.id,
                    username=message.from_user.username,
                    full_name=message.from_user.full_name,
                )
            )
            await session.commit()


async def send_intro(message: Message) -> None:
    if WELCOME_VIDEO_NOTE.exists():
        await message.answer_video_note(FSInputFile(WELCOME_VIDEO_NOTE))

    await message.answer(ABOUT_TEXT)

    review_photos = sorted(REVIEWS_DIR.glob("*.jpg")) + sorted(REVIEWS_DIR.glob("*.jpeg")) + sorted(REVIEWS_DIR.glob("*.png"))
    if review_photos:
        media = [InputMediaPhoto(media=FSInputFile(p)) for p in review_photos[:10]]
        await message.answer_media_group(media)
    else:
        await message.answer(NO_REVIEWS_TEXT)

    await message.answer(TARIFFS_INTRO, reply_markup=tariffs_keyboard())


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await _upsert_user(message)
    await message.answer(WELCOME_TEXT)
    await send_intro(message)


@router.callback_query(F.data == "show_tariffs")
async def cb_show_tariffs(callback: CallbackQuery) -> None:
    await callback.message.answer(TARIFFS_INTRO, reply_markup=tariffs_keyboard())
    await callback.answer()
