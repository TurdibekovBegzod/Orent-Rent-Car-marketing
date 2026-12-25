"""Marketing → Messages: files in Instagram Direct (desk.py).

Sent (send_file): a picture, video, audio or PDF chosen on the page goes to the customer through Meta. Meta takes a
file by its address, so it is kept here (OutFile) and served at an address no one can guess (out_file, no sign-in:
Meta's servers fetch it) for OUT_DAYS days. What a file is comes from its first bytes, not its name: only these kinds
are taken, so nothing else (a page, a script) is ever served from that address.

Received: Instagram names an attachment's kind (image, video, audio, file …), except some — a forwarded video, a post,
a story mention — it calls «unsupported_type», «share», «ig_post» … with a link only. Their kind is learnt once from
the link itself (learn_later: the first bytes Meta's server answers), so the page can show the video or picture.
"""

from __future__ import annotations

import logging
import re
import secrets
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

from django.conf import settings
from django.db import close_old_connections
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import Message, OutFile

logger = logging.getLogger(__name__)

MAX_PICTURE = 8 * 2 ** 20                  # Instagram takes a picture up to 8 MB
MAX_FILE = 25 * 2 ** 20                    # and a video, an audio or a PDF up to 25 MB
OUT_DAYS = 30                              # a sent file's address works this long (Meta fetches it at once)

# Instagram's own kinds, as the page shows them
KNOWN = {"image": "photo", "photo": "photo", "sticker": "sticker", "animated_image_share": "photo", "video": "video",
         "ig_reel": "video", "reel": "video", "audio": "audio", "file": "file"}
NAMES = {"ig_reel": "Reels", "reel": "Reels", "share": "Post", "ig_post": "Post", "story_mention": "Story",
         "fallback": "", "template": ""}


# ------------------------------------------------------------------ what a file is

def sniff(data: bytes, name: str = "", hint: str = "") -> Optional[Tuple[str, str]]:
    """(Instagram's kind — image, video, audio or file —, its MIME type) from the file's first bytes; None: not one
    Instagram takes. The name's extension and the browser's type only tell an MP4 or WebM's sound from a video."""
    h = data[:16]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    sound = hint.startswith("audio/") or ext in ("m4a", "aac", "mp3", "wav", "ogg", "oga", "opus", "weba")
    if h.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return "image", "image/gif"
    if h.startswith(b"%PDF-"):
        return "file", "application/pdf"
    if h[:4] == b"RIFF" and h[8:12] == b"WAVE":
        return "audio", "audio/wav"
    if h[:4] == b"RIFF" and h[8:12] == b"AVI ":
        return "video", "video/x-msvideo"
    if h[4:8] == b"ftyp":
        if h[8:12] in (b"M4A ", b"M4B ") or sound:
            return "audio", "audio/mp4"
        return ("video", "video/quicktime") if h[8:12] == b"qt  " or ext == "mov" else ("video", "video/mp4")
    if len(h) >= 2 and h[0] == 0xFF and h[1] & 0xF6 == 0xF0:
        return "audio", "audio/aac"
    if h[:3] == b"ID3" or (len(h) >= 2 and h[0] == 0xFF and h[1] & 0xE0 == 0xE0):
        return "audio", "audio/mpeg"
    if h[:4] == b"OggS":
        return ("audio", "audio/ogg") if sound else ("video", "video/ogg")
    if h[:4] == b"\x1aE\xdf\xa3":
        return ("audio", "audio/webm") if sound else ("video", "video/webm")
    return None


def _kind_of_mime(mime: str) -> str:
    mime = mime.split(";")[0].strip().lower()
    if mime.startswith("image/"):
        return "photo"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    return "file"


def clean_name(name: str, kind: str) -> str:
    name = re.sub(r"[^\w .()\-]+", "_", str(name or "").strip(), flags=re.UNICODE).strip(" ._")[:80]
    return name or {"image": "rasm", "video": "video", "audio": "audio", "file": "fayl"}.get(kind, "fayl")


# ------------------------------------------------------------------ received: as the page shows them

def media(m: Message) -> List[Dict[str, str]]:
    """A message's attachments as the page draws them: {kind (photo, sticker, video, audio, file), name}."""
    out = []
    for a in m.attachments or []:
        if not isinstance(a, dict):
            continue
        kind = str(a.get("type") or "file")
        shown = KNOWN.get(kind) or (_kind_of_mime(str(a["mime"])) if a.get("mime") else "file")
        payload = a.get("payload") if isinstance(a.get("payload"), dict) else {}
        name = str(a.get("name") or payload.get("title") or NAMES.get(kind, "") or "")
        out.append({"kind": shown, "name": name[:80]})
    return out


def unknown(m: Message) -> bool:
    """A message with an attachment whose kind Instagram did not name and that is not learnt yet."""
    return any(isinstance(a, dict) and str(a.get("type") or "") not in KNOWN and "mime" not in a
               and str((a.get("payload") or {}).get("url") or "").startswith("https://")
               for a in (m.attachments or []))


def learn(pk: int) -> None:
    """Such attachments' kinds learnt from their links (the first bytes only) and kept with them."""
    m = Message.objects.filter(pk=pk).first()
    if m is None or not unknown(m):
        return
    items = list(m.attachments or [])
    for a in items:
        if not isinstance(a, dict) or str(a.get("type") or "") in KNOWN or "mime" in a:
            continue
        url = str((a.get("payload") or {}).get("url") or "")
        if not url.startswith("https://"):
            continue
        mime = ""
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-15"}), timeout=8) as r:
                head = r.read(16)
                mime = str(r.headers.get("Content-Type") or "")
            if not mime or mime.startswith(("application/octet-stream", "binary/")):
                found = sniff(head)
                mime = found[1] if found else mime
        except Exception as exc:  # noqa: BLE001 — a link Meta no longer serves: shown as a file
            logger.info("Instagram ilovasi #%s turini bilib bo'lmadi: %s", m.pk, str(exc)[:120])
        a["mime"] = mime[:80]
    Message.objects.filter(pk=m.pk).update(attachments=items)


_learning = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ig-learn")


def _learn_quietly(pk: int) -> None:
    close_old_connections()
    try:
        learn(pk)
    except Exception:  # noqa: BLE001
        logger.exception("Instagram ilovasi #%s turini bilishda xato", pk)
    finally:
        close_old_connections()


def learn_later(messages: Iterable[Message]) -> None:
    """In the background (the page does not wait; its next look shows them). Never in the tests."""
    if not getattr(settings, "IG_BACKGROUND", True):
        return
    for m in messages:
        if unknown(m):
            _learning.submit(_learn_quietly, m.pk)


# ------------------------------------------------------------------ sent: kept for Meta to fetch

def keep(data: bytes, name: str, kind: str, mime: str) -> OutFile:
    OutFile.objects.filter(created_at__lt=timezone.now() - timedelta(days=OUT_DAYS)).delete()
    return OutFile.objects.create(token=secrets.token_urlsafe(32), name=clean_name(name, kind), mime=mime,
                                  size=len(data), data=data)


def address(f: OutFile) -> str:
    return f"{settings.PUBLIC_URL.rstrip('/')}/api/seller/out/{f.token}"


@require_GET
def out_file(request: HttpRequest, token: str) -> HttpResponse:
    """A file sent to a customer, for Meta to fetch (and the page to show): by its unguessable address alone."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,60}", token or ""):
        raise Http404
    f = get_object_or_404(OutFile, token=token)
    r = HttpResponse(bytes(f.data), content_type=f.mime)
    r["Content-Disposition"] = f'inline; filename="{f.name}"'
    r["X-Content-Type-Options"] = "nosniff"
    r["Content-Security-Policy"] = "sandbox; default-src 'none'"
    r["Cache-Control"] = "private, max-age=86400"
    return r


def attachment(kind: str, url: str) -> Dict[str, Any]:
    return {"type": kind, "payload": {"url": url}}
