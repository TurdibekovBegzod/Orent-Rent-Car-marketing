"""What an ad shows when it is not an Instagram post: a video or picture the client sent (it is never posted to the
profile — a "dark" ad), and the instant form of a lead-form ad. Used by boost.ads_boost_prepare.

  too_narrow(path)   → why Meta would not show the file on Instagram (narrower than 500 px), or ""
  media(path)        → {"kind": "video"|"image", "video_id"?, "image_hash"} uploaded to the ad account; a file sent
                       before is reused (data/ads/uploads.json, by content hash), a video waits until Meta is done
                       with it, its cover is a frame cut locally with ffmpeg
  lead_access()      → (True, "") or (False, why) — the token's permissions for lead forms and the page's
                       acceptance of Meta's Lead Ads terms
  lead_form(...)     → a new instant form on the page (name + phone + one optional question), its id
Never prints the token; every Meta error is an api.ApiError for the caller to explain."""

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from ..common.env import team_env
from . import api

ALLOWED_ROOTS = (Path("/opt/data"), Path("/var/lib/telegram-bot-api"))   # team files and Telegram's local downloads
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
MAX_VIDEO = 4 * 1024 ** 3                 # Meta's ad video limit
VIDEO_READY_WAIT = 480                     # seconds; a short Reels is usually ready in under a minute
UPLOADS = Path(os.environ.get("ADS_UPLOADS", "/opt/data/ads/uploads.json"))
LEAD_PERMISSIONS = ("leads_retrieval", "pages_manage_ads")
# Meta shows no ad on Instagram whose picture, video or video cover is narrower than this (error 2875006): it makes
# the ad, switches it on, then never shows it. A file is never enlarged here — the client is asked for the original.
MIN_AD_WIDTH = 500


def _file(path: str) -> Path:
    p = Path(str(path or "").strip()).resolve()
    if not any(p == r or r in p.parents for r in ALLOWED_ROOTS):
        raise ValueError(f"media must be a file under /opt/data (a path from the chat or a MEDIA line), not {p}")
    if not p.is_file():
        raise ValueError(f"No such file: {p}")
    return p


def _digest(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _cache() -> dict:
    try:
        return json.loads(UPLOADS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _remember(key: str, value: dict) -> None:
    data = _cache()
    data[key] = value
    UPLOADS.parent.mkdir(parents=True, exist_ok=True)
    tmp = UPLOADS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(UPLOADS)


def _upload_image_bytes(act: str, data: bytes) -> str:
    res = api.post(f"{act}/adimages", bytes=base64.b64encode(data).decode())
    images = res.get("images") or {}
    first = next(iter(images.values()), {})
    if not first.get("hash"):
        raise api.ApiError(0, None, f"adimages gave no hash: {json.dumps(res)[:200]}")
    return first["hash"]


def _image_bytes(p: Path) -> bytes:
    """JPEG or PNG as is; anything else (webp, gif...) converted to JPEG with ffmpeg."""
    if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
        return p.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "image.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-frames:v", "1", "-q:v", "2", str(out)],
                       check=True, timeout=120)
        return out.read_bytes()


def _cover(p: Path) -> bytes:
    """A frame from the first second of the video, as JPEG — the ad's cover."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "cover.jpg"
        for at in ("1", "0"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", at, "-i", str(p), "-frames:v", "1",
                            "-q:v", "2", str(out)], timeout=120)
            if out.is_file() and out.stat().st_size:
                return out.read_bytes()
    raise ValueError(f"Could not take a frame from the video {p.name} — is it a real video file?")


def _multipart(fields: dict, file_field: str, chunk: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="chunk"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n".encode() + chunk + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _video_call(act: str, fields: dict, chunk: bytes | None = None) -> dict:
    """POST to graph-video's advideos edge (resumable upload phases); a chunk goes as multipart."""
    s = api.settings()
    fields = {k: v for k, v in fields.items() if v is not None}
    fields["access_token"] = s["token"]
    if s["secret"]:
        fields["appsecret_proof"] = hmac.new(s["secret"].encode(), s["token"].encode(), hashlib.sha256).hexdigest()
    url = f"https://graph-video.facebook.com/{s['version']}/{act}/advideos"
    if chunk is None:
        return api.call("POST", url, {k: v for k, v in fields.items() if k not in ("access_token", "appsecret_proof")})
    body, ctype = _multipart(fields, "video_file_chunk", chunk)
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode("utf-8", "replace")).get("error") or {}
        except ValueError:
            err = {}
        raise api.ApiError(exc.code, err.get("code"), (err.get("message") or f"HTTP {exc.code}").replace(
            s["token"], "<token>"), err.get("error_subcode")) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise api.ApiError(0, None, f"network error: {getattr(exc, 'reason', exc)}") from None


def _upload_video(act: str, p: Path) -> str:
    size = p.stat().st_size
    if size > MAX_VIDEO:
        raise ValueError(f"The video is {size // 1024 ** 2} MB — Meta takes ad videos up to 4 GB.")
    start = _video_call(act, {"upload_phase": "start", "file_size": size})
    session, video_id = start["upload_session_id"], start["video_id"]
    lo, hi = int(start["start_offset"]), int(start["end_offset"])
    with p.open("rb") as f:
        while lo < hi:
            f.seek(lo)
            got = _video_call(act, {"upload_phase": "transfer", "upload_session_id": session, "start_offset": lo},
                              f.read(hi - lo))                     # Meta names the range it wants next
            lo, hi = int(got["start_offset"]), int(got["end_offset"])
    _video_call(act, {"upload_phase": "finish", "upload_session_id": session, "title": p.stem[:60]})
    return str(video_id)


def _wait_ready(video_id: str, wait: int = VIDEO_READY_WAIT) -> None:
    deadline = time.time() + wait
    while True:
        status = (api.get(video_id, fields="status").get("status") or {})
        state = status.get("video_status")
        if state == "ready":
            return
        if state == "error":
            raise ValueError(f"Meta could not process the video: {json.dumps(status)[:200]}")
        if time.time() > deadline:
            raise TimeoutError("Meta is still processing the video — call ads_boost_prepare again with the same media "
                               "in a few minutes (the upload is kept, it is not sent twice).")
        time.sleep(10)


def local(path: str) -> tuple[Path, str]:
    """The file an ad is made from, found and named: (path, "video" | "image"). Nothing is uploaded."""
    p = _file(path)
    ext = p.suffix.lower()
    if ext not in VIDEO_EXT | IMAGE_EXT:
        guess = (mimetypes.guess_type(p.name)[0] or "")
        ext = ".mp4" if guess.startswith("video/") else ".jpg" if guess.startswith("image/") else ext
    if ext not in VIDEO_EXT | IMAGE_EXT:
        raise ValueError(f"{p.name}: an ad needs a video (mp4, mov) or a picture (jpg, png)")
    return p, "image" if ext in IMAGE_EXT else "video"


def size(p: Path):
    """(width, height) a picture or video is shown at (a phone video's rotation turns it), read with ffprobe; None
    when it cannot be told (no ffprobe, an unreadable file): then nothing is refused for it."""
    probe = shutil.which("ffprobe")
    if not probe:
        return None
    try:
        done = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=width,height:stream_tags=rotate:stream_side_data=rotation", "-of", "json",
                               str(p)], capture_output=True, text=True, timeout=60)
        stream = (json.loads(done.stdout or "{}").get("streams") or [{}])[0]
        width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not width or not height:
        return None
    turns = [str((stream.get("tags") or {}).get("rotate") or "")]
    turns += [str(s.get("rotation") or "") for s in stream.get("side_data_list") or [] if isinstance(s, dict)]
    if any(t.lstrip("-") in ("90", "270") for t in turns):
        width, height = height, width
    return width, height


def too_narrow(p: Path) -> str:
    """Why Meta would not show this file on Instagram for its width, said before anything is made — or ""."""
    got = size(p)
    if not got or got[0] >= MIN_AD_WIDTH:
        return ""
    return (f"{p.name} is {got[0]}×{got[1]} px: Meta shows no ad on Instagram whose picture or video is narrower than "
            f"{MIN_AD_WIDTH} px (it makes the ad, then never shows it). Ask the client for the original file, in "
            "Telegram sent as a file (📎 → File) so Telegram does not make it smaller; the file is never enlarged "
            "here.")


def media(path: str, act: str) -> dict:
    """Upload (or reuse) a local video / picture for an ad → {"kind", "video_id"?, "image_hash", "file"}."""
    p, what = local(path)
    narrow = too_narrow(p)
    if narrow:
        raise ValueError(narrow)
    key = f"{act}:{_digest(p)}"
    known = _cache().get(key)
    if what == "image":
        if not known:
            known = {"kind": "image", "image_hash": _upload_image_bytes(act, _image_bytes(p))}
            _remember(key, known)
        return {**known, "file": p.name}
    if not known:
        known = {"kind": "video", "video_id": _upload_video(act, p), "image_hash": _upload_image_bytes(act, _cover(p))}
        _remember(key, known)                     # before waiting: a retry after a timeout reuses the upload
    _wait_ready(known["video_id"])
    return {**known, "file": p.name}


# --- lead forms ---------------------------------------------------------------

def lead_access() -> tuple[bool, str]:
    """Whether the token may create lead forms and read their leads (and the form has a privacy page)."""
    if not privacy_url():
        return False, "data/.env has no META_LEADFORM_PRIVACY_URL (Meta requires a privacy policy link on the form)"
    try:
        perms = api.get("me/permissions").get("data") or []
    except api.ApiError as exc:
        return False, f"could not read the token's permissions ({exc})"
    granted = {p.get("permission") for p in perms if p.get("status") == "granted"}
    missing = [p for p in LEAD_PERMISSIONS if p not in granted]
    if missing:
        return False, ("the Meta token lacks " + ", ".join(missing) + " — Business Settings → System users → Generate "
                       "token with them, then put it in data/.env as META_ADS_ACCESS_TOKEN")
    # Without the page's one-time acceptance of the Lead Ads terms Meta refuses the ad set with "unknown error" (code 1)
    page = api.settings()["page"]
    try:
        accepted = api.call("GET", page, {"fields": "leadgen_tos_accepted"},
                            token=page_token(page)).get("leadgen_tos_accepted")
    except api.ApiError as exc:
        return False, f"could not check the page's Lead Ads terms ({exc})"
    if not accepted:
        return False, ("the Facebook page has not accepted Meta's Lead Ads terms yet — a page admin opens "
                       f"https://www.facebook.com/ads/leadgen/tos?page_id={page} once and taps Accept")
    return True, ""


def privacy_url() -> str:
    return team_env("META_LEADFORM_PRIVACY_URL").strip()


def page_token(page: str) -> str:
    token = api.get(page, fields="access_token").get("access_token")
    if not token:
        raise api.ApiError(0, None, "the page gave no access token — the system user needs the page assigned")
    return token


FORM_QUESTION_MAX = 80       # the open question of a lead form: longer is refused when the ad is planned (boost.py)


def lead_form(page: str, name: str, question: str = "", profile_url: str = "") -> str:
    """A new instant form on the page: full name, phone, and one optional open question → the form id."""
    questions = [{"type": "FULL_NAME"}, {"type": "PHONE"}]
    if question:
        questions.append({"type": "CUSTOM", "key": "need", "label": question[:FORM_QUESTION_MAX]})
    params = {"name": name[:100], "questions": questions,
              "privacy_policy": {"url": privacy_url(), "link_text": "Maxfiylik siyosati"},
              "follow_up_action_url": profile_url or privacy_url()}
    return api.call("POST", f"{page}/leadgen_forms", params, token=page_token(page))["id"]


def archive_form(page: str, form_id: str) -> None:
    try:
        api.call("POST", form_id, {"status": "ARCHIVED"}, token=page_token(page))
    except api.ApiError:
        pass
