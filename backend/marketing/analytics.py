"""Marketing → Analytics: one brand's Instagram and ad account as Meta tells it, read with the brand's own token
(Marketing → Connections → Brands) and kept sealed (AnalyticsSnapshot) for an hour.

The page asks GET /api/marketing/analytics: it gets what was read last at once, and when that is older than an hour
(or the brand's IDs or token changed since) Meta is read again in the background; the page asks again by itself while
`reading`. Its refresh button (POST …/analytics/refresh) reads again at once, a minute after the last read at the
soonest. Only reads: nothing is written to Meta.

What is read: the account's last 30 days (reach, views, followers by day), its posts of those days, EVERY reel the
account has with its own numbers (views, reach, likes, comments, saves, shares, average watch time), the followers'
age, gender and city, the competitors named on the brand, and the ad account — every campaign that spent in the last
30 days and every campaign switched on, each with its results and what to look at. Each part is read on its own, so
one Meta refuses still leaves the others; what failed is named in `sync`.

Not from Meta: `chats`, the conversations the panel itself has (Instagram Direct, the firm's Telegram account) and how
many of them became a lead (instagram/chat_stats.py), counted anew at every look.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any, Dict, List, Mapping, Optional, Tuple

from django.db import close_old_connections
from django.utils import timezone

from . import compare as comparison
from . import sales
from .checks import MAIN, _get, brands, listed
from .graph import MetaError
from .models import AnalyticsSnapshot

logger = logging.getLogger(__name__)

DAYS = 30
READ_EVERY = timedelta(hours=1)
READING_FOR = timedelta(minutes=10)      # a read started this long ago and not done: another may start
REFRESH_GAP = timedelta(minutes=1)       # the page's refresh button reads again only this long after the last read
MAX_MEDIA = 1000                         # the account's posts read, newest first: every reel among them is measured
MAX_RIVALS = 10
REEL_METRICS = "views,reach,likes,comments,saved,shares,ig_reels_avg_watch_time"
LEADS = ("lead", "onsite_conversion.lead_grouped")
LINK_CLICKS = "link_click"                # Meta's own `clicks` also counts likes, profile taps and "more"
CONVERSATIONS = "onsite_conversion.messaging_conversation_started_7d"
RESULT = {"OUTCOME_LEADS": "lead", "LEAD_GENERATION": "lead", "OUTCOME_ENGAGEMENT": "conversations",
          "MESSAGES": "conversations", "OUTCOME_AWARENESS": "reach", "REACH": "reach", "BRAND_AWARENESS": "reach",
          "OUTCOME_TRAFFIC": "link_click", "LINK_CLICKS": "link_click", "POST_ENGAGEMENT": "post_engagement"}
AGES = ("13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65+")
HIGH_FREQUENCY = 3.0

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analytics")
_running: set = set()
_lock = threading.Lock()


# ------------------------------------------------------------------ the page

def _today() -> date:
    return timezone.localdate()


def _brand(env: Mapping[str, str], name: str) -> Tuple[Optional[str], Dict[str, str], List[str]]:
    """(key, settings, every brand's name) of the brand the page asks for: by its name, else the first."""
    found = brands(env)
    names = [b.get("name") or k for k, b in found.items()]
    for k, b in found.items():
        if name and (b.get("name") or k) == name:
            return k, b, names
    if found:
        k = next(iter(found))
        return k, found[k], names
    return None, {}, names


def _token(env: Mapping[str, str], b: Mapping[str, str], field: str) -> str:
    return str(env.get(b.get(field) or MAIN) or "")


def _missing(env: Mapping[str, str], b: Mapping[str, str]) -> Dict[str, List[str]]:
    ig = [f for f, ok in (("ig_user_id", b.get("ig_user_id")), ("ig_token", _token(env, b, "ig_token"))) if not ok]
    ads = [f for f, ok in (("ad_account_id", b.get("ad_account_id")), ("ads_token", _token(env, b, "ads_token")))
           if not ok]
    return {"instagram": ig, "ads": ads}


def _fingerprint(env: Mapping[str, str], b: Mapping[str, str]) -> str:
    """What the brand is read with: another ID, token or competitor list asks Meta again. Only this hash is kept."""
    what: Dict[str, Any] = {k: b.get(k, "") for k in ("ig_user_id", "ad_account_id", "competitors")}
    what["counted"] = 2                                   # raised when the numbers are counted another way
    what["tokens"] = [_token(env, b, "ig_token"), _token(env, b, "ads_token")]
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:24]


def _kept(snap: Optional[AnalyticsSnapshot]) -> Optional[Dict[str, Any]]:
    if snap is None or not snap.sealed:
        return None
    data = snap.data
    return data if isinstance(data, dict) else None


def page(env: Mapping[str, str], name: str = "", started: bool = False) -> Dict[str, Any]:
    """The analytics page of the brand `name` (the first when empty). `env` is views.settings_env(); `started`: a
    read was started just now (refresh), so none is started again."""
    from instagram import chat_stats

    key, b, names = _brand(env, name)
    base: Dict[str, Any] = {"sync": None, "brands": names, "brand": None, "today": _today().isoformat(),
                            "chats": chat_stats.numbers()}        # the panel's own conversations: not Meta's, not a brand's
    if key is None:
        return base
    base["brand"] = b.get("name") or key
    missing = _missing(env, b)
    snap = AnalyticsSnapshot.objects.filter(key=key).first()
    data = _kept(snap)
    now = timezone.now()
    stale = (data is None or data.get("fingerprint") != _fingerprint(env, b)
             or not snap.read_at or now - snap.read_at > READ_EVERY)
    reading = started or bool(snap and snap.reading_at and now - snap.reading_at < READING_FOR)
    if (not missing["instagram"] or not missing["ads"]) and stale and not reading:
        reading = start(env, key)
    out = {**base, "missing": missing, "reading": reading, "read_at": _iso(snap.read_at) if snap and snap.read_at
           else None}
    if data is not None:
        out.update({k: v for k, v in data.items() if k != "fingerprint"})
    out["comparison"] = comparison.page(key)
    return out


def compare(env: Mapping[str, str], name: str = "") -> Dict[str, Any]:
    """The "compare now" button: the agent team is asked for a new comparison; then the page. `asked` false: one is on
    its way already, or the brand has no competitors."""
    key, b, _ = _brand(env, name)
    asked = bool(key is not None and listed(b.get("competitors")) and comparison.ask(key))
    return {**page(env, name), "asked": asked}


def refresh(env: Mapping[str, str], name: str = "") -> Dict[str, Any]:
    """The refresh button: read the brand from Meta again now (in the background), unless it was read less than a
    minute ago or is being read; then the page as page() gives it. `refreshed` false: nothing new was started."""
    key, b, _ = _brand(env, name)
    started = False
    if key is not None:
        missing = _missing(env, b)
        snap = AnalyticsSnapshot.objects.filter(key=key).first()
        now = timezone.now()
        recent = bool(snap and snap.read_at and now - snap.read_at < REFRESH_GAP)
        busy = bool(snap and snap.reading_at and now - snap.reading_at < READING_FOR)
        if (not missing["instagram"] or not missing["ads"]) and not recent and not busy:
            started = start(env, key)
    return {**page(env, name, started), "refreshed": started}


def forget(key: str) -> None:
    """A brand removed: what was read of it goes too."""
    AnalyticsSnapshot.objects.filter(key=key).delete()
    comparison.forget(key)


# ------------------------------------------------------------------ reading in the background

def start(env: Mapping[str, str], key: str) -> bool:
    """Read the brand again in the background, unless it is being read already. True: a read is on its way."""
    now = timezone.now()
    snap, _ = AnalyticsSnapshot.objects.get_or_create(key=key, defaults={"sealed": ""})
    if snap.reading_at and now - snap.reading_at < READING_FOR:
        return True
    with _lock:
        if key in _running:
            return True
        _running.add(key)
    AnalyticsSnapshot.objects.filter(pk=snap.pk).update(reading_at=now)
    _pool.submit(_read_and_keep, dict(env), key)
    return True


def _read_and_keep(env: Dict[str, str], key: str) -> None:
    try:
        read_now(env, key)
    except Exception:                                    # noqa: BLE001 — logged; the page shows the last read
        logger.exception("Analitika o'qilmadi: %s", key)
        AnalyticsSnapshot.objects.filter(key=key).update(reading_at=None)
    finally:
        with _lock:
            _running.discard(key)
        close_old_connections()


def read_now(env: Mapping[str, str], key: str) -> Dict[str, Any]:
    """Read the brand from Meta and keep it (sealed). A part that failed keeps its last good numbers."""
    b = brands(env).get(key)
    if b is None:
        return {}
    snap = AnalyticsSnapshot.objects.filter(key=key).first()
    data = read(env, b, _kept(snap) or {})
    data["fingerprint"] = _fingerprint(env, b)
    row = snap or AnalyticsSnapshot(key=key)
    row.data = data
    row.read_at = timezone.now()
    row.reading_at = None
    row.save()
    sync = data["sync"]
    logger.info("Analitika o'qildi: %s (%s; reels %d, kampaniya %d)", key, "xatosiz" if sync["ok"] else sync["error"],
                len(data.get("reels") or []), len((data.get("ads") or {}).get("campaigns") or []))
    return data


# ------------------------------------------------------------------ Meta

def _iso(dt: datetime) -> str:
    return timezone.localtime(dt).isoformat(timespec="seconds")


def _when(text: Any) -> Optional[datetime]:
    try:
        return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return None


def _day_of(end_time: Any) -> Optional[str]:
    """An insight's day: Meta names a day by when it ends (the next midnight, Pacific time)."""
    t = _when(end_time)
    return (t - timedelta(hours=12)).date().isoformat() if t else None


def _range() -> Tuple[int, int]:
    """The last 30 days as Meta's since/until (Unix seconds), a few minutes inside Meta's 30-day limit."""
    until = int(time.time())
    return until - DAYS * 86400 + 600, until


def _pages(env, token, path: str, cap: int, **params: Any) -> List[Dict[str, Any]]:
    """Every row of a list Meta gives a page at a time (at most `cap`)."""
    out: List[Dict[str, Any]] = []
    after = None
    while len(out) < cap:
        got = _get(env, token, path, **params, **({"after": after} if after else {}))
        out.extend(got.get("data") or [])
        paging = got.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after")
        if not paging.get("next") or not after:
            break
    return out[:cap]


def _series(env, token, ig, metric, since, until) -> List[Tuple[str, int]]:
    got = _get(env, token, f"{ig}/insights", metric=metric, period="day", since=since, until=until)
    rows = (got.get("data") or [{}])[0].get("values") or []
    return [(d, int(r.get("value") or 0)) for r in rows for d in [_day_of(r.get("end_time"))] if d]


def _total(env, token, ig, metric, since, until) -> Optional[int]:
    got = _get(env, token, f"{ig}/insights", metric=metric, period="day", metric_type="total_value",
               since=since, until=until)
    value = ((got.get("data") or [{}])[0].get("total_value") or {}).get("value")
    return int(value) if value is not None else None


def _short(text: Any) -> str:
    return " ".join(str(text or "").split())[:300]


def _int(v: Any) -> Optional[int]:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _values(got: Mapping[str, Any]) -> Dict[str, Any]:
    """A media's insights as {metric: value} (Meta gives `values` or `total_value`)."""
    out: Dict[str, Any] = {}
    for d in got.get("data") or []:
        v = ((d.get("values") or [{}])[0] or {}).get("value")
        if v is None:
            v = (d.get("total_value") or {}).get("value")
        out[str(d.get("name"))] = v
    return out


def _in_feed(m: Mapping[str, Any]) -> bool:
    """False for a reel kept off the profile's grid (a trial reel, or one not shared to the feed): it often repeats a
    reel that is there, with few likes."""
    return m.get("is_shared_to_feed") is not False


def _reel(env, token, m: Mapping[str, Any], now: datetime) -> Dict[str, Any]:
    """One reel with its own numbers. A reel Meta gives no insights for (too old, or posted before the account became
    a business one) still shows, with its likes and comments."""
    vals: Dict[str, Any] = {}
    for metric in (REEL_METRICS, "ig_reels_avg_watch_time"):
        try:
            vals = _values(_get(env, token, f"{m['id']}/insights", metric=metric))
            break
        except MetaError:
            continue
    ms = _int(vals.get("ig_reels_avg_watch_time"))
    likes = _int(vals.get("likes"))
    comments = _int(vals.get("comments"))
    return {"date": _iso(_when(m.get("timestamp")) or now), "caption": _short(m.get("caption")),
            "link": m.get("permalink") or None, "value": round(ms / 1000, 1) if ms else 0,
            "measured": bool(ms), "feed": _in_feed(m), "views": _int(vals.get("views")), "reach": _int(vals.get("reach")),
            "likes": likes if likes is not None else _int(m.get("like_count")),
            "comments": comments if comments is not None else _int(m.get("comments_count")),
            "saved": _int(vals.get("saved")), "shares": _int(vals.get("shares"))}


def read(env: Mapping[str, str], b: Mapping[str, str], before: Mapping[str, Any]) -> Dict[str, Any]:
    """Everything the page shows of the brand, read now. `before`: the last read, whose parts stay when one fails."""
    out: Dict[str, Any] = {k: v for k, v in before.items() if k not in ("sync", "fingerprint")}
    failed: List[str] = []
    errors: List[str] = []
    missing = _missing(env, b)
    now = timezone.now()
    media: List[Dict[str, Any]] = []

    def fail(part: str, exc: Exception) -> None:
        failed.append(part)
        errors.append(f"{part}: {str(exc)[:160]}")
        logger.warning("Analitika (%s) o'qilmadi: %s", part, str(exc)[:200])

    if not missing["instagram"]:
        ig, token = b["ig_user_id"], _token(env, b, "ig_token")
        since, until = _range()
        try:
            profile = _get(env, token, ig, fields="username,followers_count,media_count")
        except MetaError as exc:
            fail("instagram", exc)
            profile = None
        if profile is not None:
            followers = _int(profile.get("followers_count"))
            username = str(profile.get("username") or b.get("instagram") or "")
            tiles: Dict[str, Any] = {"followers": followers, "account": f"@{username}" if username else "",
                                     "new_followers": None, "reach": None, "views": None, "avg_likes": None,
                                     "posts": 0, "reels_watch": None, "reels": 0, "engagement_pct": None}
            try:
                reach = _series(env, token, ig, "reach", since, until)
                out["reach_days"] = [{"day": d, "value": v} for d, v in reach]
                try:
                    tiles["reach"] = _total(env, token, ig, "reach", since, until)
                except MetaError:
                    tiles["reach"] = sum(v for _, v in reach)
            except MetaError as exc:
                fail("reach", exc)
            try:
                tiles["views"] = _total(env, token, ig, "views", since, until)
            except MetaError as exc:
                fail("views", exc)
            try:
                gained = _series(env, token, ig, "follower_count", since, until)
                today = _today().isoformat()
                if followers is not None and gained:
                    days, count = [{"day": today, "value": followers, "measured": True}], followers
                    for d, v in reversed(gained):
                        if d >= today:
                            continue
                        days.append({"day": d, "value": count, "measured": False})
                        count -= v
                    out["followers_days"] = list(reversed(days))
                    tiles["new_followers"] = sum(v for d, v in gained if d < today)
            except MetaError as exc:
                fail("followers", exc)        # Meta gives it only to accounts of 100 followers and more
            try:
                media = _pages(env, token, f"{ig}/media", MAX_MEDIA, limit=100,
                               fields="id,caption,media_type,media_product_type,timestamp,like_count,comments_count,"
                                      "permalink,is_shared_to_feed")
            except MetaError as exc:
                fail("posts", exc)
                media = []
            if "posts" not in failed:
                recent = [m for m in media if (_when(m.get("timestamp")) or now) > now - timedelta(days=DAYS)]
                if recent:
                    tiles["avg_likes"] = round(mean(int(m.get("like_count") or 0) for m in recent))
                    tiles["posts"] = len(recent)
                    if followers:
                        both = mean(int(m.get("like_count") or 0) + int(m.get("comments_count") or 0) for m in recent)
                        tiles["engagement_pct"] = round(both / followers * 100, 1)
                shown = recent[:8] or media[:5]
                out["posts"] = [{"date": _iso(_when(m.get("timestamp")) or now), "caption": _short(m.get("caption")),
                                 "link": m.get("permalink") or None, "value": int(m.get("like_count") or 0),
                                 "feed": _in_feed(m)} for m in shown]
                reels_of = [m for m in media if m.get("media_product_type") == "REELS"]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    reels = list(pool.map(lambda m: _reel(env, token, m, now), reels_of))
                out["reels"] = reels                                  # every reel, newest first
            reels = out.get("reels") or []
            watched = [r["value"] for r in reels if r.get("measured")]
            tiles["reels"] = len(watched)
            tiles["reels_watch"] = round(mean(watched), 1) if watched else None
            views = [r["views"] for r in reels if r.get("views") is not None]
            if views:
                tiles["video_views"], tiles["videos"] = sum(views), len(views)
            out["tiles"] = tiles
            out["months"] = _months(out.get("followers_days") or [], out.get("reach_days") or [])
            try:
                out["audience"] = _audience(env, token, ig)
            except MetaError as exc:
                fail("audience", exc)         # also only for 100 followers and more
            out["competition"] = _competition(env, token, ig, username, followers, listed(b.get("competitors")))

    if not missing["ads"]:
        before_ads = before.get("ads") if isinstance(before.get("ads"), dict) else None
        try:
            out["ads"] = _ads(env, b)
        except MetaError as exc:
            fail("ads", exc)
            kept = dict(before_ads or {"brand": None})
            last = (before_ads or {}).get("sync") or {}
            kept["sync"] = {"source": "meta-ads", "last_run_at": _iso(now), "last_ok_at": last.get("last_ok_at"),
                            "ok": False, "error": str(exc)[:200]}
            out["ads"] = kept

    ok = "instagram" not in failed and (not missing["instagram"] or not missing["ads"])
    last_ok = _iso(now) if ok else ((before.get("sync") or {}).get("last_ok_at"))
    rivals = len((out.get("competition") or {}).get("accounts") or [])
    out["sync"] = {"source": "instagram", "last_run_at": _iso(now), "last_ok_at": last_ok, "ok": ok,
                   "error": "; ".join(errors) or None,
                   "counts": {"brands": 1, "read": 1 if ok else 0, "posts": len(media), "threads": 0,
                              "rivals": max(0, rivals - 1), "failed": failed}}
    return out


def _months(followers: List[Dict[str, Any]], reach: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: Dict[str, Dict[str, Any]] = {}
    for p in reach:
        m = rows.setdefault(p["day"][:7], {"month": p["day"][:7], "days": 0, "followers": None, "reach": 0})
        m["days"] += 1
        m["reach"] += int(p["value"])
    for p in followers:                                  # the month's last day known
        m = rows.get(p["day"][:7])
        if m is not None:
            m["followers"] = p["value"]
    return sorted(rows.values(), key=lambda m: m["month"], reverse=True)


def _audience(env, token, ig) -> Optional[Dict[str, Any]]:
    out: Dict[str, Any] = {"unit": "%"}
    for part in ("age", "gender", "city"):
        got = _get(env, token, f"{ig}/insights", metric="follower_demographics", period="lifetime",
                   metric_type="total_value", breakdown=part)
        results = ((((got.get("data") or [{}])[0].get("total_value") or {}).get("breakdowns") or [{}])[0]
                   .get("results") or [])
        counts: Dict[str, int] = {}
        for r in results:
            name = str((r.get("dimension_values") or [""])[0])
            if part == "city":
                name = name.split(",")[0].strip()
            counts[name] = counts.get(name, 0) + int(r.get("value") or 0)
        total = sum(counts.values())
        if not total:
            continue
        rows = [[k, round(v * 100 / total)] for k, v in counts.items()]
        if part == "age":
            rows.sort(key=lambda r: AGES.index(r[0]) if r[0] in AGES else 99)
        else:
            rows.sort(key=lambda r: r[1], reverse=True)
        out[part] = rows[:6] if part == "city" else rows
    return out if len(out) > 1 else None


def _competition(env, token, ig, username, followers, rivals: List[str]) -> Dict[str, Any]:
    """The competitors' followers (what they post is compared by the agent team: compare.py), through Instagram business discovery (it needs a
    Facebook token: an Instagram-login one cannot)."""
    out: Dict[str, Any] = {"listed": bool(rivals), "accounts": [], "failed": []}
    if not rivals:
        return out
    if token.startswith("IG"):
        out["failed"] = [{"username": r, "error": "business discovery needs a Facebook (system user) token"}
                         for r in rivals[:MAX_RIVALS]]
        return out
    out["accounts"].append({"username": username, "followers": followers, "ours": True})
    for r in rivals[:MAX_RIVALS]:
        try:
            got = _get(env, token, ig, fields=f"business_discovery.username({r}){{username,followers_count}}")
            d = got.get("business_discovery") or {}
            out["accounts"].append({"username": str(d.get("username") or r), "followers": d.get("followers_count"),
                                    "ours": False})
        except MetaError as exc:
            out["failed"].append({"username": r, "error": str(exc)[:160]})
    out["accounts"].sort(key=lambda a: a["followers"] or 0, reverse=True)
    if len(out["accounts"]) < 2:
        out["accounts"] = []
    return out


# ------------------------------------------------------------------ the ad account

def _actions(row: Mapping[str, Any]) -> Dict[str, float]:
    return {str(a.get("action_type")): float(a.get("value") or 0) for a in row.get("actions") or []}


def _leads(acts: Mapping[str, float]) -> int:
    for name in LEADS:
        if name in acts:
            return int(acts[name])
    return 0


def _sums(row: Mapping[str, Any]) -> Dict[str, Any]:
    acts = _actions(row)
    spend = round(float(row.get("spend") or 0), 2)
    leads, convs = _leads(acts), int(acts.get(CONVERSATIONS, 0))
    people = leads + convs                                # who came from the ads; `reach` only saw them
    shown, clicks = int(float(row.get("impressions") or 0)), int(acts.get(LINK_CLICKS, 0))
    return {"spend": spend, "impressions": shown, "reach": int(float(row.get("reach") or 0)),
            "clicks": clicks, "leads": leads, "conversations": convs,
            "video_views": int(acts.get("video_view", 0)), "people": people,
            "post_engagement": int(acts.get("post_engagement", 0)),
            "cost_per_lead": round(spend / leads, 2) if leads else None,
            "cost_per_conversation": round(spend / convs, 2) if convs else None,
            "cost_per_person": round(spend / people, 2) if people else None,
            "ctr_pct": round(clicks / shown * 100, 2) if shown else None}


def _warnings(c: Mapping[str, Any], s: Mapping[str, Any], freq: Optional[float], typical: Optional[float],
              cost: Optional[float]) -> List[str]:
    """What to look at in a campaign, as codes the page words ("code" or "code:value")."""
    out = []
    active = c.get("effective_status") == "ACTIVE"
    if active and not s["impressions"]:
        out.append("idle")                                # switched on, shown to no one in 30 days
    if s["spend"] and cost is None:
        out.append("no_results")                          # spent, nothing of what it is for came
    if freq and freq >= HIGH_FREQUENCY:
        out.append(f"frequency:{freq:.1f}")               # the same people again and again
    if cost and typical and cost > typical * 2:
        out.append("pricey")                              # a result costs over twice the account's usual
    ends = _when(c.get("stop_time"))
    if active and ends and ends - timezone.now() < timedelta(days=3):
        out.append(f"ends:{ends.date().isoformat()}")
    return out


ENDED = "COMPLETED"       # switched on in Meta, but nothing of it is shown any more: its ad sets' days are over


def _delivering(env: Mapping[str, str], token: str, act: str) -> Optional[set]:
    """The campaigns that are really shown now: with an ad switched on in an ad set that is on and whose days are not
    over. Meta's own word for a campaign (effective_status ACTIVE) only says its switch is on — one whose ad sets all
    ended weeks ago still carries it. None when Meta did not say (then its word is shown as before)."""
    now = timezone.now()
    try:
        sets = _pages(env, token, f"{act}/adsets", 1000, limit=200, fields="id,campaign_id,end_time",
                      effective_status='["ACTIVE"]')
        ads = _pages(env, token, f"{act}/ads", 2000, limit=200, fields="id,campaign_id,adset_id",
                     effective_status='["ACTIVE"]')
    except MetaError as exc:
        logger.warning("Ko'rsatilayotgan kampaniyalar aniqlanmadi: %s", exc)
        return None
    open_sets = {str(x.get("id")) for x in sets if not ((_when(x.get("end_time")) or now + timedelta(days=1)) <= now)}
    return {str(a.get("campaign_id")) for a in ads if str(a.get("adset_id")) in open_sets}


def _state(c: Mapping[str, Any], live: Optional[set]) -> str:
    """A campaign's state as the page shows it: Meta's, except that one switched on but no longer shown is ENDED."""
    said = str(c.get("effective_status") or c.get("status") or "")
    if said != "ACTIVE" or live is None:
        return said
    stop = _when(c.get("stop_time"))
    return "ACTIVE" if str(c.get("id")) in live and not (stop and stop <= timezone.now()) else ENDED


def _ads(env: Mapping[str, str], b: Mapping[str, str], since: Optional[date] = None,
         until: Optional[date] = None) -> Dict[str, Any]:
    """The ad account between two days (both counted; the 30 days up to yesterday when not said), with the same number
    of days just before them to compare with."""
    token = _token(env, b, "ads_token")
    act = b["ad_account_id"] if b["ad_account_id"].startswith("act_") else f"act_{b['ad_account_id']}"
    today = _today()
    if since is None or until is None:
        since, until = today - timedelta(days=DAYS), today - timedelta(days=1)
    length = (until - since).days + 1
    span = {"since": since.isoformat(), "until": until.isoformat()}
    earlier = {"since": (since - timedelta(days=length)).isoformat(), "until": (since - timedelta(days=1)).isoformat()}
    fields = "spend,impressions,reach,actions"
    account = _get(env, token, act, fields="currency,name")
    totals_rows = _get(env, token, f"{act}/insights", fields=fields, time_range=span).get("data") or []
    totals = _sums(totals_rows[0] if totals_rows else {})
    prev_rows = _get(env, token, f"{act}/insights", fields=fields, time_range=earlier).get("data") or []
    previous = _sums(prev_rows[0]) if prev_rows else None
    by_day: Dict[str, Dict[str, Any]] = {}
    for r in _pages(env, token, f"{act}/insights", 100, fields="spend,actions", time_range=span,
                    time_increment=1, limit=50):
        acts = _actions(r)
        day = str(r.get("date_start") or "")
        by_day[day] = {"day": day, "spend": round(float(r.get("spend") or 0), 2), "leads": _leads(acts),
                       "conversations": int(acts.get(CONVERSATIONS, 0)), "clicks": int(acts.get(LINK_CLICKS, 0))}
    # Meta leaves out the days no ad ran: they are zeros, or one day of ads could not be drawn
    dates = [(since + timedelta(days=n)).isoformat() for n in range(length)] if by_day else []
    days = [by_day.get(d) or {"day": d, "spend": 0, "leads": 0, "conversations": 0, "clicks": 0} for d in dates]
    camps = {str(c.get("id")): c for c in _pages(
        env, token, f"{act}/campaigns", 500, limit=100,
        fields="id,name,status,effective_status,objective,daily_budget,lifetime_budget,stop_time")}
    spent = {str(r.get("campaign_id")): r for r in _pages(
        env, token, f"{act}/insights", 500, level="campaign", time_range=span, limit=100,
        fields="campaign_id,campaign_name,spend,impressions,reach,frequency,actions")}
    live = _delivering(env, token, act)
    states = {i: _state(c, live) for i, c in camps.items()}
    # every campaign that spent in the 30 days, and every one really shown now even when it did not
    ids = list(spent) + [i for i in camps if states[i] == "ACTIVE" and i not in spent]
    worked = []
    for i in ids:
        c, r = camps.get(i, {}), spent.get(i, {})
        s = _sums(r)
        kind = RESULT.get(str(c.get("objective") or ""), "link_click")
        results = {"lead": s["leads"], "conversations": s["conversations"], "reach": s["reach"],
                   "post_engagement": s["post_engagement"]}.get(kind, s["clicks"])
        cost = round(s["spend"] / results, 2) if results else None
        worked.append((i, c, r, s, kind, results, cost))
    costs = [w[6] for w in worked if w[6]]
    typical = sorted(costs)[len(costs) // 2] if len(costs) >= 2 else None
    rows = []
    read_at = _iso(timezone.now())
    for i, c, r, s, kind, results, cost in worked:
        budget = c.get("daily_budget")
        stop = _when(c.get("stop_time"))
        freq = float(r.get("frequency") or 0) or None
        rows.append({"id": i, "name": str(r.get("campaign_name") or c.get("name") or ""),
                     "status": states.get(i) or str(c.get("effective_status") or c.get("status") or ""),
                     "goal": str(c.get("objective") or ""), "result_type": kind,
                     "daily_budget": round(int(budget) / 100, 2) if budget else None,
                     "ends": stop.date().isoformat() if stop else None, "spend": s["spend"], "results": results,
                     "cost_per_result": cost, "leads": s["leads"], "conversations": s["conversations"],
                     "cost_per_lead": s["cost_per_lead"], "cost_per_conversation": s["cost_per_conversation"],
                     "clicks": s["clicks"], "ctr_pct": s["ctr_pct"], "frequency": round(freq, 2) if freq else None,
                     "video_views": s["video_views"],
                     "warnings": _warnings({**c, "effective_status": states.get(i)}, s, freq, typical, cost),
                     "read_at": read_at})
    rows.sort(key=lambda r: (r["status"] != "ACTIVE", -r["spend"]))
    totals["active"] = sum(1 for i in camps if states[i] == "ACTIVE")
    return {"sync": {"source": "meta-ads", "last_run_at": read_at, "last_ok_at": read_at, "ok": True, "error": None},
            "brand": b.get("name") or "", "own": True, "currency": str(account.get("currency") or ""),
            "totals": totals, "previous": previous, "days": days, "campaigns": rows,
            "since": span["since"], "until": span["until"]}


# ------------------------------------------------------------------ a span of days chosen on the page

MAX_SPAN = 366                           # days in one span
IG_WINDOW = 30 * 86400                   # Meta gives an account's insights 30 days at a time (30 whole days pass)
PERIOD_KEEP = timedelta(minutes=10)      # a span read this long ago is given again without asking Meta
_periods: Dict[Tuple[str, str, str, str], Tuple[datetime, Dict[str, Any]]] = {}


class SpanError(ValueError):
    """The days asked for cannot be read: its text is the code the page words."""


def span_of(since: str, until: str) -> Tuple[date, date]:
    """The two days of a span as the page sent them (YYYY-MM-DD), checked."""
    try:
        a, b = date.fromisoformat(str(since)), date.fromisoformat(str(until))
    except ValueError:
        raise SpanError("dates") from None
    if a > b:
        raise SpanError("order")
    if b > _today():
        raise SpanError("future")
    if (b - a).days + 1 > MAX_SPAN:
        raise SpanError("long")
    return a, b


def _seconds(a: date, b: date) -> Tuple[int, int]:
    """The days a..b (both counted, the site's time zone) as Unix seconds, never past now."""
    zone = timezone.get_current_timezone()
    start = datetime.combine(a, datetime.min.time(), zone)
    end = datetime.combine(b + timedelta(days=1), datetime.min.time(), zone)
    return int(start.timestamp()), min(int(end.timestamp()), int(time.time()))


def _windows(since: int, until: int) -> List[Tuple[int, int]]:
    out, at = [], since
    while at < until:
        out.append((at, min(at + IG_WINDOW, until)))
        at += IG_WINDOW
    return out


def _ig_span(env, token, ig, a: date, b: date, followers: Optional[int], days: bool) -> Dict[str, Any]:
    """The account's own numbers between two days: reach, views, the posts published and their likes. Reach over more
    than 30 days is the sum of its 30-day parts (a person seen in two parts is counted twice): `reach_approx`."""
    since, until = _seconds(a, b)
    parts = _windows(since, until)
    out: Dict[str, Any] = {"reach": None, "views": None, "posts": 0, "avg_likes": None, "engagement_pct": None,
                           "new_followers": None, "reach_approx": len(parts) > 1, "errors": []}
    if not parts:
        return out
    try:
        out["reach"] = sum(_total(env, token, ig, "reach", s, u) or 0 for s, u in parts)
    except MetaError as exc:
        out["errors"].append(f"reach: {str(exc)[:160]}")
    try:
        out["views"] = sum(_total(env, token, ig, "views", s, u) or 0 for s, u in parts)
    except MetaError as exc:
        out["errors"].append(f"views: {str(exc)[:160]}")
    try:
        media = _pages(env, token, f"{ig}/media", MAX_MEDIA, limit=100, since=since, until=until,
                       fields="id,timestamp,like_count,comments_count")
        inside = [m for m in media for t in [_when(m.get("timestamp"))] if t and since <= t.timestamp() < until]
        out["posts"] = len(inside)
        if inside:
            out["avg_likes"] = round(mean(int(m.get("like_count") or 0) for m in inside))
            if followers:
                both = mean(int(m.get("like_count") or 0) + int(m.get("comments_count") or 0) for m in inside)
                out["engagement_pct"] = round(both / followers * 100, 1)
    except MetaError as exc:
        out["errors"].append(f"posts: {str(exc)[:160]}")
    if not days:
        return out
    try:
        series: Dict[str, int] = {}
        for s, u in parts:
            series.update(dict(_series(env, token, ig, "reach", s, u)))
        out["reach_days"] = [{"day": d, "value": v} for d, v in sorted(series.items())
                             if a.isoformat() <= d <= b.isoformat()]
    except MetaError as exc:
        out["errors"].append(f"reach days: {str(exc)[:160]}")
    if since >= int(time.time()) - DAYS * 86400:          # Meta keeps the followers gained each day for 30 days only
        try:
            gained = _series(env, token, ig, "follower_count", since, until)
            out["new_followers"] = sum(v for d, v in gained if a.isoformat() <= d <= b.isoformat())
        except MetaError as exc:
            out["errors"].append(f"followers: {str(exc)[:160]}")
    return out


def period(env: Mapping[str, str], name: str, since: date, until: date) -> Dict[str, Any]:
    """The brand between two days chosen on the page, read from Meta now (kept ten minutes), and the same number of
    days just before them: the account's reach, views and posts, and the ad account's every number and campaign.
    Today's followers, the audience and the reels' own numbers are not of a span: the page keeps them as they are."""
    key, b, _names = _brand(env, name)
    length = (until - since).days + 1
    before = (since - timedelta(days=length), since - timedelta(days=1))
    out: Dict[str, Any] = {"brand": (b.get("name") or key) if key else None, "since": since.isoformat(),
                           "until": until.isoformat(), "days": length,
                           "previous": {"since": before[0].isoformat(), "until": before[1].isoformat()},
                           "tiles": None, "before": None, "reach_days": [], "ads": None, "sales": None, "errors": []}
    if key is None:
        return out
    held = (key, out["since"], out["until"], _fingerprint(env, b))
    now = timezone.now()
    kept = _periods.get(held)
    if kept and now - kept[0] < PERIOD_KEEP:
        return kept[1]
    missing = _missing(env, b)
    snap = _kept(AnalyticsSnapshot.objects.filter(key=key).first()) or {}
    followers = (snap.get("tiles") or {}).get("followers")

    def instagram() -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
        if missing["instagram"]:
            return None
        ig, token = b["ig_user_id"], _token(env, b, "ig_token")
        return (_ig_span(env, token, ig, since, until, followers, True),
                _ig_span(env, token, ig, before[0], before[1], followers, False))

    def ads() -> Optional[Dict[str, Any]]:
        if missing["ads"]:
            return None
        try:
            return _ads(env, b, since, until)
        except MetaError as exc:
            out["errors"].append(f"ads: {str(exc)[:160]}")
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        ig_job, ads_job = pool.submit(instagram), pool.submit(ads)
        both, out["ads"] = ig_job.result(), ads_job.result()
    if both:
        mine, earlier = both
        out["errors"] += mine.pop("errors")
        earlier.pop("errors")
        out["reach_days"] = mine.pop("reach_days", [])
        out["tiles"], out["before"] = mine, earlier
    if out["ads"] is not None:              # what the ads brought in money: the operations centre's own rentals
        out["sales"] = sales.block(since, until, before, out["ads"])
    out["read_at"] = _iso(now)
    for old in [k for k, (at, _) in _periods.items() if now - at >= PERIOD_KEEP]:
        _periods.pop(old, None)
    if not out["errors"]:
        _periods[held] = (now, out)
    return out
