"""Basic account and help commands."""

from typing import Any

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.config import load_settings
from app.database.db import get_user

router = Router()

HELP_TEXT = (
    "Mivelo help\n\n"
    "Available now:\n"
    "/start - Register or return to Mivelo\n"
    "/help - Show this help\n"
    "/profile - View your Mivelo registration status\n"
    "/settings - Check preference settings availability\n\n"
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
    if message.from_user is None:
        return

    settings = load_settings()
    user = await get_user(settings.database_path, message.from_user.id)
    await message.answer(build_profile_text(user))


@router.message(Command("settings"))
async def handle_settings(message: Message) -> None:
    await message.answer(
        "There are no user preferences to change yet. "
        "Settings will appear when language and matching preferences are implemented."
    )
