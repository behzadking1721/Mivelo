"""Anonymous matching, session controls, and privacy-preserving message relay."""

import asyncio
import logging
import weakref

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from app.config import load_settings
from app.database.rate_limits import allow_action
from app.database.db import (
    block_active_partner,
    enqueue_or_match,
    get_active_chat,
    leave_queue_or_session,
    report_active_partner,
)

router = Router()
logger = logging.getLogger(__name__)

# A session lock serializes relay and session-ending actions in this bot process.
# The database session ID is checked again after acquiring the lock.
_session_locks: weakref.WeakValueDictionary[int, asyncio.Lock] = weakref.WeakValueDictionary()


def session_lock(session_id: int) -> asyncio.Lock:
    return _session_locks.setdefault(session_id, asyncio.Lock())


async def _require_private_chat(message: Message) -> bool:
    if message.chat.type != "private":
        await message.answer("Please use Mivelo in a private chat with the bot.")
        return False
    return True


async def _notify_partner(bot, partner_id: int | None, text: str) -> None:
    if partner_id is None:
        return
    try:
        await bot.send_message(partner_id, text)
    except TelegramAPIError as exc:
        # Log only the exception class; never log message bodies or participant IDs.
        logger.warning("Partner notification failed (%s).", type(exc).__name__)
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
            "You are now connected to a chat partner. Send a text message to begin.\n\n"
            "Privacy reminder: Mivelo does not reveal your Telegram profile through "
            "message forwarding, but anything you write can identify you. Do not share "
            "your name, phone number, address, accounts, links, or other personal details. "
            "Only text messages are currently supported. Use /next or /stop at any time."
        )
        await _notify_partner(
            message.bot,
            result.get("partner_id"),
            "You are now connected to a chat partner. Send a text message to begin. "
            "Remember not to share personal details. Only text messages are supported. "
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
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    allowed, remaining = await allow_action(
        settings.database_path, message.from_user.id, "find", 5
    )
    if not allowed:
        await message.answer(
            f"Please wait {max(1, int(remaining + 0.999))} second(s) before using /find again."
        )
        return
    result = await enqueue_or_match(settings.database_path, message.from_user.id)
    await _present_match_result(message, result)


@router.message(Command("next"))
async def handle_next(message: Message) -> None:
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    allowed, remaining = await allow_action(
        settings.database_path, message.from_user.id, "next", 5
    )
    if not allowed:
        await message.answer(
            f"Please wait {max(1, int(remaining + 0.999))} second(s) before using /next again."
        )
        return

    active = await get_active_chat(settings.database_path, message.from_user.id)
    if active:
        async with session_lock(active["session_id"]):
            current = await get_active_chat(settings.database_path, message.from_user.id)
            if current and current["session_id"] == active["session_id"]:
                ended = await leave_queue_or_session(
                    settings.database_path, message.from_user.id
                )
                if ended["status"] == "session_ended":
                    await _notify_partner(
                        message.bot,
                        ended.get("partner_id"),
                        "Your chat partner has ended this chat. You can use /find to meet someone new.",
                    )
    else:
        await leave_queue_or_session(settings.database_path, message.from_user.id)

    result = await enqueue_or_match(settings.database_path, message.from_user.id)
    await _present_match_result(message, result)


@router.message(Command("stop"))
async def handle_stop(message: Message) -> None:
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    active = await get_active_chat(settings.database_path, message.from_user.id)
    if active:
        async with session_lock(active["session_id"]):
            current = await get_active_chat(settings.database_path, message.from_user.id)
            if current and current["session_id"] == active["session_id"]:
                result = await leave_queue_or_session(
                    settings.database_path, message.from_user.id
                )
            else:
                result = {"status": "not_in_chat"}
    else:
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
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    active = await get_active_chat(settings.database_path, message.from_user.id)
    if active:
        async with session_lock(active["session_id"]):
            current = await get_active_chat(settings.database_path, message.from_user.id)
            if current and current["session_id"] == active["session_id"]:
                result = await report_active_partner(
                    settings.database_path, message.from_user.id
                )
            else:
                result = {"status": "not_in_chat"}
    else:
        result = await report_active_partner(settings.database_path, message.from_user.id)

    if result["status"] == "reported":
        await _notify_partner(message.bot, result.get("partner_id"), "This chat has ended.")
        await message.answer(
            "Your report has been submitted. The chat has ended. "
            "Thank you for helping keep Mivelo safer."
        )
    else:
        await message.answer("You are not in an active chat to report.")


@router.message(Command("block"))
async def handle_block(message: Message) -> None:
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    active = await get_active_chat(settings.database_path, message.from_user.id)
    if active:
        async with session_lock(active["session_id"]):
            current = await get_active_chat(settings.database_path, message.from_user.id)
            if current and current["session_id"] == active["session_id"]:
                result = await block_active_partner(
                    settings.database_path, message.from_user.id
                )
            else:
                result = {"status": "not_in_chat"}
    else:
        result = await block_active_partner(settings.database_path, message.from_user.id)

    if result["status"] == "blocked":
        await _notify_partner(message.bot, result.get("partner_id"), "This chat has ended.")
        await message.answer(
            "This user has been blocked. The chat has ended, and Mivelo will not match "
            "you with this account again."
        )
    else:
        await message.answer("You are not in an active chat to block.")


@router.message()
async def relay_chat_message(message: Message) -> None:
    """Relay plain text only, while binding delivery to the original session."""
    if not await _require_private_chat(message):
        return
    if message.from_user is None:
        return
    settings = load_settings()
    active = await get_active_chat(settings.database_path, message.from_user.id)
    if active is None:
        await message.answer("You are not in an active chat. Send /find to meet someone.")
        return

    if message.text is None or message.forward_origin is not None:
        await message.answer(
            "For privacy, Mivelo currently accepts plain text messages only. "
            "Media, contacts, locations, and forwarded messages are not supported. "
            "Please remove any personal details before sending text."
        )
        return

    # Hold the original session's lock through the Telegram API call. /stop,
    # /next, /report, and /block use the same lock before ending that session.
    async with session_lock(active["session_id"]):
        current = await get_active_chat(settings.database_path, message.from_user.id)
        if (
            current is None
            or current["session_id"] != active["session_id"]
            or current["partner_id"] != active["partner_id"]
        ):
            await message.answer(
                "Your chat has changed or ended. Send /find if you want to meet someone new."
            )
            return

        allowed, remaining = await allow_action(
            settings.database_path, message.from_user.id, "message", 1
        )
        if not allowed:
            await message.answer(
                f"Please wait {max(1, int(remaining + 0.999))} second(s) before sending another message."
            )
            return

        try:
            await message.bot.copy_message(
                chat_id=active["partner_id"],
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
        except TelegramAPIError as exc:
            # Keep delivery errors observable without logging message content or chat IDs.
            logger.warning("Anonymous message delivery failed (%s).", type(exc).__name__)
            await message.answer("This message could not be delivered. Please try again.")
