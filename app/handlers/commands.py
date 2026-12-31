"""Basic user commands available before anonymous matching is released."""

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
    "Anonymous matching and moderation commands are not available yet. "
    "Mivelo will clearly tell you when those features are released."
)

NOT_RELEASED_TEXT = (
    "This feature is not available yet.\n\n"
    "Anonymous matching and in-chat moderation are still under development. "
    "No chat has been started or changed."
)


def build_profile_text(user: dict[str, Any] | None) -> str:
    """Build a privacy-minimal profile summary without exposing Telegram metadata."""
    if user is None:
        return "Your Mivelo profile was not found. Please send /start first."

    if user["is_blocked"] == 1:
        return "Your Mivelo account is currently unavailable."

    age_status = (
        "18+ self-declaration confirmed"
        if user["is_adult_confirmed"] == 1
        else "18+ self-declaration not completed"
    )
    return (
        "Your Mivelo profile\n\n"
        f"Registration: active\n"
        f"Age status: {age_status}\n"
        "Anonymous matching: not released yet"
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


@router.message(Command("find", "next", "stop", "report", "block"))
async def handle_unreleased_command(message: Message) -> None:
    await message.answer(NOT_RELEASED_TEXT)
