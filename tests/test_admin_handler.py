"""Authorization and output tests for the admin report command."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.handlers import admin


class FakeMessage:
    def __init__(self, user_id):
        self.from_user = SimpleNamespace(id=user_id) if user_id is not None else None
        self.chat = SimpleNamespace(type="private")
        self.responses = []

    async def answer(self, text):
        self.responses.append(text)


def test_reports_command_denies_non_admin(monkeypatch, tmp_path):
    async def scenario():
        settings = SimpleNamespace(database_path=Path(tmp_path / "mivelo.db"), admin_ids=(100,))
        monkeypatch.setattr(admin, "load_settings", lambda: settings)

        async def unexpected_lookup(*args, **kwargs):
            raise AssertionError("Database must not be queried for unauthorized users.")

        monkeypatch.setattr(admin, "get_recent_reports", unexpected_lookup)
        message = FakeMessage(200)
        await admin.handle_reports(message)

        assert len(message.responses) == 1
        assert "authorized" in message.responses[0].lower()

    asyncio.run(scenario())


def test_reports_command_shows_metadata_only_to_admin(monkeypatch, tmp_path):
    async def scenario():
        settings = SimpleNamespace(database_path=Path(tmp_path / "mivelo.db"), admin_ids=(100,))
        monkeypatch.setattr(admin, "load_settings", lambda: settings)

        async def fake_reports(*args, **kwargs):
            assert kwargs == {"limit": 10}
            return [{
                "report_id": 7,
                "reporter_id": 101,
                "reported_id": 202,
                "session_id": "session-7",
                "created_at": "2027-01-01 10:00:00",
            }]

        monkeypatch.setattr(admin, "get_recent_reports", fake_reports)
        message = FakeMessage(100)
        await admin.handle_reports(message)

        output = message.responses[0]
        assert "#7" in output
        assert "reporter: 101" in output
        assert "reported: 202" in output
        assert "session-7" in output
        assert "automatic bans" in output
        assert "message content" in output.lower()
        assert "secret message" not in output.lower()
        assert "username" not in output.lower()

    asyncio.run(scenario())


def test_reports_command_handles_user_without_sender(monkeypatch):
    async def scenario():
        message = FakeMessage(None)
        await admin.handle_reports(message)
        assert message.responses == []

    asyncio.run(scenario())


def test_reports_command_handles_empty_inbox(monkeypatch, tmp_path):
    async def scenario():
        settings = SimpleNamespace(database_path=Path(tmp_path / "mivelo.db"), admin_ids=(100,))
        monkeypatch.setattr(admin, "load_settings", lambda: settings)

        async def fake_reports(*args, **kwargs):
            return []

        monkeypatch.setattr(admin, "get_recent_reports", fake_reports)
        message = FakeMessage(100)
        await admin.handle_reports(message)
        assert message.responses == ["There are no moderation reports yet."]

    asyncio.run(scenario())



def test_reports_command_rejects_group_chat_before_loading_settings(monkeypatch):
    async def scenario():
        message = FakeMessage(100)
        message.chat.type = "group"

        def unexpected_settings():
            raise AssertionError("Settings must not be loaded for group requests.")

        monkeypatch.setattr(admin, "load_settings", unexpected_settings)
        await admin.handle_reports(message)

        assert len(message.responses) == 1
        assert "private chat" in message.responses[0].lower()

    asyncio.run(scenario())
