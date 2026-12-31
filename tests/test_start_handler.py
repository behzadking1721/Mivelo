"""Tests for the start and age self-declaration handlers."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.handlers import start


class FakeMessage:
    def __init__(self, user_id=123):
        self.from_user = SimpleNamespace(id=user_id)
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append((text, kwargs))


class FakeCallback:
    def __init__(self, user_id=123):
        self.from_user = SimpleNamespace(id=user_id)
        self.answers = []
        self.message = SimpleNamespace(edited_text=None)

        async def edit_text(text):
            self.message.edited_text = text

        self.message.edit_text = edit_text

    async def answer(self, text, **kwargs):
        self.answers.append((text, kwargs))


def test_start_does_not_offer_age_confirmation_after_underage_denial(monkeypatch, tmp_path):
    async def scenario():
        settings = SimpleNamespace(database_path=Path(tmp_path / "mivelo.db"))
        monkeypatch.setattr(start, "load_settings", lambda: settings)
        monkeypatch.setattr(start, "ensure_user", async_noop)
        monkeypatch.setattr(
            start,
            "get_user",
            lambda *args: async_value({
                "is_blocked": 0,
                "is_adult_confirmed": 0,
                "age_denied_at": "2027-01-01 10:00:00",
            }),
        )
        monkeypatch.setattr(start, "is_user_eligible", async_false)

        message = FakeMessage()
        await start.handle_start(message)

        assert len(message.answers) == 1
        assert "adults-only" in message.answers[0][0]
        assert "18 or older" not in message.answers[0][0]
        assert "reply_markup" not in message.answers[0][1]

    asyncio.run(scenario())


def test_underage_callback_persists_denial(monkeypatch, tmp_path):
    async def scenario():
        settings = SimpleNamespace(database_path=Path(tmp_path / "mivelo.db"))
        calls = []

        async def fake_deny(path, user_id):
            calls.append((path, user_id))
            return True

        monkeypatch.setattr(start, "load_settings", lambda: settings)
        monkeypatch.setattr(start, "deny_underage", fake_deny)

        callback = FakeCallback(456)
        await start.handle_underage_denial(callback)

        assert calls == [(settings.database_path, 456)]
        assert callback.message.edited_text is not None
        assert "adults-only" in callback.message.edited_text

    asyncio.run(scenario())


async def async_noop(*args, **kwargs):
    return None


async def async_value(value):
    return value


async def async_false(*args, **kwargs):
    return False
