"""Admin-only, read-only moderation report inbox."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.config import load_settings
from app.database.db import get_recent_reports

router = Router()


@router.message(Command("reports"))
async def handle_reports(message: Message) -> None:
    if message.from_user is None:
        return

    if message.chat.type != "private":
        await message.answer("For privacy, use /reports only in a private chat with Mivelo.")
        return

    settings = load_settings()
    if message.from_user.id not in settings.admin_ids:
        await message.answer("This command is available to authorized Mivelo administrators only.")
        return

    reports = await get_recent_reports(settings.database_path, limit=10)
    if not reports:
        await message.answer("There are no moderation reports yet.")
        return

    lines = ["Recent moderation reports (metadata only):"]
    for report in reports:
        lines.append(
            f"#{report['report_id']} | reporter: {report['reporter_id']} | "
            f"reported: {report['reported_id']} | session: {report['session_id']} | "
            f"{report['created_at']}"
        )
    lines.append(
        "\nReports are not automatic bans. This inbox contains no message content "
        "and does not provide an automated sanction action."
    )
    await message.answer("\n".join(lines))
