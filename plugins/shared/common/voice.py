"""pre_transcription hook: a voice message sent to a bot is transcribed with the client's language named.

Without a language the speech model guesses it from the sound, and on a voice note of a second or two it guesses
wrong: on 2026-12-24 a 1.7-second Uzbek question came back as Korean, and "ob-havo" as "bu xo". With the language named
the same recordings came out right, and longer ones did not change. Only the bots' incoming voice messages are
hinted (source "gateway", up to LONG seconds): the speech in a video that video_watch transcribes is left to the model,
since competitors' Reels are often in Russian.

The language is STT_LANGUAGE in data/.env — "uz" when it is not set; "auto" switches the hint off. A language set in
config (stt.<provider>.language) wins."""

import subprocess

from .env import team_env

LONG = 90.0          # seconds: a longer recording has enough speech for the model to tell the language itself
OFF = ("auto", "none", "off", "-")


def seconds(path: str) -> float:
    """Length of an audio file, 0 when it cannot be told."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, timeout=15).stdout
        return float(out.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def pre_transcription(file_path: str = "", language=None, source=None, **kwargs):
    try:
        if source != "gateway" or (isinstance(language, str) and language.strip()):
            return None
        hint = (team_env("STT_LANGUAGE") or "uz").strip().lower()
        if not hint or hint in OFF:
            return None
        return {"language": hint} if 0 < seconds(file_path) <= LONG else None
    except Exception:            # a hint must never stop a voice message from being heard
        return None
