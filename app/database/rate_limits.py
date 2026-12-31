"""Persistent per-user cooldowns for chat actions and relayed messages."""

import time
from pathlib import Path

import aiosqlite


async def allow_action(
    database_path: Path,
    telegram_id: int,
    action: str,
    cooldown_seconds: float,
    *,
    now: float | None = None,
) -> tuple[bool, float]:
    """Atomically allow an action after its cooldown; store no message content."""
    if cooldown_seconds < 0:
        raise ValueError("cooldown_seconds must be non-negative")
    timestamp = time.time() if now is None else float(now)

    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS user_action_cooldowns (
                telegram_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                last_allowed_at REAL NOT NULL,
                PRIMARY KEY (telegram_id, action)
            )
            """
        )
        await db.execute("BEGIN IMMEDIATE")
        cursor = await db.execute(
            """
            SELECT last_allowed_at
            FROM user_action_cooldowns
            WHERE telegram_id = ? AND action = ?
            """,
            (telegram_id, action),
        )
        row = await cursor.fetchone()

        if row is not None:
            elapsed = max(0.0, timestamp - row[0])
            remaining = cooldown_seconds - elapsed
            if remaining > 0:
                await db.commit()
                return False, remaining

        await db.execute(
            """
            INSERT INTO user_action_cooldowns
                (telegram_id, action, last_allowed_at)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id, action)
            DO UPDATE SET last_allowed_at = excluded.last_allowed_at
            """,
            (telegram_id, action, timestamp),
        )
        await db.commit()
        return True, 0.0
