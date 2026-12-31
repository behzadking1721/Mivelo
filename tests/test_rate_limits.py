"""Tests for persistent, atomic action cooldowns."""

import asyncio
import sqlite3

from app.database.rate_limits import allow_action


def test_cooldown_allows_first_action_and_rejects_repeats(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        first = await allow_action(database_path, 101, "message", 1, now=100)
        repeated = await allow_action(database_path, 101, "message", 1, now=100.5)
        boundary = await allow_action(database_path, 101, "message", 1, now=101)

        assert first == (True, 0.0)
        assert repeated[0] is False
        assert repeated[1] == 0.5
        assert boundary == (True, 0.0)

    asyncio.run(scenario())


def test_cooldowns_are_separate_per_user_and_action(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        assert (await allow_action(database_path, 101, "find", 5, now=10))[0]
        assert (await allow_action(database_path, 101, "next", 5, now=10))[0]
        assert (await allow_action(database_path, 202, "find", 5, now=10))[0]
        assert not (await allow_action(database_path, 101, "find", 5, now=11))[0]

    asyncio.run(scenario())


def test_cooldown_persists_in_sqlite_between_calls(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        assert (await allow_action(database_path, 303, "message", 1, now=50))[0]
        # A separate call opens a fresh connection, as it would after a restart.
        allowed, remaining = await allow_action(
            database_path, 303, "message", 1, now=50.25
        )
        assert not allowed
        assert remaining == 0.75

        with sqlite3.connect(database_path) as connection:
            rows = connection.execute(
                "SELECT telegram_id, action FROM user_action_cooldowns"
            ).fetchall()
        assert rows == [(303, "message")]

    asyncio.run(scenario())


def test_concurrent_calls_only_allow_one_action(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        results = await asyncio.gather(
            *[
                allow_action(database_path, 404, "find", 5, now=100)
                for _ in range(8)
            ]
        )
        assert sum(1 for allowed, _ in results if allowed) == 1

    asyncio.run(scenario())


def test_invalid_negative_cooldown_is_rejected(tmp_path):
    async def scenario():
        try:
            await allow_action(tmp_path / "mivelo.db", 505, "find", -1, now=1)
        except ValueError as exc:
            assert "non-negative" in str(exc)
        else:
            raise AssertionError("Expected ValueError")

    asyncio.run(scenario())
