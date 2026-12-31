"""Tests for privacy-minimal reporting, blocking, and match exclusions."""

import asyncio
import sqlite3

from app.database.db import (
    block_active_partner,
    confirm_adult,
    enqueue_or_match,
    ensure_user,
    initialize_database,
    report_active_partner,
)


def test_report_records_minimal_metadata_and_ends_session(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (101, 202):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 101)
        matched = await enqueue_or_match(database_path, 202)
        result = await report_active_partner(database_path, 101)

        assert result == {
            "status": "reported",
            "partner_id": 202,
            "session_id": matched["session_id"],
        }
        with sqlite3.connect(database_path) as connection:
            report = connection.execute(
                "SELECT reporter_id, reported_id, session_id FROM user_reports"
            ).fetchone()
            assert report == (101, 202, matched["session_id"])
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 0
            assert connection.execute(
                "SELECT ended_at FROM chat_sessions WHERE session_id = ?",
                (matched["session_id"],),
            ).fetchone()[0] is not None

            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(user_reports)")
            }
            assert "message_text" not in columns
            assert "username" not in columns

    asyncio.run(scenario())


def test_block_ends_session_and_prevents_future_matching_in_both_directions(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (303, 404):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 303)
        await enqueue_or_match(database_path, 404)
        result = await block_active_partner(database_path, 303)

        assert result["status"] == "blocked"
        assert result["partner_id"] == 404

        first = await enqueue_or_match(database_path, 303)
        second = await enqueue_or_match(database_path, 404)
        assert first["status"] == "waiting"
        assert second["status"] == "waiting"

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT blocker_id, blocked_id FROM user_blocks"
            ).fetchall() == [(303, 404)]
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 0

    asyncio.run(scenario())


def test_existing_reverse_block_also_prevents_matching(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (505, 606):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "INSERT INTO user_blocks (blocker_id, blocked_id) VALUES (?, ?)",
                (606, 505),
            )

        assert (await enqueue_or_match(database_path, 505))["status"] == "waiting"
        assert (await enqueue_or_match(database_path, 606))["status"] == "waiting"

    asyncio.run(scenario())


def test_moderation_commands_without_active_chat_do_not_create_records(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 707)

        from app.database.db import block_active_partner, report_active_partner

        assert await report_active_partner(database_path, 707) == {"status": "not_in_chat"}
        assert await block_active_partner(database_path, 707) == {"status": "not_in_chat"}

        with sqlite3.connect(database_path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM user_reports").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM user_blocks").fetchone()[0] == 0

    asyncio.run(scenario())



def test_single_report_does_not_automatically_ban_reported_user(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (808, 909, 1001):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 808)
        matched = await enqueue_or_match(database_path, 909)
        await report_active_partner(database_path, 808)

        # A report is retained as moderation metadata; it is not an automatic ban.
        assert (await enqueue_or_match(database_path, 909))["status"] == "waiting"
        next_match = await enqueue_or_match(database_path, 1001)

        assert next_match == {
            "status": "matched",
            "session_id": next_match["session_id"],
            "partner_id": 909,
        }
        assert next_match["session_id"] != matched["session_id"]

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM user_reports WHERE reported_id = ?",
                (909,),
            ).fetchone()[0] == 1
            assert connection.execute(
                "SELECT is_blocked FROM users WHERE telegram_id = ?",
                (909,),
            ).fetchone()[0] == 0

    asyncio.run(scenario())
