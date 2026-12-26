"""Instagram Direct answered by the same Hermes `support` profile as the firm's Telegram account. The panel owns
Instagram (Meta's webhook and token are there); this process only asks it every POLL seconds who is due an answer (GET
…/tga/ig_next: its Instagram switch or test mode, its wait, Instagram's 24 hours, whether staff wrote) and puts them in
the queue. A worker (tasks.py) then takes the messages, has Hermes answer and gives the answer to the panel, which sends
it through Meta. While no worker runs the panel is not asked, so its page shows that nobody answers. The panel also
names the customers staff are answering themselves whose lead card is behind: a worker has it read.

Here too: a customer's messages as the model takes them (to_content). Meta's own servers only are read from.

A video (a Reels, a post, a story, a clip) is looked at only when the customer says something with it or about it (the
owner, 2026-12-26): one sent without a word is not opened — the seller asks what it is for —, and it is opened with
the customer's next words. Opening it is four frames and its speech (hermes.watch)."""

import base64
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import hermes
import store
from hermes import log

POLL = 3
META = (".fbsbx.com", ".cdninstagram.com", ".fbcdn.net")     # where Meta keeps the files of a message
MAX_FILE = 20 * 1024 * 1024
KINDS = {"video": "video", "file": "fayl", "sticker": "stiker"}


def _meta(url: str) -> bool:
    got = urllib.parse.urlsplit(url)
    return got.scheme == "https" and str(got.hostname or "").endswith(META)


def fetch(url: str, limit: int) -> bytes:
    """A message's file from Meta; b"" when it is not there, not Meta's or too big."""
    if not _meta(url):
        return b""
    try:
        with urllib.request.urlopen(url, timeout=30) as r:       # noqa: S310 — Meta's address, checked above
            data = r.read(limit + 1) if _meta(r.url) else b""
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        log.warning("attachment not read: %s", type(exc).__name__)
        return b""
    return data if len(data) <= limit else b""


def _picture(data: bytes) -> str:
    return "image/png" if data.startswith(b"\x89PNG") else "image/webp" if data[8:12] == b"WEBP" else \
        "image/jpeg" if data.startswith(b"\xff\xd8\xff") else ""


UNSEEN = "[Mijoz {what} yubordi, yoniga hech narsa yozmadi. Video OCHILMADI — unda nima borligini bilmaysiz.]"


def part(a: dict, watch: bool = True):
    """One attachment as a content part for the model (a video: several — its frames and what is said in it; not
    looked at when `watch` is false)."""
    kind, url = str(a.get("kind") or "file"), str(a.get("url") or "")
    if kind == "photo":
        data = fetch(url, hermes.MAX_PHOTO)
        mime = _picture(data)
        if mime:
            return {"type": "image_url", "image_url": {"url": f"data:{mime};base64," + base64.b64encode(data).decode()}}
        return {"type": "text", "text": "[Rasm yubordi, ochilmadi]"}
    if kind == "audio":
        data, heard = fetch(url, MAX_FILE), ""
        if data:
            hermes.INBOX.mkdir(parents=True, exist_ok=True)
            path = hermes.INBOX / f"ig-{uuid.uuid4().hex}.m4a"
            path.write_bytes(data)
            try:
                heard = hermes.transcribe(path)
            finally:
                path.unlink(missing_ok=True)
        return {"type": "text", "text": f"[OVOZLI XABAR] {heard}" if heard else
                "[OVOZLI XABAR] [matnini o'qib bo'lmadi; iltimos, yozib yuborishini so'rang]"}
    name = str(a.get("name") or "")
    if kind == "video" and not watch:                # sent without a word: not opened, the seller asks what it is for
        return {"type": "text", "text": UNSEEN.format(what=name or "video")}
    if kind == "video":                              # a Reels, a post's video, a story, a clip: frames and its speech
        data, seen = fetch(url, hermes.MAX_VIDEO), []
        if data:
            hermes.INBOX.mkdir(parents=True, exist_ok=True)
            path = hermes.INBOX / f"ig-{uuid.uuid4().hex}.mp4"
            path.write_bytes(data)
            try:
                seen = hermes.watch(path, name or "video")
            finally:
                path.unlink(missing_ok=True)
        if seen:
            return seen
    return {"type": "text", "text": f"[Mijoz {KINDS.get(kind, 'fayl')} yubordi{f': {name}' if name else ''}]"}


def to_content(item: dict) -> list:
    """What the customer wrote since the last answer, and what staff wrote meanwhile, for the model."""
    name = " ".join(str(item.get("name") or "").split()) or "mijoz"
    user = str(item.get("username") or "")
    parts = [{"type": "text", "text": f"[Instagram: {name}" + (f", @{user}" if user else "") + "]"}]
    if "missed" in item:                                 # the conversation as it went without the AI, both sides
        seen = hermes.missed_part(item["missed"])
        parts += [seen] if seen else []
    else:                                                # a panel from before that: staff's words alone
        parts += [{"type": "text", "text": f"[Firma xodimi mijozga yozgan: {x}]"} for x in item.get("staff") or []]
    said = []
    who = item.get("contact")
    spoke = any(str(m.get("text") or "").strip() for m in item.get("messages") or [])
    videos = [a for m in item.get("messages") or [] for a in m.get("attachments") or [] if a.get("kind") == "video"]
    if spoke and not videos and who is not None:     # the words came after a video sent alone: it is opened now
        kept = store.video(who)
        if kept and kept.get("seen") in (None, item.get("message")):
            got = part({"kind": "video", "name": kept.get("name"), "url": kept.get("url")})
            said.append({"type": "text", "text": "[Mijoz oldinroq yuborgan videosi, endi ochildi:]"})
            said += got if isinstance(got, list) else [got]
            store.keep_video(who, {**kept, "seen": item.get("message")})      # the same batch tried again opens it again
        elif kept:
            store.drop_video(who)
    for m in item.get("messages") or []:
        for a in m.get("attachments") or []:
            got = part(a, watch=spoke)
            if a.get("kind") == "video" and not spoke and who is not None and a.get("url"):
                store.keep_video(who, {"url": str(a["url"]), "name": str(a.get("name") or "")})
            said += got if isinstance(got, list) else [got]
        if str(m.get("text") or "").strip():
            said.append({"type": "text", "text": str(m["text"]).strip()})
    return parts + said if said else []


def main() -> None:
    import tasks

    hermes.INBOX.mkdir(parents=True, exist_ok=True)
    store.follow_redis()
    log.info("instagram watcher started")
    while True:
        try:
            if store.worker_alive():
                got = hermes.panel("GET", "ig_next") or {}
                for who in got.get("due") or []:
                    tasks.schedule("ig", int(who))
                for who in got.get("cards") or []:       # staff answer these themselves: the lead card follows
                    tasks.schedule_card("ig", int(who))
        except Exception as exc:  # noqa: BLE001 — Redis or the panel for a moment: asked again
            log.warning("not queued: %s: %s", type(exc).__name__, exc)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
