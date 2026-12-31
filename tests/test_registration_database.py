"""Tests for the minimal registration and adult-confirmation data layer."""

import asyncio
import sqlite3

from app.database.db import (
    confirm_adult,
    deny_underage,
    ensure_user,
    get_user,
    initialize_database,
    is_user_eligible,
)


def test_new_user_is_not_eligible_until_adult_confirmation(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 123456)
        user = await get_user(database_path, 123456)

        assert user is not None
        assert user["is_adult_confirmed"] == 0
        assert user["is_blocked"] == 0
        assert await is_user_eligible(database_path, 123456) is False

    asyncio.run(scenario())


def test_adult_confirmation_makes_unblocked_user_eligible(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 123456)

        assert await confirm_adult(database_path, 123456) is True
        assert await is_user_eligible(database_path, 123456) is True

        user = await get_user(database_path, 123456)
        assert user is not None
        assert user["adult_confirmed_at"] is not None

    asyncio.run(scenario())


def test_confirmation_fails_for_unknown_user(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        assert await confirm_adult(database_path, 999999) is False
        assert await is_user_eligible(database_path, 999999) is False

    asyncio.run(scenario())


def test_blocked_user_cannot_confirm_or_be_eligible(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 123456)

        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "UPDATE users SET is_blocked = 1 WHERE telegram_id = ?",
                (123456,),
            )

        assert await confirm_adult(database_path, 123456) is False
        assert await is_user_eligible(database_path, 123456) is False

    asyncio.run(scenario())


def test_initialization_migrates_existing_users_table(tmp_path):
    database_path = tmp_path / "mivelo.db"

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE users (
                telegram_id INTEGER PRIMARY KEY,
                is_adult_confirmed INTEGER NOT NULL DEFAULT 0,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            "INSERT INTO users (telegram_id) VALUES (?)",
            (123456,),
        )

    async def scenario():
        await initialize_database(database_path)
        user = await get_user(database_path, 123456)
        assert user is not None
        assert user["adult_confirmed_at"] is None
        assert user["age_denied_at"] is None
        assert user["is_adult_confirmed"] == 0

    asyncio.run(scenario())



def test_re_registering_blocked_user_does_not_reset_block_or_age_state(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 765432)
        assert await confirm_adult(database_path, 765432) is True

        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "UPDATE users SET is_blocked = 1 WHERE telegram_id = ?",
                (765432,),
            )

        # /start calls ensure_user; an existing blocked account must remain blocked.
        await ensure_user(database_path, 765432)
        user = await get_user(database_path, 765432)

        assert user is not None
        assert user["is_blocked"] == 1
        assert user["is_adult_confirmed"] == 1
        assert await is_user_eligible(database_path, 765432) is False

    asyncio.run(scenario())



def test_underage_denial_persists_and_prevents_confirmation(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 333444)

        assert await deny_underage(database_path, 333444) is True
        user = await get_user(database_path, 333444)
        assert user is not None
        assert user["age_denied_at"] is not None
        assert user["is_adult_confirmed"] == 0
        assert await confirm_adult(database_path, 333444) is False
        assert await is_user_eligible(database_path, 333444) is False

        # Re-running /start registration must not clear the denial.
        await ensure_user(database_path, 333444)
        user = await get_user(database_path, 333444)
        assert user is not None
        assert user["age_denied_at"] is not None
        assert await is_user_eligible(database_path, 333444) is False

    asyncio.run(scenario())
