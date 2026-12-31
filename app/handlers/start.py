"""Start command and adult self-declaration handlers."""

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.config import load_settings
from app.database.db import (
    confirm_adult,
    deny_underage,
    ensure_user,
    get_user,
    is_user_eligible,
)

router = Router()


def adult_consent_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="I am 18 or older",
                    callback_data="age:confirm",
                )
            ],
            [
                InlineKeyboardButton(
                    text="I am under 18",
                    callback_data="age:deny",
                )
            ],
        ]
    )


async def show_registered_menu(message: Message) -> None:
    await message.answer(
        "Welcome to Mivelo!\n\n"
        "Your 18+ self-declaration has been recorded. "
        "Available commands: /find, /next, /stop, /help and /profile.\n"
        "Use /find to meet a chat partner.\n\n"
        "For your privacy, Mivelo stores only the Telegram ID needed "
        "to operate your account; it does not save your Telegram name "
        "or username in the user profile."
    )


@router.message(CommandStart())
async def handle_start(message: Message) -> None:
    if message.chat.type != "private":
        await message.answer("Please open a private chat with Mivelo to register.")
        return
    if message.from_user is None:
        return

    settings = load_settings()
    telegram_id = message.from_user.id
    await ensure_user(settings.database_path, telegram_id)

    user = await get_user(settings.database_path, telegram_id)
    if user is None or user["is_blocked"] == 1:
        await message.answer(
            "Mivelo is currently unable to provide access to this account."
        )
        return

    if user["age_denied_at"] is not None:
        await message.answer(
            "Access is unavailable because Mivelo is an adults-only service."
        )
        return

    if await is_user_eligible(settings.database_path, telegram_id):
        await show_registered_menu(message)
        return

    await message.answer(
        "Welcome to Mivelo!\n\n"
        "Mivelo is an anonymous conversation service for adults only. "
        "You must be at least 18 years old to continue.\n\n"
        "Please confirm your age. This is a self-declaration, not an "
        "independent identity or age verification.",
        reply_markup=adult_consent_keyboard(),
    )


@router.callback_query(F.data == "age:confirm")
async def handle_adult_confirmation(callback: CallbackQuery) -> None:
    if callback.message is None or callback.message.chat.type != "private":
        await callback.answer("Please complete age confirmation in a private chat with Mivelo.", show_alert=True)
        return
    settings = load_settings()
    telegram_id = callback.from_user.id

    confirmed = await confirm_adult(settings.database_path, telegram_id)
    if not confirmed:
        await callback.answer(
            "We could not confirm access. Please send /start again.",
            show_alert=True,
        )
        return

    await callback.answer("Age declaration recorded.")
    if callback.message:
        await callback.message.edit_text(
            "Welcome to Mivelo!\n\n"
            "Your 18+ self-declaration has been recorded. "
            "You can now use /find to meet a chat partner.\n\n"
            "Mivelo stores only the Telegram ID needed to operate your "
            "account; it does not save your Telegram name or username "
            "in the user profile."
        )


@router.callback_query(F.data == "age:deny")
async def handle_underage_denial(callback: CallbackQuery) -> None:
    if callback.message is None or callback.message.chat.type != "private":
        await callback.answer("Please use Mivelo in a private chat.", show_alert=True)
        return
    settings = load_settings()
    await deny_underage(settings.database_path, callback.from_user.id)
    await callback.answer(
        "Mivelo is available only to people aged 18 or older.",
        show_alert=True,
    )
    if callback.message:
        await callback.message.edit_text(
            "Access is unavailable because Mivelo is an adults-only service."
        )
