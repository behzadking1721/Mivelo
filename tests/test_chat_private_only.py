"""Tests that chat features are unavailable in group chats."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.handlers import chat


@pytest.mark.parametrize(
    "handler",
    [
        chat.handle_find,
        chat.handle_next,
        chat.handle_stop,
        chat.handle_report,
        chat.handle_block,
        chat.relay_chat_message,
    ],
)
def test_chat_handlers_reject_group_messages_before_database_access(handler, monkeypatch):
    def unexpected_settings_load():
        raise AssertionError("Group messages must be rejected before database access.")

    monkeypatch.setattr(chat, "load_settings", unexpected_settings_load)
    message = SimpleNamespace(
        chat=SimpleNamespace(type="supergroup", id=-100123),
        from_user=SimpleNamespace(id=123),
        answer=AsyncMock(),
    )

    asyncio.run(handler(message))

    message.answer.assert_awaited_once_with(
        "Please use Mivelo in a private chat with the bot."
    )
