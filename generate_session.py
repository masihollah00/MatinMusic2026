"""Generate a Pyrogram session string for the authorized MATIN voice-player account.

Run on a trusted local device, not in a public/shared terminal. Never share the output.
"""
import asyncio
import getpass
import os

from pyrogram import Client
from pyrogram.errors import SessionPasswordNeeded


async def main():
    api_id = os.getenv("API_ID") or input("API_ID: ").strip()
    api_hash = os.getenv("API_HASH") or getpass.getpass("API_HASH: ").strip()
    if not api_id.isdigit() or not api_hash:
        raise SystemExit("API_ID/API_HASH are missing or invalid.")

    client = Client(
        "matin_session_generator",
        api_id=int(api_id),
        api_hash=api_hash,
        in_memory=True,
    )
    await client.connect()
    try:
        phone = input("Phone number with country code: ").strip()
        sent = await client.send_code(phone)
        code = getpass.getpass("Telegram login code: ").strip().replace(" ", "")
        try:
            await client.sign_in(phone, sent.phone_code_hash, code)
        except SessionPasswordNeeded:
            password = getpass.getpass("Two-step verification password: ")
            await client.check_password(password)
        session = await client.export_session_string()
        print("\nCopy this value directly into the private Wispbyte variable VOICE_SESSION_STRING.")
        print("Do not send it to anyone or commit it to GitHub.\n")
        print(session)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
