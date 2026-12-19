"""meta_ads — advertisers' ads from the Meta Ad Library (Facebook, Instagram, Messenger, WhatsApp) through Apify's own
apify~facebook-ads-scraper (~$0.006 per ad, 6-hour cache). Two modes:

  page  — a Facebook page URL or an Ad Library page id: that advertiser's ads (precise, the cheap normal case);
  query — a name or keyword: finds advertisers; when several pages match, the result lists them so the agent asks the
          user which ones are the competitors instead of paying for more searches.

Meta does not show targeting, budget, reach or results for commercial ads outside the EU — no tool can get them.
What it does show are the signals of an ad that pays off, computed here per ad and per advertiser: how long it has
been running (losing ads are switched off fast), how many variants / relaunches of the same creative (budget being
scaled), how many placements, and where the CTA leads (WhatsApp / Telegram / Direct = lead generation)."""

import datetime
import json
import urllib.parse

from ..common.apify import clip, fail, last_call, run_actor

ACTOR = "apify~facebook-ads-scraper"
LIBRARY = "https://www.facebook.com/ads/library/"
PRICE_PER_AD = 0.0058
MAX_ADS = 30


def _start_url(args: dict) -> tuple:
    status = {"all": "all", "inactive": "inactive"}.get(str(args.get("status") or "").lower(), "active")
    media = {"video": "video", "image": "image"}.get(str(args.get("media") or "").lower(), "all")
    country = str(args.get("country") or "ALL").strip().upper() or "ALL"
    page = str(args.get("page") or "").strip()
    params = {"active_status": status, "ad_type": "all", "country": country, "media_type": media}
    if page:
        if "facebook.com/ads/library" in page:
            return page, "page"
        if page.isdigit():
            return LIBRARY + "?" + urllib.parse.urlencode({**params, "view_all_page_id": page, "search_type": "page"}), "page"
        if not page.startswith("http"):
            page = "https://www.facebook.com/" + page.lstrip("@/")
        return page, "page"
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("Give page (a Facebook page URL or Ad Library page id) or query (a name or keyword).")
    kind = "keyword_exact_phrase" if args.get("exact") else "keyword_unordered"
    return LIBRARY + "?" + urllib.parse.urlencode({**params, "q": query, "search_type": kind}), "query"


def _ad(item: dict) -> dict:
    snap = item.get("snapshot") or {}
    body = snap.get("body")
    body = body.get("text") if isinstance(body, dict) else body
    video = (snap.get("videos") or [{}])[0] or {}
    cards = snap.get("cards") or []
    images = [i.get("originalImageUrl") or i.get("resizedImageUrl") for i in snap.get("images") or []]
    images += [c.get("originalImageUrl") for c in cards if c.get("originalImageUrl")]
    ad_id = item.get("adArchiveID") or item.get("adArchiveId")
    out = {
        "page_name": item.get("pageName") or snap.get("pageName"),
        "page_id": item.get("pageID") or item.get("pageId"),
        "ad_id": ad_id,
        "library_url": f"{LIBRARY}?id={ad_id}" if ad_id else None,
        "active": item.get("isActive"),
        "started": (item.get("startDateFormatted") or "")[:10] or None,
        "ended": (item.get("endDateFormatted") or "")[:10] if item.get("isActive") is False else None,
        "platforms": item.get("publisherPlatform") or None,
        "variants": item.get("collationCount"),
        "format": snap.get("displayFormat"),
        "text": clip(body, 700) or None,
        "title": clip(snap.get("title"), 150) or None,
        "link_description": clip(snap.get("linkDescription"), 150) or None,
        "cta": snap.get("ctaText"),
        "link": snap.get("linkUrl"),
        "video_url": video.get("videoHdUrl") or video.get("videoSdUrl"),
        "video_preview": video.get("videoPreviewImageUrl"),
        "images": [i for i in images if i][:3] or None,
        "cards": len(cards) or None,
    }
    out["days_running"] = _days(out.get("started"), out.get("ended"))
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def _days(started, ended=None):
    try:
        a = datetime.date.fromisoformat(started)
        b = datetime.date.fromisoformat(ended) if ended else datetime.date.today()
        return max(0, (b - a).days)
    except (TypeError, ValueError):
        return None


LEAD_LINKS = ("wa.me", "whatsapp", "t.me", "telegram", "m.me", "messenger", "instagram.com/direct", "ig.me")


def _signals(ads: list) -> None:
    """Add winner signals to each ad: long run, relaunches of the same text, variants, placements, lead CTA."""
    reuse = {}
    for ad in ads:
        key = (ad.get("page_id"), (ad.get("text") or "")[:200])
        reuse[key] = reuse.get(key, 0) + 1
    for ad in ads:
        sig = []
        days = ad.get("days_running")
        if days is not None and days >= 30:
            sig.append(f"running {days} days (30+: it most likely pays off)")
        elif days is not None and days >= 14:
            sig.append(f"running {days} days")
        same = reuse.get((ad.get("page_id"), (ad.get("text") or "")[:200]), 1)
        if same >= 2 and ad.get("text"):
            sig.append(f"same text in {same} ads of this result (relaunched / scaled)")
        if (ad.get("variants") or 0) >= 2:
            sig.append(f"{ad['variants']} variants of this creative")
        if len(ad.get("platforms") or []) >= 3:
            sig.append(f"{len(ad['platforms'])} placements")
        link = (ad.get("link") or "").lower()
        cta = (ad.get("cta") or "").lower()
        if any(k in link for k in LEAD_LINKS) or any(k in cta for k in ("whatsapp", "message", "messenger")):
            sig.append("lead-generation CTA (chat)")
        if sig:
            ad["signals"] = sig
        score = (2 if (days or 0) >= 30 else 1 if (days or 0) >= 14 else 0) + (1 if same >= 2 else 0) + \
                (1 if (ad.get("variants") or 0) >= 2 else 0) + (1 if len(ad.get("platforms") or []) >= 3 else 0)
        ad["winner_score"] = score


def _pages(ads: list, items: list) -> list:
    pages = {}
    for ad, item in zip(ads, items):
        key = ad.get("page_id") or ad.get("page_name")
        snap = item.get("snapshot") or {}
        p = pages.setdefault(key, {"page_name": ad.get("page_name"), "page_id": ad.get("page_id"),
                                   "page_url": snap.get("pageProfileUri"), "ads_in_result": 0,
                                   "oldest_running_since": ad.get("started"), "sample_text": clip(ad.get("text"), 120)})
        p["ads_in_result"] += 1
        p["best_winner_score"] = max(p.get("best_winner_score", 0), ad.get("winner_score", 0))
        if ad.get("started") and (not p["oldest_running_since"] or ad["started"] < p["oldest_running_since"]):
            p["oldest_running_since"] = ad["started"]
    return sorted(pages.values(), key=lambda p: -p["ads_in_result"])


def meta_ads(args: dict, **kwargs) -> str:
    try:
        url, mode = _start_url(args or {})
        limit = max(1, min(int(args.get("limit") or 10), MAX_ADS))
        data = {"startUrls": [{"url": url}], "resultsLimit": limit}
        if mode == "page" and "ads/library" not in url:
            data["activeStatus"] = {"all": "", "inactive": "inactive"}.get(str(args.get("status") or "").lower(), "active")
        items = run_actor(ACTOR, data, timeout=280, fresh=bool(args.get("fresh")))
    except Exception as exc:
        return fail(exc)
    items = [i for i in items if isinstance(i, dict) and (i.get("adArchiveID") or i.get("adArchiveId"))]
    ads = [_ad(i) for i in items]
    _signals(ads)
    pages = _pages(ads, items)
    order = sorted(range(len(ads)), key=lambda k: (-ads[k].get("winner_score", 0), -(ads[k].get("days_running") or 0)))
    ads, items = [ads[k] for k in order], [items[k] for k in order]
    info = last_call()
    result = {"success": True, "mode": mode, "searched": url, "count": len(ads), "pages": pages, "ads": ads}
    result["score_note"] = ("winner_score (0-5) and signals are OUR estimate from what the Ad Library shows (days running, "
                            "relaunches, variants, placements) — not a Meta metric; Meta publishes no results.")
    if not info.get("cached"):
        result["cost_usd_approx"] = round(len(ads) * PRICE_PER_AD, 3)
    if info:
        result["apify"] = info
    if not ads:
        result["next_step"] = ("No ads found. Tell the user plainly. Don't retry with other words on your own — ask "
                               "for the competitor's exact Facebook/Instagram page link, or whether to search with "
                               "status 'all' (ads that already stopped).")
    elif mode == "query" and len(pages) > 1:
        result["next_step"] = (f"{len(pages)} different advertisers match. Tell the user how many were found and list "
                               "them (name, page link, ads in the result, running since), then ask which of them are "
                               "the competitors. Don't search again: save the confirmed ones to the competitor note "
                               "and use meta_ads(page: <page_id>) for them.")
    else:
        result["next_step"] = ("Ads are sorted by winner_score (signals of an ad that pays off). Explain WHY the top "
                               "ones most likely bring leads and money: the signals, the offer, the barrier it removes, "
                               "the hook, the CTA and where it leads — and what the client can borrow as a technique. "
                               "Say these are signals, not published results. If this competitor is not in the "
                               "client's competitor note yet, save it there (name, page_id, page link). To study a video ad, "
                               "video_watch(video_url) — the top 1-3 by winner_score only; video_url links expire in a "
                               "few days, give them to the user when asked.")
    return json.dumps(result, ensure_ascii=False)
