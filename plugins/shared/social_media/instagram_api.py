"""The team's own Instagram account through the official Instagram API (Instagram Login) — free and complete:
account totals by period (split by follower / non-follower and by Reels / post / story), the audience, every post's
insights (Reels watch time and skip rate), live stories and comments. Other accounts (competitors) are not reachable
through this API — they stay on Apify (instagram.py).

Two ways in, both in the main data/.env (every profile falls back to it). Instagram Login: INSTAGRAM_ACCESS_TOKEN,
INSTAGRAM_APP_SECRET (graph.instagram.com, "me"). Facebook Login — the account linked to the client's Facebook page,
the same System User token the ads use: META_ADS_ACCESS_TOKEN, META_APP_SECRET, META_IG_ACCOUNT_ID (else found through
META_PAGE_ID) (graph.facebook.com, the account id); used when there is no INSTAGRAM_ACCESS_TOKEN. Also
optional INSTAGRAM_USERNAME (the account the team expects, a username or a profile link — a mismatch with the token is
reported), COMPANY_NAME and TIMEZONE (posting times and online hours; default Asia/Tashkent). The connected account is whatever the token belongs to; nothing about it is fixed in code or prompts.
The Instagram Login token (60 days) is refreshed weekly and kept in STATE_FILE; keep_token_fresh() runs that in the
gateway, so the token never expires while the server runs. The token and the secret never appear in a result."""

import hashlib
import hmac
import json
import logging
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..common.apify import clip as _clip, fail as _fail
from ..common.env import env, team_env

logger = logging.getLogger(__name__)

GRAPH = "https://graph.instagram.com/v25.0/"
FB_GRAPH = "https://graph.facebook.com/v25.0/"        # Facebook Login: the Instagram account behind the client's page
REFRESH_URL = "https://graph.instagram.com/refresh_access_token"
TEAM_ENV = Path(os.environ.get("MARKETOLOG_TEAM_ENV", "/opt/data/.env"))
STATE_FILE = Path(os.environ.get("INSTAGRAM_STATE_FILE", "/opt/data/cache/instagram/token.json"))
REFRESH_EVERY = 7 * 86400
RETRY_AFTER = 86400                  # Meta refreshes only tokens older than 24 h; a failed try waits a day
WINDOW_DAYS = 30                     # Meta gives account totals for at most 30 days per call
MAX_DAYS = 90
MAX_POSTS = 50
MIN_AUDIENCE = 100                   # demographics, online hours and follows/unfollows start at 100 followers
DEFAULT_TZ = "Asia/Tashkent"

ACCOUNT_METRICS = ("reach,views,accounts_engaged,total_interactions,likes,comments,shares,saves,replies,"
                   "profile_views,profile_links_taps,website_clicks")
POST_METRICS = {
    "REELS": ("reach,views,likes,comments,shares,saved,total_interactions,ig_reels_avg_watch_time,"
              "ig_reels_video_view_total_time,reels_skip_rate"),
    "FEED": "reach,views,likes,comments,shares,saved,total_interactions,follows,profile_visits,profile_activity",
    "STORY": "reach,views,replies,shares,total_interactions,follows,profile_visits,navigation",
}
BASIC_METRICS = {"STORY": "reach,views,replies,shares"}
BASIC_FEED = "reach,views,likes,comments,shares,saved,total_interactions"
MEDIA_FIELDS = "id,caption,media_type,media_product_type,timestamp,permalink,shortcode,like_count,comments_count"
SPLITS = {"REEL": "reels", "POST": "posts", "STORY": "stories", "AD": "ads",
          "FOLLOWER": "followers", "NON_FOLLOWER": "non_followers", "UNKNOWN": "unknown"}

_lock = threading.Lock()
_refresher = False


class NotConnected(RuntimeError):
    pass


class ApiError(RuntimeError):
    def __init__(self, status: int, code, message: str):
        super().__init__(message)
        self.status, self.code = status, code


# --- keys and token ----------------------------------------------------------

def _key(name: str) -> str:
    """The agent profile's .env value, else the team's main data/.env — the keys are kept in one place."""
    value = env(name)
    if value:
        return value
    try:
        for line in TEAM_ENV.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip().removeprefix("export ").strip() == name:
                return v.strip().strip("'\"")
    except OSError:
        pass
    return ""


def _local():
    """The client's time zone (TIMEZONE in data/.env, e.g. Asia/Tashkent, Asia/Almaty, Europe/Moscow)."""
    name = _key("TIMEZONE") or DEFAULT_TZ
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return timezone(timedelta(hours=5), DEFAULT_TZ)


def _tz_name(tz) -> str:
    return getattr(tz, "key", None) or str(tz)


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_name(f"{STATE_FILE.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, STATE_FILE)
    except OSError as exc:
        logger.warning("instagram token state not saved: %s", exc)


def _state() -> dict:
    """The token to use: the refreshed one, or a fresh start when data/.env got a new token."""
    base = _key("INSTAGRAM_ACCESS_TOKEN")
    if not base:
        raise NotConnected(
            "Instagram API is not connected (no INSTAGRAM_ACCESS_TOKEN in data/.env). Tell the client in one line "
            "(\"Instagram API ulanmagan\") that reach, saves, shares, watch time and audience need the connection; "
            "public likes, comments and plays of the account are still available through instagram_posts / "
            "instagram_reels (Apify, paid).")
    state = _load_state()
    if state.get("source") != _fingerprint(base):
        state = {"source": _fingerprint(base), "token": base}
    return state


def refresh_if_due() -> bool:
    """Extend the long-lived token (another 60 days) once a week; True when it was refreshed."""
    with _lock:
        try:
            state = _state()
        except NotConnected:
            return False
        now = time.time()
        if now - state.get("refreshed", 0) < REFRESH_EVERY or now - state.get("tried", 0) < RETRY_AFTER:
            return False
        state["tried"] = now
        try:
            data = _request(REFRESH_URL, {"grant_type": "ig_refresh_token"}, state["token"], proof=False)
            state.update(token=data["access_token"], refreshed=now, expires=now + int(data.get("expires_in") or 0))
            ok = True
        except (ApiError, KeyError) as exc:
            logger.info("instagram token not refreshed yet: %s", exc)
            ok = False
        _save_state(state)
        return ok


def keep_token_fresh() -> None:
    """Gateway only: a background thread that refreshes the token, so it never runs out while nobody uses it."""
    global _refresher
    if _refresher or "gateway" not in sys.argv[1:3] or os.environ.get("HERMES_KANBAN_TASK"):
        return
    _refresher = True

    def loop():
        while True:
            try:
                if refresh_if_due():
                    logger.info("instagram token refreshed")
            except Exception as exc:          # never let the thread die
                logger.warning("instagram token refresh failed: %s", exc)
            time.sleep(6 * 3600)

    threading.Thread(target=loop, name="instagram-token", daemon=True).start()


# --- HTTP ----------------------------------------------------------------------

def _request(path: str, params: dict, token: str, proof: bool = True, graph: str = GRAPH,
             secret_key: str = "INSTAGRAM_APP_SECRET") -> dict:
    params = dict(params, access_token=token)
    secret = _key(secret_key)
    if proof and secret:
        params["appsecret_proof"] = hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()
    url = (path if path.startswith("https://") else graph + path) + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=40) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode("utf-8", "replace")).get("error") or {}
        except ValueError:
            err = {}
        message = str(err.get("message") or f"HTTP {exc.code}").replace(token, "<token>")
        raise ApiError(exc.code, err.get("code"), message) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ApiError(0, None, f"network error: {getattr(exc, 'reason', exc)}") from None


class _Client:
    """One tool call: one token for all the parallel requests. `me` is the account's path: "me" (Instagram Login) or
    the account id (Facebook Login)."""

    def __init__(self):
        self.base = _key("INSTAGRAM_ACCESS_TOKEN")
        meta = _key("META_ADS_ACCESS_TOKEN")
        if self.base or not meta:
            self.state, self.me, self.graph, self.secret_key = _state(), "me", GRAPH, "INSTAGRAM_APP_SECRET"
            self.profile = "user_id,username,name,account_type,"
            return
        self.state, self.graph, self.secret_key = {"source": _fingerprint(meta), "token": meta}, FB_GRAPH, "META_APP_SECRET"
        self.profile = "id,username,name,"
        self.me = _key("META_IG_ACCOUNT_ID")
        if not self.me:
            page = _key("META_PAGE_ID")
            if not page:
                raise NotConnected("Instagram goes through the Facebook page, but data/.env has neither "
                                   "META_IG_ACCOUNT_ID nor META_PAGE_ID — tell the client in one line.")
            linked = self._get(page, fields="instagram_business_account").get("instagram_business_account") or {}
            if not linked.get("id"):
                raise NotConnected("The Facebook page META_PAGE_ID has no linked Instagram business account — the "
                                   "client links it in the page settings (Linked accounts → Instagram).")
            self.me = linked["id"]

    def _get(self, path: str, **params) -> dict:
        return _request(path, params, self.state["token"], graph=self.graph, secret_key=self.secret_key)

    def get(self, path: str, **params) -> dict:
        try:
            return self._get(path, **params)
        except ApiError as exc:
            if exc.code == 190 and self.me == "me" and self.state["token"] != self.base:   # a refreshed token died — the .env one
                with _lock:
                    self.state = {"source": _fingerprint(self.base), "token": self.base}
                    _save_state(self.state)
                return _request(path, params, self.base)
            raise


def _explain(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    if code == 190:
        if not _key("INSTAGRAM_ACCESS_TOKEN"):
            return ("The Meta token (META_ADS_ACCESS_TOKEN — Instagram goes through the Facebook page) is invalid or "
                    "expired. The client generates a new System User token in Business Settings and puts it in data/.env.")
        return ("The Instagram token is invalid or expired. The client must create a new one in the Meta app "
                "(Instagram API → Generate access token) and put it in data/.env as INSTAGRAM_ACCESS_TOKEN.")
    if code in (4, 17, 32, 613):
        return "Instagram API rate limit reached — try again in about an hour."
    if code in (10, 200) or (code and 200 <= code < 300):
        return (f"The token lacks a permission ({exc}). Needed: instagram_business_basic, "
                "instagram_business_manage_insights (comments: instagram_business_manage_comments); through the "
                "Facebook page: instagram_basic, instagram_manage_insights, instagram_manage_comments, "
                "pages_read_engagement.")
    return f"Instagram API: {exc}"


# --- data ----------------------------------------------------------------------

def _value(item: dict):
    total = item.get("total_value") or {}
    if "value" in total:
        return total["value"]
    values = item.get("values") or []
    return values[0].get("value") if values else None


def _split(item: dict, rename: bool = True) -> dict:
    """{'reels': n, 'stories': n, ...} from a total_value breakdown (rename=False keeps Meta's names: cities…)."""
    out = {}
    for bd in (item.get("total_value") or {}).get("breakdowns") or []:
        for r in bd.get("results") or []:
            key = str((r.get("dimension_values") or ["?"])[0])
            out[SPLITS.get(key, key.lower()) if rename else key] = r.get("value")
    return out


def _pct(part, whole, digits: int = 1):
    return round(part / whole * 100, digits) if isinstance(part, (int, float)) and whole else None


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def _windows(days: int) -> list:
    """(since, until) pairs of up to 30 days, newest first."""
    out, end = [], int(time.time())
    while days > 0:
        span = min(days, WINDOW_DAYS)
        out.append((end - span * 86400, end))
        end -= span * 86400
        days -= span
    return out


CONFLICTING = ("reach", "views", "accounts_engaged", "reach_by_format", "views_by_format", "reach_by_audience",
               "views_by_audience", "non_follower_reach_pct", "engaged_pct_of_reach", "paid_reach_pct",
               "paid_views_pct", "organic_reach")


def _paid(row: dict) -> None:
    """How much of a period came from ads: Instagram counts ads as a format of their own, whoever ran them (another ad
    account or the Boost button too). Without it an agent reads bought reach as the account's own growth."""
    for split, key in (("reach_by_format", "paid_reach_pct"), ("views_by_format", "paid_views_pct")):
        parts = {k: v for k, v in (row.get(split) or {}).items() if isinstance(v, (int, float))}
        if parts.get("ads") and sum(parts.values()):
            row[key] = _pct(parts["ads"], sum(parts.values()))
            if split == "reach_by_format":
                row["organic_reach"] = int(sum(v for k, v in parts.items() if k != "ads"))


def _conflict(row: dict) -> bool:
    """Whether a period's totals cannot all be right: Meta sometimes counts reach without some of the views' sources."""
    reach, engaged = row.get("reach"), row.get("accounts_engaged")
    if isinstance(reach, int) and isinstance(engaged, int) and engaged > reach:
        return True
    counted = row.get("reach_by_format") or {}
    return bool(counted) and any(isinstance(views, int) and views >= 1000 and not counted.get(name)
                                 for name, views in (row.get("views_by_format") or {}).items())


def _drop_conflicting(row: dict) -> dict:
    """Such totals are left out, not only marked: an agent quotes whatever number it is given."""
    if _conflict(row):
        for key in CONFLICTING:
            row.pop(key, None)
        row["data_conflict"] = ("Instagram's own totals for this period (reach, views, engaged accounts) contradict each "
                                "other, so they are left out. Rest the answer on followers and the posts' own numbers and "
                                "write nothing about this gap; only if the client asks for exactly these totals, say in "
                                "one plain sentence that Instagram gives no reliable figure for the period. Never "
                                "estimate them or take them from an older note.")
    return row


def _period(api: _Client, since: int, until: int, big: bool) -> dict:
    row = {"from": _day(since), "to": _day(until)}
    common = dict(period="day", metric_type="total_value", since=since, until=until)
    try:
        for item in api.get(f"{api.me}/insights", metric=ACCOUNT_METRICS, **common).get("data", []):
            row[item["name"]] = _value(item)
    except ApiError as exc:
        row["error"] = _explain(exc)
        return row
    asks = [("views", "media_product_type", "views_by_format"), ("reach", "media_product_type", "reach_by_format"),
            ("views", "follow_type", "views_by_audience"), ("reach", "follow_type", "reach_by_audience")]
    if big:
        asks.append(("follows_and_unfollows", "follow_type", "follows"))
    for metric, breakdown, key in asks:
        try:
            data = api.get(f"{api.me}/insights", metric=metric, breakdown=breakdown, **common).get("data") or []
        except ApiError:
            continue
        if data and _split(data[0]):
            row[key] = _split(data[0])
    follows = row.pop("follows", None)
    if follows:
        row["new_followers"], row["unfollows"] = follows.get("followers"), follows.get("non_followers")
    audience = row.get("reach_by_audience") or {}
    reach = sum(v for v in audience.values() if isinstance(v, (int, float)))
    row["non_follower_reach_pct"] = _pct(audience.get("non_followers"), reach)
    row["engaged_pct_of_reach"] = _pct(row.get("accounts_engaged"), row.get("reach"))
    _paid(row)
    return _drop_conflicting({k: v for k, v in row.items() if v is not None})


def _demographics(api: _Client, metric: str, breakdown: str, top: int) -> list:
    for extra in ({}, {"timeframe": "this_month"}):
        try:
            data = api.get(f"{api.me}/insights", metric=metric, period="lifetime", metric_type="total_value",
                           breakdown=breakdown, **extra).get("data") or []
        except ApiError:
            continue
        results = sorted(_split(data[0], rename=False).items(), key=lambda r: -(r[1] or 0)) if data else []
        if results:
            total = sum(v or 0 for _, v in results) or 1
            return [{"name": n, "pct": round((v or 0) / total * 100, 1)} for n, v in results[:top]]
    return []


HOME_TOP = 8                         # cities given to the agent; the home city's share is counted over all of them


def _home_city(cities: list) -> dict:
    """Where the followers are against where the client works (CLIENT_CITY in data/.env, as Instagram spells it):
    the share in that city and in its region, and the biggest city — computed, so that it cannot be passed over."""
    home = _key("CLIENT_CITY").strip()
    if not home or not cities:
        return {}
    want = home.lower()
    in_city = sum(c["pct"] for c in cities if c["name"].lower().split(",")[0].strip() == want)
    around = sum(c["pct"] for c in cities if want in c["name"].lower())
    top = cities[0]
    out = {"city": home, "followers_pct_in_city": round(in_city, 1),
           "followers_pct_in_city_and_region": round(around, 1),
           "largest_city": f"{top['name']} — {top['pct']}%",
           "elsewhere_pct": round(100 - around, 1)}
    out["finding"] = (f"REQUIRED in the audience part: {out['elsewhere_pct']}% of the followers Instagram places "
                      f"are outside {home} and its region ({out['followers_pct_in_city_and_region']}% are in it), "
                      f"while the client works — and aims its ads — in {home}. Say these two numbers and "
                      f"what follows: followers elsewhere can still be customers if they come to {home} or are "
                      "served there (ask the client once); otherwise content and ads aimed at the home city reach "
                      "a small part of the audience.")
    return out


def _online_hours(api: _Client) -> dict:
    """Hours when followers are online. Meta's day ends at 07:00 UTC (Pacific midnight), so its hours are taken as
    Pacific time and shifted to the client's time zone — approximate."""
    try:
        data = api.get(f"{api.me}/insights", metric="online_followers", period="lifetime").get("data") or []
    except ApiError:
        return {}
    totals, days = {}, 0
    for v in (data[0].get("values") if data else []) or []:
        if isinstance(v.get("value"), dict) and v["value"]:
            days += 1
            for hour, n in v["value"].items():
                totals[int(hour)] = totals.get(int(hour), 0) + (n or 0)
    if not totals:
        return {}
    local = _local()
    try:
        from zoneinfo import ZoneInfo
        pacific = datetime.now(ZoneInfo("America/Los_Angeles")).utcoffset()
    except Exception:
        pacific = timedelta(hours=-7)
    shift = int((datetime.now(local).utcoffset() - pacific).total_seconds() // 60)     # minutes

    def clock(h: int) -> str:
        m = (h * 60 + shift) % 1440
        return f"{m // 60:02d}:{m % 60:02d}"

    best = sorted(totals, key=lambda h: -totals[h])[:3]
    return {"best_hours_local": [clock(h) for h in best],
            "avg_online_by_hour_local": {clock(h): round(totals[h] / max(days, 1))
                                         for h in sorted(totals, key=lambda h: clock(h))},
            "note": f"approximate: Instagram's hours are in Pacific time, shifted to {_tz_name(local)}"}


def _kind(media: dict) -> str:
    product, mtype = media.get("media_product_type"), media.get("media_type")
    if product == "REELS":
        return "reel"
    if product == "STORY":
        return "story"
    return {"CAROUSEL_ALBUM": "carousel", "VIDEO": "video"}.get(mtype, "photo")


def _insights(api: _Client, media: dict) -> dict:
    product = media.get("media_product_type") or "FEED"
    tries = [POST_METRICS.get(product, POST_METRICS["FEED"]), BASIC_METRICS.get(product, BASIC_FEED)]
    for i, metrics in enumerate(tries):
        try:
            data = api.get(f"{media['id']}/insights", metric=metrics).get("data") or []
            out = {item["name"]: _value(item) for item in data}
            if product == "STORY":
                try:
                    nav = api.get(f"{media['id']}/insights", metric="navigation",
                                  breakdown="story_navigation_action_type").get("data") or []
                    if nav:
                        out["navigation_split"] = _split(nav[0])
                except ApiError:
                    pass
            return out
        except ApiError as exc:
            if exc.code != 100 or i == len(tries) - 1:
                return {"error": _explain(exc)}
    return {}


def _comments(api: _Client, media_id: str, limit: int, own: str) -> list:
    """Top-level comments; replies come back as their own comments too (without an author), so they are matched
    by id: a reply is not listed twice, and account_replied says whether the account answered the comment."""
    try:
        data = api.get(f"{media_id}/comments", fields="id,text,timestamp,like_count,from,replies{id}",
                       limit=50).get("data") or []
    except ApiError as exc:
        return [{"error": _explain(exc)}]
    reply_ids = {r.get("id") for c in data for r in (c.get("replies") or {}).get("data") or []}
    own_ids = {c.get("id") for c in data if ((c.get("from") or {}).get("username") or "").lower() == own}
    out = []
    for c in data:
        if c.get("id") in reply_ids:
            continue
        item = {"text": _clip(c.get("text"), 300), "date": (c.get("timestamp") or "")[:10], "likes": c.get("like_count")}
        if c.get("id") in own_ids:
            item["by_account"] = True
        replies = [r.get("id") for r in (c.get("replies") or {}).get("data") or []]
        if replies:
            item["replies"] = len(replies)
            item["account_replied"] = any(r in own_ids for r in replies)
        out.append(item)
    return out[:limit]


def _post_row(media: dict, ins: dict, tz) -> dict:
    ts = media.get("timestamp") or ""
    try:
        local = datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).astimezone(tz)
        posted = local.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        posted = ts[:16]
    reach = ins.get("reach")
    saves, shares = ins.get("saved"), ins.get("shares")
    row = {
        "url": media.get("permalink"),
        "kind": _kind(media),
        "posted_local": posted,
        "caption": _clip(media.get("caption"), 300),
        "reach": reach,
        "views": ins.get("views"),
        "likes": ins.get("likes", media.get("like_count")),
        "comments": ins.get("comments", media.get("comments_count")),
        "shares": shares,
        "saves": saves,
        "interactions": ins.get("total_interactions"),
        "replies": ins.get("replies"),
        "follows": ins.get("follows"),
        "profile_visits": ins.get("profile_visits"),
        "navigation": ins.get("navigation_split"),
    }
    if ins.get("ig_reels_avg_watch_time") is not None:
        row["avg_watch_seconds"] = round(ins["ig_reels_avg_watch_time"] / 1000, 1)
    if ins.get("ig_reels_video_view_total_time") is not None:
        row["total_watch_minutes"] = round(ins["ig_reels_video_view_total_time"] / 60000, 1)
    if ins.get("reels_skip_rate") is not None:
        row["skip_rate_pct"] = round(ins["reels_skip_rate"], 1)
    row["engagement_rate_pct"] = _pct(ins.get("total_interactions"), reach)
    if isinstance(saves, int) and isinstance(shares, int):
        row["save_share_rate_pct"] = _pct(saves + shares, reach, 2)
    if isinstance(row["views"], int) and reach:
        row["views_per_viewer"] = round(row["views"] / reach, 2)
    if ins.get("error"):
        row["error"] = ins["error"]
    return {k: v for k, v in row.items() if v not in (None, "", [], {})}


def _summary(rows: list, tz) -> dict:
    def median(key, items=rows):
        vals = [r[key] for r in items if isinstance(r.get(key), (int, float))]
        return round(statistics.median(vals), 1) if vals else None

    out = {"posts": len(rows)}
    for key in ("reach", "views", "engagement_rate_pct", "save_share_rate_pct", "avg_watch_seconds", "skip_rate_pct"):
        out[f"median_{key}"] = median(key)
    kinds = sorted({r["kind"] for r in rows})
    if len(kinds) > 1:
        out["by_kind"] = {k: {"count": sum(r["kind"] == k for r in rows),
                              "median_reach": median("reach", [r for r in rows if r["kind"] == k]),
                              "median_views": median("views", [r for r in rows if r["kind"] == k])} for k in kinds}
    ranked = sorted((r for r in rows if isinstance(r.get("views"), int) and not r.get("duplicate_upload")),
                    key=lambda r: -r["views"])
    if len(ranked) >= 4:                                        # fewer posts: the list itself is the ranking
        out["best_by_views"] = [r["url"] for r in ranked[:min(3, len(ranked) // 2)]]
        out["weakest_by_views"] = [r["url"] for r in ranked[-min(2, len(ranked) // 2):]]
    doubles = [r["url"] for r in rows if r.get("duplicate_upload")]
    if doubles:
        out["duplicate_uploads"] = doubles
    dates = sorted(r["posted_local"][:10] for r in rows if r.get("posted_local"))
    if dates:
        last = datetime.strptime(dates[-1], "%Y-%m-%d").replace(tzinfo=tz)
        out["days_since_last_post"] = (datetime.now(tz) - last).days
        # up to today, not up to the last post: a month of silence must lower the pace, not hide behind it
        span = (datetime.now(tz) - datetime.strptime(dates[0], "%Y-%m-%d").replace(tzinfo=tz)).days
        if len(dates) > 1 and span > 0:
            out["posts_per_week"] = round(len(dates) / span * 7, 1)
        month = (datetime.now(tz) - timedelta(days=30)).strftime("%Y-%m-%d")
        if dates[0] <= month:                                 # the list reaches back a month, so the count is whole
            out["posts_last_30_days"] = sum(d > month for d in dates)
    return {k: v for k, v in out.items() if v is not None}


def _mark_duplicates(rows: list) -> None:
    """The same video uploaded twice (one caption, a day apart at most): the copy with fewer views is marked — it is
    an upload slip, not weak content, and is left out of the weakest posts."""
    seen = {}
    for r in sorted(rows, key=lambda r: -(r.get("views") or 0)):
        key = " ".join((r.get("caption") or "").split()).lower()
        if len(key) < 12 or not r.get("posted_local"):
            continue
        first = seen.setdefault(key, r)
        if first is not r:
            try:
                gap = abs(datetime.strptime(first["posted_local"], "%Y-%m-%d %H:%M")
                          - datetime.strptime(r["posted_local"], "%Y-%m-%d %H:%M"))
            except ValueError:
                continue
            if gap <= timedelta(days=1):
                r["duplicate_upload"] = True


def _username(value) -> str:
    """'@name', 'name' or a profile URL → 'name' (lowercase)."""
    text = str(value or "").strip().split("?")[0].rstrip("/")
    if "instagram.com/" in text:
        text = text.split("instagram.com/", 1)[1].split("/")[0]
    return text.lstrip("@").lower()


def _shortcode(value: str) -> str:
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", value or "")
    return m.group(1) if m else ""


def _find_media(api: _Client, post: str) -> dict:
    post = str(post).strip()
    if post.isdigit():
        return api.get(post, fields=MEDIA_FIELDS)
    code = _shortcode(post) or post
    after = None
    for _ in range(4):                                          # the latest 200 posts
        page = api.get(f"{api.me}/media", fields=MEDIA_FIELDS, limit=50, **({"after": after} if after else {}))
        for m in page.get("data") or []:
            if m.get("shortcode") == code or code in (m.get("permalink") or ""):
                return m
        after = ((page.get("paging") or {}).get("cursors") or {}).get("after")
        if not (page.get("paging") or {}).get("next"):
            break
    raise ApiError(404, None, "this post is not among the connected account's latest 200 posts — another "
                              "account's post goes to video_watch / instagram_posts")


def _media_list(api: _Client, limit: int) -> list:
    items, after = [], None
    while len(items) < limit:
        page = api.get(f"{api.me}/media", fields=MEDIA_FIELDS, limit=min(50, limit - len(items)),
                       **({"after": after} if after else {}))
        items += page.get("data") or []
        after = ((page.get("paging") or {}).get("cursors") or {}).get("after")
        if not page.get("data") or not (page.get("paging") or {}).get("next"):
            break
    return items[:limit]


def _int(args: dict, key: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(int(args.get(key) if args.get(key) is not None else default), high))
    except (TypeError, ValueError):
        return default


# --- tool ----------------------------------------------------------------------

def instagram_insights(args: dict, **kwargs) -> str:
    try:
        refresh_if_due()
        api = _Client()
    except NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    try:
        me = api.get(api.me, fields=api.profile + "followers_count,follows_count,media_count,biography,website")
    except ApiError as exc:
        return _fail(_explain(exc))
    own = (me.get("username") or "").lower()
    with _lock:
        state = _load_state()
        if api.me != "me" and state.get("source") != api.state["source"]:     # Facebook Login: no token kept
            state = {"source": api.state["source"]}
        if state.get("source") == api.state["source"] and state.get("username") != own:
            state["username"] = own
            _save_state(state)
    followers = me.get("followers_count") or 0
    big = followers >= MIN_AUDIENCE
    tz = _local()
    account = {
        "username": me.get("username"),
        "url": f"https://www.instagram.com/{me.get('username')}/",
        "name": me.get("name"),
        "company": _key("COMPANY_NAME") or None,
        "type": me.get("account_type"),
        "followers": me.get("followers_count"),
        "following": me.get("follows_count"),
        "posts": me.get("media_count"),
        "bio": _clip(me.get("biography"), 300),
        "website": me.get("website"),
        "timezone": _tz_name(tz),
    }
    result = {"success": True, "source": "official Instagram API (free)" + ("" if api.me == "me" else ", through the Facebook page"),
              "account": {k: v for k, v in account.items() if v not in (None, "")}}
    expected = _username(_key("INSTAGRAM_USERNAME"))
    if expected and expected != own:
        result["account_warning"] = (f"data/.env INSTAGRAM_USERNAME is @{expected}, but the token belongs to @{own} "
                                     f"— these numbers are @{own}'s. Tell the client to put @{expected}'s token.")
    notes = []

    if args.get("post"):                                        # one post in full
        try:
            media = _find_media(api, args["post"])
        except ApiError as exc:
            return _fail(_explain(exc) if exc.code else str(exc))
        row = _post_row(media, _insights(api, media), tz)
        if media.get("caption"):
            row["caption"] = _clip(media["caption"], 2200)
        n = _int(args, "comments", 20, 0, 50)
        if n:
            row["latest_comments"] = _comments(api, media["id"], n, own)
        result["post"] = row
        if row.get("kind") in ("reel", "video"):
            result["next_step"] = _watch_step([row.get("url")], "why this post did well or badly")
        return json.dumps(result, ensure_ascii=False)

    days = _int(args, "days", 30, 1, MAX_DAYS)
    limit = _int(args, "posts", 12, 0, MAX_POSTS)
    n_comments = _int(args, "comments", 0, 0, 30)
    with ThreadPoolExecutor(max_workers=6) as pool:
        periods = [pool.submit(_period, api, s, u, big) for s, u in _windows(days)]
        try:
            media = _media_list(api, limit) if limit else []
            stories = (api.get(f"{api.me}/stories", fields=MEDIA_FIELDS).get("data") or [])
        except ApiError as exc:
            return _fail(_explain(exc))
        post_ins = [pool.submit(_insights, api, m) for m in media]
        story_ins = [pool.submit(_insights, api, m) for m in stories]
        post_com = [pool.submit(_comments, api, m["id"], n_comments, own) if n_comments and m.get("comments_count")
                    else None for m in media]
        if big:
            audience = {"followers_" + b: pool.submit(_demographics, api, "follower_demographics", b, top)
                        for b, top in (("country", 5), ("city", 60), ("age", 8), ("gender", 3))}
            audience["engaged_age"] = pool.submit(_demographics, api, "engaged_audience_demographics", "age", 8)
            online = pool.submit(_online_hours, api)
        result["periods"] = [f.result() for f in periods]
        rows = []
        for m, ins, com in zip(media, post_ins, post_com):
            row = _post_row(m, ins.result(), tz)
            if com:
                row["latest_comments"] = com.result()
            rows.append(row)
        live = [_post_row(m, f.result(), tz) for m, f in zip(stories, story_ins)]
        if big:
            result["audience"] = {k: v for k, v in ((k, f.result()) for k, f in audience.items()) if v}
            home = _home_city(result["audience"].get("followers_city") or [])
            if result["audience"].get("followers_city"):
                result["audience"]["followers_city"] = result["audience"]["followers_city"][:HOME_TOP]
            if home:
                result["audience"]["home_city"] = home
            if online.result():
                result["audience"]["online"] = online.result()
    if rows:
        _mark_duplicates(rows)
        result["posts"] = rows
        result["posts_summary"] = _summary(rows, tz)
        if result["posts_summary"].get("duplicate_uploads"):
            notes.append("duplicate_upload: the same video was uploaded twice — the copy with fewer views is an "
                         "upload slip, not weak content; it is left out of weakest_by_views. Say it once as a slip.")
    result["live_stories"] = live or "none now (story insights exist only while the story is live, 24 h)"
    if not big:
        notes.append(f"Audience demographics, online hours and follows/unfollows appear from {MIN_AUDIENCE} "
                     f"followers (now {followers}).")
    notes.append("periods: account totals per window of up to 30 days, newest first (Meta's limit); reach is unique "
                 "within one window — don't add windows' reach together. Stories' past totals are in "
                 "views_by_format / reach_by_format.")
    if any(p.get("paid_reach_pct") or p.get("paid_views_pct") for p in result["periods"]):
        notes.append("paid_reach_pct / paid_views_pct: the share of the period that came from ADS (Instagram counts "
                     "them whoever ran them — another ad account or the Boost button too); organic_reach is the rest. "
                     "reach, views and non_follower_reach_pct include the ads: say the paid share next to them, and "
                     "call non-follower reach growth only for the organic part.")
    if (result.get("posts_summary") or {}).get("posts_per_week") is not None:
        notes.append("posts_per_week counts from the oldest listed post up to today, so a pause lowers it; "
                     "days_since_last_post is the pause itself.")
    result["notes"] = notes
    summary = result.get("posts_summary") or {}
    step = _watch_step((summary.get("best_by_views") or [])[:1] + (summary.get("weakest_by_views") or [])[:1])
    if step:
        result["next_step"] = step
    return json.dumps(result, ensure_ascii=False)


def _watch_step(urls: list, what: str = "why a post did well or badly") -> str:
    """The tool's own word that a reason needs the video watched: an agent follows a result's next step far more
    often than a line of its skill."""
    urls = [u for u in dict.fromkeys(urls) if u]
    if not urls:
        return ""
    calls = "; ".join(f'video_watch(url="{u}", analysis="basic")' for u in urls)
    return (f"REQUIRED before you write {what}: watch the video — {calls}. Give the reason from what is said and "
            "shown in its first 3 seconds and from its length (duration_seconds against the average watch time). "
            "Whatever you say about a video you did not watch is marked \"taxmin (matnidan)\" in the answer and "
            "in the saved note. Skip this only when the answer explains no post at all (plain totals).")


# --- other accounts: Business Discovery (Facebook Login only) --------------------

DISCOVERY_FIELDS = ("username,name,biography,website,followers_count,follows_count,media_count,"
                    "media.limit({n}){{caption,like_count,comments_count,view_count,timestamp,media_type,"
                    "media_product_type,permalink}}")
MAX_DISCOVERY = 10
PAID_LIKE_SHARE = 5          # likes per 1000 views below 1/5 of the account's organic level ...
PAID_VIEWS_X = 2             # ... on a post with at least twice its median views → reach bought with ads


def _mark_paid_reach(rows: list) -> list:
    """Meta's like_count leaves out the likes on the promoted copy of a post, while view_count keeps its paid plays
    (developers.facebook.com/docs/instagram-platform/reference/instagram-media), so a boosted Reel shows many views and
    very few likes. Marks those rows (paid_reach_likely) and returns them. The organic level is the upper quartile of
    likes per 1000 views — promoted posts drag the median down. Checked on real accounts 2026-12-21: the flagged Reels
    had 10-60x more likes on their public page than in the API."""
    pairs = [(r, r["likes"] * 1000 / r["views"]) for r in rows
             if isinstance(r.get("views"), int) and r["views"] >= 1000 and isinstance(r.get("likes"), int)]
    if len(pairs) < 4:
        return []
    for r, ratio in pairs:
        r["likes_per_1000_views"] = round(ratio, 1)
    ratios = sorted(x for _, x in pairs)
    organic = ratios[int(len(ratios) * 0.75)]
    views_median = statistics.median(r["views"] for r, _ in pairs)
    flagged = [r for r, ratio in pairs if ratio < organic / PAID_LIKE_SHARE and r["views"] >= PAID_VIEWS_X * views_median]
    for r in flagged:
        r["paid_reach_likely"] = True
    return flagged


def _discover(api: _Client, name: str, n: int, tz) -> dict:
    """One business / creator account's public numbers and its latest posts, with medians and engagement."""
    try:
        bd = api.get(api.me, fields=f"business_discovery.username({name}){{{DISCOVERY_FIELDS.format(n=n)}}}")
        bd = bd.get("business_discovery") or {}
    except ApiError as exc:
        if exc.code in (100, 110):
            return {"username": name, "error": "not found, or a personal / private account — Business Discovery "
                    "sees only business and creator accounts (check the spelling; instagram_profile on Apify, paid, "
                    "may still reach it)"}
        return {"username": name, "error": _explain(exc)}
    followers = bd.get("followers_count") or 0
    rows = []
    for m in (bd.get("media") or {}).get("data") or []:
        row = _post_row(m, {"views": m.get("view_count")}, tz)
        likes, comments = m.get("like_count"), m.get("comments_count")
        if isinstance(likes, int) and isinstance(comments, int):
            row["engagement_pct_of_followers"] = _pct(likes + comments, followers, 2)
        rows.append(row)
    paid = _mark_paid_reach(rows)
    summary = _summary(rows, tz) if rows else {}
    dates = sorted(r["posted_local"][:10] for r in rows if r.get("posted_local"))
    if dates:
        summary["window"] = f"the latest {len(rows)} posts, {dates[0]} – {dates[-1]}"
    if paid:
        summary["paid_reach_likely"] = [{"url": r["url"], "date": (r.get("posted_local") or "")[:10],
                                         "views": r["views"], "likes": r["likes"]} for r in paid]
        _leave_out_boosted(summary, [r for r in rows if not r.get("paid_reach_likely")])
    share = _pct(summary.get("median_views"), followers)          # after the boosted posts are left out
    if share is not None:
        summary["median_views_pct_of_followers"] = share
    for key in ("likes", "comments", "engagement_pct_of_followers"):
        vals = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        if vals:
            summary[f"median_{key}"] = round(statistics.median(vals), 2)
    if len(rows) >= 4 and not summary.get("best_by_views"):            # photos only: rank by likes + comments
        ranked = sorted(rows, key=lambda r: -((r.get("likes") or 0) + (r.get("comments") or 0)))
        summary["best_by_engagement"] = [r["url"] for r in ranked[:min(3, len(ranked) // 2)]]
    account = {"username": bd.get("username"), "url": f"https://www.instagram.com/{bd.get('username')}/",
               "name": bd.get("name"), "followers": followers, "following": bd.get("follows_count"),
               "posts": bd.get("media_count"), "bio": _clip(bd.get("biography"), 300), "website": bd.get("website")}
    out = {"account": {k: v for k, v in account.items() if v not in (None, "")}}
    if rows:
        out["posts"], out["posts_summary"] = rows, summary
    return out


def _leave_out_boosted(summary: dict, organic: list) -> None:
    """With boosted posts found, median_views and best_by_views become the organic ones — the names an agent reaches
    for first (2026-12-21: it quoted the median with the paid views); the totals with them get *_with_boosted."""
    for key in ("median_views", "best_by_views"):
        if key in summary:
            summary[f"{key}_with_boosted"] = summary.pop(key)
    views = [r["views"] for r in organic if isinstance(r.get("views"), int)]
    if views:
        summary["median_views"] = round(statistics.median(views), 1)
    ranked = sorted((r for r in organic if isinstance(r.get("views"), int)), key=lambda r: -r["views"])
    if len(ranked) >= 4:
        summary["best_by_views"] = [r["url"] for r in ranked[:3]]


def panel_competitors() -> list:
    """The competitors the owner listed on the client's panel (Marketing → Connections → Brands), in the owner's
    order; [] when the panel is not connected, has none or does not answer."""
    url, key = team_env("PANEL_URL").strip().rstrip("/"), team_env("PANEL_KEY").strip()
    if not (url.startswith("http") and key):
        return []
    req = urllib.request.Request(f"{url}/api/hermes/competitors", data=b"{}", method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            got = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return []
    return [n for n in (_username(x) for x in got.get("competitors") or []) if n]


def instagram_discovery(args: dict, **kwargs) -> str:
    try:
        api = _Client()
    except NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    if api.me == "me":
        return _fail("instagram_discovery needs Instagram through the Facebook page (META_ADS_ACCESS_TOKEN in "
                     "data/.env); with an Instagram Login token use instagram_profile / instagram_posts (Apify, paid).")
    names = (args or {}).get("usernames") or []
    names = names if isinstance(names, list) else [names]
    names = list(dict.fromkeys(n for n in (_username(x) for x in names) if n))
    listed = []                                  # no account named: the owner's list on the panel
    if not names:
        listed = [n for n in panel_competitors() if n != connected_username()]
        names = listed
    left, names = names[MAX_DISCOVERY:], names[:MAX_DISCOVERY]
    if not names:
        return _fail("give one or more Instagram usernames (the client's panel lists no competitors: Marketing → "
                     "Ulanishlar → Brendlar)")
    own = connected_username()
    if own in names:
        return _fail(f"@{own} is the team's own account — use instagram_insights (reach, saves, watch time, "
                     "audience). Call again without @" + own + " for the others.")
    n = _int(args, "posts", 12, 0, 50)
    tz = _local()
    with ThreadPoolExecutor(max_workers=5) as pool:
        ours = pool.submit(_discover, api, own, n, tz) if own and n else None
        accounts = list(pool.map(lambda name: _discover(api, name, n, tz), names))
        ours = ours.result() if ours else {}
    out = {
        "success": True, "source": "official Instagram API — Business Discovery (free)", "accounts": accounts,
        "notes": ["Public numbers only: followers, posts, likes, comments, Reels views. Reach, saves, shares, "
                  "comment texts and stories are the owner's — for comment texts or a personal account use the "
                  "Apify tools (paid); for a video's hook and editing use video_watch.",
                  "engagement_pct_of_followers = (likes + comments) / followers; median_views_pct_of_followers = "
                  "median views / followers — the fair way to compare accounts of different size (views per "
                  "follower: never call it reach, \"qamrov\").",
                  "paid_reach_likely: many views but likes far below the account's usual level — Meta leaves the "
                  "likes of a promoted post out of these numbers but keeps its paid views, so the post was boosted "
                  "with ads (around its date). Its views were bought: never explain them by the video, never compare "
                  "them with our organic numbers. median_views and best_by_views already leave the boosted posts "
                  "out (the totals with them: *_with_boosted) — learn from and compare those. "
                  "video_watch shows the public like count — many times the likes here confirms the boost.",
                  "window: the posts these numbers come from — say it with every median or best number."]}
    if listed:
        out["competitor_list"] = {"source": "the client's panel (Marketing → Ulanishlar → Brendlar): the owner's own "
                                            "list, confirmed competitors, in the owner's order", "usernames": listed}
    if left:
        out["not_read_yet"] = {"usernames": left, "note": f"{MAX_DISCOVERY} accounts at a time: call again with these"}
    if ours.get("posts_summary"):
        out["own_account"] = {"account": {k: ours["account"].get(k) for k in ("username", "followers")},
                              "posts_summary": ours["posts_summary"]}
        out["notes"].append("own_account: the team's own account by the SAME public numbers, for the comparison only "
                            "(everything deeper about it is instagram_insights). Put it next to the others.")
    return json.dumps(out, ensure_ascii=False)


# --- Apify guard (content-maker) ---------------------------------------------------

def connected_username() -> str:
    """The connected account's username without a network call ('' when not connected or not known yet)."""
    token = _key("INSTAGRAM_ACCESS_TOKEN") or _key("META_ADS_ACCESS_TOKEN")
    if not token:
        return ""
    state = _load_state()
    if state.get("username") and state.get("source") == _fingerprint(token):
        return state["username"]
    return _username(_key("INSTAGRAM_USERNAME"))


def own_account_first(handler):
    """Wrap a paid Apify Instagram tool: the connected own account goes to instagram_insights instead."""
    def wrapped(args: dict, **kwargs) -> str:
        own = connected_username()
        if own:
            names = (args or {}).get("usernames") or (args or {}).get("username") or []
            names = names if isinstance(names, list) else [names]
            if any(_username(n) == own for n in names):
                return _fail(f"@{own} is the team's own connected account — use instagram_insights (official API, "
                             "free: reach, saves, shares, watch time, audience, comments). The Apify tools are for "
                             "other accounts; call again without @" + own + " if others are needed.")
        return handler(args, **kwargs)
    return wrapped
