"""SQLite persistence for registration, matching queues, and chat sessions."""

from pathlib import Path
from typing import Any

import aiosqlite


async def initialize_database(database_path: Path) -> None:
    """Create the database and apply additive, backward-compatible migrations."""
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(database_path) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                is_adult_confirmed INTEGER NOT NULL DEFAULT 0,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                adult_confirmed_at TEXT,
                age_denied_at TEXT
            )
            """
        )

        # Additive migration for databases created by earlier Mivelo versions.
        cursor = await db.execute("PRAGMA table_info(users)")
        columns = await cursor.fetchall()
        existing_columns = {row[1] for row in columns}
        if "adult_confirmed_at" not in existing_columns:
            await db.execute("ALTER TABLE users ADD COLUMN adult_confirmed_at TEXT")
        if "age_denied_at" not in existing_columns:
            await db.execute("ALTER TABLE users ADD COLUMN age_denied_at TEXT")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS match_queue (
                telegram_id INTEGER PRIMARY KEY,
                queued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ended_at TEXT
            )
            """
        )
        # Only active participants live in this table. Its primary key guarantees
        # that one Telegram account cannot belong to two active sessions at once.
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS active_session_members (
                telegram_id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(session_id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS user_blocks (
                blocker_id INTEGER NOT NULL,
                blocked_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (blocker_id, blocked_id),
                CHECK (blocker_id != blocked_id),
                FOREIGN KEY (blocker_id) REFERENCES users(telegram_id) ON DELETE CASCADE,
                FOREIGN KEY (blocked_id) REFERENCES users(telegram_id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS user_reports (
                report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter_id INTEGER NOT NULL,
                reported_id INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (reporter_id, reported_id, session_id),
                FOREIGN KEY (reporter_id) REFERENCES users(telegram_id) ON DELETE CASCADE,
                FOREIGN KEY (reported_id) REFERENCES users(telegram_id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(session_id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_match_queue_order ON match_queue(queued_at, telegram_id)"
        )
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
                   created_at, adult_confirmed_at, age_denied_at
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
            WHERE telegram_id = ? AND is_blocked = 0 AND age_denied_at IS NULL
            """,
            (telegram_id,),
        )
        await db.commit()
        return cursor.rowcount == 1


async def deny_underage(database_path: Path, telegram_id: int) -> bool:
    """Persist an under-18 denial and revoke any prior self-declaration."""
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            """
            UPDATE users
            SET age_denied_at = CURRENT_TIMESTAMP,
                is_adult_confirmed = 0,
                adult_confirmed_at = NULL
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
        and user["age_denied_at"] is None
    )


async def enqueue_or_match(database_path: Path, telegram_id: int) -> dict[str, Any]:
    """Atomically enqueue an eligible user or create a session with the oldest peer."""
    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute("BEGIN IMMEDIATE")

        cursor = await db.execute(
            """
            SELECT is_adult_confirmed, is_blocked
            FROM users WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        user = await cursor.fetchone()
        if user is None or user[0] != 1 or user[1] != 0:
            await db.rollback()
            return {"status": "ineligible"}

        cursor = await db.execute(
            """
            SELECT session_id FROM active_session_members
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        active = await cursor.fetchone()
        if active:
            cursor = await db.execute(
                """
                SELECT telegram_id FROM active_session_members
                WHERE session_id = ? AND telegram_id != ?
                """,
                (active[0], telegram_id),
            )
            peer = await cursor.fetchone()
            await db.commit()
            return {
                "status": "already_in_chat",
                "session_id": active[0],
                "partner_id": peer[0] if peer else None,
            }

        # Remove stale queue entries before selecting a candidate.
        await db.execute(
            """
            DELETE FROM match_queue
            WHERE telegram_id IN (
                SELECT q.telegram_id
                FROM match_queue q
                LEFT JOIN users u ON u.telegram_id = q.telegram_id
                LEFT JOIN active_session_members a ON a.telegram_id = q.telegram_id
                WHERE u.telegram_id IS NULL
                   OR u.is_adult_confirmed != 1
                   OR u.is_blocked != 0
                   OR a.telegram_id IS NOT NULL
            )
            """
        )
        await db.execute(
            "INSERT OR IGNORE INTO match_queue (telegram_id) VALUES (?)",
            (telegram_id,),
        )

        cursor = await db.execute(
            """
            SELECT q.telegram_id
            FROM match_queue q
            JOIN users u ON u.telegram_id = q.telegram_id
            LEFT JOIN active_session_members a ON a.telegram_id = q.telegram_id
            WHERE q.telegram_id != ?
              AND u.is_adult_confirmed = 1
              AND u.is_blocked = 0
              AND a.telegram_id IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM user_blocks b
                  WHERE (b.blocker_id = ? AND b.blocked_id = q.telegram_id)
                     OR (b.blocker_id = q.telegram_id AND b.blocked_id = ?)
              )
            ORDER BY q.queued_at ASC, q.telegram_id ASC
            LIMIT 1
            """,
            (telegram_id, telegram_id, telegram_id),
        )
        candidate = await cursor.fetchone()
        if candidate is None:
            await db.commit()
            return {"status": "waiting"}

        partner_id = candidate[0]
        cursor = await db.execute(
            "INSERT INTO chat_sessions DEFAULT VALUES"
        )
        session_id = cursor.lastrowid
        await db.executemany(
            """
            INSERT INTO active_session_members (telegram_id, session_id)
            VALUES (?, ?)
            """,
            [(telegram_id, session_id), (partner_id, session_id)],
        )
        await db.execute(
            "DELETE FROM match_queue WHERE telegram_id IN (?, ?)",
            (telegram_id, partner_id),
        )
        await db.commit()
        return {
            "status": "matched",
            "session_id": session_id,
            "partner_id": partner_id,
        }


async def leave_queue_or_session(
    database_path: Path, telegram_id: int
) -> dict[str, Any]:
    """Remove a user from the queue or end their active session without retaining chat data."""
    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute("BEGIN IMMEDIATE")
        await db.execute(
            "DELETE FROM match_queue WHERE telegram_id = ?",
            (telegram_id,),
        )
        cursor = await db.execute(
            """
            SELECT session_id FROM active_session_members
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        active = await cursor.fetchone()
        if active is None:
            await db.commit()
            return {"status": "not_in_chat"}

        session_id = active[0]
        cursor = await db.execute(
            """
            SELECT telegram_id FROM active_session_members
            WHERE session_id = ? AND telegram_id != ?
            """,
            (session_id, telegram_id),
        )
        peer = await cursor.fetchone()
        await db.execute(
            "UPDATE chat_sessions SET ended_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (session_id,),
        )
        await db.execute(
            "DELETE FROM active_session_members WHERE session_id = ?",
            (session_id,),
        )
        await db.commit()
        return {
            "status": "session_ended",
            "session_id": session_id,
            "partner_id": peer[0] if peer else None,
        }


async def get_active_chat(database_path: Path, telegram_id: int) -> dict[str, int] | None:
    """Return the active session ID and partner ID for internal routing."""
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            """
            SELECT current.session_id, peer.telegram_id
            FROM active_session_members AS current
            JOIN active_session_members AS peer
              ON peer.session_id = current.session_id
             AND peer.telegram_id != current.telegram_id
            WHERE current.telegram_id = ?
            LIMIT 1
            """,
            (telegram_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return {"session_id": row[0], "partner_id": row[1]}


async def get_active_partner(database_path: Path, telegram_id: int) -> int | None:
    """Return only the other participant's Telegram ID for internal message routing."""
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            """
            SELECT peer.telegram_id
            FROM active_session_members AS current
            JOIN active_session_members AS peer
              ON peer.session_id = current.session_id
             AND peer.telegram_id != current.telegram_id
            WHERE current.telegram_id = ?
            LIMIT 1
            """,
            (telegram_id,),
        )
        row = await cursor.fetchone()
        return row[0] if row else None



async def report_active_partner(
    database_path: Path, telegram_id: int
) -> dict[str, Any]:
    """Record a minimal report and end the active session atomically."""
    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute("BEGIN IMMEDIATE")
        cursor = await db.execute(
            """
            SELECT current.session_id, peer.telegram_id
            FROM active_session_members AS current
            JOIN active_session_members AS peer
              ON peer.session_id = current.session_id
             AND peer.telegram_id != current.telegram_id
            WHERE current.telegram_id = ?
            LIMIT 1
            """,
            (telegram_id,),
        )
        active = await cursor.fetchone()
        if active is None:
            await db.commit()
            return {"status": "not_in_chat"}

        session_id, partner_id = active
        await db.execute(
            """
            INSERT OR IGNORE INTO user_reports
                (reporter_id, reported_id, session_id)
            VALUES (?, ?, ?)
            """,
            (telegram_id, partner_id, session_id),
        )
        await db.execute(
            "UPDATE chat_sessions SET ended_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (session_id,),
        )
        await db.execute(
            "DELETE FROM active_session_members WHERE session_id = ?",
            (session_id,),
        )
        await db.commit()
        return {
            "status": "reported",
            "partner_id": partner_id,
            "session_id": session_id,
        }


async def block_active_partner(
    database_path: Path, telegram_id: int
) -> dict[str, Any]:
    """Block the active partner and end the session atomically."""
    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute("BEGIN IMMEDIATE")
        cursor = await db.execute(
            """
            SELECT current.session_id, peer.telegram_id
            FROM active_session_members AS current
            JOIN active_session_members AS peer
              ON peer.session_id = current.session_id
             AND peer.telegram_id != current.telegram_id
            WHERE current.telegram_id = ?
            LIMIT 1
            """,
            (telegram_id,),
        )
        active = await cursor.fetchone()
        if active is None:
            await db.commit()
            return {"status": "not_in_chat"}

        session_id, partner_id = active
        await db.execute(
            """
            INSERT OR IGNORE INTO user_blocks (blocker_id, blocked_id)
            VALUES (?, ?)
            """,
            (telegram_id, partner_id),
        )
        await db.execute(
            "UPDATE chat_sessions SET ended_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (session_id,),
        )
        await db.execute(
            "DELETE FROM active_session_members WHERE session_id = ?",
            (session_id,),
        )
        await db.commit()
        return {
            "status": "blocked",
            "partner_id": partner_id,
            "session_id": session_id,
        }


async def delete_user_account(
    database_path: Path, telegram_id: int
) -> dict[str, Any]:
    """Delete a user's stored account data and safely end any active session."""
    async with aiosqlite.connect(database_path, timeout=30) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA busy_timeout = 5000")
        await db.execute("BEGIN IMMEDIATE")

        cursor = await db.execute(
            """
            SELECT current.session_id, peer.telegram_id
            FROM active_session_members AS current
            JOIN active_session_members AS peer
              ON peer.session_id = current.session_id
             AND peer.telegram_id != current.telegram_id
            WHERE current.telegram_id = ?
            LIMIT 1
            """,
            (telegram_id,),
        )
        active = await cursor.fetchone()
        partner_id = active[1] if active else None

        if active:
            await db.execute(
                "UPDATE chat_sessions SET ended_at = CURRENT_TIMESTAMP WHERE session_id = ?",
                (active[0],),
            )
            await db.execute(
                "DELETE FROM active_session_members WHERE session_id = ?",
                (active[0],),
            )

        await db.execute(
            "DELETE FROM match_queue WHERE telegram_id = ?",
            (telegram_id,),
        )
        # Create the table if this account has never triggered a rate-limited action.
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
        # Cooldowns intentionally have no foreign key, so remove them explicitly.
        await db.execute(
            "DELETE FROM user_action_cooldowns WHERE telegram_id = ?",
            (telegram_id,),
        )
        cursor = await db.execute(
            "DELETE FROM users WHERE telegram_id = ?",
            (telegram_id,),
        )
        deleted = cursor.rowcount == 1
        await db.commit()
        return {
            "status": "deleted" if deleted else "not_found",
            "partner_id": partner_id,
        }




async def get_recent_reports(
    database_path: Path, limit: int = 10
) -> list[dict[str, Any]]:
    """Return a bounded list of report metadata without message content or profile data."""
    if not 1 <= limit <= 50:
        raise ValueError("Report limit must be between 1 and 50.")

    async with aiosqlite.connect(database_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT report_id, reporter_id, reported_id, session_id, created_at
            FROM user_reports
            ORDER BY created_at DESC, report_id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [dict(row) for row in await cursor.fetchall()]
