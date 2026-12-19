"""video_study handler: the Gemini fallback for videos video_watch cannot download (YouTube blocks this
server's IP) — a timestamped map of the whole video, then close-up step-by-step notes of chosen parts.
YouTube links go to Gemini as-is; other sources are downloaded and uploaded through the Gemini File API."""

import json
import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..common import gemini
from . import sources
from .video_watch import CLOSEUP, _contact_sheets, _extract_frames, _playlist_result, _probe, _workdir, hms

logger = logging.getLogger(__name__)

MAX_DURATION = 4 * 3600         # seconds
MAP_CHUNK = 600                 # 10-min windows keep Gemini's timestamps accurate
MAP_FPS = 1                     # 0.5 drifts by several minutes on long videos
ZOOM_PIECE = 60
ZOOM_PAD = 60                   # map timestamps can be off by a minute or two
ZOOM_MAX_TOTAL = 30 * 60
ZOOM_MAX_SEGMENTS = 6
ZOOM_FRAMES = 8                 # per segment, local videos only
WORKERS = 8
MODES = ["talking_head", "screen_demo", "slides", "b_roll", "other"]

MAP_SCHEMA = {
    "type": "OBJECT",
    "properties": {"segments": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "start_sec": {"type": "INTEGER"},
        "end_sec": {"type": "INTEGER"},
        "mode": {"type": "STRING", "enum": MODES},
        "topic": {"type": "STRING"},
        "on_screen": {"type": "STRING"},
        "key_points": {"type": "STRING"},
        "zoom_worthy": {"type": "BOOLEAN"},
    }, "required": ["start_sec", "end_sec", "mode", "topic", "on_screen", "zoom_worthy"]}}},
    "required": ["segments"],
}

LANGUAGE = ("Always answer in Uzbek (Latin script), whatever language the video is in. Keep only app, button, "
            "menu and on-screen text names exactly as shown, in their original language.")


def parse_time(value) -> int:
    """'1:14:00' / '74:00' / '4440' / 4440 -> seconds."""
    if isinstance(value, (int, float)):
        return int(value)
    total = 0
    for part in str(value).strip().split(":"):
        total = total * 60 + int(float(part))
    return total


# --- source -------------------------------------------------------------------

def _youtube_meta(url: str) -> tuple:
    """(duration_seconds, metadata) from the Apify YouTube scraper."""
    from ..common.apify import run_actor
    from ..social_media.youtube import SCRAPER, _seconds, _UNAVAILABLE, video_summary
    try:
        items = run_actor(SCRAPER, {"startUrls": [{"url": url}], "maxResults": 1})
    except RuntimeError as exc:
        if "NO_RESULTS" in str(exc) or "UNAVAILABLE" in str(exc):
            raise RuntimeError(_UNAVAILABLE) from exc
        raise
    item = items[0] if items else {}
    if not item or item.get("error"):
        raise RuntimeError(_UNAVAILABLE)
    return _seconds(item.get("duration")), video_summary(item, description_limit=800)


def _durations(work: Path, url: str, duration: int = None) -> int:
    """YouTube durations remembered from map, so zoom can stay inside the video without another lookup."""
    path = work.parent / "durations.json"
    match = sources.VIDEO_ID.search(url)
    key = match.group(1) if match else url
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if duration is None and key not in cache:
        duration = _youtube_meta(url)[0]
    if duration is not None:
        cache[key] = duration
        path.write_text(json.dumps(cache), encoding="utf-8")
    return int(cache[key] or 0)


def _local_video(url: str, work: Path) -> tuple:
    """(video_path, metadata or None) for non-YouTube sources (first video of a carousel)."""
    local = Path(url.removeprefix("file://"))
    if local.is_absolute() and local.is_file():
        return local, None
    slides, meta, _ = sources.get_media(url, work, MAX_DURATION)
    video = next((s["path"] for s in slides if s["type"] == "video" and s["path"]), None)
    if not video:
        raise RuntimeError("This post is not a video (an image or a carousel) — look at its images with video_watch.")
    return video, meta


# --- map ----------------------------------------------------------------------

def _map_chunk(uri: str, mime: str, a: int, b: int, question: str) -> tuple:
    focus = (f" The viewer is especially interested in: {question}. Mark zoom_worthy=true for parts that "
             "show or explain this.") if question else ""
    prompt = (
        f"This is the part of a long video from {hms(a)} to {hms(b)}. Split it into consecutive sections "
        "of 30 seconds to 5 minutes, without gaps, following real topic and scene changes. Give start_sec and "
        "end_sec as whole seconds from the start of the FULL video. For each section: the topic, the mode, "
        "what is visible on screen (app, window, panel, slide or on-screen text), the key points said, and "
        "zoom_worthy=true only when something concrete is demonstrated on screen (steps, settings, UI, "
        f"a technique being shown) that is worth watching closely.{focus}"
    )
    text, tokens = gemini.generate([gemini.video_part(uri, a, b, MAP_FPS, mime), {"text": prompt}],
                                   resolution="LOW", schema=MAP_SCHEMA, system=LANGUAGE)
    segments = json.loads(text).get("segments") or []
    starts = [int(s.get("start_sec") or 0) for s in segments]
    # Gemini sometimes counts from the start of the clip instead of the full video.
    relative = a > 0 and starts and max(starts) <= (b - a) + 5 and min(starts) < a - 5
    out = []
    for s in segments:
        start = max(int(s.get("start_sec") or 0) + (a if relative else 0), a)
        if start < b - 5:       # sections starting at the very end belong to the next window
            out.append({**s, "start_sec": start})
    return sorted(out, key=lambda s: s["start_sec"]), tokens


def _map(uri: str, mime: str, duration: int, question: str) -> tuple:
    windows = [(a, min(a + MAP_CHUNK, duration)) for a in range(0, duration, MAP_CHUNK)]
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda w: _map_chunk(uri, mime, w[0], w[1], question), windows))
    segments, tokens = [], 0
    for (a, b), (chunk, used) in zip(windows, results):
        tokens += used
        for i, s in enumerate(chunk):
            end = chunk[i + 1]["start_sec"] if i + 1 < len(chunk) else b
            if end <= s["start_sec"]:
                continue
            item = {"start": hms(s["start_sec"]), "end": hms(end), "mode": s.get("mode"),
                    "topic": s.get("topic"), "on_screen": (s.get("on_screen") or "")[:300]}
            if s.get("key_points"):
                item["key_points"] = s["key_points"][:300]
            if s.get("zoom_worthy"):
                item["zoom_worthy"] = True
            segments.append(item)
    return segments, tokens


# --- zoom ---------------------------------------------------------------------

def _zoom_spans(raw: list, duration: int) -> list:
    spans = []
    for seg in raw[:ZOOM_MAX_SEGMENTS]:
        a, b = parse_time(seg.get("start")), parse_time(seg.get("end"))
        if b <= a:
            raise RuntimeError(f"Invalid range: {seg.get('start')}–{seg.get('end')}")
        if duration and a >= duration:
            raise RuntimeError(f"{seg.get('start')} is after the end of the video ({hms(duration)}).")
        a, b = max(a - ZOOM_PAD, 0), b + ZOOM_PAD
        spans.append((a, min(b, duration) if duration else b))
    if sum(b - a for a, b in spans) > ZOOM_MAX_TOTAL:
        raise RuntimeError(f"Zoom segments must not exceed {ZOOM_MAX_TOTAL // 60} minutes in total — shorten the ranges.")
    return spans


def _split(a: int, b: int) -> list:
    """1-minute pieces: Gemini summarises long clips coarsely but reads the UI closely in short ones."""
    pieces = [[x, min(x + ZOOM_PIECE, b)] for x in range(a, b, ZOOM_PIECE)]
    if len(pieces) > 1 and pieces[-1][1] - pieces[-1][0] < 15:
        pieces[-2][1] = pieces.pop()[1]
    return [tuple(p) for p in pieces]


def _zoom_piece(uri: str, mime: str, a: int, b: int, question: str) -> tuple:
    task = (f"Focus on: {question}. " if question else "") + (
        "Write a step-by-step guide that lets someone reproduce what is done on screen. For each step give the "
        "timestamp (H:MM:SS of the FULL video) and read the interface carefully: the tool or button selected, "
        "panel and menu names, values in option bars and dialogs (size, opacity, speed, font, colour, etc.), "
        "layers or tracks added and changed, keyboard shortcut overlays, and what visibly changes as a result. "
        "Many videos have little or no narration, so read everything you can from the screen. Add the speaker's "
        "important tips if any (short quotes translated into Uzbek) and meaningful on-screen text. Never guess a "
        "value you cannot read — write \"unreadable\". Output only the list of steps, no introduction.")
    prompt = f"Watch this part of the video closely ({hms(a)}–{hms(b)}). {task}"
    return gemini.generate([gemini.video_part(uri, a, b, 1, mime), {"text": prompt}], resolution="HIGH",
                           system=LANGUAGE)


def _zoom(uri: str, mime: str, spans: list, question: str) -> tuple:
    jobs = [(i, a, b) for i, span in enumerate(spans) for a, b in _split(*span)]
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda j: _zoom_piece(uri, mime, j[1], j[2], question), jobs))
    notes = []
    for i, (a, b) in enumerate(spans):
        parts = [text.strip() for (k, _, _), (text, _) in zip(jobs, results) if k == i]
        notes.append({"start": hms(a), "end": hms(b), "notes": "\n\n".join(parts)})
    return notes, sum(t for _, t in results)


def _segment_sheets(video: Path, spans: list, work: Path) -> list:
    sheets = []
    for i, (a, b) in enumerate(spans):
        step = (b - a) / ZOOM_FRAMES
        times = [round(a + step * (k + 0.5), 1) for k in range(ZOOM_FRAMES)]
        sub = work / f"segment_{i + 1}"
        sub.mkdir(exist_ok=True)
        frames = _extract_frames(video, times, sub, CLOSEUP["width"])
        if frames:
            sheets += _contact_sheets(frames, sub, CLOSEUP)
    return sheets


# --- tool ---------------------------------------------------------------------

def video_study(args: dict, **kwargs) -> str:
    url = (args.get("url") or "").strip()
    if not url:
        return json.dumps({"success": False, "error": "url is required"})
    mode = args.get("mode") or "map"
    question = str(args.get("question") or "").strip()
    raw_segments = args.get("segments") or []
    if mode == "zoom" and not raw_segments:
        return json.dumps({"success": False, "error": "zoom needs segments: [{start, end}]"})

    site = sources.site(url)
    if sources.is_playlist(url):
        try:
            return _playlist_result(url).replace("with video_watch", "with video_study", 1)
        except Exception as exc:
            return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    work = _workdir()
    uploaded = None
    try:
        meta, video = None, None
        if site == "youtube":
            match = sources.VIDEO_ID.search(url)   # drop list=, si=, t=: Gemini gets one plain video link
            uri, mime = (f"https://www.youtube.com/watch?v={match.group(1)}" if match else url), "video/*"
            if mode == "map":
                duration, meta = _youtube_meta(url)
                if not duration:
                    raise RuntimeError("Could not determine the video's duration.")
                _durations(work, url, duration)
            else:
                duration = _durations(work, url)
        else:
            video, meta = _local_video(url, work)
            duration = int(_probe(video)[0])
            uploaded = gemini.upload(video)
            uri, mime = uploaded["uri"], uploaded.get("mimeType") or "video/mp4"
        if duration > MAX_DURATION:
            raise RuntimeError(f"The video is {hms(duration)} — longer than {MAX_DURATION // 3600} hours, not analysed.")

        local = Path(url.removeprefix("file://")).is_absolute()
        result = {"success": True, "source": "file" if local else site, "model": gemini.model()}
        if meta:
            result["metadata"] = meta
        if duration:
            result["duration"] = hms(duration)

        if mode == "zoom":
            spans = _zoom_spans(raw_segments, duration)
            result["segments"], result["gemini_tokens"] = _zoom(uri, mime, spans, question)
            if video is not None:
                result["contact_sheets"] = _segment_sheets(video, spans, work)
                result["next_step"] = "Call vision_analyze on contact_sheets to see the frames yourself."
        else:
            result["segments"], result["gemini_tokens"] = _map(uri, mime, duration, question)
            result["next_step"] = ("Pick the parts that matter (zoom_worthy ones first) and call video_study again "
                                   "with mode='zoom' and segments=[{start, end}] for step-by-step details.")
        return json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        logger.warning("video_study failed for %s: %s", url, exc)
        return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    finally:
        if uploaded:
            gemini.delete(uploaded["name"])
        sources.cleanup(work)
        for p in work.glob("*.info.json"):
            p.unlink(missing_ok=True)
        if not any(work.iterdir()):
            shutil.rmtree(work, ignore_errors=True)
