"""Getting media from a link, direct first: yt-dlp from this server, then paid or remote fallbacks.

get_media() returns the post as slides — one video for a Reel/Short/clip, several images and videos for an
Instagram carousel. Order per site:
  instagram  yt-dlp (free) -> Apify post/reel scraper
  youtube    yt-dlp (works only with cookies or a proxy: YouTube blocks the server IP) -> Apify downloader
  other      yt-dlp (also plain .mp4 links)
YouTube playlists are not media: playlist() lists their videos so each one is studied on its own."""

import json
import logging
import os
import re
import subprocess
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..common.env import env as _env

logger = logging.getLogger(__name__)

YTDLP = os.environ.get("VIDEO_WATCH_YTDLP", "/opt/data/bin/yt-dlp")
SECRETS_DIR = Path(os.environ.get("VIDEO_WATCH_SECRETS_DIR", "/opt/data/secrets"))
MAX_FILESIZE = "300M"
MAX_FILESIZE_BYTES = 300 * 1024 * 1024
MAX_SLIDES = 20
MAX_SLIDE_VIDEOS = 4
PLAYLIST_LIMIT = 50
VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})")
MEDIA_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4a", ".part", ".ytdl"}

_SITES = {
    "youtube": ("youtube.com", "youtu.be"),
    "instagram": ("instagram.com",),
    "tiktok": ("tiktok.com",),
}


def site(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for name, domains in _SITES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return "other"


def is_playlist(url: str) -> bool:
    """A YouTube playlist link (a watch?v=...&list=... link is one video)."""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    return site(url) == "youtube" and "list" in query and "v" not in query and "/shorts/" not in parsed.path


def _run(cmd: list, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _net_args(name: str) -> list:
    args = []
    cookies = SECRETS_DIR / f"{name}-cookies.txt"
    if cookies.is_file():
        args += ["--cookies", str(cookies)]
    proxy = _env(f"VIDEO_WATCH_{name.upper()}_PROXY") or _env("VIDEO_WATCH_PROXY")
    if proxy:
        args += ["--proxy", proxy]
    return args


def _ytdlp_error(proc: subprocess.CompletedProcess) -> str:
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    return next((ln for ln in reversed(lines) if "ERROR" in ln), lines[-1] if lines else "unknown error")


def _blocked(err: str) -> bool:
    low = err.lower()
    return any(s in low for s in ("confirm you", "sign in", "login required", "log in", "cookies",
                                  "rate-limit", "not available"))


def download(target: str, name: str, work: Path, max_duration: int, stem: str = "video",
             info_json: bool = False) -> tuple:
    """yt-dlp a page URL (or, with info_json, a saved .info.json) -> (video_path, info_dict).
    Raises RuntimeError with a user-facing message."""
    cmd = [
        YTDLP, "--no-playlist", "--no-progress", "--js-runtimes", "node",
        # Best quality up to 720 on the SHORTER side ("res" in yt-dlp): a vertical 720p Reel is 720x1280, which a
        # plain height<=720 filter rejected — it fell back to 360x640, too small for colours and on-screen text.
        "-f", "bv*+ba/b", "-S", "res:720",
        "--merge-output-format", "mp4",
        "--max-filesize", MAX_FILESIZE,
        "--match-filter", f"duration <=? {max_duration}",
        "--write-info-json",
        "-o", str(work / f"{stem}.%(ext)s"),
        "--print", "after_move:filepath",
        *_net_args(name),
    ]
    cmd += ["--load-info-json", target] if info_json else [target]

    proc = _run(cmd, timeout=600)
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
    video = Path(lines[-1]) if lines else None
    if proc.returncode != 0 or not video or not video.is_file():
        err = _ytdlp_error(proc)
        if _blocked(err):
            raise RuntimeError(f"{name} blocked the request from the server or required a login. Fix: "
                               f"add the file {SECRETS_DIR / f'{name}-cookies.txt'} (a cookies.txt "
                               f"exported from a browser) or set VIDEO_WATCH_{name.upper()}_PROXY / VIDEO_WATCH_PROXY "
                               f"ni sozlash. yt-dlp: {err}")
        if "does not pass filter" in err.lower():
            raise RuntimeError(f"The video is longer than {max_duration // 60} minutes — give a shorter video.")
        raise RuntimeError(f"Could not download the video. yt-dlp: {err}")

    info = {}
    info_path = work / f"{stem}.info.json"
    if info_path.is_file():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
        except Exception:
            info = {}
    return video, info


def fetch(url: str, dest: Path) -> Path:
    """Stream a direct media URL to disk (Instagram CDN, Apify download links)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    size = 0
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
        while chunk := resp.read(1 << 20):
            size += len(chunk)
            if size > MAX_FILESIZE_BYTES:
                raise RuntimeError(f"The file is larger than {MAX_FILESIZE}.")
            out.write(chunk)
    return dest


def cleanup(work: Path) -> None:
    """Drop the heavy media; frames, sheets and slide images stay for vision_analyze."""
    for p in work.rglob("*"):
        if p.is_file() and p.suffix in MEDIA_SUFFIXES:
            p.unlink(missing_ok=True)


def metadata(info: dict, url: str) -> dict:
    keys = ("title", "uploader", "channel", "view_count", "like_count", "comment_count", "upload_date")
    meta = {k: info.get(k) for k in keys if info.get(k) not in (None, "")}
    meta["url"] = info.get("webpage_url") or url
    if info.get("duration"):
        meta["duration_seconds"] = round(info["duration"], 1)
    description = (info.get("description") or "").strip()
    if description:
        meta["description"] = description[:1500] + ("…" if len(description) > 1500 else "")
    return meta


# --- instagram ---------------------------------------------------------------

def _instagram_kind(url: str, entries: int, video: bool) -> str:
    if entries > 1:
        return "carousel"
    if "/reel/" in url or "/reels/" in url:
        return "reel"
    return "video" if video else "photo"


def _instagram_direct(url: str, work: Path, max_duration: int) -> tuple:
    if "/stories/" in url and not (SECRETS_DIR / "instagram-cookies.txt").is_file():
        raise RuntimeError("Instagram stories can only be fetched with a login: "
                           f"add the file {SECRETS_DIR / 'instagram-cookies.txt'}.")
    proc = _run([YTDLP, "-J", "--ignore-no-formats-error", "--no-progress", "--js-runtimes", "node",
                 *_net_args("instagram"), url], timeout=180)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"yt-dlp: {_ytdlp_error(proc)}")
    info = json.loads(proc.stdout)
    entries = (info.get("entries") or [info])[:MAX_SLIDES]
    slides, videos = [], 0
    for n, entry in enumerate(entries, 1):
        stem = f"slide_{n:02d}"
        if entry.get("formats") and videos < MAX_SLIDE_VIDEOS:
            videos += 1
            src = work / f"{stem}.src.json"
            src.write_text(json.dumps(entry), encoding="utf-8")
            path, _ = download(str(src), "instagram", work, max_duration, stem=stem, info_json=True)
            src.unlink(missing_ok=True)
            slides.append({"type": "video", "path": path})
        elif entry.get("formats"):
            slides.append({"type": "video", "path": None})
        elif entry.get("thumbnail"):
            slides.append({"type": "image", "path": fetch(entry["thumbnail"], work / f"{stem}.jpg")})
    if not slides:
        raise RuntimeError("yt-dlp found neither an image nor a video in the post.")
    head = entries[0] if len(entries) == 1 else info
    meta = metadata({**head, "description": info.get("description") or head.get("description"),
                     "title": None}, url)
    meta["url"] = url.split("?")[0]
    meta["kind"] = _instagram_kind(url, len(entries), any(s["type"] == "video" for s in slides))
    return slides, meta


def _instagram_apify(url: str, work: Path) -> tuple:
    from ..social_media.instagram import slides_for_watch
    raw, meta = slides_for_watch(url)
    slides, videos = [], 0
    for n, slide in enumerate(raw[:MAX_SLIDES], 1):
        if slide["type"] == "video" and videos < MAX_SLIDE_VIDEOS:
            videos += 1
            slides.append({"type": "video", "path": fetch(slide["url"], work / f"slide_{n:02d}.mp4")})
        elif slide["type"] == "video":
            slides.append({"type": "video", "path": None})
        else:
            slides.append({"type": "image", "path": fetch(slide["url"], work / f"slide_{n:02d}.jpg")})
    return slides, meta


# --- youtube -----------------------------------------------------------------

def _youtube_apify(url: str, work: Path, max_duration: int) -> tuple:
    from ..social_media.youtube import media_for_watch
    file_url, meta = media_for_watch(url, max_duration)
    meta["url"] = url
    return [{"type": "video", "path": fetch(file_url, work / "video.mp4")}], meta


def playlist(url: str) -> dict:
    """The videos of a YouTube playlist: yt-dlp lists them without downloading, Apify as a fallback."""
    proc = _run([YTDLP, "-J", "--flat-playlist", "--playlist-end", str(PLAYLIST_LIMIT), "--no-progress",
                 *_net_args("youtube"), url], timeout=180)
    if proc.returncode == 0 and proc.stdout.strip():
        info = json.loads(proc.stdout)
        videos = [{"url": f"https://www.youtube.com/watch?v={e['id']}", "title": e.get("title"),
                   "duration_seconds": e.get("duration")} for e in info.get("entries") or [] if e.get("id")]
        head = {"title": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
                "count": info.get("playlist_count") or len(videos)}
    else:
        logger.info("yt-dlp playlist failed (%s), using Apify", _ytdlp_error(proc))
        from ..common.apify import run_actor
        from ..social_media.youtube import SCRAPER, _seconds
        items = [i for i in run_actor(SCRAPER, {"startUrls": [{"url": url}], "maxResults": PLAYLIST_LIMIT})
                 if not i.get("error")]
        videos = [{"url": i.get("url"), "title": i.get("title"), "duration_seconds": _seconds(i.get("duration"))}
                  for i in items]
        head = {"channel": items[0].get("channelName") if items else None, "count": len(videos)}
    if not videos:
        raise RuntimeError("The playlist is empty or private.")
    for n, v in enumerate(videos, 1):
        v["n"] = n
    return {"playlist": {k: v for k, v in head.items() if v}, "videos": videos}


# --- entry point -------------------------------------------------------------

def get_media(url: str, work: Path, max_duration: int, youtube_apify_max: int = None) -> tuple:
    """(slides, metadata, via) for a page URL. slides: [{"type": "video"|"image", "path": Path|None}];
    path is None for carousel videos beyond MAX_SLIDE_VIDEOS. youtube_apify_max: longest YouTube video
    the paid Apify downloader may fetch (None = no Apify fallback for YouTube)."""
    name = site(url)
    try:
        if name == "instagram":
            slides, meta = _instagram_direct(url, work, max_duration)
            return slides, meta, "yt-dlp"
        video, info = download(url, name, work, max_duration)
        return [{"type": "video", "path": video}], metadata(info, url), "yt-dlp"
    except subprocess.TimeoutExpired:
        direct_error = "yt-dlp vaqti tugadi"
    except Exception as exc:
        direct_error = str(exc)
    cleanup(work)

    if name == "instagram" and _env("APIFY_TOKEN") and "/stories/" not in url:
        logger.info("yt-dlp failed for %s (%s), using Apify", url, direct_error)
        slides, meta = _instagram_apify(url, work)
        return slides, meta, "apify"
    if name == "youtube" and youtube_apify_max and _env("APIFY_TOKEN"):
        logger.info("yt-dlp failed for %s (%s), using Apify", url, direct_error)
        try:
            slides, meta = _youtube_apify(url, work, youtube_apify_max)
        except RuntimeError as exc:
            raise RuntimeError(f"YouTube blocked the direct download from the server; it failed through Apify "
                               f"too: {exc}") from exc
        return slides, meta, "apify"
    raise RuntimeError(direct_error)
