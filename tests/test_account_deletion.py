"""Tests for privacy-focused account deletion."""

import asyncio
import sqlite3

from app.database.db import (
    confirm_adult,
    delete_user_account,
    enqueue_or_match,
    ensure_user,
    initialize_database,
)


def test_delete_account_ends_active_chat_and_cleans_user_data(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (101, 202):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 101)
        matched = await enqueue_or_match(database_path, 202)

        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "INSERT INTO user_action_cooldowns "
                "(telegram_id, action, last_allowed_at) VALUES (?, ?, ?)",
                (101, "find", 100.0),
            )
            connection.execute(
                "INSERT INTO user_blocks (blocker_id, blocked_id) VALUES (?, ?)",
                (202, 101),
            )
            connection.execute(
                "INSERT INTO user_reports (reporter_id, reported_id, session_id) "
                "VALUES (?, ?, ?)",
                (202, 101, matched["session_id"]),
            )

        result = await delete_user_account(database_path, 101)
        assert result == {"status": "deleted", "partner_id": 202}

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM users WHERE telegram_id = 101"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM match_queue WHERE telegram_id = 101"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM user_action_cooldowns WHERE telegram_id = 101"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM user_blocks WHERE blocker_id = 101 OR blocked_id = 101"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM user_reports WHERE reporter_id = 101 OR reported_id = 101"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members WHERE session_id = ?",
                (matched["session_id"],),
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT ended_at FROM chat_sessions WHERE session_id = ?",
                (matched["session_id"],),
            ).fetchone()[0] is not None

    asyncio.run(scenario())


def test_delete_account_works_before_any_rate_limited_action(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 303)

        result = await delete_user_account(database_path, 303)
        assert result == {"status": "deleted", "partner_id": None}

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM users WHERE telegram_id = 303"
            ).fetchone()[0] == 0

    asyncio.run(scenario())


def test_delete_unknown_account_is_safe(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        result = await delete_user_account(database_path, 404)
        assert result == {"status": "not_found", "partner_id": None}

    asyncio.run(scenario())
