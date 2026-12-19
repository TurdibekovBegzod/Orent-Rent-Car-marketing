"""Minimal Gemini client for video_study and book_ingest: generateContent on YouTube URLs or uploaded files."""

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://generativelanguage.googleapis.com"
MODELS = {  # kind -> (env override, default)
    "video": ("VIDEO_STUDY_MODEL", "gemini-3.5-flash-lite"),   # long videos: cheap, many tokens
    "book": ("BOOK_MODEL", "gemini-3.6-flash"),                # books: read once, notes must be complete
    "text": ("TEXT_FIX_MODEL", "gemini-3.5-flash-lite"),        # textfix: rewriting a few sentences
}
RETRY_CODES = (429, 500, 503)


def _key() -> str:
    from .env import env
    key = env("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not found — add it to the profile's .env file.")
    return key


def model(kind: str = "video") -> str:
    from .env import env
    key, default = MODELS[kind]
    return env(key) or default


def _request(url: str, data: bytes = None, headers: dict = None, method: str = None, timeout: int = 600):
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"x-goog-api-key": _key(), **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def _error(exc: urllib.error.HTTPError) -> RuntimeError:
    body = exc.read().decode("utf-8", "replace")
    try:
        message = json.loads(body)["error"]["message"]
    except Exception:
        message = body[:300]
    if exc.code in (401, 403) and "API key" in message:
        return RuntimeError(f"The Gemini API key is invalid ({exc.code}).")
    if exc.code == 429:
        return RuntimeError("Gemini rate limit reached (429) — retry a bit later or enable the paid tier.")
    return RuntimeError(f"Gemini error {exc.code}: {message}")


def video_part(uri: str, start: int = None, end: int = None, fps: float = None, mime: str = "video/*") -> dict:
    meta = {}
    if start is not None:
        meta["startOffset"] = f"{int(start)}s"
    if end is not None:
        meta["endOffset"] = f"{int(end)}s"
    if fps:
        meta["fps"] = fps
    part = {"fileData": {"fileUri": uri, "mimeType": mime}}
    if meta:
        part["videoMetadata"] = meta
    return part


def file_part(uri: str, mime: str) -> dict:
    return {"fileData": {"fileUri": uri, "mimeType": mime}}


def generate(parts: list, resolution: str = "LOW", schema: dict = None, system: str = None,
             retries: int = 2, kind: str = "video", cache: str = None, timeout: int = 600) -> tuple:
    """Returns (text, prompt tokens billed at the full rate). resolution: LOW | MEDIUM | HIGH, or None for the model default.
    With `cache` (from create_cache) the cached document and system instruction are reused."""
    config = {"mediaResolution": f"MEDIA_RESOLUTION_{resolution}"} if resolution else {}
    if schema:
        config.update(responseMimeType="application/json", responseSchema=schema)
    request = {"contents": [{"role": "user", "parts": parts}], "generationConfig": config}
    if cache:
        request["cachedContent"] = cache
    elif system:
        request["systemInstruction"] = {"parts": [{"text": system}]}
    body = json.dumps(request).encode()
    url = f"{API}/v1beta/models/{model(kind)}:generateContent"
    for attempt in range(retries + 1):
        try:
            with _request(url, body, {"Content-Type": "application/json"}, timeout=timeout) as resp:
                data = json.load(resp)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in RETRY_CODES and attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise _error(exc) from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:   # network blips
            if attempt < retries:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"Could not connect to Gemini: {exc}") from exc
    candidates = data.get("candidates") or []
    text = "".join(p.get("text", "") for c in candidates[:1] for p in (c.get("content") or {}).get("parts", []))
    if not text:
        reason = (candidates[0].get("finishReason") if candidates else None) or \
                 (data.get("promptFeedback") or {}).get("blockReason") or "empty response"
        raise RuntimeError(f"Gemini returned no answer ({reason}).")
    usage = data.get("usageMetadata") or {}
    # Tokens billed at the full rate: cached document tokens are cheaper and reported apart by Gemini.
    return text, max(usage.get("promptTokenCount", 0) - usage.get("cachedContentTokenCount", 0), 0)


def create_cache(parts: list, system: str = None, kind: str = "book", ttl: int = 1800) -> str:
    """Cache a document so repeated questions about it are billed at the cached rate. Returns the cache name,
    or None when caching is not possible (e.g. the document is below the model's minimum size)."""
    body = {"model": f"models/{model(kind)}", "contents": [{"role": "user", "parts": parts}], "ttl": f"{ttl}s"}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        with _request(f"{API}/v1beta/cachedContents", json.dumps(body).encode(),
                      {"Content-Type": "application/json"}) as resp:
            return json.load(resp).get("name")
    except urllib.error.HTTPError:
        return None


def upload(path: Path, mime: str = "video/mp4", wait: int = 600) -> dict:
    """Upload a local file (video, PDF, text) via the File API and wait until it is ACTIVE."""
    size = path.stat().st_size
    try:
        with _request(f"{API}/upload/v1beta/files", json.dumps({"file": {"display_name": path.name}}).encode(), {
            "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(size), "X-Goog-Upload-Header-Content-Type": mime,
            "Content-Type": "application/json"}) as resp:
            upload_url = resp.headers["X-Goog-Upload-URL"]
        with open(path, "rb") as fh, _request(upload_url, fh.read(), {
                "Content-Length": str(size), "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize"}, timeout=900) as resp:
            file = json.load(resp)["file"]
        deadline = time.time() + wait
        while file.get("state") == "PROCESSING" and time.time() < deadline:
            time.sleep(5)
            with _request(f"{API}/v1beta/{file['name']}") as resp:
                file = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise _error(exc) from exc
    if file.get("state") != "ACTIVE":
        raise RuntimeError(f"Gemini could not process the video (state: {file.get('state')}).")
    return file


def delete(name: str) -> None:
    try:
        _request(f"{API}/v1beta/{name}", method="DELETE").close()
    except Exception:
        pass
