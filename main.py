"""Matin Music bot entry point.

The production voice player requires a valid MTProto session and a group
where the account is allowed to join and manage voice chats.
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from pyrogram import Client

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("matinmusic")


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


async def run() -> None:
    Path("data").mkdir(parents=True, exist_ok=True)
    bot_token = required_env("BOT_TOKEN")
    api_id = int(required_env("API_ID"))
    api_hash = required_env("API_HASH")
    session_string = required_env("PLAYER_SESSION_STRING")

    # The bot and the MTProto player are separate Telegram clients.
    bot = Client(
        "matin_bot",
        api_id=api_id,
        api_hash=api_hash,
        bot_token=bot_token,
        workdir="data",
    )
    player = Client(
        "matin_player",
        api_id=api_id,
        api_hash=api_hash,
        session_string=session_string,
        workdir="data",
    )

    log.info("Starting Telegram bot and MTProto player clients")
    await bot.start()
    try:
        await player.start()
        log.info("Clients started. Voice playback handlers are being initialized.")
        # Feature modules will attach handlers and PyTgCalls in the next build step.
        await asyncio.Event().wait()
    finally:
        await player.stop()
        await bot.stop()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
    except Exception:
        log.exception("Matin Music stopped during startup")
        raise
