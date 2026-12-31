"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_path: Path


def load_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "put_your_bot_token_here":
        raise ValueError(
            "BOT_TOKEN is missing. Copy .env.example to .env and set your bot token."
        )

    database_path = Path(os.getenv("DATABASE_PATH", "data/mivelo.db"))
    return Settings(bot_token=token, database_path=database_path)
