"""Tests for verified SQLite backup creation."""

import asyncio
import sqlite3

import pytest

from app.database.backup import create_backup
from app.database.db import confirm_adult, ensure_user, initialize_database


def test_backup_contains_consistent_database_snapshot(tmp_path):
    database_path = tmp_path / "data" / "mivelo.db"
    backup_directory = tmp_path / "private-backups"

    async def seed_database():
        await initialize_database(database_path)
        await ensure_user(database_path, 123456)
        await confirm_adult(database_path, 123456)

    asyncio.run(seed_database())

    backup_path = create_backup(database_path, backup_directory)

    assert backup_path.parent == backup_directory.resolve()
    assert backup_path.is_file()
    assert backup_path.stat().st_size > 0
    with sqlite3.connect(backup_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        row = db.execute(
            "SELECT telegram_id, is_adult_confirmed FROM users"
        ).fetchone()
        assert row == (123456, 1)


def test_backup_can_be_opened_as_an_independent_restore_copy(tmp_path):
    database_path = tmp_path / "mivelo.db"
    restore_path = tmp_path / "restored.db"

    async def seed_database():
        await initialize_database(database_path)
        await ensure_user(database_path, 222333)

    asyncio.run(seed_database())
    backup_path = create_backup(database_path, tmp_path / "backups")

    with sqlite3.connect(backup_path) as backup, sqlite3.connect(restore_path) as restored:
        backup.backup(restored)
        assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert restored.execute(
            "SELECT telegram_id FROM users"
        ).fetchone() == (222333,)


def test_backup_rejects_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_backup(tmp_path / "missing.db", tmp_path / "backups")
