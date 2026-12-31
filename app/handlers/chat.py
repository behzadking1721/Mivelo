"""Anonymous matching, session controls, and privacy-preserving message relay."""

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from app.config import load_settings
from app.database.rate_limits import allow_action
from app.database.db import (
    enqueue_or_match,
    get_active_partner,
    leave_queue_or_session,
    report_active_partner,
    block_active_partner,
)

router = Router()


async def _notify_partner(bot, partner_id: int | None, text: str) -> None:
    if partner_id is None:
        return
    try:
        await bot.send_message(partner_id, text)
    except TelegramAPIError:
        # Never log message bodies or participant metadata.
        return


async def _present_match_result(message: Message, result: dict) -> None:
    status = result["status"]
    if status == "waiting":
        await message.answer(
            "You are in the waiting queue. Mivelo will connect you when another "
            "eligible user is available.\n\nSend /stop to leave the queue."
        )
    elif status == "matched":
        await message.answer(
            "You are now connected to a chat partner. Send a message to begin.\n\n"
            "Do not share personal details if you want to remain anonymous. "
            "Use /next or /stop at any time."
        )
        await _notify_partner(
            message.bot,
            result.get("partner_id"),
            "You are now connected to a chat partner. Send a message to begin. "
            "Use /next or /stop at any time.",
        )
    elif status == "already_in_chat":
        await message.answer(
            "You are already in an active chat. Send a message, or use /next or /stop."
        )
    else:
        await message.answer(
            "You cannot join matching yet. Please complete the 18+ self-declaration "
            "with /start. Mivelo is for adults only."
        )


@router.message(Command("find"))
async def handle_find(message: Message) -> None:
    if message.from_user is None:
        return
    settings = load_settings()
    allowed, _ = await allow_action(settings.database_path, message.from_user.id, "find", 5)
    if not allowed:
        return
    result = await enqueue_or_match(settings.database_path, message.from_user.id)
    await _present_match_result(message, result)


@router.message(Command("next"))
async def handle_next(message: Message) -> None:
    if message.from_user is None:
        return
    settings = load_settings()
    allowed, _ = await allow_action(settings.database_path, message.from_user.id, "next", 5)
    if not allowed:
        return
    ended = await leave_queue_or_session(settings.database_path, message.from_user.id)
    if ended["status"] == "session_ended":
        await _notify_partner(
            message.bot,
            ended.get("partner_id"),
            "Your chat partner has ended this chat. You can use /find to meet someone new.",
        )
    result = await enqueue_or_match(settings.database_path, message.from_user.id)
    await _present_match_result(message, result)


@router.message(Command("stop"))
async def handle_stop(message: Message) -> None:
    if message.from_user is None:
        return
    settings = load_settings()
    result = await leave_queue_or_session(settings.database_path, message.from_user.id)
    if result["status"] == "session_ended":
        await _notify_partner(
            message.bot,
            result.get("partner_id"),
            "Your chat partner has ended this chat.",
        )
        await message.answer("Your chat has ended. Use /find whenever you want to meet someone new.")
    else:
        await message.answer("You have left the waiting queue. You are not in an active chat.")


@router.message(Command("report"))
async def handle_report(message: Message) -> None:
    if message.from_user is None:
        return
    settings = load_settings()
    result = await report_active_partner(settings.database_path, message.from_user.id)
    if result["status"] == "reported":
        await _notify_partner(
            message.bot,
            result.get("partner_id"),
            "This chat has ended.",
        )
        await message.answer(
            "Your report has been submitted. The chat has ended. "
            "Thank you for helping keep Mivelo safer."
        )
    else:
        await message.answer("You are not in an active chat to report.")


@router.message(Command("block"))
async def handle_block(message: Message) -> None:
    if message.from_user is None:
        return
    settings = load_settings()
    result = await block_active_partner(settings.database_path, message.from_user.id)
    if result["status"] == "blocked":
        await _notify_partner(
            message.bot,
            result.get("partner_id"),
            "This chat has ended.",
        )
        await message.answer(
            "This user has been blocked. The chat has ended, and Mivelo will not match "
            "you with this account again."
        )
    else:
        await message.answer("You are not in an active chat to block.")


@router.message()
async def relay_chat_message(message: Message) -> None:
    """Copy message content without forwarding attribution or sender metadata."""
    if message.from_user is None:
        return
    settings = load_settings()
    partner_id = await get_active_partner(settings.database_path, message.from_user.id)
    if partner_id is None:
        await message.answer("You are not in an active chat. Send /find to meet someone.")
        return
    allowed, _ = await allow_action(settings.database_path, message.from_user.id, "message", 1)
    if not allowed:
        return
    try:
        await message.bot.copy_message(
            chat_id=partner_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )
    except TelegramAPIError:
        # Avoid exposing internals or logging potentially sensitive message content.
        await message.answer(
            "This message could not be delivered. Please try a text message or another format."
        )
