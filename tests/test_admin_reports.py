"""Tests for the read-only moderation report inbox data access."""

import asyncio
import sqlite3

import pytest

from app.database.db import (
    confirm_adult,
    enqueue_or_match,
    ensure_user,
    get_recent_reports,
    initialize_database,
    report_active_partner,
)


def test_recent_reports_are_bounded_and_contain_metadata_only(tmp_path):
    database_path = tmp_path / "mivelo.db"

    async def scenario():
        await initialize_database(database_path)
        for user_id in (111, 222, 333, 444):
            await ensure_user(database_path, user_id)
            await confirm_adult(database_path, user_id)

        await enqueue_or_match(database_path, 111)
        await enqueue_or_match(database_path, 222)
        await report_active_partner(database_path, 111)
        await enqueue_or_match(database_path, 333)
        await enqueue_or_match(database_path, 444)
        await report_active_partner(database_path, 333)

        reports = await get_recent_reports(database_path, limit=1)
        assert len(reports) == 1
        assert set(reports[0]) == {
            "report_id", "reporter_id", "reported_id", "session_id", "created_at"
        }
        assert reports[0]["reporter_id"] == 333

        with sqlite3.connect(database_path) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(user_reports)")}
            assert "message_text" not in columns
            assert "username" not in columns

    asyncio.run(scenario())


def test_recent_reports_reject_invalid_limits(tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(get_recent_reports(tmp_path / "missing.db", limit=0))
    with pytest.raises(ValueError):
        asyncio.run(get_recent_reports(tmp_path / "missing.db", limit=51))
