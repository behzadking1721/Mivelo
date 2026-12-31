"""Tests for message relay without forwarding sender attribution."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.database.db import (
    confirm_adult,
    enqueue_or_match,
    ensure_user,
    initialize_database,
)
from app.handlers import chat


def test_relay_copies_message_to_active_partner_without_forwarding(tmp_path, monkeypatch):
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
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=202),
            chat=SimpleNamespace(id=202),
            message_id=987,
            bot=bot,
            answer=AsyncMock(),
        )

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
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=303),
            chat=SimpleNamespace(id=303),
            message_id=654,
            bot=bot,
            answer=AsyncMock(),
        )

        await chat.relay_chat_message(message)

        bot.copy_message.assert_not_awaited()
        message.answer.assert_awaited_once()

    asyncio.run(scenario())
