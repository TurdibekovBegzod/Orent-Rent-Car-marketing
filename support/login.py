"""One-time login of the firm's Telegram account for the support bridge (bridge.py). Run it in a terminal:

    docker compose run --rm support python /app/login.py

It asks for the phone number, the code Telegram sends and, if set, the two-step password — typed by the account's
owner, never stored. What it keeps is the session file /opt/data/support/firm.session (mode 600): the key to the whole
account. To log the server out: Telegram → Settings → Devices → "Orient Rent Car support" → Terminate, then delete that file."""

import asyncio
import getpass
import os

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from bridge import DATA, SESSION, env


async def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    client = TelegramClient(str(SESSION), int(env("TELEGRAM_API_ID")), env("TELEGRAM_API_HASH"),
                            device_model="Orient Rent Car support", system_version="server", app_version="1.0")
    await client.connect()
    if await client.is_user_authorized():
        me = await client.get_me()
        print(f"Allaqachon kirilgan: {me.first_name} (+{me.phone}). Hech narsa o'zgarmadi.")
        await client.disconnect()
        return
    phone = input("Firmaning Telegram raqami (+998...): ").strip()
    await client.send_code_request(phone)
    code = input("Telegram yuborgan kod (Telegram ilovasidagi xabarda): ").strip()
    try:
        await client.sign_in(phone=phone, code=code)
    except SessionPasswordNeededError:
        await client.sign_in(password=getpass.getpass("Ikki bosqichli parol (ko'rinmaydi): "))
    me = await client.get_me()
    await client.disconnect()
    os.chmod(SESSION.with_suffix(".session"), 0o600)
    print(f"Tayyor: {me.first_name} (+{me.phone}) ulandi. Endi: docker compose up -d support")


if __name__ == "__main__":
    asyncio.run(main())
