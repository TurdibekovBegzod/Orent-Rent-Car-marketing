"""Ads for the team's client — ads_boost_prepare (targetolog) and ads_activate (Marketolog, the targetolog's own bot).

prepare: what the ad shows — the client's own Instagram post (link, shortcode or id) or a video / picture file the
client sent (uploaded to the ad account, never posted to the profile: creative.py) — and every setting, checked with
Meta's own validation and kept as a PLAN: no campaign, ad set, ad, form or audience is made (2026-12-22: "ha demasa
kampaniya ham yaratmasin"). Goals (GOALS): Direct messages, profile visits, post engagement, clicks to a link (the shop's Telegram
bot, a site), reach, video views (ThruPlay), a lead form (name + phone on Meta's instant form; while the token lacks
the lead permissions or the page has not accepted the Lead Ads terms it falls back to Direct messages and says why).
Places: countries, cities (+ radius) or a point
(the shop) with a 1-80 km radius. The ad set has a lifetime budget = daily × days, a hard cap on what the ad can ever
spend. Stored in store.boosts. Nothing is spent and nothing can start from the worker: it has no activation tool.

activate: only Marketolog, the Telegram front door, has it — with two independent locks, so the model alone can
never start spending:
  1. pre_tool_call returns {"action": "approve"} → Hermes asks the user in Telegram with buttons (plugin rules never
     go through the "smart" LLM approver; no answer, cron and one-shot sessions fail closed);
  2. post_approval_response records the user's tap for exactly this boost (once / session / always); the handler
     refuses without that record from the last 15 minutes — auto-approved paths (yolo, approve-modes) leave none.
After the tap the campaign → ad set → creative → ad are made (_make) and read back from Meta (the budget, the
post, a retargeting audience not widened); at any failure what was made is deleted. Whether it is then switched on is the
user's own word, never the model's guess (2026-12-24: "paused yoki active holatda ishlashini userni o'zi aytadi"):
ads_activate takes `start` — "active" (made and switched on) or "paused" (made with the campaign, the ad set and the ad
all PAUSED; it stays so until the user asks to switch it on, which is another ads_activate with another tap). The button
names the choice and a tap counts only for the choice it was shown for (_approvals is keyed boost_id:start). A boost
that already has its paused campaign is compared with its payload.snapshot (verify_before_start) before it is switched on.
discard: drops the plan (deletes the paused campaign of an old one) — no approval, nothing is spent."""

import json
import os
import re
import time
from datetime import datetime, timezone

from ..common.apify import clip, fail
from ..common.env import team_env
from . import api, creative, store

GOALS = {
    "profile_visits": {"objective": "OUTCOME_TRAFFIC", "optimization_goal": "PROFILE_VISIT",
                       "destination_type": "INSTAGRAM_PROFILE", "promote_page": True,
                       "cta": {"type": "VIEW_INSTAGRAM_PROFILE"}, "label": "Instagram profilga tashrif"},
    "messages": {"objective": "OUTCOME_ENGAGEMENT", "optimization_goal": "CONVERSATIONS",
                 "destination_type": "INSTAGRAM_DIRECT", "promote_page": True,
                 "cta": {"type": "INSTAGRAM_MESSAGE", "value": {"app_destination": "INSTAGRAM_DIRECT"}},
                 "label": "Direct'ga xabar"},
    "engagement": {"objective": "OUTCOME_ENGAGEMENT", "optimization_goal": "POST_ENGAGEMENT",
                   "destination_type": None, "promote_page": False, "cta": None,
                   "label": "post faolligi (like, izoh, saqlash, ulashish)"},
    "link_clicks": {"objective": "OUTCOME_TRAFFIC", "optimization_goal": "LINK_CLICKS",
                    "destination_type": "WEBSITE", "promote_page": False, "cta": {"type": "LEARN_MORE"},
                    "label": "havolaga o'tish"},
    "reach": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "REACH", "destination_type": None,
              "promote_page": True, "cta": None, "label": "qamrov (iloji boricha ko'p odamga ko'rsatish)"},
    "video_views": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "THRUPLAY", "destination_type": None,
                    "promote_page": True, "cta": None, "label": "video ko'rishlar (ThruPlay)"},
    "impressions": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "IMPRESSIONS", "destination_type": None,
                    "promote_page": True, "cta": None, "label": "ko'rsatishlar (bir odamga bir necha marta — eslatma)"},
    "ad_recall": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "AD_RECALL_LIFT", "destination_type": None,
                  "promote_page": True, "cta": None, "label": "brendni eslab qolish (ad recall lift)"},
    "video_views_2s": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "TWO_SECOND_CONTINUOUS_VIDEO_VIEWS",
                       "destination_type": None, "promote_page": True, "cta": None,
                       "label": "video ko'rishlar (2 soniya, eng arzon)"},
    "lead_form": {"objective": "OUTCOME_LEADS", "optimization_goal": "LEAD_GENERATION", "destination_type": "ON_AD",
                  "promote_page": True, "cta": {"type": "SIGN_UP"}, "label": "lid formasi (ism va telefon)"},
}
LINK = re.compile(r"https://[^\s]+$")
SHORTCODE = re.compile(r"instagram\.com/(?:[^/?#]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)")
MEDIA_FIELDS = "id,permalink,shortcode,media_type,media_product_type,caption,timestamp,like_count,comments_count"
MAX_DAYS = 30
APPROVAL_WINDOW = 900
RULE_PREFIX = "ads_activate:"
_approvals: dict = {}        # boost_id → when the user tapped an approve button (gateway process memory)


def _money(amount: float, cur: str) -> str:
    return api.money(amount, cur)


def _find_media(post, ig_id: str) -> dict:
    text = str(post or "").strip()
    if not text:
        raise ValueError("Give post — the link of the client's own Instagram post or Reels (from instagram_insights).")
    if text.isdigit():
        media = api.get_fields(text, MEDIA_FIELDS + ",boost_eligibility_info", MEDIA_FIELDS)
    else:
        found = SHORTCODE.search(text)
        code = found.group(1) if found else (text if re.fullmatch(r"[A-Za-z0-9_-]{5,20}", text) else "")
        if not code:
            raise ValueError(f"Not an Instagram post link: {clip(text, 80)}")
        media = None
        for item in api.get_all(f"{ig_id}/media", pages=4, fields=MEDIA_FIELDS, limit=50):
            if item.get("shortcode") == code or f"/{code}" in (item.get("permalink") or ""):
                media = item
                break
        if not media:
            raise LookupError(f"Post {code} is not among the latest 200 posts of the connected Instagram account — "
                              "only the account's own posts can be boosted.")
        try:
            media.update(api.get(media["id"], fields="boost_eligibility_info"))
        except api.ApiError:
            pass
    info = media.get("boost_eligibility_info") or {}
    if info.get("eligible_to_boost") is False:
        reason = {k: v for k, v in info.items() if k != "eligible_to_boost"}
        raise ValueError(f"Meta says this post can't be boosted: {json.dumps(reason, ensure_ascii=False)} (copyrighted "
                         "music, interactive stickers or a shopping tag often cause it — pick another post).")
    return media


VIDEO_GOALS = ("video_views", "video_views_2s")


def _cities(names: list, country: str, radius_km) -> tuple:
    keys, labels = [], []
    for name in names:
        res = api.get("search", type="adgeolocation", location_types=["city"], q=name, country_code=country, limit=5, locale="en_US")
        hit = next((r for r in res.get("data") or [] if r.get("type") == "city"), None)
        if not hit:
            raise LookupError(f"Meta has no city '{name}' in {country} — check the spelling (Tashkent, Samarkand...).")
        city = {"key": hit["key"]}
        if radius_km:
            city.update(radius=radius_km, distance_unit="kilometer")
        keys.append(city)
        labels.append(hit.get("name") + (f" +{radius_km} km" if radius_km else ""))
    return keys, labels


def _regions(names: list, country: str) -> tuple:
    """Whole regions (viloyat) as Meta names them: "Tashkent Region", "Samarqand Region"…"""
    keys, labels = [], []
    for name in names:
        res = api.get("search", type="adgeolocation", location_types=["region"], q=name, country_code=country, limit=5, locale="en_US")
        hit = next((r for r in res.get("data") or [] if r.get("type") == "region"), None)
        if not hit:
            raise LookupError(f"Meta has no region '{name}' in {country} — use Meta's English name (Tashkent Region, "
                              "Samarqand Region, Fergana Region...); Tashkent city itself is a city, not a region.")
        keys.append({"key": hit["key"]})
        labels.append(hit.get("name") + " (butun viloyat)")
    return keys, labels


RETARGET = {   # who → the Instagram business-account event Meta's engagement audience keeps
    "engaged": ("ig_business_profile_engaged", "profil bilan muloqot qilganlar (like, izoh, saqlash, Direct)"),
    "all": ("ig_business_profile_all", "profilga har qanday ta'sir qilganlar"),
    "visited": ("ig_business_profile_visit", "profilga kirganlar"),
    "messaged": ("ig_user_messaged_business", "Direct'ga yozganlar"),
    "saved": ("ig_user_saved_media", "post yoki Reels'ni saqlaganlar"),
}
RETARGET_DAYS = (30, 60, 90, 180, 365)


def retarget_spec(a: dict) -> dict | None:
    """{"who", "days"} of a retargeting ad (ValueError if wrong), or None."""
    r = a.get("retarget")
    if not r:
        return None
    if not isinstance(r, dict):
        r = {"who": str(r)}
    who = str(r.get("who") or "engaged").strip().lower()
    days = int(r.get("days") or 90)
    if who not in RETARGET or days not in RETARGET_DAYS:
        raise ValueError("retarget.who must be one of " + ", ".join(RETARGET) + "; retarget.days one of "
                         + ", ".join(map(str, RETARGET_DAYS)))
    return {"who": who, "days": days}


def audiences(act: str, ig_id: str, a: dict, create: bool = True) -> tuple:
    """Custom audiences for a retargeting ad → ([{"id"}], label, smallest known size or None). An engagement audience
    of the client's Instagram account is found by its name or made once (create=False — ads_check — never makes one);
    audience_ids are the account's existing audiences (ads_audiences lists them)."""
    ids, labels, sizes = [], [], []
    spec = retarget_spec(a)
    if spec:
        event, text = RETARGET[spec["who"]]
        name = f"Retarget IG · {spec['who']} · {spec['days']}d"
        found = next((x for x in api.get(f"{act}/customaudiences", fields="name,approximate_count_lower_bound",
                                          limit=200).get("data") or [] if x.get("name") == name), None)
        if found:
            ids.append(found["id"])
            sizes.append(found.get("approximate_count_lower_bound"))
        elif create:
            rule = {"inclusions": {"operator": "or", "rules": [{
                "event_sources": [{"type": "ig_business", "id": ig_id}], "retention_seconds": spec["days"] * 86400,
                "filter": {"operator": "and", "filters": [{"field": "event", "operator": "eq", "value": event}]}}]}}
            ids.append(api.post(f"{act}/customaudiences", name=name, rule=rule, prefill=True,
                                description=f"Orient marketolog: {text}, {spec['days']} kun")["id"])
            sizes.append(None)
        labels.append(f"qayta ko'rsatish: {text} (oxirgi {spec['days']} kun)")
    for aid in [str(x).strip() for x in a.get("audience_ids") or [] if str(x).strip()]:
        x = api.get(aid, fields="name,approximate_count_lower_bound")
        ids.append(aid)
        sizes.append(x.get("approximate_count_lower_bound"))
        labels.append(f"auditoriya: {x.get('name') or aid}")
    known = [n for n in sizes if isinstance(n, int) and n >= 0]
    return [{"id": i} for i in ids], "; ".join(labels), (min(known) if known else None)


POSITIONS = {   # the client's words → Instagram / Facebook placements (Meta: Explore is no longer offered for ads)
    "feed": ("stream", "feed", "lenta"), "stories": ("story", "story", "Stories"), "reels": ("reels", "facebook_reels", "Reels"),
}


def positions(a: dict) -> list:
    """The chosen Instagram placements (feed / stories / reels), or [] — every one (Meta spreads the money itself)."""
    got = [str(p).strip().lower() for p in a.get("positions") or [] if str(p).strip()]
    bad = [p for p in got if p not in POSITIONS]
    if bad:
        raise ValueError("positions must be feed, stories and/or reels")
    return [p for p in POSITIONS if p in got]


def positions_text(a: dict, placements: list) -> str:
    chosen = positions(a)
    where = " + ".join(POSITIONS[p][2] for p in chosen) if chosen else "lenta + Reels + Stories"
    return " + ".join(pl.capitalize() for pl in placements) + f" ({where})"


def _targeting(a: dict, geo: dict, placements: list, custom: list | None = None, custom_text: str = "") -> tuple:
    gender = {"male": [1], "female": [2]}.get(str(a.get("gender") or "").lower())
    t = {"geo_locations": geo, "publisher_platforms": placements}
    chosen = positions(a)
    if chosen:
        t["instagram_positions"] = [POSITIONS[p][0] for p in chosen]
        if "facebook" in placements:
            t["facebook_positions"] = [POSITIONS[p][1] for p in chosen]
    if custom:     # retargeting: only these people — Advantage+ would treat the audience as a hint and go wider
        t.update(custom_audiences=custom, age_min=max(18, min(int(a.get("age_min") or 18), 65)),
                 targeting_automation={"advantage_audience": 0},
                 targeting_relaxation_types={"lookalike": 0, "custom_audience": 0})   # left out, Meta turns it on
        if a.get("age_max"):
            t["age_max"] = max(t["age_min"], min(int(a["age_max"]), 65))
        return t, custom_text + " · faqat shu odamlar" 
    if a.get("age_min") or a.get("age_max") or gender:
        age_min = max(18, min(int(a.get("age_min") or 18), 65))
        t.update(age_min=age_min, age_max=max(age_min, min(int(a.get("age_max") or 65), 65)),
                 targeting_automation={"advantage_audience": 0})
        if gender:
            t["genders"] = gender
        text = f"{t['age_min']}-{t['age_max']} yosh · " + {None: "hamma", 1: "erkaklar", 2: "ayollar"}[
            gender[0] if gender else None] + " · aniq auditoriya"
    else:
        t.update(age_min=18, targeting_automation={"advantage_audience": 1})
        text = "18+ · hamma · Advantage+ auditoriya (Meta o'zi topadi)"
    return t, text


def _cleanup(ids: dict) -> list:
    errors = []
    for key in ("campaign_id", "creative_id"):          # deleting the campaign removes its ad set and ad
        if ids.get(key):
            try:
                api.patient(api.delete, ids[key], until=time.time() + 330)      # never leave a campaign for a full limit
            except api.ApiError as exc:
                errors.append(f"{key} {ids[key]}: {exc}")
    return errors


STARTS = ("active", "paused")
BUTTON = {   # (the plan has no campaign yet, start) → the button's first and last line
    (True, "active"): ("Kampaniyani yaratish va YOQISH",
                       "Tasdiqlasangiz, kampaniya yaratiladi va yoqiladi; Meta tekshiruvidan keyin pul sarflana boshlaydi."),
    (True, "paused"): ("Kampaniyani PAUZADA yaratish (yoqilmaydi)",
                       "Tasdiqlasangiz, kampaniya kabinetda pauzada yaratiladi. Yoqilmaydi, pul sarflanmaydi — "
                       "yoqishni keyin o'zingiz aytasiz."),
    (False, "active"): ("Pauzadagi kampaniyani YOQISH",
                        "Tasdiqlasangiz, reklama yoqiladi va Meta tekshiruvidan keyin pul sarflana boshlaydi."),
}


def start_of(a: dict, p: dict) -> tuple:
    """(start, why not): how the user wants the campaign — "active" or "paused". A plan needs their word for it; a
    campaign already made paused can only be switched on."""
    start = str((a or {}).get("start") or "").strip().lower()
    if p.get("campaign_id"):
        if start == "paused":
            return "", "This campaign is already made and paused in the ad account; nothing more to do until the user asks to switch it on."
        return "active", ""
    if start not in STARTS:
        return "", ("start is missing: ask the user, in one line, whether the campaign is to be made switched ON "
                    "(\"yoqilgan holda\") or PAUSED (\"pauzada\"), and call ads_activate with start active or paused "
                    "— their own word, never your guess. Nothing was made.")
    return start, ""


def summary(p: dict, start: str = "active") -> str:
    """The confirmation text the user sees next to the Telegram buttons."""
    # One fact per line — the user, 2026-12-18: "hammasi chaplanib yotibdi, line ma line bo'lsa yaxshi".
    shows = p["post"].get("url") or p["post"].get("label") or "reklama"
    head, tail = BUTTON[(not p.get("campaign_id"), start)]
    return "\n".join([
        head,
        "",
        f"🎬 Nima: {shows}",
        f"🎯 Maqsad: {p['goal_text']}",
        f"💵 Byudjet: kuniga {p['daily_text']} × {p['days']} kun = jami {p['total_text']} dan oshmaydi",
        f"📍 Joy: {p['places']}",
        f"👥 Kimga: {p['audience']}",
        f"📱 Qayerda: {p['placements_text']}",
        "",
        tail])


# City centres for "a city, N km around it" with N under Meta's 17 km city-radius minimum: such a radius is drawn
# around the centre as a point (1-80 km allowed) instead of being raised to 17 km (2026-12-18: "Toshkent, 15 km").
CITY_CENTRES = {"tashkent": (41.3111, 69.2797), "toshkent": (41.3111, 69.2797),
                "samarkand": (39.6542, 66.9597), "samarqand": (39.6542, 66.9597),
                "bukhara": (39.7681, 64.4556), "buxoro": (39.7681, 64.4556)}


def _place(a: dict, countries: list, cities: list) -> tuple:
    """The ad's places: a point (latitude/longitude, the shop) with a 1-80 km radius, whole regions (viloyat),
    cities (+ 17-80 km), or countries → (geo_locations, readable list). Regions and cities may go together."""
    if a.get("latitude") is not None or a.get("longitude") is not None:
        try:
            lat, lng = float(a["latitude"]), float(a["longitude"])
            radius = float(a.get("radius_km") or 15)   # client's default: 15 km around the point
        except (KeyError, TypeError, ValueError):
            raise ValueError("latitude and longitude must both be numbers (the shop's point), radius_km 1-80")
        if not (-90 <= lat <= 90 and -180 <= lng <= 180 and 1 <= radius <= 80):
            raise ValueError("latitude -90..90, longitude -180..180, radius_km 1-80 (Meta's limits around a point)")
        geo = {"custom_locations": [{"latitude": lat, "longitude": lng, "radius": radius,
                                     "distance_unit": "kilometer"}]}
        named = {(41.3111, 69.2797): "Toshkent", (39.6542, 66.9597): "Samarqand", (39.7681, 64.4556): "Buxoro"}.get((lat, lng), "")
        return geo, [f"{named} markazidan {radius:g} km" if named else f"{lat:.4f}, {lng:.4f} atrofida {radius:g} km"]
    radius = None
    if a.get("radius_km"):
        try:
            radius = int(a["radius_km"])
        except (TypeError, ValueError):
            radius = 0
        centre = CITY_CENTRES.get(str(cities[0]).strip().lower()) if len(cities) == 1 and not a.get("regions") else None
        if centre and 1 <= radius < 17:
            return _place({**a, "latitude": centre[0], "longitude": centre[1], "cities": []}, countries, [])
        if not 17 <= radius <= 80:
            raise ValueError("radius_km around a city must be 17-80 (Meta's limits); for a smaller circle ask the client "
                             "for a location pin (a branch) and pass latitude/longitude — never raise it to 17 by yourself")
    regions = [str(r).strip() for r in a.get("regions") or [] if str(r).strip()]
    geo, labels = {}, []
    if regions:
        geo["regions"], labels = _regions(regions, countries[0])
    if cities:
        geo["cities"], more = _cities(cities, countries[0], radius)
        labels += more
    if geo:
        return geo, labels
    return {"countries": countries}, countries


def _creative(goal_key: str, goal: dict, s: dict, ig: dict, media: dict | None, shown: dict, a: dict,
              form_id: str = "") -> dict:
    """The ad creative: the Instagram post itself, or a dark ad from the uploaded video / picture."""
    profile = f"https://www.instagram.com/{ig['username']}/" if ig.get("username") else "https://www.instagram.com/"
    link = {"link_clicks": a.get("link"), "lead_form": "http://fb.me/"}.get(goal_key, profile)
    cta = dict(goal["cta"]) if goal["cta"] else None
    if cta:
        # Meta wants a link on every button, Direct / profile / lead form ones too ("The link field is required")
        cta["value"] = {**(cta.get("value") or {}), "link": link}
        if goal_key == "lead_form":
            cta["value"]["lead_gen_form_id"] = form_id
    # Instagram Direct takes INSTAGRAM_MESSAGE only: Meta refuses MESSAGE_PAGE at the ad step ("призыв к действию не
    # поддерживается в Instagram"), for a dark ad (tested 2026-12-18) and for an existing post as well (2026-12-21).
    if media is None:
        creative = {"object_id": s["page"], "instagram_user_id": ig["id"], "source_instagram_media_id": shown["id"]}
        if cta:
            creative["call_to_action"] = cta
        return creative
    text, title = str(a.get("text") or "").strip(), str(a.get("headline") or "").strip()[:40]
    spec = {"page_id": s["page"], "instagram_user_id": ig["id"]}
    if media["kind"] == "video":
        data = {"video_id": media["video_id"], "image_hash": media["image_hash"], "message": text}
        if title:
            data["title"] = title
        if cta:
            data["call_to_action"] = cta
        spec["video_data"] = data
    elif cta:
        data = {"image_hash": media["image_hash"], "message": text, "link": link, "call_to_action": cta}
        if title:
            data["name"] = title
        spec["link_data"] = data
    else:
        spec["photo_data"] = {"image_hash": media["image_hash"], "caption": text}
    return {"object_story_spec": spec}


def parse(a: dict, test: bool = False) -> dict:
    """The arguments of ads_boost_prepare, checked → what the ad is; ValueError says what is wrong. With test
    (ads_check) what is not known yet — the post or file, the budget, the days — may be left out: `assumed` names what
    the test took instead."""
    key = str(a.get("goal") or "").strip().lower()
    goal = GOALS.get(key)
    if not goal:
        raise ValueError("goal must be one of: " + ", ".join(GOALS))
    post, media_path = str(a.get("post") or "").strip(), str(a.get("media") or "").strip()
    if (post and media_path) or not (post or media_path or test):
        raise ValueError("Give exactly one: post (the client's own Instagram post or Reels) or media (a video / "
                         "picture file the client sent — the path from the chat; it is not posted to the profile)")
    if media_path and not str(a.get("text") or "").strip() and not test:
        raise ValueError("An ad from a file needs text — the words shown above it (from the client or the copywriter)")
    if key == "link_clicks" and not LINK.match(str(a.get("link") or "").strip()):
        raise ValueError("link_clicks needs link — a full https:// address (e.g. https://t.me/your_bot or the site)")
    assumed = {}
    if test and a.get("daily_budget") in (None, ""):
        assumed["daily_budget"] = 1
    if test and a.get("days") in (None, ""):
        assumed["days"] = 5
    try:
        daily = float(assumed.get("daily_budget", a.get("daily_budget")))
        days = int(assumed.get("days", a.get("days")))
    except (TypeError, ValueError):
        raise ValueError("daily_budget (a number in the ad account's currency) and days (1-30) are required")
    if daily <= 0 or not 1 <= days <= MAX_DAYS:
        raise ValueError(f"daily_budget must be above 0 and days between 1 and {MAX_DAYS}")
    countries = [str(c).strip().upper() for c in (a.get("countries") or ["UZ"]) if str(c).strip()] or ["UZ"]
    return {"key": key, "goal": goal, "post": post, "media": media_path, "daily": daily, "days": days,
            "countries": countries, "cities": [str(c).strip() for c in a.get("cities") or [] if str(c).strip()],
            "placements": (["instagram", "facebook"] if a.get("placements") == "instagram_and_facebook"
                           else ["instagram"]), "assumed": assumed}


def budget_error(acct: dict, daily: float, days: int) -> str:
    """Why this budget cannot run on this ad account (its state, Meta's daily minimum, the team's total limit), or ""."""
    if not acct.get("active"):
        return (f"The ad account is {acct.get('status')} — nothing can run until the client fixes it in Ads "
                "Manager (Billing / Account quality).")
    cur = acct.get("currency", "USD")
    total = round(daily * days, 2)
    if acct.get("min_daily_budget") and daily < acct["min_daily_budget"]:
        return f"Meta's minimum for this account is {_money(acct['min_daily_budget'], cur)} a day."
    cap = team_env("META_ADS_MAX_TOTAL")
    if cap and total > float(cap):
        return (f"The total {_money(total, cur)} is above the team's limit META_ADS_MAX_TOTAL "
                f"({_money(float(cap), cur)}) — ask the client to raise the limit in data/.env or lower the budget.")
    return ""


def _km(lat1, lng1, lat2, lng2) -> float:
    import math
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lng2 - lng1)
    return 6371 * math.acos(min(1.0, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)))


def warnings(key: str, a: dict, geo: dict, daily: float | None, days: int | None, audience_size=None) -> list:
    """Settings that don't fit this goal or this place — the user sees them before confirming (2026-12-18: "berilgan
    sozlamalar yoqilayotgan targetga tushmasa yoki masofaga tushmasa ogohlantirish bo'lsin")."""
    out = []
    point = (geo.get("custom_locations") or [None])[0]
    wide = bool(geo.get("countries") or geo.get("regions")) or (point and point["radius"] > 30) or \
        any(c.get("radius", 0) > 30 for c in geo.get("cities") or [])
    if point:
        r = float(point["radius"])
        if r < 3:
            out.append(f"Radius {r:g} km juda kichik: auditoriya tor, reklama sekin ketadi va qimmatlashadi. 5–15 km tavsiya.")
        far = _km(point["latitude"], point["longitude"], 41.3111, 69.2797)
        if far > 60:
            out.append(f"Nuqta Toshkentdan ~{far:.0f} km uzoqda — filial yoki kerakli joy shu yerdami? Lokatsiyani tekshiring.")
    if key == "impressions" and wide:
        out.append("Impressions keng hududda (viloyat, davlat yoki 30 km dan katta radius) ma'nosiz: odamlar ko'p, "
                   "takror kam bo'ladi. Keng hudud uchun reach, impressions uchun 5–15 km radius tavsiya.")
    if key == "ad_recall" and daily is not None and daily < 10:
        out.append(f"Brendni eslab qolish kuniga {daily:g}$ da yaxshi ishlamaydi — Meta kuniga o'nlab dollar kutadi, "
                   "rad etishi mumkin. Kichik byudjetga reach to'g'riroq.")
    if key in ("messages", "lead_form", "link_clicks", "profile_visits"):
        if daily is not None and daily < 2:
            out.append(f"Kuniga {daily:g}$ so'rov maqsadi uchun juda kam: Meta o'rganib ulgurmaydi, natija tasodifiy chiqadi. Kamida 3–5$ tavsiya.")
        elif daily is not None and daily < 10 and key in ("messages", "lead_form"):
            out.append(f"Kuniga {daily:g}$: Ads Manager yangi reklamaga odatda \"kuniga kamida 1 natija uchun byudjetni "
                       "oshiring\" deb ogohlantiradi (ko'pincha ~15$/kun taklif qiladi). Bu Meta'ning umumiy taklifi — "
                       "hisobimizda Direct suhbat ~0.35$ turgan; avval shu byudjetda 3 kun sinab, natijaga qarab oshirish mumkin.")
        if days is not None and days < 3:
            out.append(f"{days} kun so'rov maqsadi uchun qisqa: Meta kamida 3–5 kunda o'rganadi.")
    chosen = positions(a)
    if chosen and "feed" not in chosen:
        dims = None
        if a.get("media"):
            try:
                dims = creative.size(creative._file(str(a["media"])))
            except Exception:
                dims = None
        if dims and dims[1] < dims[0] * 1.5:
            out.append(f"Fayl {dims[0]}×{dims[1]} — vertikal emas. Faqat Reels / Stories'da u to'liq ekranni egallamaydi, "
                       "yuqori-pastda bo'sh joy qoladi va kamroq bosiladi. 9:16 (masalan 1080×1920) tavsiya.")
        if key in ("link_clicks", "lead_form") and chosen == ["stories"]:
            out.append("Faqat Stories'da havola yoki forma tugmasi kichik ko'rinadi — lenta yoki Reels ham qo'shish tavsiya.")
    if a.get("retarget") or a.get("audience_ids"):
        if point and float(point["radius"]) < 15:
            out.append("Qayta ko'rsatish + kichik radius: auditoriya juda kichrayadi. Qayta ko'rsatishda butun shahar "
                       "yoki viloyat tavsiya.")
        if audience_size is None and a.get("retarget"):
            out.append("Qayta ko'rsatish auditoriyasi yangi — Meta uning hajmini bir necha soat hisoblaydi. Kichik chiqsa "
                       "reklama deyarli ko'rsatilmaydi; natijani 1-kuni tekshiramiz.")
        if isinstance(audience_size, int) and 0 <= audience_size < 1000:
            out.append(f"Auditoriyada ~{audience_size} kishi — 1000 dan kam: Meta ko'rsatmasligi yoki juda qimmat "
                       "bo'lishi mumkin. Muddatni uzaytiring (masalan 180–365 kun) yoki boshqa guruh tanlang.")
        if key in ("reach", "impressions", "ad_recall"):
            out.append("Qayta ko'rsatish bu odamlarni allaqachon biladi — tanilish (reach) o'rniga Direct xabar yoki "
                       "lid forma to'g'riroq.")
    return out


SHORT = {"messages": "Direct", "lead_form": "Lid forma", "link_clicks": "Havola", "profile_visits": "Profilga tashrif",
         "engagement": "Faollik", "reach": "Qamrov", "impressions": "Ko'rsatish", "ad_recall": "Brend eslash",
         "video_views": "ThruPlay", "video_views_2s": "Video 2s"}


def ad_name(a: dict, key: str, goal: dict, shown: dict | None) -> str:
    """The campaign's name in Ads Manager, readable (2026-12-18: "nega bunday nom qo'yvordi" — it was
    "Ad video video_25e3998b1ff8.mp4 · messages"): the agent's `name`, else what the ad is about + the goal + date."""
    stamp = datetime.now(timezone.utc).strftime("%d.%m.%Y")
    given = re.sub(r"\s+", " ", str(a.get("name") or "")).strip()[:80]
    if given:
        return f"{given} · {SHORT.get(key, key)} · {stamp}"
    about = (shown or {}).get("caption") or a.get("text") or ""
    about = re.sub(r"[#@]\S+", "", str(about)).split("\n")[0]
    about = re.sub(r"\s+", " ", about).strip(" .,!?—-")
    if len(about) > 45:
        about = about[:45].rsplit(" ", 1)[0].rstrip(" .,!?—-")
    about = about or ("Instagram post" if shown else "Yangi video/rasm")
    return f"{about} · {SHORT.get(key, key)} · {stamp}"


def adset_spec(name: str, campaign_id: str, goal: dict, daily: float, days: int, cur: str, targeting: dict,
               page: str, start: int, status: str = "PAUSED") -> dict:
    """The ad set of a boost: a lifetime budget = daily × days (the hard cap)."""
    adset = {"name": name, "campaign_id": campaign_id, "status": status, "billing_event": "IMPRESSIONS",
             "optimization_goal": goal["optimization_goal"], "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
             "lifetime_budget": api.minor(daily, cur) * days, "start_time": start,
             "end_time": start + days * 86400, "targeting": targeting}
    if goal["destination_type"]:
        adset["destination_type"] = goal["destination_type"]
    if goal["promote_page"]:
        adset["promoted_object"] = {"page_id": page}
    return adset


NAMES = {"campaign": "kampaniya", "adset": "reklama guruhi", "ad": "reklama"}
READ_FIELDS = {"campaign": "status,effective_status,objective,daily_budget,lifetime_budget",
               "adset": "status,effective_status,daily_budget,lifetime_budget,optimization_goal,destination_type,"
                        "targeting",
               "ad": "status,effective_status,creative{id}"}
PAUSED = {"PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED"}
TARGETING_KEYS = ("age_min", "age_max", "genders", "geo_locations", "excluded_geo_locations", "publisher_platforms",
                  "instagram_positions", "facebook_positions", "messenger_positions", "audience_network_positions",
                  "custom_audiences", "excluded_custom_audiences", "locales", "flexible_spec", "exclusions")
GEO_KEEP = {"countries": None, "location_types": None, "regions": ("key",), "zips": ("key",),
            "cities": ("key", "radius", "distance_unit"),
            "custom_locations": ("latitude", "longitude", "radius", "distance_unit")}
SETTING_LABELS = {"objective": "maqsad", "campaign_budget": "kampaniya byudjeti", "adset_budget": "byudjet",
                  "optimization_goal": "optimizatsiya", "destination_type": "qayerga olib boradi",
                  "targeting": "auditoriya", "creative_id": "reklamadagi post / kreativ"}
TARGETING_LABELS = {"age_min": "yosh", "age_max": "yosh", "genders": "jins", "geo_locations": "joy",
                    "excluded_geo_locations": "chiqarilgan joylar", "publisher_platforms": "qayerda (platforma)",
                    "instagram_positions": "qayerda (lenta / Reels / Stories)", "facebook_positions": "qayerda (Facebook)",
                    "custom_audiences": "saqlangan auditoriya", "excluded_custom_audiences": "chiqarilgan auditoriya",
                    "locales": "til", "flexible_spec": "qiziqishlar", "exclusions": "chiqarilganlar",
                    "advantage_audience": "Meta auditoriyani o'zi topishi (Advantage+)"}


def _norm_geo(geo) -> dict:
    """The places only (Meta adds names, region and city ids of its own when it is read back)."""
    out = {}
    for key, keep in GEO_KEEP.items():
        rows = (geo or {}).get(key)
        if not rows:
            continue
        if keep is None:
            out[key] = sorted(str(r) for r in rows)
            continue
        out[key] = sorted(json.dumps({f: (round(float(r[f]), 5) if f in ("latitude", "longitude") else r[f])
                                      for f in keep if f in r}, sort_keys=True)
                          for r in rows if isinstance(r, dict))
    return out


def _norm_targeting(t) -> dict:
    """Who sees the ad, as compared between the card and the start: place, age, gender, placements, audiences."""
    t = t if isinstance(t, dict) else {}
    out = {k: t[k] for k in TARGETING_KEYS if t.get(k) not in (None, [], {})}
    for k in ("geo_locations", "excluded_geo_locations"):
        if k in out:
            out[k] = _norm_geo(out[k])
    for k in ("custom_audiences", "excluded_custom_audiences"):
        if k in out:
            out[k] = sorted(str(x.get("id") if isinstance(x, dict) else x) for x in out[k])
    for k in ("genders", "publisher_platforms", "instagram_positions", "facebook_positions", "messenger_positions",
              "audience_network_positions", "locales"):
        if isinstance(out.get(k), list):
            out[k] = sorted(str(x) for x in out[k])
    adv = (t.get("targeting_automation") or {}).get("advantage_audience")
    if adv is not None:
        out["advantage_audience"] = int(adv)
    return json.loads(json.dumps(out, sort_keys=True))


def _goes_wider(t) -> bool:
    """A retargeting ad that Meta may also show outside the chosen audience."""
    t = t if isinstance(t, dict) else {}
    wider = t.get("targeting_relaxation_types") or {}
    return bool(t.get("custom_audiences")) and any(str(v) == "1" for v in wider.values())


def _read(ids: dict) -> dict:
    """The boost's campaign, ad set and ad as Meta has them now ({name: fields}); api.ApiError when Meta refuses."""
    return {name: api.get(ids[f"{name}_id"], fields=READ_FIELDS[name])
            for name in ("campaign", "adset", "ad") if ids.get(f"{name}_id")}


def _settings(read: dict) -> dict:
    """What must not change between the card the user saw and the start: the goal, the budgets, who sees it, the post."""
    def money_of(obj, key):
        v = str((obj or {}).get(key) or "")
        return v if v not in ("", "0") else None

    c, s, ad = read.get("campaign") or {}, read.get("adset") or {}, read.get("ad") or {}
    return {"objective": c.get("objective"),
            "campaign_budget": [money_of(c, "daily_budget"), money_of(c, "lifetime_budget")],
            "adset_budget": [money_of(s, "daily_budget"), money_of(s, "lifetime_budget")],
            "optimization_goal": s.get("optimization_goal"), "destination_type": s.get("destination_type"),
            "targeting": _norm_targeting(s.get("targeting")),
            "creative_id": str((ad.get("creative") or {}).get("id") or "")}


def _changes(want: dict, have: dict) -> list:
    """Which settings differ, in the user's words (the audience by its parts: place, age, placements...)."""
    out = []
    for key in want:
        if want[key] == have.get(key):
            continue
        if key == "targeting":
            a, b = want[key] or {}, have.get(key) or {}
            parts = sorted({TARGETING_LABELS.get(k, k) for k in set(a) | set(b) if a.get(k) != b.get(k)})
            out.append(f"{SETTING_LABELS[key]} ({', '.join(parts)})" if parts else SETTING_LABELS[key])
        else:
            out.append(SETTING_LABELS.get(key, key))
    return out


def verify_before_start(p: dict) -> str:
    """Read the boost back from Meta right before it is started: "" when the campaign, ad set and ad are still all
    paused and exactly what the user saw on the card (goal, budget, who sees it, the post); else why it must not be
    started. A read Meta refuses is a no too: what is not known is never started."""
    try:
        now = _read(p)
    except api.ApiError as exc:
        return f"Meta'dan reklamani qayta o'qib bo'lmadi, tekshirmasdan yoqilmaydi: {api.explain(exc)}"
    states = {n: str(v.get("status") or "?") for n, v in now.items()}
    gone = [NAMES[n] for n, st in states.items() if st in ("DELETED", "ARCHIVED")]
    if gone:
        return f"Kabinetda o'chirilgan yoki arxivlangan: {', '.join(gone)}."
    running = [NAMES[n] for n, st in states.items() if st == "ACTIVE"]
    if running:
        return f"Kabinetda allaqachon yoqilgan (tasdiq tugmasisiz): {', '.join(running)}."
    odd = {NAMES[n]: st for n, st in states.items() if st != "PAUSED"}
    if odd:
        return f"Kutilmagan holat: {', '.join(f'{k} — {v}' for k, v in odd.items())}."
    if _goes_wider((now.get("adset") or {}).get("targeting")):
        return ("Meta'da auditoriyani kengaytirish yoqilgan: qayta ko'rsatish reklamasi begonalarga ham chiqadi. "
                "Reklama qaytadan tayyorlanadi.")
    have = _settings(now)
    want = p.get("snapshot")
    if want:
        changed = _changes(want, have)
    else:                         # prepared before the snapshot was kept: what its own record says
        changed = []
        budget = str(api.minor(p["daily"], p["currency"]) * int(p["days"]))
        if have["adset_budget"][1] != budget:
            changed.append(SETTING_LABELS["adset_budget"])
        if p.get("creative_id") and have["creative_id"] != str(p["creative_id"]):
            changed.append(SETTING_LABELS["creative_id"])
    if changed:
        return ("Tayyorlangandan keyin kabinetda o'zgartirilgan: " + "; ".join(changed)
                + ". Kartada ko'rsatilgan reklama endi bu emas.")
    return ""


PLAN_LINE = "reja — Meta kabinetida kampaniya hali yaratilmagan, pul ketmaydi"
NEW_AUDIENCE = "new"


LIMIT_WAIT = 330             # seconds a confirmed ad waits for Meta's call limit to open again


class MakeError(Exception):
    """The campaign could not be made; says what Meta refused and whether anything was left behind. again: only the
    call limit stopped it and nothing is left, so the same plan can be confirmed again."""

    def __init__(self, text: str, again: bool = False):
        super().__init__(text)
        self.again = again


def _refused_by_meta(make: dict, s: dict, daily: float, days: int, cur: str, before: dict | None = None) -> str:
    """Why Meta would refuse this ad, by its own validation (nothing is made) — or "". What it cannot tell now (its
    request limit, no campaign to test the ad set under) is not a refusal: it is found out when the ad is made.
    before: the plan this one changes — what it already had checked is not checked again (every call counts)."""
    from . import check                                    # check.py builds on this module
    act, key, goal = s["account"], make["goal"], GOALS[make["goal"]]
    as_goal = "engagement" if key == "lead_form" else key  # the form's button needs a form: made with the campaign
    tests = [("campaigns", {"objective": goal["objective"], "status": "PAUSED", "special_ad_categories": [],
                            "is_adset_budget_sharing_enabled": False}),
             ("adcreatives", _creative(as_goal, GOALS[as_goal], s, make["ig"], make["media"],
                                       {"id": make["shown_id"]}, make["args"]))]
    under = check._campaign_of(act, goal)
    if under and {"id": NEW_AUDIENCE} not in make["targeting"].get("custom_audiences", []):
        spec = adset_spec("check", under, goal, daily, days, cur, make["targeting"], s["page"],
                          int(time.time()) + 3600)
        tests.append(("adsets", {k: v for k, v in spec.items() if k != "name"}))
    if before and all(before.get(k) == make.get(k) for k in ("goal", "media", "shown_id", "args")):
        tests = [t for t in tests if t[0] == "adsets"]     # the money, the days or the audience changed
    for path, params in tests:
        said = check.validated(f"{act}/{path}", name="check", **params)
        if said["ok"] is False:
            return said.get("error") or path
    return ""


def _make(p: dict, until: float, under: str = "ACTIVE") -> dict:
    """The planned ad made in the ad account → its ids. The campaign is PAUSED, so nothing runs. under: the status of
    the ad set and the ad — ACTIVE for an ad that is switched on right after (switching the campaign on is the one
    call left), PAUSED for a campaign the user wants made but not running. All or nothing: MakeError leaves nothing
    behind."""
    def post(path, **params):
        return api.patient(api.post, path, until=until, **params)

    start = int(time.time()) + 120
    m, s = p["make"], api.settings()
    act, a, key, goal, ig, name = s["account"], m["args"], m["goal"], GOALS[m["goal"]], m["ig"], m["name"]
    ids, step = {}, "audience"
    try:
        targeting = dict(m["targeting"])
        if targeting.get("custom_audiences"):
            targeting["custom_audiences"] = api.patient(audiences, act, ig["id"], a, until=until)[0]
        step = "campaign"
        ids["campaign_id"] = post(f"{act}/campaigns", name=name, objective=goal["objective"], status="PAUSED",
                                      special_ad_categories=[], is_adset_budget_sharing_enabled=False)["id"]
        step = "ad set"
        ids["adset_id"] = post(f"{act}/adsets", **adset_spec(name, ids["campaign_id"], goal, p["daily"], p["days"],
                                                                 p["currency"], targeting, s["page"], start,
                                                                 under))["id"]
        if key == "lead_form":
            step = "lead form"
            ids["form_id"] = api.patient(creative.lead_form, s["page"], name, str(a.get("form_question") or "").strip(),
                                         f"https://www.instagram.com/{ig['username']}/" if ig.get("username") else "",
                                         until=until)
        step = "creative"
        spec = _creative(key, goal, s, ig, m["media"], {"id": m["shown_id"]}, a, ids.get("form_id", ""))
        ids["creative_id"] = post(f"{act}/adcreatives", name=name, **spec)["id"]
        step = "ad"
        ids["ad_id"] = post(f"{act}/ads", name=name, adset_id=ids["adset_id"],
                                creative={"creative_id": ids["creative_id"]}, status=under)["id"]
        ids["start"] = start
    except (api.ApiError, ValueError, LookupError) as exc:
        said = api.explain(exc) if isinstance(exc, api.ApiError) else str(exc)
        undone = _undo(ids)
        raise MakeError(f"Meta refused at the {step} step: {said}. {undone}",
                        api.limited(exc) and undone == NOTHING_LEFT) from None
    return ids


NOTHING_LEFT = "Nothing was left in the ad account."


def _undo(ids: dict) -> str:
    """Delete what was just made for an ad that will not run; says what is left."""
    left = _cleanup(ids)
    if ids.get("form_id"):
        creative.archive_form(api.settings()["page"], ids["form_id"])
    return (NOTHING_LEFT if not left else
            f"Cleanup failed, delete by hand in Ads Manager: {'; '.join(left)}.")


def _replace(old_id: str, new_id: str) -> str:
    """Drop the plan this one replaces (the client changed a setting): one plan of an ad waits, never two."""
    old = store.get(old_id) if old_id else None
    if not old or old["status"] != "prepared":
        return ""
    if old["payload"].get("campaign_id"):
        return (f"{old_id} already has a paused campaign in the ad account: discard it with ads_activate "
                "(action discard) before starting the new one.")
    store.finish(old_id, "discarded", {"replaced_by": new_id})
    return f"The earlier plan {old_id} was dropped; only {new_id} can be started."


def ads_boost_prepare(args: dict, **kwargs) -> str:
    a = args or {}
    try:
        q = parse(a)
    except ValueError as exc:
        return fail(str(exc))
    key, goal, post, media_path = q["key"], q["goal"], q["post"], q["media"]
    daily, days, countries, cities, placements = q["daily"], q["days"], q["countries"], q["cities"], q["placements"]
    fallback = ""
    try:
        s = api.require("token", "account", "page")
        acct = api.account()
        stop = budget_error(acct, daily, days)
        if stop:
            return fail(stop)
        cur = acct.get("currency", "USD")
        total = round(daily * days, 2)
        if key == "lead_form":
            ok, why = creative.lead_access()
            if not ok:
                fallback = f"Lid formasi hozircha ishlamaydi ({why}) — reklama Direct'ga xabar maqsadida tayyorlandi."
                key, goal = "messages", GOALS["messages"]
        ig = api.instagram_account(s["page"])
        if not ig.get("username"):
            try:
                ig["username"] = api.get(ig["id"], fields="username").get("username")
            except api.ApiError:
                pass
        geo, places = _place(a, countries, cities)
        custom, custom_text, aud_size = audiences(s["account"], ig["id"], a, create=False) if (
            a.get("retarget") or a.get("audience_ids")) else ([], "", None)
        if a.get("retarget") and not custom:
            custom = [{"id": NEW_AUDIENCE}]                # made with the campaign, after the user's button
        targeting, audience = _targeting(a, geo, placements, custom, custom_text)
        warns = warnings(key, a, geo, daily, days, aud_size)
        if post:
            shown, media = _find_media(post, ig["id"]), None
            is_video = (shown.get("media_type") == "VIDEO" or shown.get("media_product_type") == "REELS")
        else:
            media = creative.media(media_path, s["account"])
            shown, is_video = {"id": media.get("video_id") or media["image_hash"]}, media["kind"] == "video"
        if key in VIDEO_GOALS and not is_video:
            return fail(f"{key} needs a video — a Reels / video post or a video file")
        question = str(a.get("form_question") or "").strip()
        if key == "lead_form" and len(question) > creative.FORM_QUESTION_MAX:
            # it used to be cut silently: the customer saw half a question (the owner's ad, 2026-12-25)
            return fail(f"form_question is {len(question)} characters; the form shows at most "
                        f"{creative.FORM_QUESTION_MAX}. Shorten it to one short open question (no list of choices "
                        "in brackets: the customer types the answer) and prepare again.")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    except (ValueError, LookupError, TimeoutError) as exc:
        return fail(str(exc))
    except api.ApiError as exc:
        return fail(api.explain(exc))

    name = ad_name(a, key, goal, shown if post else None)
    make = {"name": name, "goal": key, "targeting": targeting, "media": media, "shown_id": shown["id"], "ig": ig,
            "args": {k: a[k] for k in ("text", "headline", "link", "form_question", "retarget", "audience_ids")
                     if a.get(k)}}
    old = store.get(str(a.get("replaces") or "").strip().lower()) or {}
    why = _refused_by_meta(make, s, daily, days, cur, (old.get("payload") or {}).get("make"))
    if why:
        return fail(f"Meta would refuse this ad: {why}. Nothing was made in the ad account.")

    if post:
        shows = {"url": shown.get("permalink"), "id": shown["id"],
                 "type": shown.get("media_product_type") or shown.get("media_type"),
                 "date": (shown.get("timestamp") or "")[:10], "likes": shown.get("like_count"),
                 "comments": shown.get("comments_count"), "caption": clip(shown.get("caption"), 150)}
    else:
        shows = {"url": None, "id": shown["id"], "type": media["kind"], "file": media["file"],
                 "label": f"yangi {'video' if media['kind'] == 'video' else 'rasm'} ({media['file']}, profilga "
                          "joylanmaydi)", "caption": clip(a.get("text"), 150)}
    goal_text = goal["label"] + (f" → {a['link']}" if key == "link_clicks" else "")
    payload = {"post": shows, "goal": key, "goal_text": goal_text, "currency": cur, "daily": daily, "days": days,
               "total": total, "daily_text": _money(daily, cur), "total_text": _money(total, cur),
               "places": ", ".join(places), "audience": audience,
               "placements_text": positions_text(a, placements),
               "instagram": ig.get("username"), "task": os.environ.get("HERMES_KANBAN_TASK"),
               "note": clip(a.get("note"), 300), "fallback": fallback, "make": make}
    boost_id = store.create(payload)
    replaced = _replace(str(a.get("replaces") or "").strip().lower(), boost_id)
    out = {"success": True, "boost_id": boost_id,
           "status": "a plan only — no campaign exists in the ad account, nothing is spent",
           "ad_account_status": {"line": PLAN_LINE},
           "shows": shows, "goal": key, "goal_text": goal_text,
           "daily_budget": payload["daily_text"], "days": days, "total_limit": payload["total_text"],
           "places": payload["places"], "audience": audience, "placements": payload["placements_text"],
           "expires_in_hours": store.TTL // 3600,
           "confirmation_text": summary(payload),
           "next": ("Show the user this preview (in Kanban: put boost_id and the preview in kanban_complete — "
                    "metadata.text and metadata.boost_id — for Marketolog) and ask two things in one question: "
                    "whether to make the campaign with these settings, and how — switched on (\"yoqilgan holda\") or "
                    "paused (\"pauzada\"). The campaign is made only by ads_activate (start active | paused, the "
                    "user's own word), after the user says yes and confirms with the Telegram button; without that "
                    "nothing is ever made, and a campaign made paused runs only when the user later says to switch "
                    "it on.")}
    if replaced:
        out["replaced"] = replaced
    if fallback:
        out["fallback"] = fallback + " Tell the user this in one line."
    if warns:
        out["warnings"] = warns
        out["warnings_note"] = ("Show every warning to the user above the preview, plainly, and ask whether to keep or "
                                "change the setting before they confirm.")
    return json.dumps(out, ensure_ascii=False)


def ads_activate(args: dict, **kwargs) -> str:
    a = args or {}
    boost_id = str(a.get("boost_id") or "").strip().lower()
    action = str(a.get("action") or "activate").strip().lower()
    if action not in ("activate", "discard"):
        return fail("action must be activate or discard")
    b = store.get(boost_id)
    if not b:
        return fail(f"There is no boost {boost_id!r}. Latest boosts: {json.dumps(store.recent(5), ensure_ascii=False)}")
    if b["expired"] and action == "activate":
        return fail("This boost was prepared more than 3 days ago — ask targetolog to prepare it again "
                    "(action discard drops the old one).")
    if b["status"] != "prepared" and not (action == "discard" and b["status"] == "active"):
        return fail(f"This boost is already {b['status']}." + _live(b["payload"]))
    try:
        api.require("token", "account")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    if action == "discard" and b["status"] == "active":
        return _discard_made(boost_id, b["payload"])
    if action == "discard":
        return _discard(boost_id, b["payload"])

    p = b["payload"]
    start_as, why = start_of(a, p)
    if why:
        return fail(why)
    tapped = _approvals.get(f"{boost_id}:{start_as}")      # a tap counts only for the choice its button showed
    if not tapped or time.time() - tapped > APPROVAL_WINDOW:
        return fail("BLOCKED: no confirmation from the user's Telegram button for this boost. ads_activate asks for "
                    "it by itself — call it only in the user's chat, right after the user says to make or start the "
                    "ad. If the user pressed Deny or did not answer in time, nothing is made and nothing starts.")
    _approvals.pop(f"{boost_id}:{start_as}", None)         # one tap, one action
    if not p.get("campaign_id"):                           # a plan: the campaign is made only now, after the tap
        return _make_and_start(boost_id, p, start_as)
    why = verify_before_start(p)
    if why:
        store.log_action("activate_refused", b["payload"].get("campaign_id"), {"boost_id": boost_id, "why": why})
        return fail(f"NOT STARTED — checked with Meta right before starting: {why} The campaign stays paused, nothing "
                    "is spent. Tell the user this in plain Uzbek and offer: discard it and prepare it again with the "
                    "settings they want (ads_activate action discard, then targetolog), or leave it paused.")
    if not store.claim(boost_id, "activating"):
        return fail("This boost is being activated or was already handled.")
    start = int(time.time()) + 60
    end = start + int(p["days"]) * 86400
    try:
        api.post(p["adset_id"], start_time=start, end_time=end)
        for oid in (p["ad_id"], p["adset_id"], p["campaign_id"]):       # the campaign last: nothing spends early
            api.post(oid, status="ACTIVE")
    except api.ApiError as exc:
        try:
            api.post(p["campaign_id"], status="PAUSED")
        except api.ApiError:
            pass
        msg = api.explain(exc)
        store.finish(boost_id, "failed", {"error": msg})
        store.log_action("activate_failed", p["campaign_id"], {"boost_id": boost_id, "error": msg})
        return fail(f"Meta did not start the ad: {msg}. The campaign is set back to paused. No automatic retry (the "
                    "request may have reached Meta) — check the campaign in Ads Manager.")
    return _started(boost_id, p, start, end)


def _make_and_start(boost_id: str, p: dict, start_as: str = "active") -> str:
    """After the user's tap: make the planned ad with its campaign paused, read it back and — only when the user
    asked for it switched on (start_as active) — switch the campaign on. start_as paused: everything stays PAUSED and
    the boost goes back to prepared, now with its campaign and a snapshot of it. At a failure what was made is
    deleted; when only Meta's call limit stopped it, the plan stays and can be confirmed again."""
    if not store.claim(boost_id, "activating"):
        return fail("This boost is being activated or was already handled.")
    until = time.time() + LIMIT_WAIT

    def stopped(why: str, again: bool, campaign=None) -> str:
        store.log_action("activate_failed", campaign, {"boost_id": boost_id, "error": why})
        if again:
            store.finish(boost_id, "prepared", {"error": why})
            return fail(f"NOT STARTED: {why} Nothing is spent. The plan is kept: tell the user Meta is busy for a few "
                        "minutes and that saying \"ha\" again then starts the same ad (ads_activate, the same boost_id).")
        store.finish(boost_id, "failed", {"error": why})
        return fail(f"NOT STARTED: {why} Nothing is spent. Tell the user the reason in plain Uzbek.")

    try:
        ids = _make(p, until, "ACTIVE" if start_as == "active" else "PAUSED")
    except MakeError as exc:
        return stopped(str(exc), exc.again)
    start = ids.pop("start")
    made = {**p, **ids}
    store.update(boost_id, made)
    limit, now = False, {}
    try:
        now = api.patient(_read, made, until=until)
        why = _not_as_planned(made, now)
        if not why and start_as == "paused" and any(v.get("status") != "PAUSED" for v in now.values()):
            why = "something in the new campaign is not paused as the user asked"
        if not why and start_as == "active":
            api.patient(api.post, made["campaign_id"], until=until, status="ACTIVE")
    except api.ApiError as exc:
        why, limit = api.explain(exc), api.limited(exc)
    if why:
        undone = _undo(made)
        clean = undone == NOTHING_LEFT
        if clean:
            store.update(boost_id, p)
        return stopped(f"{why}. {undone}", limit and clean, made["campaign_id"])
    if start_as == "paused":
        return _made_paused(boost_id, made, now)
    return _started(boost_id, made, start, start + int(p["days"]) * 86400)


def _made_paused(boost_id: str, made: dict, now: dict) -> str:
    """The campaign exists in the ad account and nothing in it runs: keep what Meta has (the snapshot the later
    switch-on is compared with) and say so."""
    store.update(boost_id, {**made, "snapshot": _settings(now)})
    store.finish(boost_id, "prepared", {"made_paused": int(time.time())})
    store.log_action("create_paused", made["campaign_id"], {"boost_id": boost_id, "total": made["total_text"]})
    return json.dumps({"success": True, "boost_id": boost_id, "status": "created — PAUSED, nothing is spent",
                       "ad_account_status": {"campaign": "PAUSED", "ad_set": "PAUSED", "ad": "PAUSED"},
                       "shows": made["post"].get("url") or made["post"].get("label"),
                       "total_limit": made["total_text"], "campaign_id": made["campaign_id"],
                       "can_be_switched_on_for_hours": store.TTL // 3600,
                       "next": "The user has ALREADY tapped the confirm button and the campaign is made in the ad "
                               "account, PAUSED: tell them it is there, that it does not run and spends nothing, and "
                               "that it starts only when they say to switch it on (ads_activate with start active — "
                               "Telegram asks them with a new button then; within 3 days, after that it is prepared "
                               "again). Never switch it on by yourself and never ask them to press the button again."},
                      ensure_ascii=False)


def _not_as_planned(p: dict, now: dict) -> str:
    """Why the ad just made is not the one on the card (its campaign must still be paused), or ""."""
    if (now.get("campaign") or {}).get("status") != "PAUSED":
        return "the new campaign is not paused as it should be"
    if _goes_wider((now.get("adset") or {}).get("targeting")):
        return "Meta would show the retargeting ad to strangers too"
    have = _settings(now)
    if have["adset_budget"] != [None, str(api.minor(p["daily"], p["currency"]) * int(p["days"]))]:
        return "Meta kept another budget than the card's"
    if have["creative_id"] != str(p["creative_id"]):
        return "Meta kept another post than the card's"
    return ""


def _started(boost_id: str, p: dict, start: int, end: int) -> str:
    """The ad is on: record it and say so. Meta's review status is a detail — not knowing it changes nothing."""
    try:
        ad = api.get(p["ad_id"], fields="effective_status")
    except api.ApiError:
        ad = {}
    _approvals.pop(boost_id, None)
    ends = datetime.fromtimestamp(end, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    zone = team_env("TIMEZONE") or "Asia/Tashkent"
    try:
        from zoneinfo import ZoneInfo
        ends_local = datetime.fromtimestamp(end, ZoneInfo(zone)).strftime("%d.%m %H:%M") + f" ({zone})"
    except Exception:  # noqa: BLE001 — an unknown zone name: the ad is already on, UTC is still right
        ends_local = ends
    store.finish(boost_id, "active", {"started": start, "ends": ends, "effective_status": ad.get("effective_status")})
    store.log_action("activate", p["campaign_id"], {"boost_id": boost_id, "total": p["total_text"]})
    return json.dumps({"success": True, "boost_id": boost_id, "status": "active",
                       "effective_status": ad.get("effective_status"),
                       "shows": p["post"].get("url") or p["post"].get("label"),
                       "total_limit": p["total_text"], "ends": ends, "ends_local": ends_local,
                       "campaign_id": p["campaign_id"],
                       "note": "Meta reviews the ad first (PENDING_REVIEW — usually minutes, sometimes hours); "
                               "spending starts after approval and can never exceed the total limit.",
                       "next": "The user has ALREADY tapped the confirm button (this call waited for that tap) and "
                               "the ad is started. Tell them it is on: the total limit, the end time (ends_local) "
                               "and that Meta reviews it first. Never ask them to press the button again."},
                      ensure_ascii=False)


def _live(p: dict) -> str:
    """What the campaign of a boost is in Meta right now, for an answer that must not guess (" Its campaign … is
    ACTIVE …"); "" when it has none or Meta does not say."""
    cid = p.get("campaign_id")
    if not cid:
        return ""
    try:
        got = api.get(cid, fields="name,effective_status")
    except api.ApiError:
        return ""
    return (f" Its campaign {cid} ({got.get('name')}) is {got.get('effective_status')} in Meta now — tell the user "
            "exactly that; do not call ads_activate for it again.")


def _discard_made(boost_id: str, p: dict) -> str:
    """A boost whose campaign was made and started, then paused (ads_pause, or by hand): dropped only while it is
    PAUSED in Meta and has spent nothing — a campaign that ran is history and is never deleted from here."""
    cid = p.get("campaign_id")
    if not cid:
        store.finish(boost_id, "discarded", {})
        return json.dumps({"success": True, "boost_id": boost_id, "status": "discarded",
                           "note": "The plan was dropped; nothing had been made in the ad account."}, ensure_ascii=False)
    try:
        got = api.get(cid, fields="name,effective_status")
        spent = api.get_all(f"{cid}/insights", pages=1, fields="spend", date_preset="maximum")
    except api.ApiError as exc:
        return fail(f"Meta did not say what the campaign is now ({exc}): nothing was deleted.")
    if got.get("effective_status") != "PAUSED":
        return fail(f"The campaign {cid} is {got.get('effective_status')} in Meta, not paused: pause it first "
                    "(ads_pause) if the user wants it gone. Nothing was deleted.")
    if any(float(r.get("spend") or 0) > 0 for r in spent):
        return fail(f"The campaign {cid} has already spent money: it stays in the account as history, paused, and "
                    "spends nothing more. Nothing was deleted.")
    left = _cleanup(p)
    if p.get("form_id"):
        creative.archive_form(api.settings()["page"], p["form_id"])
    store.finish(boost_id, "discarded", {"cleanup_errors": left, "was": "active"})
    store.log_action("discard", cid, {"boost_id": boost_id, "was": "active, paused, no spend"})
    return json.dumps({"success": True, "boost_id": boost_id, "status": "discarded",
                       "note": "The paused campaign that never spent was deleted." if not left else
                       f"Marked discarded; delete by hand in Ads Manager: {'; '.join(left)}"}, ensure_ascii=False)


def _discard(boost_id: str, p: dict) -> str:
    if not store.claim(boost_id, "discarding") and not store.get(boost_id)["expired"]:
        return fail("This boost is being handled already.")
    left = _cleanup(p)
    if p.get("form_id"):                  # the lead form of a discarded ad stays on the page otherwise
        creative.archive_form(api.settings()["page"], p["form_id"])
    store.finish(boost_id, "discarded", {"cleanup_errors": left})
    store.log_action("discard", p.get("campaign_id"), {"boost_id": boost_id})
    return json.dumps({"success": True, "boost_id": boost_id, "status": "discarded",
                       "note": ("The paused campaign was deleted; nothing was spent." if p.get("campaign_id") else
                                "The plan was dropped; nothing had been made in the ad account.") if not left else
                       f"Marked discarded; delete by hand in Ads Manager: {'; '.join(left)}"}, ensure_ascii=False)


# --- the two locks (Marketolog plugin hooks) ----------------------------------

def pre_tool_call(tool_name: str = "", args=None, **kwargs):
    """Escalate ads_activate (action activate) and ads_pause to Hermes' human-approval gate with a summary."""
    if tool_name == "ads_pause":
        return _pause_approval(args if isinstance(args, dict) else {})
    if tool_name != "ads_activate":
        return None
    a = args if isinstance(args, dict) else {}
    if str(a.get("action") or "activate").strip().lower() != "activate":
        return None
    boost_id = str(a.get("boost_id") or "").strip().lower()
    b = store.get(boost_id)
    if not b or b["status"] != "prepared" or b["expired"]:
        return None                       # the handler explains; there is nothing to approve
    start_as, why = start_of(a, b["payload"])
    if why:
        return None                       # the user has not said active or paused: the handler asks, no button yet
    return {"action": "approve", "message": summary(b["payload"], start_as),
            "rule_key": f"{RULE_PREFIX}{boost_id}:{start_as}"}


def _pause_approval(a: dict):
    """Pausing stops the client's ad: the user confirms it with the same button (2026-12-18, "o'chirishda ham")."""
    oid = str(a.get("id") or "").strip()
    if not oid.isdigit():
        return None                       # the handler explains the missing id
    try:
        obj = api.get(oid, fields="name,status,effective_status")
    except api.ApiError:
        obj = {}
    if obj.get("status") == "PAUSED":
        return None                       # already paused: nothing changes, nothing to confirm
    why = clip(a.get("reason"), 200)
    text = (f"Reklamani to'xtatish: «{obj.get('name') or oid}» (hozir: {obj.get('effective_status') or '?'})."
            + (f" Sabab: {why}." if why else "") + " Tasdiqlasangiz, pul sarflanishi to'xtaydi.")
    return {"action": "approve", "message": text, "rule_key": f"ads_pause:{oid}:{int(time.time())}"}


def post_approval_response(pattern_key: str = "", choice: str = "", decided_by: str = "", **kwargs):
    """Record a human approve tap for one boost and the choice its button showed (boost_id:start) — the handler's
    second lock."""
    prefix = "plugin_rule:" + RULE_PREFIX
    if str(pattern_key).startswith(prefix) and choice in ("once", "session", "always") and decided_by != "aux_llm":
        _approvals[str(pattern_key)[len(prefix):]] = time.time()
    return None
