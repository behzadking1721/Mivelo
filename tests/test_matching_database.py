"""Tests for durable matching queue and active-session operations."""

import asyncio
import sqlite3

from app.database.db import (
    confirm_adult,
    enqueue_or_match,
    ensure_user,
    get_active_chat,
    initialize_database,
    leave_queue_or_session,
)


def test_two_eligible_users_are_matched_atomically(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (101, 202):
            await ensure_user(database_path, user_id)
            assert await confirm_adult(database_path, user_id)

        first = await enqueue_or_match(database_path, 101)
        assert first == {"status": "waiting"}

        second = await enqueue_or_match(database_path, 202)
        assert second["status"] == "matched"
        assert second["partner_id"] == 101

        repeat = await enqueue_or_match(database_path, 101)
        assert repeat["status"] == "already_in_chat"
        assert repeat["session_id"] == second["session_id"]
        assert repeat["partner_id"] == 202

        with sqlite3.connect(database_path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM match_queue").fetchone()[0] == 0
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 2

    asyncio.run(scenario())


def test_ineligible_user_cannot_enter_matching_queue(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 303)

        result = await enqueue_or_match(database_path, 303)
        assert result == {"status": "ineligible"}

        with sqlite3.connect(database_path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM match_queue").fetchone()[0] == 0

    asyncio.run(scenario())


def test_stop_ends_session_and_notifies_partner_id_to_caller(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (111, 222):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 111)
        matched = await enqueue_or_match(database_path, 222)

        stopped = await leave_queue_or_session(database_path, 111)
        assert stopped["status"] == "session_ended"
        assert stopped["session_id"] == matched["session_id"]
        assert stopped["partner_id"] == 222

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 0
            ended_at = connection.execute(
                "SELECT ended_at FROM chat_sessions WHERE session_id = ?",
                (matched["session_id"],),
            ).fetchone()[0]
            assert ended_at is not None

        # A former participant can safely re-enter the queue after stopping.
        again = await enqueue_or_match(database_path, 111)
        assert again["status"] == "waiting"

    asyncio.run(scenario())


def test_stopping_while_waiting_removes_queue_entry(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 404)
        await confirm_adult(database_path, 404)
        assert (await enqueue_or_match(database_path, 404))["status"] == "waiting"

        stopped = await leave_queue_or_session(database_path, 404)
        assert stopped == {"status": "not_in_chat"}

        with sqlite3.connect(database_path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM match_queue").fetchone()[0] == 0

    asyncio.run(scenario())


def test_blocked_waiting_user_is_not_matched(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (505, 606):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        assert (await enqueue_or_match(database_path, 505))["status"] == "waiting"
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "UPDATE users SET is_blocked = 1 WHERE telegram_id = ?",
                (505,),
            )

        result = await enqueue_or_match(database_path, 606)
        assert result == {"status": "waiting"}

        with sqlite3.connect(database_path) as connection:
            queued_ids = [
                row[0] for row in connection.execute(
                    "SELECT telegram_id FROM match_queue"
                ).fetchall()
            ]
            assert queued_ids == [606]

    asyncio.run(scenario())


def test_active_partner_lookup_returns_only_the_other_member(tmp_path):
    from app.database.db import get_active_partner

    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (707, 808):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)
        await enqueue_or_match(database_path, 707)
        await enqueue_or_match(database_path, 808)

        assert await get_active_partner(database_path, 707) == 808
        assert await get_active_partner(database_path, 808) == 707
        assert await get_active_partner(database_path, 909) is None

    asyncio.run(scenario())


def test_concurrent_find_requests_do_not_create_duplicate_sessions(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (1001, 1002):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        results = await asyncio.gather(
            enqueue_or_match(database_path, 1001),
            enqueue_or_match(database_path, 1002),
        )
        assert sorted(result["status"] for result in results) == ["matched", "waiting"]

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 2
            assert connection.execute(
                "SELECT COUNT(*) FROM chat_sessions WHERE ended_at IS NULL"
            ).fetchone()[0] == 1
            assert connection.execute(
                "SELECT COUNT(*) FROM match_queue"
            ).fetchone()[0] == 0

    asyncio.run(scenario())



def test_active_chat_returns_both_session_and_partner_ids(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (1111, 2222):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 1111)
        matched = await enqueue_or_match(database_path, 2222)

        assert await get_active_chat(database_path, 1111) == {
            "session_id": matched["session_id"],
            "partner_id": 2222,
        }
        assert await get_active_chat(database_path, 2222) == {
            "session_id": matched["session_id"],
            "partner_id": 1111,
        }
        await leave_queue_or_session(database_path, 1111)
        assert await get_active_chat(database_path, 2222) is None

    asyncio.run(scenario())


def test_waiting_queue_survives_database_reinitialization(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        await ensure_user(database_path, 3001)
        await confirm_adult(database_path, 3001)
        assert await enqueue_or_match(database_path, 3001) == {"status": "waiting"}

        # Simulate a process restart: close all connections, then initialize again.
        await initialize_database(database_path)

        with sqlite3.connect(database_path) as connection:
            queued = connection.execute(
                "SELECT telegram_id FROM match_queue"
            ).fetchall()
        assert queued == [(3001,)]

        # A new eligible user should still match with the person who was waiting.
        await ensure_user(database_path, 3002)
        await confirm_adult(database_path, 3002)
        matched = await enqueue_or_match(database_path, 3002)
        assert matched["status"] == "matched"
        assert matched["partner_id"] == 3001

    asyncio.run(scenario())


def test_active_session_survives_database_reinitialization(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (4001, 4002):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 4001)
        matched = await enqueue_or_match(database_path, 4002)
        assert matched["status"] == "matched"

        # Re-running initialization must not discard the active session.
        await initialize_database(database_path)

        assert await get_active_chat(database_path, 4001) == {
            "session_id": matched["session_id"],
            "partner_id": 4002,
        }
        assert await get_active_chat(database_path, 4002) == {
            "session_id": matched["session_id"],
            "partner_id": 4001,
        }

        # The restored session remains manageable after restart.
        ended = await leave_queue_or_session(database_path, 4001)
        assert ended == {
            "status": "session_ended",
            "session_id": matched["session_id"],
            "partner_id": 4002,
        }
        assert await get_active_chat(database_path, 4002) is None

    asyncio.run(scenario())


def test_database_initialization_is_idempotent_for_existing_queue_and_sessions(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (5001, 5002, 5003):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 5001)
        matched = await enqueue_or_match(database_path, 5002)
        await enqueue_or_match(database_path, 5003)

        await initialize_database(database_path)
        await initialize_database(database_path)

        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0] == 3
            assert connection.execute(
                "SELECT COUNT(*) FROM chat_sessions WHERE ended_at IS NULL"
            ).fetchone()[0] == 1
            assert connection.execute(
                "SELECT COUNT(*) FROM active_session_members"
            ).fetchone()[0] == 2
            assert connection.execute(
                "SELECT COUNT(*) FROM match_queue"
            ).fetchone()[0] == 1

        assert await get_active_chat(database_path, 5001) == {
            "session_id": matched["session_id"],
            "partner_id": 5002,
        }

    asyncio.run(scenario())
