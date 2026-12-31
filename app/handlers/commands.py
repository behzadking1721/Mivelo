"""Basic account, help, and privacy commands."""

from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.config import load_settings
from app.database.db import delete_user_account, get_active_chat, get_user
from app.handlers.chat import session_lock

router = Router()

HELP_TEXT = (
    "Mivelo help\n\n"
    "Available now:\n"
    "/start - Register or return to Mivelo\n"
    "/help - Show this help\n"
    "/profile - View your Mivelo registration status\n"
    "/settings - Check preference settings availability\n"
    "/delete_account - Permanently delete your Mivelo account data\n\n"
    "Matching: /find, /next, /stop\n"
    "Safety: /report to report your current partner, /block to block them.\n\n"
    "Messages are copied without Telegram forwarding attribution. Avoid sharing personal details."
)


def build_profile_text(user: dict[str, Any] | None) -> str:
    """Build a privacy-minimal profile summary without exposing Telegram metadata."""
    if user is None:
        return "Your Mivelo profile was not found. Please send /start first."

    if user["is_blocked"] == 1:
        return "Your Mivelo account is currently unavailable."

    age_confirmed = user["is_adult_confirmed"] == 1
    age_status = (
        "18+ self-declaration confirmed"
        if age_confirmed
        else "18+ self-declaration not completed"
    )
    matching_status = (
        "Anonymous matching: available with /find"
        if age_confirmed
        else "Anonymous matching: unavailable until you complete the 18+ self-declaration with /start"
    )
    return (
        "Your Mivelo profile\n\n"
        "Registration: active\n"
        f"Age status: {age_status}\n"
        f"{matching_status}"
    )


@router.message(Command("help"))
async def handle_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("profile"))
async def handle_profile(message: Message) -> None:
    if message.chat.type != "private":
        await message.answer("For privacy, use /profile in a private chat with Mivelo.")
        return
    if message.from_user is None:
        return

    settings = load_settings()
    user = await get_user(settings.database_path, message.from_user.id)
    await message.answer(build_profile_text(user))


@router.message(Command("settings"))
async def handle_settings(message: Message) -> None:
    if message.chat.type != "private":
        await message.answer("For privacy, use /settings in a private chat with Mivelo.")
        return
    await message.answer(
        "There are no user preferences to change yet. "
        "Settings will appear when language and matching preferences are implemented."
    )


@router.message(Command("delete_account"))
async def handle_delete_account(message: Message) -> None:
    if message.chat.type != "private":
        await message.answer("For privacy, use /delete_account in a private chat with Mivelo.")
        return
    if message.from_user is None:
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Yes, delete my account",
                    callback_data=f"account:delete:{message.from_user.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data="account:delete:cancel",
                )
            ],
        ]
    )
    await message.answer(
        "Permanently delete your Mivelo account?\n\n"
        "This removes your registration, queue entry, block/report records "
        "associated with your account, and stored cooldowns. "
        "Your current chat will end. This action cannot be undone. "
        "Send /start later if you want to register again.",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("account:delete:"))
async def handle_delete_account_confirmation(callback: CallbackQuery) -> None:
    if callback.message is None or callback.message.chat.type != "private":
        await callback.answer("Please manage your account in a private chat with Mivelo.", show_alert=True)
        return
    if callback.data == "account:delete:cancel":
        await callback.answer("Account deletion cancelled.")
        if callback.message:
            await callback.message.edit_text("Account deletion cancelled.")
        return

    expected = f"account:delete:{callback.from_user.id}"
    if callback.data != expected:
        await callback.answer(
            "This confirmation belongs to another account.",
            show_alert=True,
        )
        return

    settings = load_settings()
    while True:
        active = await get_active_chat(settings.database_path, callback.from_user.id)
        if active is None:
            result = await delete_user_account(settings.database_path, callback.from_user.id)
            break
        async with session_lock(active["session_id"]):
            current = await get_active_chat(settings.database_path, callback.from_user.id)
            if current is None or current["session_id"] != active["session_id"]:
                # The session changed while waiting; acquire the new session's lock.
                continue
            result = await delete_user_account(settings.database_path, callback.from_user.id)
            break
    await callback.answer("Account data deleted." if result["status"] == "deleted" else "Account not found.")
    if callback.message:
        await callback.message.edit_text(
            "Your Mivelo account data has been deleted. "
            "Send /start only if you choose to register again."
            if result["status"] == "deleted"
            else "No active Mivelo account was found."
        )

    if result.get("partner_id") is not None:
        try:
            await callback.bot.send_message(
                result["partner_id"],
                "Your chat partner has ended this chat.",
            )
        except TelegramAPIError:
            # Account deletion must not fail because partner notification failed.
            pass
