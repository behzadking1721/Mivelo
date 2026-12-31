"""SQLite persistence for Mivelo's first registration and safety milestone."""

from pathlib import Path
from typing import Any

import aiosqlite


async def initialize_database(database_path: Path) -> None:
    """Create the database and apply additive, backward-compatible migrations."""
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                is_adult_confirmed INTEGER NOT NULL DEFAULT 0,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                adult_confirmed_at TEXT
            )
            """
        )

        # Older Mivelo databases may already have the original users table.
        columns = await db.execute_fetchall("PRAGMA table_info(users)")
        existing_columns = {row[1] for row in columns}
        if "adult_confirmed_at" not in existing_columns:
            await db.execute("ALTER TABLE users ADD COLUMN adult_confirmed_at TEXT")

        await db.commit()


async def ensure_user(database_path: Path, telegram_id: int) -> None:
    """Create a minimal user record without storing usernames or profile names."""
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (telegram_id) VALUES (?)",
            (telegram_id,),
        )
        await db.commit()


async def get_user(database_path: Path, telegram_id: int) -> dict[str, Any] | None:
    """Return the minimal stored user record, if it exists."""
    async with aiosqlite.connect(database_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT telegram_id, is_adult_confirmed, is_blocked,
                   created_at, adult_confirmed_at
            FROM users
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def confirm_adult(database_path: Path, telegram_id: int) -> bool:
    """Record the user's explicit 18+ self-declaration."""
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            """
            UPDATE users
            SET is_adult_confirmed = 1,
                adult_confirmed_at = CURRENT_TIMESTAMP
            WHERE telegram_id = ? AND is_blocked = 0
            """,
            (telegram_id,),
        )
        await db.commit()
        return cursor.rowcount == 1


async def is_user_eligible(database_path: Path, telegram_id: int) -> bool:
    """Only adult-confirmed, non-blocked users may proceed to future matching."""
    user = await get_user(database_path, telegram_id)
    return bool(
        user
        and user["is_adult_confirmed"] == 1
        and user["is_blocked"] == 0
    )
