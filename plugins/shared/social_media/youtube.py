"""YouTube via Apify actors (streamers/youtube-scraper, streamers/youtube-video-downloader)."""

import json

from ..common.apify import clip, fail, last_call, limit_arg, run_actor

SCRAPER = "streamers~youtube-scraper"
DOWNLOADER = "streamers~youtube-video-downloader"
# Downloader bills per MB. Its labels run one step high (a "720p" Short arrives as 360x640, "360p" as 144x256),
# so short clips ask for more — colours and on-screen text need it, and they stay a few MB.
DOWNLOAD_QUALITY = "720p"
SHORT_QUALITY = "1080p"
SHORT_SECONDS = 3 * 60
SORT_CHANNEL = {"newest": "NEWEST", "popular": "POPULAR", "oldest": "OLDEST"}
SORT_SEARCH = ("relevance", "views", "date", "rating")
DATE_FILTERS = ("hour", "today", "week", "month", "year")


def video_summary(item: dict, description_limit: int = 300) -> dict:
    out = {
        "url": item.get("url"),
        "kind": item.get("type"),
        "title": item.get("title"),
        "channel": item.get("channelName"),
        "channel_url": item.get("channelUrl"),
        "subscribers": item.get("numberOfSubscribers"),
        "date": (item.get("date") or "")[:10],
        "views": item.get("viewCount"),
        "likes": item.get("likes"),
        "comments": item.get("commentsCount"),
        "duration": item.get("duration"),
        "hashtags": item.get("hashtags") or None,
        "description": clip(item.get("text"), description_limit),
    }
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def _channel_url(channel: str) -> str:
    channel = channel.strip()
    if channel.startswith("http"):
        return channel
    return f"https://www.youtube.com/@{channel.lstrip('@')}"


_UNAVAILABLE = "The video is not available on YouTube (deleted, private or age-restricted)."


def _seconds(duration) -> int:
    """'HH:MM:SS' / 'MM:SS' -> seconds (0 when unknown)."""
    try:
        parts = [int(p) for p in str(duration).split(":")]
    except ValueError:
        return 0
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def media_for_watch(url: str, max_seconds: int) -> tuple:
    """For video_watch: (downloadable file URL, metadata).

    Metadata first: the downloader bills per MB, so long or unavailable videos are rejected
    before anything is downloaded."""
    items = run_actor(SCRAPER, {"startUrls": [{"url": url}], "maxResults": 1})
    item = items[0] if items else {}
    if not item or item.get("error"):
        raise RuntimeError(_UNAVAILABLE)
    seconds = _seconds(item.get("duration"))
    if seconds > max_seconds:
        raise RuntimeError(f"The video is {item.get('duration')} — Apify only downloads videos up to {max_seconds // 60} "
                           "minutes (charged per MB). Watch it with video_study.")
    try:
        downloads = run_actor(DOWNLOADER, {"videos": [{"url": url}], "preferredQuality": SHORT_QUALITY if seconds <= SHORT_SECONDS else DOWNLOAD_QUALITY,
                                           "storeInKVStore": True}, timeout=600)
    except RuntimeError as exc:
        if "NO_RESULTS" in str(exc) or "UNAVAILABLE" in str(exc):
            raise RuntimeError(_UNAVAILABLE) from exc
        raise
    file_url = next((d.get("downloadedFileUrl") for d in downloads if d.get("downloadedFileUrl")), None)
    if not file_url:
        raise RuntimeError("Apify could not download the YouTube video.")
    return file_url, video_summary(item, description_limit=1500)


# --- tools -------------------------------------------------------------------

def youtube_channel(args: dict, **kwargs) -> str:
    channel = str(args.get("channel") or "").strip()
    if not channel:
        return fail("channel is required")
    limit = limit_arg(args)
    kind = args.get("kind") or "videos"
    data = {
        "startUrls": [{"url": _channel_url(channel)}],
        "maxResults": limit if kind in ("videos", "both") else 0,
        "maxResultsShorts": limit if kind in ("shorts", "both") else 0,
        "maxResultStreams": 0,
        "sortVideosBy": SORT_CHANNEL.get(str(args.get("sort") or "newest").lower(), "NEWEST"),
    }
    if args.get("newer_than"):
        data["oldestPostDate"] = str(args["newer_than"])
    try:
        items = run_actor(SCRAPER, data, fresh=bool(args.get("fresh")))
    except Exception as exc:
        return fail(exc)
    meta = last_call()
    items = [i for i in items if not i.get("error")]
    first = items[0] if items else {}
    return json.dumps({
        "success": True,
        "channel": {k: v for k, v in {"name": first.get("channelName"), "url": first.get("channelUrl"),
                                      "subscribers": first.get("numberOfSubscribers")}.items() if v},
        "count": len(items),
        "videos": [video_summary(x) for x in items],
        **({"apify": meta} if meta else {}),
    }, ensure_ascii=False)


def youtube_search(args: dict, **kwargs) -> str:
    query = str(args.get("query") or "").strip()
    if not query:
        return fail("query is required")
    limit = limit_arg(args, default=10)
    shorts = bool(args.get("shorts"))
    data = {"searchQueries": [query], "maxResults": 0 if shorts else limit,
            "maxResultsShorts": limit if shorts else 0, "maxResultStreams": 0}
    if str(args.get("sort") or "") in SORT_SEARCH:
        data["sortingOrder"] = args["sort"]
    if str(args.get("date_filter") or "") in DATE_FILTERS:
        data["dateFilter"] = args["date_filter"]
    try:
        items = run_actor(SCRAPER, data, fresh=bool(args.get("fresh")))
    except Exception as exc:
        return fail(exc)
    meta = last_call()
    items = [i for i in items if not i.get("error")]
    return json.dumps({"success": True, "count": len(items),
                       "videos": [video_summary(x) for x in items], **({"apify": meta} if meta else {})},
                      ensure_ascii=False)
