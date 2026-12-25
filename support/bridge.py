"""Support bridge: the firm's own Telegram account (a user account, through Telethon), answered by Hermes' `support`
profile. The customer sees the firm writing, not a bot. This process alone holds the account: it takes messages in and
sends answers out; the answers themselves are written by the workers (tasks.py), many at once, and wait in Redis
(store.py) until they are sent, so a restart of any of them loses nothing.

  - every message both ways is handed to the firm's panel (Marketing → Messages, channel "tga": PANEL_URL, PANEL_KEY);
    when a worker begins with a person, the panel decides whether the AI may answer (its switch, or test mode and its
    Telegram testers, and the person's Bitrix24 deal) and gives the rules: its Marketing → Guide as it is then; replies
    staff write on the panel wait in its outbox and are sent from here; without the panel nothing is answered;
  - before the AI answers, the panel reads the conversation into a lead card and writes to the managers when needed
    (POST …/tga/lead); what really happened is told to the AI, so it promises the customer nothing that is not so;
  - the guide's functions (lid_yuborish, lid_yangilash, operatorga_otkazish) are the profile's plugin's tools
    (plugins/support): they act on this conversation alone, by its session key;
  - private chats with people only: groups, channels, bots, Telegram's service account and the account itself are left
    alone; messages that came while the bridge was down are caught up with;
  - several quick messages from one person get one answer (the panel's wait);
  - a voice message is turned into text (OpenAI-style STT, e.g. OpenRouter: VOICE_TOOLS_OPENAI_KEY,
    STT_OPENAI_BASE_URL, STT_OPENAI_MODEL); a photo goes to the model as an image; a video or a file is saved under
    /opt/data/support/inbox (the same path inside Hermes) and named in the message;
  - when someone from the firm writes in a chat themselves (from the phone, the desktop or the panel), the AI steps
    back in that chat: silent for 30 minutes after their message, and what the person writes meanwhile waits as long
    for them to answer; then the AI answers, having read what was written without it (the panel decides and hands
    that over: its seller.silent_until, seller.missed);
  - guard against Telegram's anti-spam limits: so many AI answers an hour (store.LIMITS), MIN_GAP seconds between two
    sends; above that the answers wait in line. When Telegram says to wait (FloodWait) or limits the account (PeerFlood)
    the AI stops by itself for a while and the panel shows why (its health line) — messages keep reaching the panel;
  - a failure is logged, never sent to the customer.

Run by docker compose (service `support`, sharing Hermes' network). The account is logged in once with login.py; its
session file is the key to the whole account — kept only on the server (/opt/data/support/, mode 600), never in git."""

import asyncio
import mimetypes
import os
import signal
import time
import uuid
from pathlib import Path

from telethon import TelegramClient, errors, events, functions
from telethon.tl.types import SendMessageTypingAction, User

import hermes
import store
import tasks
from hermes import DATA, INBOX, env, log, panel

SESSION = DATA / "firm"                     # Telethon adds .session
TG_LIMIT = 4000
SERVICE_IDS = {777000, 42777}               # Telegram's own notification accounts
POLL = 3                                    # seconds between two looks at the panel's outbox
MIN_GAP = float(os.environ.get("SUPPORT_MIN_GAP", "2"))                    # seconds between two sends
FLOOD_PAUSE_MIN = 300                       # after a FloodWait the AI rests at least this long
PEER_FLOOD_PAUSE = 24 * 3600                # the account was limited as spam: a day without the AI

_last_send = [0.0]
_send_lock = asyncio.Lock()


async def safe_send(client: TelegramClient, chat_id: int, text: str):
    """One message from the account, never faster than MIN_GAP after the last one. Telegram's FloodWait or PeerFlood
    puts the AI to rest (and is raised for the caller to report)."""
    async with _send_lock:
        gap = MIN_GAP - (time.time() - _last_send[0])
        if gap > 0:
            await asyncio.sleep(gap)
        try:
            sent = await client.send_message(chat_id, text, link_preview=False)
        except errors.FloodWaitError as exc:
            store.rest(f"Telegram {exc.seconds} soniya kutishni so'radi (FloodWait)", max(exc.seconds, FLOOD_PAUSE_MIN))
            raise
        except errors.PeerFloodError:
            store.rest("Telegram akkauntni spam deb cheklagan (PeerFlood): @SpamBot'dan tekshiring", PEER_FLOOD_PAUSE)
            raise
        finally:
            _last_send[0] = time.time()
        store.mark_ours(chat_id, sent.id)
    return sent


def _who(user: User) -> dict:
    return {"telegram_id": user.id, "username": user.username or "", "first_name": user.first_name or "",
            "last_name": user.last_name or ""}


def _summary(parts: list) -> str:
    """A message's content parts as the panel keeps them: the words, a picture as its mark."""
    out = []
    for p in parts:
        if p.get("type") == "photo":
            out.append("🖼 Rasm")
        elif p.get("type") == "text":
            out.append(str(p.get("text") or ""))
    return "\n".join(x for x in out if x)


async def tell_panel(path: str, body: dict, times: int = 6) -> bool:
    """Handed to the panel, again for about two minutes while it does not answer (a deploy restarts it)."""
    for n in range(times):
        if await asyncio.to_thread(panel, "POST", path, body) is not None:
            return True
        await asyncio.sleep(min(2 ** (n + 1), 40))
    log.error("the panel did not take %s of chat %s", path, body.get("telegram_id"))
    return False


# --------------------------------------------------------------------------------------------- messages in

async def to_content(client: TelegramClient, msg) -> list:
    """One incoming message as content parts for the model."""
    text = (msg.message or "").strip()
    parts = []
    if msg.voice or msg.audio:
        path = Path(await client.download_media(msg, file=str(INBOX)))
        heard = await asyncio.to_thread(hermes.transcribe, path)
        parts.append({"type": "text", "text": f"[OVOZLI XABAR] {heard}" if heard else
                      "[OVOZLI XABAR] [matnini o'qib bo'lmadi; iltimos, yozib yuborishini so'rang]"})
    elif msg.photo:
        data = await client.download_media(msg, file=bytes)
        if data and len(data) <= hermes.MAX_PHOTO:
            path = INBOX / f"tg-{uuid.uuid4().hex}.jpg"      # until its answer is written (tasks.py)
            path.write_bytes(data)
            parts.append({"type": "photo", "path": str(path)})
        else:
            parts.append({"type": "text", "text": "[Rasm yubordi — juda katta, ochilmadi]"})
    elif msg.video or msg.video_note or msg.document:
        path = Path(await client.download_media(msg, file=str(INBOX)))
        kind = "video" if (msg.video or msg.video_note) else "fayl"
        mime = mimetypes.guess_type(path.name)[0] or ""
        seen = []
        if kind == "video" and path.stat().st_size <= hermes.MAX_VIDEO:      # frames of it and what is said in it
            seen = await asyncio.to_thread(hermes.watch, path)
        if seen:
            parts += seen
            path.unlink(missing_ok=True)
        else:
            parts.append({"type": "text", "text": f"[Mijoz {kind} yubordi: {path} ({mime or 'noma`lum tur'}, "
                                                  f"{path.stat().st_size // 1024} KB)]"})
    elif msg.sticker:
        parts.append({"type": "text", "text": "[Stiker yubordi]"})
    elif msg.geo:
        parts.append({"type": "text", "text": f"[Lokatsiya yubordi: {msg.geo.lat}, {msg.geo.long}]"})
    elif msg.contact:
        parts.append({"type": "text", "text": f"[Kontakt yubordi: {msg.contact.first_name or ''} "
                                              f"{msg.contact.phone_number or ''}]"})
    if text:
        parts.append({"type": "text", "text": text})
    return parts


_turns: dict = {}                           # chat -> its messages are taken in one by one, in their order


async def take_in(client: TelegramClient, chat_id: int, user: User, msg) -> None:
    """One message: kept on the panel, then in line for the workers."""
    async with _turns.setdefault(chat_id, asyncio.Lock()):
        if store.seen(chat_id, msg.id):
            return
        try:
            parts = await to_content(client, msg)
        except Exception as exc:  # noqa: BLE001 — one unreadable attachment must not drop the rest
            log.warning("message %s not read: %s", msg.id, exc)
            parts = [{"type": "text", "text": "[Xabarni o'qib bo'lmadi]"}]
        if not parts:
            return
        kind = "voice" if (msg.voice or msg.audio) else "photo" if msg.photo else "video" if (msg.video or msg.video_note) \
            else "file" if msg.document else "text"
        at = int(msg.date.timestamp())
        await tell_panel("message", {**_who(user), "message_id": msg.id, "date": at, "kind": kind, "text": _summary(parts)})
        name = " ".join(x for x in (user.first_name, user.last_name) if x) or "mijoz"
        head = f"[Telegram: {name}" + (f", @{user.username}" if user.username else "") + "]"
        store.push(chat_id, {"id": msg.id, "at": at, "parts": parts, "head": head})
        tasks.schedule("tg", chat_id, store.wait())


async def sweep() -> None:
    """Every minute: chats in line that no worker is to look at (a worker died with the task) are given to one."""
    while True:
        await asyncio.sleep(60)
        try:
            for chat in store.waiting():
                tasks.schedule("tg", chat)
        except Exception as exc:  # noqa: BLE001 — Redis for a moment
            log.warning("line not looked through: %s", type(exc).__name__)


# --------------------------------------------------------------------------------------------- answers out

async def send_answers(client: TelegramClient) -> None:
    """The workers' answers, one after another."""
    store.recover()
    while True:
        try:
            if store.guarded()[1]:
                await asyncio.sleep(5)
                continue
            raw, item = await asyncio.to_thread(store.next_reply)
            if raw:
                await send_one(client, raw, item or {})
        except Exception as exc:  # noqa: BLE001 — Redis for a moment
            log.warning("answers not sent now: %s: %s", type(exc).__name__, exc)
            await asyncio.sleep(3)


async def send_one(client: TelegramClient, raw: str, item: dict) -> None:
    chat, text = int(item.get("chat") or 0), str(item.get("text") or "")
    if not chat or time.time() - float(item.get("at") or 0) > store.STALE or store.human(chat):
        log.info("chat %s: answer not sent (old, or a person from the firm writes there)", chat)
        store.done(raw)
        return
    while text:
        piece = text[:TG_LIMIT]
        try:
            sent = await safe_send(client, chat, piece)
        except (errors.FloodWaitError, errors.PeerFloodError, ConnectionError, asyncio.TimeoutError):
            store.back(raw, {**item, "text": text})         # goes out when the AI has rested or the line is back
            await asyncio.sleep(5)
            return
        except Exception as exc:  # noqa: BLE001 — refused for good (the person blocked the account, …)
            log.error("chat %s: answer refused: %s: %s", chat, type(exc).__name__, exc)
            break
        text = text[TG_LIMIT:]
        _later(tell_panel("answer", {"telegram_id": chat, "message_id": sent.id, "text": piece, "model": "hermes/support"}))
    store.done(raw)
    try:
        await client.send_read_acknowledge(chat, max_id=int(item.get("last") or 0))
    except Exception as exc:  # noqa: BLE001 — the answer is sent all the same
        log.info("chat %s: not marked read: %s", chat, type(exc).__name__)


async def show_typing(client: TelegramClient) -> None:
    while True:
        try:
            for chat in store.who_types():
                await client(functions.messages.SetTypingRequest(await client.get_input_entity(chat), SendMessageTypingAction()))
        except Exception as exc:  # noqa: BLE001 — a courtesy only
            log.debug("typing not shown: %s", exc)
        await asyncio.sleep(4)


async def deliver_outbox(client: TelegramClient, me) -> None:
    """Replies staff wrote on the panel, sent from the account; each call is also the bridge's sign of life."""
    account = {"id": me.id, "name": " ".join(x for x in (me.first_name, me.last_name) if x),
               "username": me.username or "", "phone": me.phone or ""}
    while True:
        try:
            why, until = store.guarded()
            if not why:
                why, until = store.full("tg") if store.worker_alive() else ("AI worker ishlamayapti", time.time() + 60)
            got = await asyncio.to_thread(panel, "GET", "outbox", None,
                                          {**account, **({"limited_reason": why, "limited_until": int(until)} if why else {})})
            if got and isinstance(got.get("wait"), (int, float)) and got["wait"] > 0:
                store.set_wait(float(got["wait"]))
            for item in (got or {}).get("items") or []:
                try:
                    sent = await safe_send(client, int(item["telegram_id"]), str(item["text"]))
                    store.human_took_over(int(item["telegram_id"]))    # staff answered: the AI steps back here
                    report = {"id": item["id"], "message_id": sent.id}
                except Exception as exc:  # noqa: BLE001 — Telegram's refusal is shown on the panel
                    report = {"id": item["id"], "error": f"{type(exc).__name__}: {exc}"[:300]}
                    log.warning("panel reply %s not sent: %s", item.get("id"), exc)
                await asyncio.to_thread(panel, "POST", "sent", report)
        except Exception as exc:  # noqa: BLE001 — Redis for a moment
            log.warning("outbox: %s: %s", type(exc).__name__, exc)
        await asyncio.sleep(POLL)


_jobs: set = set()


def _later(job) -> None:
    task = asyncio.ensure_future(job)
    _jobs.add(task)
    task.add_done_callback(_jobs.discard)


async def main() -> None:
    INBOX.mkdir(parents=True, exist_ok=True)
    api_id, api_hash = env("TELEGRAM_API_ID"), env("TELEGRAM_API_HASH")
    if not (api_id and api_hash):
        raise SystemExit("TELEGRAM_API_ID / TELEGRAM_API_HASH are not set")
    if not SESSION.with_suffix(".session").is_file():
        raise SystemExit("not logged in yet: run login.py once (docker compose run --rm support python /app/login.py)")
    store.import_old(DATA)
    store.r.set("first", int(time.time()), nx=True)
    first = int(store.r.get("first"))           # what is older was the bridge's before the queue: caught up with, not taken again
    store.follow_redis()
    client = TelegramClient(str(SESSION), int(api_id), api_hash, device_model="Orient Rent Car support",
                            system_version="server", app_version="1.0", catch_up=True)

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
    async def incoming(event):
        sender = await event.get_sender()
        if not isinstance(sender, User) or sender.bot or sender.is_self or sender.id in SERVICE_IDS:
            return
        if int(event.message.date.timestamp()) >= first:
            await take_in(client, event.chat_id, sender, event.message)

    @client.on(events.NewMessage(outgoing=True, func=lambda e: e.is_private))
    async def outgoing(event):
        # written from the account by a person (not by this bridge): no AI answer goes to that chat now, and the panel is
        # told — it keeps the AI silent there for its 30 minutes (tasks.telegram asks it)
        await asyncio.sleep(1.5)
        at = int(event.message.date.timestamp())
        if at < first or store.ours(event.chat_id, event.message.id):
            return
        left = at + store.HUMAN - time.time()
        if left > 0:
            store.human_took_over(event.chat_id, left)
        log.info("chat %s: a person from the firm wrote — the AI steps back", event.chat_id)
        peer = await event.get_chat()
        body = {**(_who(peer) if isinstance(peer, User) else {"telegram_id": event.chat_id}),
                "message_id": event.message.id, "date": at, "text": event.message.message or "[fayl]"}
        await tell_panel("staff", body)

    await client.connect()
    if not await client.is_user_authorized():
        raise SystemExit("the session is no longer valid: run login.py again")
    me = await client.get_me()
    log.info("connected as %s (id %s)", me.first_name, me.id)
    # stopped by docker: Telethon writes down how far it has read, so the next start catches up from there
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: _later(client.disconnect()))
    for job in (deliver_outbox(client, me), send_answers(client), show_typing(client), sweep()):
        _later(job)
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
