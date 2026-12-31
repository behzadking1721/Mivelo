"""Private-chat-only guards for onboarding and account controls."""

import asyncio
from types import SimpleNamespace

from app.handlers import commands, start


class FakeMessage:
    def __init__(self, chat_type="group", user_id=123):
        self.chat = SimpleNamespace(type=chat_type)
        self.from_user = SimpleNamespace(id=user_id)
        self.responses = []

    async def answer(self, text, **kwargs):
        self.responses.append((text, kwargs))


class FakeCallback:
    def __init__(self, chat_type="group", user_id=123, data="age:confirm"):
        self.message = SimpleNamespace(chat=SimpleNamespace(type=chat_type))
        self.from_user = SimpleNamespace(id=user_id)
        self.data = data
        self.responses = []

    async def answer(self, text, **kwargs):
        self.responses.append((text, kwargs))


def test_start_rejects_group_without_creating_user(monkeypatch):
    async def scenario():
        def unexpected_settings():
            raise AssertionError("Group /start must not access application settings.")

        monkeypatch.setattr(start, "load_settings", unexpected_settings)
        message = FakeMessage()
        await start.handle_start(message)

        assert len(message.responses) == 1
        assert "private chat" in message.responses[0][0].lower()

    asyncio.run(scenario())


def test_age_confirmation_callback_rejects_group(monkeypatch):
    async def scenario():
        def unexpected_settings():
            raise AssertionError("Group callback must not access the database.")

        monkeypatch.setattr(start, "load_settings", unexpected_settings)
        callback = FakeCallback(data="age:confirm")
        await start.handle_adult_confirmation(callback)

        assert "private chat" in callback.responses[0][0].lower()
        assert callback.responses[0][1]["show_alert"] is True

    asyncio.run(scenario())


def test_underage_denial_callback_rejects_group(monkeypatch):
    async def scenario():
        def unexpected_settings():
            raise AssertionError("Group callback must not access the database.")

        monkeypatch.setattr(start, "load_settings", unexpected_settings)
        callback = FakeCallback(data="age:deny")
        await start.handle_underage_denial(callback)

        assert "private chat" in callback.responses[0][0].lower()

    asyncio.run(scenario())


def test_delete_account_command_rejects_group(monkeypatch):
    async def scenario():
        message = FakeMessage()

        def unexpected_settings():
            raise AssertionError("Group command must not access account settings.")

        monkeypatch.setattr(commands, "load_settings", unexpected_settings)
        await commands.handle_delete_account(message)

        assert len(message.responses) == 1
        assert "private chat" in message.responses[0][0].lower()
        assert "reply_markup" not in message.responses[0][1]

    asyncio.run(scenario())


def test_delete_confirmation_callback_rejects_group(monkeypatch):
    async def scenario():
        callback = FakeCallback(data="account:delete:123")

        def unexpected_settings():
            raise AssertionError("Group callback must not access account data.")

        monkeypatch.setattr(commands, "load_settings", unexpected_settings)
        await commands.handle_delete_account_confirmation(callback)

        assert "private chat" in callback.responses[0][0].lower()
        assert callback.responses[0][1]["show_alert"] is True

    asyncio.run(scenario())


def test_profile_and_settings_commands_reject_group(monkeypatch):
    async def scenario():
        profile = FakeMessage()
        settings = FakeMessage()

        def unexpected_settings():
            raise AssertionError("Group account commands must not access settings.")

        monkeypatch.setattr(commands, "load_settings", unexpected_settings)
        await commands.handle_profile(profile)
        await commands.handle_settings(settings)

        assert "private chat" in profile.responses[0][0].lower()
        assert "private chat" in settings.responses[0][0].lower()

    asyncio.run(scenario())
