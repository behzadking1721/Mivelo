"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_path: Path
    admin_ids: tuple[int, ...] = ()


def parse_admin_ids(raw_value: str) -> tuple[int, ...]:
    """Parse a comma-separated Telegram user ID allowlist."""
    if not raw_value.strip():
        return ()
    try:
        values = tuple(dict.fromkeys(int(item.strip()) for item in raw_value.split(",") if item.strip()))
    except ValueError as exc:
        raise ValueError("ADMIN_IDS must contain comma-separated numeric Telegram user IDs.") from exc
    if any(value <= 0 for value in values):
        raise ValueError("ADMIN_IDS must contain positive Telegram user IDs.")
    return values


def load_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "put_your_bot_token_here":
        raise ValueError(
            "BOT_TOKEN is missing. Copy .env.example to .env and set your bot token."
        )

    database_path = Path(os.getenv("DATABASE_PATH", "data/mivelo.db"))
    admin_ids = parse_admin_ids(os.getenv("ADMIN_IDS", ""))
    return Settings(bot_token=token, database_path=database_path, admin_ids=admin_ids)
