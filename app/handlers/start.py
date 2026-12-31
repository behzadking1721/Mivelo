"""Start command handler."""

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

router = Router()


@router.message(CommandStart())
async def handle_start(message: Message) -> None:
    await message.answer(
        "Welcome to Mivelo!\n\n"
        "Mivelo is an anonymous chat service for adults (18+).\n"
        "The service is under development. Please check back soon."
    )
