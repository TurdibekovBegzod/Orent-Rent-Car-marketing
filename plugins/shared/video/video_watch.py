"""video_watch handler: download the video (direct first, see sources.py) -> frame contact sheets + a
timestamped transcript, so the agent's own model watches it. Videos up to 2 hours: the whole length is
sampled, and start/end looks closely at one part (dense, larger frames). Downloads are cached for a few
hours, so the close-ups after an overview do not download again."""

import hashlib
import json
import logging
import math
import shutil
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from . import deep, sources

logger = logging.getLogger(__name__)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MAX_DURATION = 2 * 3600          # seconds, direct downloads
YOUTUBE_APIFY_MAX = 10 * 60      # the Apify fallback bills per MB
CACHE_TTL = 12 * 3600
MAX_FRAMES = 120
SLIDE_VIDEO_FRAMES = 8
TRANSCRIPT_CHUNK = 600           # long audio is transcribed in 10-min pieces, each gets a [H:MM:SS] mark
TRANSCRIBE_WORKERS = 4
INLINE_TRANSCRIPT = 30_000       # chars; longer transcripts go to a file the agent reads
OVERVIEW = {"width": 360, "cols": 4, "per_sheet": 12}
CLOSEUP = {"width": 640, "cols": 3, "per_sheet": 6}
HOOK_WIDTH = 540                 # first_second_frame, for report cards


def _home() -> Path:
    try:
        from hermes_constants import get_hermes_home
        return Path(get_hermes_home())
    except Exception:
        import os
        return Path(os.environ.get("HERMES_HOME", "/opt/data"))


def _workdir() -> Path:
    path = _home() / "workspace" / "video_watch" / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run(cmd: list, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def hms(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def parse_time(value) -> float:
    """'1:14:00' / '74:00' / '4440' / 4440 -> seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    total = 0.0
    for part in str(value).strip().split(":"):
        total = total * 60 + float(part)
    return total


# --- download cache -----------------------------------------------------------

def _cache_key(url: str) -> str:
    """Same video, same key: tracking params (si, utm, img_index...) are ignored."""
    match = sources.VIDEO_ID.search(url) if sources.site(url) == "youtube" else None
    if match:
        key = "youtube:" + match.group(1)
    elif sources.site(url) == "instagram":
        key = "instagram:" + urlparse(url).path.replace("/reels/", "/reel/").rstrip("/")
    else:
        key = url
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def _media(url: str) -> tuple:
    """(slides, metadata, via, cache_dir) from the cache or a fresh download."""
    root = _home() / "workspace" / "video_cache"
    root.mkdir(parents=True, exist_ok=True)
    for old in root.iterdir():
        if old.is_dir() and time.time() - old.stat().st_mtime > CACHE_TTL:
            shutil.rmtree(old, ignore_errors=True)
    entry = root / _cache_key(url)
    saved = entry / "media.json"
    if saved.is_file():
        data = json.loads(saved.read_text(encoding="utf-8"))
        slides = [{**s, "path": Path(s["path"]) if s["path"] else None} for s in data["slides"]]
        if all(s["path"] is None or s["path"].is_file() for s in slides):
            return slides, data["meta"], data["via"], entry
    shutil.rmtree(entry, ignore_errors=True)
    entry.mkdir()
    try:
        slides, meta, via = sources.get_media(url, entry, MAX_DURATION, youtube_apify_max=YOUTUBE_APIFY_MAX)
    except Exception:
        shutil.rmtree(entry, ignore_errors=True)
        raise
    for p in entry.glob("*.info.json"):
        p.unlink(missing_ok=True)
    saved.write_text(json.dumps({"slides": [{**s, "path": str(s["path"]) if s["path"] else None} for s in slides],
                                 "meta": meta, "via": via}, ensure_ascii=False), encoding="utf-8")
    return slides, meta, via, entry


# --- frames -------------------------------------------------------------------

def _probe(video: Path) -> tuple:
    """(duration_seconds, has_audio)."""
    proc = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                 "-of", "json", str(video)], timeout=60)
    data = json.loads(proc.stdout or "{}")
    duration = float((data.get("format") or {}).get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return duration, has_audio


def _timestamps(duration: float, n: int) -> list:
    """Dense sampling of the first 3 seconds (the hook), then even spacing to the end."""
    if duration <= 0:
        return [0.0]
    hook = [t for t in (0.3, 1.0, 2.0, 3.0) if t < duration - 0.2]
    rest_n = max(n - len(hook), 1)
    start = 4.0 if duration > 6 else duration / 2
    end = max(duration - 0.4, start)
    step = (end - start) / max(rest_n - 1, 1)
    rest = [start + i * step for i in range(rest_n)] if duration > 4 else []
    times = []
    for t in sorted(round(t, 1) for t in hook + rest if t < duration):
        if not times or t - times[-1] >= 0.3:
            times.append(t)
    return times[:n] or [0.0]


def _span_times(a: float, b: float, n: int) -> list:
    step = (b - a) / n
    return [round(a + step * (k + 0.5), 1) for k in range(n)]


def _default_frames(duration: float) -> int:
    """12 for clips; about one frame a minute for long videos."""
    return 12 if duration <= 12 * 60 else min(MAX_FRAMES, math.ceil(duration / 60))


def _extract_frames(video: Path, times: list, work: Path, width: int, prefix: str = "") -> list:
    def grab(item):
        i, t = item
        out = work / f"{prefix}frame_{i:03d}.jpg"
        _run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
              "-vf", f"scale={width}:-2", "-q:v", "4", "-y", str(out)], timeout=60)
        return {"time": hms(t) if t >= 3600 else f"{int(t // 60)}:{t % 60:04.1f}", "path": out} \
            if out.is_file() else None
    with ThreadPoolExecutor(8) as pool:
        return [f for f in pool.map(grab, enumerate(times)) if f]


def _hook_frame(video: Path, work: Path, duration: float, prefix: str = "") -> str:
    """The frame a scroller sees at 1 s, larger (540 px wide), for report cards."""
    out = work / f"{prefix}first_second.jpg"
    t = min(1.0, max(duration - 0.1, 0))
    _run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
          "-vf", f"scale={HOOK_WIDTH}:-2", "-q:v", "3", "-y", str(out)], timeout=60)
    if not out.is_file():
        return ""
    try:                                # saved again by Pillow: a standard JPEG that Word and PDF tools read
        from PIL import Image
        with Image.open(out) as im:
            im.convert("RGB").save(out, format="JPEG", quality=88)
    except Exception:
        pass
    return str(out)


def _contact_sheets(frames: list, work: Path, layout: dict, prefix: str = "") -> list:
    """Grids of frames (left-to-right, top-to-bottom) with the frame number and time drawn on each."""
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(FONT, 22)
    except Exception:
        font = ImageFont.load_default()
    sheets, per = [], layout["per_sheet"]
    for s in range(0, len(frames), per):
        chunk = frames[s:s + per]
        images = [Image.open(f["path"]).convert("RGB") for f in chunk]
        w, h = images[0].size
        cols = min(layout["cols"], len(images))
        rows = math.ceil(len(images) / cols)
        sheet = Image.new("RGB", (cols * w, rows * h), "black")
        draw = ImageDraw.Draw(sheet)
        for i, (img, f) in enumerate(zip(images, chunk)):
            x, y = (i % cols) * w, (i // cols) * h
            sheet.paste(img.resize((w, h)), (x, y))
            label = f"#{s + i + 1}  {f['time']}"
            box = draw.textbbox((x + 6, y + 6), label, font=font)
            draw.rectangle((box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), fill="black")
            draw.text((x + 6, y + 6), label, fill="yellow", font=font)
        path = work / f"{prefix}contact_sheet_{s // per + 1}.jpg"
        sheet.save(path, quality=85)
        sheets.append(str(path))
    return sheets


# --- transcript ---------------------------------------------------------------

def _transcribe_piece(video: Path, a: float, b: float, out: Path) -> dict:
    _run(["ffmpeg", "-v", "error", "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", str(video), "-vn", "-ac", "1",
          "-ar", "16000", "-b:a", "64k", "-y", str(out)], timeout=300)
    if not out.is_file():
        return {"error": "Could not extract the audio"}
    try:
        from tools.transcription_tools import transcribe_audio
        res = transcribe_audio(str(out))
    finally:
        out.unlink(missing_ok=True)
    if res.get("success"):
        return {"text": (res.get("transcript") or "").strip(), "provider": res.get("provider")}
    return {"error": res.get("error") or "Transkripsiya muvaffaqiyatsiz"}


def _transcribe(video: Path, work: Path, a: float, b: float) -> dict:
    """Speech in [a, b]. Pieces longer than TRANSCRIPT_CHUNK are marked with their start time."""
    pieces = [(x, min(x + TRANSCRIPT_CHUNK, b)) for x in _frange(a, b, TRANSCRIPT_CHUNK)]
    with ThreadPoolExecutor(TRANSCRIBE_WORKERS) as pool:
        results = list(pool.map(lambda p: _transcribe_piece(video, p[0], p[1], work / f"audio_{int(p[0])}.mp3"),
                                pieces))
    marked = len(pieces) > 1 or a > 0
    texts = [(f"[{hms(x)}] " if marked else "") + r["text"] for (x, _), r in zip(pieces, results) if r.get("text")]
    errors = [r["error"] for r in results if r.get("error") and "empty transcript" not in r["error"].lower()]
    out = {"transcript": "\n\n".join(texts)}
    if errors and not texts:
        out["error"] = errors[0]
    elif errors:
        out["error"] = f"{len(errors)} piece(s) were not transcribed: {errors[0]}"
    elif not texts:
        out["error"] = "No speech found (it may be music only or silent)"
    provider = next((r.get("provider") for r in results if r.get("provider")), None)
    if provider:
        out["provider"] = provider
    return out


def _frange(a: float, b: float, step: float) -> list:
    out, x = [], a
    while x < b - 1:
        out.append(x)
        x += step
    return out or [a]


def _speech(video: Path, has_audio: bool, transcribe: bool, work: Path, span: tuple, cache: Path) -> dict:
    if not has_audio:
        return {"transcript": "", "note": "no audio"}
    if not transcribe:
        return {"transcript": "", "note": "transcription disabled"}
    saved = cache / f"transcript_{int(span[0])}_{int(span[1])}.json" if cache else None
    if saved and saved.is_file():
        return json.loads(saved.read_text(encoding="utf-8"))
    speech = _transcribe(video, work, *span)
    if saved and not speech.get("error"):
        saved.write_text(json.dumps(speech, ensure_ascii=False), encoding="utf-8")
    return speech


def _put_transcript(result: dict, speech: dict, work: Path, prefix: str = "") -> None:
    text = speech.get("transcript", "")
    if len(text) > INLINE_TRANSCRIPT:
        path = work / f"{prefix}transcript.txt"
        path.write_text(text, encoding="utf-8")
        result["transcript_file"] = str(path)
        result["transcript"] = text[:3000] + "…"
        result["transcript_note"] = (f"The transcript is long ({len(text)} characters): read the full text from transcript_file "
                                     "with read_file. [H:MM:SS] marks — the start time of each piece.")
    else:
        result["transcript"] = text
    for key in ("error", "note", "provider"):
        if speech.get(key):
            result[f"transcript_{key}"] = speech[key]
    error = str(speech.get("error") or "").lower()
    if any(w in error for w in ("quota", "credits", "insufficient", "payment", "402")):
        result["transcript_note"] = (
            "The voice was NOT heard: the speech-to-text balance is used up (OpenRouter when data/.env has "
            "OPENROUTER_API_KEY, otherwise ElevenLabs). Read the on-screen text from the frames, never guess what "
            "was said, and tell the user once that the voice wasn't heard because that balance needs a top-up.")


# --- watching -----------------------------------------------------------------

def _watch_video(video: Path, work: Path, args: dict, cache: Path, prefix: str = "", frames_default: int = None,
                 transcribe: bool = True) -> dict:
    duration, has_audio = _probe(video)
    start, end = args.get("start"), args.get("end")
    if start not in (None, "") or end not in (None, ""):
        a = max(parse_time(start or 0), 0)
        b = min(parse_time(end), duration) if end not in (None, "") else duration
        if a >= duration:
            raise RuntimeError(f"{start} is after the end of the video ({hms(duration)}).")
        if b <= a:
            raise RuntimeError(f"Invalid range: {start}–{end}")
        n = _frames_arg(args, 12)
        times, layout, span = _span_times(a, b, n), CLOSEUP, (a, b)
    else:
        n = _frames_arg(args, frames_default or _default_frames(duration))
        times, layout, span = _timestamps(duration, n), OVERVIEW, (0, duration)
    fps_note = None
    if args.get("fps"):                                 # frame by frame: fps frames every second of the span
        times, fps_note = _fps_times(span, args["fps"])
        layout = CLOSEUP if span[1] - span[0] <= 30 else OVERVIEW

    frames = _extract_frames(video, times, work, layout["width"], prefix)
    if not frames:
        raise RuntimeError("Could not extract frames from the video")
    out = {
        "duration": hms(duration),
        "contact_sheets": _contact_sheets(frames, work, layout, prefix),
    }
    if span != (0, duration):
        out["span"] = f"{hms(span[0])}–{hms(span[1])}"
    if fps_note:
        out["frames_note"] = fps_note
    if len(frames) <= 24:
        out["frames"] = [{"n": i + 1, "time": f["time"], "path": str(f["path"])} for i, f in enumerate(frames)]
    if span == (0, duration) and duration > 0:
        hook = _hook_frame(video, work, duration, prefix)
        if hook:
            out["first_second_frame"] = hook
    _put_transcript(out, _speech(video, has_audio, transcribe, work, span, cache), work, prefix)
    out.update(_analysis(video, work, args, span, has_audio, prefix))
    return out


def _analysis(video: Path, work: Path, args: dict, span: tuple, has_audio: bool, prefix: str) -> dict:
    """auto: deep for parts up to 5 min, a light map for longer ones; basic: frames and transcript only."""
    mode = str(args.get("analysis") or "auto").lower()
    a, b = span
    if mode == "basic":
        return {}
    if mode not in ("map", "deep"):
        mode = "deep" if b - a <= deep.DEEP_MAX else "map"
    try:
        if mode == "deep" and b - a <= deep.DEEP_MAX:
            return {"analysis": deep.deep(video, a, b, work, has_audio, args.get("bucket_seconds"),
                                          _extract_frames, _contact_sheets, prefix)}
        result = deep.light_map(video, a, b, args.get("bucket_seconds"), has_audio)
        if mode == "deep":
            result["deep_note"] = (f"The deep analysis is for ranges up to {deep.DEEP_MAX // 60} minutes: find the needed part "
                                   "in the map and call again with start/end.")
        return {"analysis": result}
    except subprocess.TimeoutExpired:
        return {"analysis_error": "Tahlil vaqti tugadi"}
    except Exception as exc:
        logger.warning("analysis failed: %s", exc)
        return {"analysis_error": str(exc)}


def _fps_times(span: tuple, fps) -> tuple:
    """Every 1/fps seconds across the span (fps 0.2-5), at most MAX_FRAMES; the note says what was taken."""
    a, b = span
    try:
        fps = max(0.2, min(float(fps), 5.0))
    except (TypeError, ValueError):
        fps = 1.0
    step = 1 / fps
    if (b - a) / step > MAX_FRAMES:
        step = (b - a) / MAX_FRAMES
        note = (f"{fps:g} frames a second would exceed {MAX_FRAMES} frames for {b - a:.0f} s — one every "
                f"{step:.2f} s taken; for {fps:g} a second give a shorter part with start/end.")
    else:
        note = f"{fps:g} frames a second: one every {step:.2f} s, {math.floor((b - a) / step) + 1} frames."
    times, t = [], a
    while t < b - 0.05 and len(times) < MAX_FRAMES:
        times.append(round(t, 2))
        t += step
    return times or [a], note


def _frames_arg(args: dict, default: int) -> int:
    try:
        return max(4, min(int(args.get("max_frames") or default), MAX_FRAMES))
    except (TypeError, ValueError):
        return default


NEXT_VIDEO = ("Call vision_analyze on each contact_sheets path, in order. Each sheet is a grid read left-to-right, "
              "top-to-bottom; every frame is labelled '#n time'. In a full view frames #1-4 cover the first 3 "
              "seconds (the hook). If analysis.mode is 'deep', also look at analysis.shot_sheets (one frame per "
              "shot, in order) and analysis.palette_strip, and use the numbers (shots, timeline, music_sync, "
              "loudness_hits, audio) — read analysis.legend first. If it is 'map' (long video), find the parts that "
              "answer the task in the timeline and call video_watch again with start/end (up to 5 min) for a deep "
              "look. The download is cached; bucket_seconds sets the timeline step (1 = per second, 60 = per minute). "
              "first_second_frame is the picture at 1 s (what a scroller decides on) — the image for a video card "
              "in a report; the first sentence of the transcript is what is heard then.")


def _playlist_result(url: str) -> str:
    data = sources.playlist(url)
    return json.dumps({
        "success": True, "source": "youtube_playlist", **data,
        "next_step": ("This is a playlist, not one video. Study the videos one by one in order with video_watch "
                      "(only the ones the task needs); keep notes per video and combine them at the end."),
    }, ensure_ascii=False)


def video_watch(args: dict, **kwargs) -> str:
    url = (args.get("url") or "").strip()
    if not url:
        return json.dumps({"success": False, "error": "url is required"})
    transcribe = args.get("transcribe", True) is not False

    work = _workdir()
    try:
        if sources.is_playlist(url):
            return _playlist_result(url)
        local = Path(url.removeprefix("file://"))
        if local.is_absolute() and local.is_file():
            slides, meta, via, cache = [{"type": "video", "path": local}], {}, "file", None
        else:
            slides, meta, via, cache = _media(url)

        result = {"success": True, "source": sources.site(url) if via != "file" else "file", "via": via,
                  "metadata": meta}
        if len(slides) == 1 and slides[0]["type"] == "video":
            result.update(_watch_video(slides[0]["path"], work, args, cache, transcribe=transcribe))
            result["metadata"].setdefault("duration_seconds", round(parse_time(result["duration"])))
            result["next_step"] = NEXT_VIDEO
            return json.dumps(result, ensure_ascii=False)

        # Photo post or carousel: every slide in order; video slides get their own frames and transcript.
        out = []
        for n, slide in enumerate(slides, 1):
            if slide["type"] == "image":
                out.append({"n": n, "type": "image", "path": str(slide["path"])})
            elif slide["path"] is None:
                out.append({"n": n, "type": "video", "note": "not watched: too many videos in the carousel"})
            else:
                slide_args = {k: args.get(k) for k in ("max_frames", "analysis", "bucket_seconds")}
                watched = _watch_video(slide["path"], work, slide_args, None,
                                       prefix=f"slide_{n:02d}_", frames_default=SLIDE_VIDEO_FRAMES,
                                       transcribe=transcribe)
                out.append({"n": n, "type": "video", **watched})
        result["slides"] = out
        if str(args.get("analysis") or "auto").lower() != "basic":
            colors = deep.image_colors([s for s in out if s["type"] == "image"], work)
            if colors:
                result["image_colors"] = colors
        result["next_step"] = ("Go through the slides in order. Call vision_analyze on every image path (one call "
                               "per slide, or several paths at once) and, for video slides, on their contact_sheets; "
                               "read video slides' transcripts and analysis. image_colors gives each image's colours and a palette_strip "
                               "image of the whole carousel. Carousel slide order matters: slide 1 is the hook.")
        return json.dumps(result, ensure_ascii=False)
    except subprocess.TimeoutExpired:
        return json.dumps({"success": False, "error": "Timed out (the video is too large or the network is slow)"})
    except Exception as exc:
        logger.warning("video_watch failed for %s: %s", url, exc)
        error = {"success": False, "error": str(exc)}
        if sources.site(url) == "youtube":
            error["next_step"] = ("The video could not be downloaded to this server. Call video_study with the "
                                  "same url: Gemini watches the YouTube link directly.")
        return json.dumps(error, ensure_ascii=False)
    finally:
        sources.cleanup(work)
        if not any(work.iterdir()):
            shutil.rmtree(work, ignore_errors=True)
