"""Tests for privacy-conscious message relay behavior."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramAPIError
from aiogram.methods import CopyMessage, SendMessage

from app.database.db import (
    confirm_adult,
    enqueue_or_match,
    ensure_user,
    initialize_database,
)
from app.handlers import chat


def _message(user_id, bot, *, text="hello", forward_origin=None):
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(id=user_id, type="private"),
        message_id=987,
        text=text,
        forward_origin=forward_origin,
        bot=bot,
        answer=AsyncMock(),
    )


def test_relay_copies_plain_text_to_active_partner_without_forwarding(tmp_path, monkeypatch):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (101, 202):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)
        await enqueue_or_match(database_path, 101)
        await enqueue_or_match(database_path, 202)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        bot = SimpleNamespace(copy_message=AsyncMock())
        message = _message(202, bot)

        await chat.relay_chat_message(message)

        bot.copy_message.assert_awaited_once_with(
            chat_id=101,
            from_chat_id=202,
            message_id=987,
        )
        message.answer.assert_not_awaited()

    asyncio.run(scenario())


def test_relay_does_not_send_when_user_has_no_active_partner(tmp_path, monkeypatch):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 303)
        await confirm_adult(database_path, 303)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        bot = SimpleNamespace(copy_message=AsyncMock())
        message = _message(303, bot)

        await chat.relay_chat_message(message)

        bot.copy_message.assert_not_awaited()
        message.answer.assert_awaited_once()

    asyncio.run(scenario())


def test_relay_rejects_non_text_payloads(tmp_path, monkeypatch):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (404, 405):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)
        await enqueue_or_match(database_path, 404)
        await enqueue_or_match(database_path, 405)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        bot = SimpleNamespace(copy_message=AsyncMock())
        message = _message(405, bot, text=None)

        await chat.relay_chat_message(message)

        bot.copy_message.assert_not_awaited()
        message.answer.assert_awaited_once()
        assert "plain text" in message.answer.await_args.args[0]

    asyncio.run(scenario())


def test_relay_rejects_forwarded_text(tmp_path, monkeypatch):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (505, 506):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)
        await enqueue_or_match(database_path, 505)
        await enqueue_or_match(database_path, 506)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        bot = SimpleNamespace(copy_message=AsyncMock())
        message = _message(506, bot, text="forwarded text", forward_origin=object())

        await chat.relay_chat_message(message)

        bot.copy_message.assert_not_awaited()
        message.answer.assert_awaited_once()

    asyncio.run(scenario())


def test_relay_rechecks_chat_before_delivery(tmp_path, monkeypatch):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 606)
        await ensure_user(database_path, 607)
        await confirm_adult(database_path, 606)
        await confirm_adult(database_path, 607)
        await enqueue_or_match(database_path, 606)
        await enqueue_or_match(database_path, 607)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        monkeypatch.setattr(
            chat,
            "get_active_chat",
            AsyncMock(side_effect=[
                {"session_id": 1, "partner_id": 606},
                {"session_id": 2, "partner_id": 606},
            ]),
        )
        bot = SimpleNamespace(copy_message=AsyncMock())
        message = _message(607, bot)

        await chat.relay_chat_message(message)

        bot.copy_message.assert_not_awaited()
        message.answer.assert_awaited_once()
        assert "changed or ended" in message.answer.await_args.args[0]

    asyncio.run(scenario())

def test_session_lock_is_shared_per_session_and_separate_between_sessions():
    first = chat.session_lock(9001)
    same = chat.session_lock(9001)
    other = chat.session_lock(9002)

    assert first is same
    assert first is not other



def test_relay_handles_telegram_delivery_error_without_exposing_details(tmp_path, monkeypatch, caplog):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (707, 708):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)
        await enqueue_or_match(database_path, 707)
        await enqueue_or_match(database_path, 708)

        monkeypatch.setattr(
            chat,
            "load_settings",
            lambda: SimpleNamespace(database_path=database_path),
        )
        bot = SimpleNamespace(
            copy_message=AsyncMock(
                side_effect=TelegramAPIError(
                    method=CopyMessage(chat_id=707, from_chat_id=708, message_id=987),
                    message="temporary transport failure with private details",
                )
            )
        )
        message = _message(708, bot)

        await chat.relay_chat_message(message)

        bot.copy_message.assert_awaited_once()
        message.answer.assert_awaited_once_with(
            "This message could not be delivered. Please try again."
        )

    asyncio.run(scenario())
    assert "Anonymous message delivery failed (TelegramAPIError)." in caplog.text
    assert "private details" not in caplog.text
    assert "708" not in caplog.text


def test_partner_notification_failure_is_swallowed_and_privacy_safe(caplog):
    async def scenario():
        bot = SimpleNamespace(
            send_message=AsyncMock(
                side_effect=TelegramAPIError(
                    method=SendMessage(chat_id=909, text="private notification"),
                    message="temporary transport failure with private details",
                )
            )
        )
        await chat._notify_partner(bot, 909, "private notification")

        bot.send_message.assert_awaited_once_with(909, "private notification")

    asyncio.run(scenario())
    assert "Partner notification failed (TelegramAPIError)." in caplog.text
    assert "private details" not in caplog.text
    assert "909" not in caplog.text
