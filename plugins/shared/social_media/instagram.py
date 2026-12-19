"""Instagram via Apify actors: post, profile and reel scrapers (no Instagram login needed)."""

import json

from ..common.apify import clip as _clip, fail as _fail, last_call, limit_arg, run_actor

ACTORS = {
    "post": "apify~instagram-post-scraper",
    "profile": "apify~instagram-profile-scraper",
    "reel": "apify~instagram-reel-scraper",
}
MAX_PROFILES = 10


def _kind(item: dict) -> str:
    product = item.get("productType")
    if product == "clips":
        return "reel"
    if item.get("type") == "Sidecar" or product == "carousel_container":
        return "carousel"
    return "video" if item.get("type") == "Video" else "photo"


def post_summary(item: dict, caption_limit: int = 300, comments: int = 0) -> dict:
    out = {
        "url": item.get("url"),
        "kind": _kind(item),
        "owner": item.get("ownerUsername"),
        "date": (item.get("timestamp") or "")[:10],
        "caption": _clip(item.get("caption"), caption_limit),
        "likes": item.get("likesCount"),
        "comments": item.get("commentsCount"),
        "plays": item.get("videoPlayCount"),
        "views": item.get("videoViewCount"),
        "shares": item.get("sharesCount"),
        "duration_seconds": round(item["videoDuration"], 1) if item.get("videoDuration") else None,
        "hashtags": item.get("hashtags") or None,
        "coauthors": [c.get("username") for c in item.get("coauthorProducers") or [] if c.get("username")] or None,
        "paid_partnership": item.get("paidPartnership") or None,
    }
    music = item.get("musicInfo") or {}
    if music.get("song_name") or music.get("artist_name"):
        out["music"] = f"{music.get('artist_name', '')} — {music.get('song_name', '')}".strip(" —")
    if comments:
        out["top_comments"] = [_clip(c.get("text"), 200) for c in (item.get("latestComments") or [])[:comments]
                               if c.get("text")] or None
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def slides_for_watch(url: str) -> tuple:
    """For video_watch (fallback when yt-dlp fails): ([{"type": "video"|"image", "url"}], metadata) of one
    Instagram post/reel URL; a carousel gives every slide in order."""
    kind = "reel" if ("/reel/" in url or "/reels/" in url) else "post"
    items = run_actor(ACTORS[kind], {"username": [url], "resultsLimit": 1})
    if not items:
        raise RuntimeError("Apify found no post for this link (it may be deleted or the account private).")
    item = items[0]
    slides = []
    for c in item.get("childPosts") or [item]:
        if c.get("videoUrl"):
            slides.append({"type": "video", "url": c["videoUrl"]})
        elif c.get("displayUrl"):
            slides.append({"type": "image", "url": c["displayUrl"]})
    if not slides:
        slides = [{"type": "image", "url": u} for u in item.get("images") or []]
    if not slides:
        raise RuntimeError("Apify found neither an image nor a video in the post.")
    return slides, post_summary(item, caption_limit=1500, comments=5)


# --- tools -------------------------------------------------------------------

def _meta() -> dict:
    """Cache / repeat info from the Apify client (see common/apify.py)."""
    info = last_call()
    return {"apify": info} if info else {}


def _feed_input(args) -> dict:
    data = {"username": [str(args.get("username") or "").strip()], "resultsLimit": limit_arg(args)}
    if args.get("newer_than"):
        data["onlyPostsNewerThan"] = str(args["newer_than"])
    if args.get("skip_pinned"):
        data["skipPinnedPosts"] = True
    return data


def instagram_profile(args: dict, **kwargs) -> str:
    names = args.get("usernames") or []
    if isinstance(names, str):
        names = [names]
    names = [n.strip().lstrip("@") for n in names if str(n).strip()][:MAX_PROFILES]
    if not names:
        return _fail("usernames is required")
    try:
        items = run_actor(ACTORS["profile"], {"usernames": names,
                                              "includeAboutSection": bool(args.get("include_about"))},
                          fresh=bool(args.get("fresh")))
    except Exception as exc:
        return _fail(exc)
    profiles = []
    for p in items:
        profile = {
            "username": p.get("username"),
            "full_name": p.get("fullName"),
            "url": p.get("url"),
            "bio": p.get("biography"),
            "external_url": p.get("externalUrl"),
            "followers": p.get("followersCount"),
            "following": p.get("followsCount"),
            "posts": p.get("postsCount"),
            "category": p.get("businessCategoryName"),
            "verified": p.get("verified"),
            "private": p.get("private"),
            "about": p.get("about"),
            "latest_posts": [post_summary(x, caption_limit=150) for x in (p.get("latestPosts") or [])[:12]],
        }
        profiles.append({k: v for k, v in profile.items() if v not in (None, "", [])})
    return json.dumps({"success": True, "profiles": profiles, **_meta()}, ensure_ascii=False)


def instagram_posts(args: dict, **kwargs) -> str:
    if not args.get("username"):
        return _fail("username is required")
    try:
        items = run_actor(ACTORS["post"], _feed_input(args), fresh=bool(args.get("fresh")))
    except Exception as exc:
        return _fail(exc)
    comments = max(0, min(int(args.get("comments") or 0), 15))   # latestComments come with the data — no extra cost
    return json.dumps({"success": True, "count": len(items),
                       "posts": [post_summary(x, comments=comments) for x in items], **_meta()}, ensure_ascii=False)


def instagram_reels(args: dict, **kwargs) -> str:
    if not args.get("username"):
        return _fail("username is required")
    data = _feed_input(args)
    if args.get("include_shares"):
        data["includeSharesCount"] = True
    try:
        items = run_actor(ACTORS["reel"], data, fresh=bool(args.get("fresh")))
    except Exception as exc:
        return _fail(exc)
    return json.dumps({"success": True, "count": len(items),
                       "reels": [post_summary(x) for x in items], **_meta()}, ensure_ascii=False)
