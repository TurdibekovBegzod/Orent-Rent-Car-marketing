"""Marketing → Connections: what each brand's Meta settings can do, asked of Meta itself, only reading.

Ported from Agentic (marketplace/connectors/instagram: account_check, publish_readiness, direct_readiness;
marketplace/connectors/meta-ads: readiness), with the same check ids and answer shapes, so the page shows them as
Agentic does. Four answers, each {"mode", "brands": [{brand, instagram, ready, missing, checks, goals?}], "as_of"}:

    accounts  each brand's ids and tokens: every token opens Meta, the ids are the brand's own, competitors found
    ads       what it lacks to launch ads: permissions, the ad account's state, payment, daily limit, roles, the app Live,
              the non-discrimination policy, the page and its Instagram, a lead form
    posts     what it lacks to post on Instagram: the account, the publishing permission, the page role, today's quota,
              and which formats it can publish (photo, carousel, reel, story)
    direct    whether its Instagram Direct can be read and answered: both ways (the account's own Instagram-login token,
              the main token through the page), the app secret, the verify token and the webhook reachable

Nothing is created, changed or spent: Meta's own checks of an ad (`validate_only`) make nothing, and no message or post
is ever sent. Only brands are checked: META_BRANDS (JSON), as views.settings_env() builds it from the brands added on
the page (the database) and .env's own, each token under the name its brand names (left out: META_SYSTEM_USER_TOKEN).
No brand: nothing is asked.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from django.utils import timezone

from . import graph
from .graph import LIMITED, MetaError

MAIN = "META_SYSTEM_USER_TOKEN"
Env = Mapping[str, str]


# ------------------------------------------------------------------ settings

def brands(env: Env) -> Dict[str, Dict[str, str]]:
    """META_BRANDS as {key: {field: text}}; {} when there is none or it cannot be read."""
    out: Dict[str, Dict[str, str]] = {}
    for key, b in raw_brands(env).items():
        out[key] = {str(k): (", ".join(str(x) for x in v) if isinstance(v, list) else str(v))
                    for k, v in b.items() if v not in (None, "", [])}
    return out


def raw_brands(env: Env) -> Dict[str, Dict[str, Any]]:
    text = str(env.get("META_BRANDS") or "").strip()
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k).strip().lower(): dict(v) for k, v in data.items() if isinstance(v, dict)}


def plain(text: Any) -> str:
    return re.sub(r"[\s@_.\-]", "", str(text or "").lower())


def listed(value: Any) -> List[str]:
    items = value if isinstance(value, list) else re.split(r"[,\s]+", str(value or ""))
    return [str(x).strip().lstrip("@") for x in items if str(x).strip().lstrip("@")]


def _pairs(env: Env, brand: str) -> List[Tuple[str, str, Dict[str, str]]]:
    """(key, name, settings) of every brand `brand` names (all when empty). No brand: nothing to check."""
    found = brands(env)
    want = plain(brand)
    return [(k, b.get("name") or k, b) for k, b in found.items()
            if not want or want in {plain(k), plain(b.get("name")), plain(b.get("instagram"))}]


def _num(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def _stamp() -> str:
    return timezone.localtime().strftime("%Y-%m-%d %H:%M")


def _check(cid: str, ok: Optional[bool], **detail: Any) -> Dict[str, Any]:
    return {"id": cid, "ok": ok, **{k: v for k, v in detail.items() if v not in (None, "", [])}}


def _limited(said: Any) -> bool:
    return bool(LIMITED.search(str(said or "")))


def _failed(cid: str, exc: Exception, **detail: Any) -> Dict[str, Any]:
    """Meta answered with an error: failed — unless only its call limit refused, which says nothing of the brand."""
    text = str(exc)[:200]
    if _limited(text):
        return _check(cid, None, limited=True, error=text, **detail)
    return _check(cid, False, error=text, **detail)


def _get(env: Env, token: str, path: str, **params: Any) -> Dict[str, Any]:
    return graph.call("GET", path, token, env, **params)


def _post(env: Env, token: str, path: str, **params: Any) -> Dict[str, Any]:
    return graph.call("POST", path, token, env, **params)


def _granted(env: Env, token: str) -> set:
    return {p.get("permission") for p in _get(env, token, "me/permissions").get("data") or []
            if p.get("status") == "granted"}


def _pages(env: Env, token: str, fields: str):
    """Meta's list of the pages the token's user has a role on, 100 at a time (a token has a handful)."""
    after: Optional[str] = None
    for _ in range(5):
        got = _get(env, token, "me/accounts", fields=fields, limit=100, **({"after": after} if after else {}))
        yield from got.get("data") or []
        paging = got.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after") if paging.get("next") else None
        if not after:
            return


def _page_tasks(env: Env, token: str, page: str, ig: str = "") -> Tuple[Optional[List[str]], Dict[str, Any]]:
    """The token's own tasks on the brand's Facebook page (the one named, else the one its Instagram is linked to): a
    permission given to the token is not enough, its user must have a role on the page too. ([], …): no role there;
    (None, …): Meta did not say."""
    listed_ok = False
    try:
        for p in _pages(env, token, "id,name,tasks,instagram_business_account{id}"):
            linked = str((p.get("instagram_business_account") or {}).get("id") or "")
            if (page and str(p.get("id") or "") == page) or (not page and ig and linked == ig):
                return [str(t) for t in p.get("tasks") or []], {"page": str(p.get("name") or p.get("id") or "")}
        listed_ok = True
    except MetaError:
        pass                                              # pages_show_list not given: ask the page itself
    if page:
        try:
            me = str(_get(env, token, "me", fields="id").get("id") or "")
            business = str((_get(env, token, page, fields="business{id}").get("business") or {}).get("id") or "")
            if me and business:
                users = _get(env, token, f"{page}/assigned_users", business=business, fields="tasks",
                             limit=100).get("data") or []
                tasks = next((list(u.get("tasks") or []) for u in users if str(u.get("id") or "") == me), None)
                return [str(t) for t in tasks or []], {}
        except MetaError:
            pass
    return ([] if listed_ok else None), {}


def _page_role(env: Env, token: str, page: str, ig: str, can: Tuple[str, ...]) -> Dict[str, Any]:
    try:
        tasks, detail = _page_tasks(env, token, page, ig)
    except MetaError as exc:
        return _failed("page_role", exc) if _limited(exc) else _check("page_role", None, error=str(exc)[:200])
    if tasks is None:
        return _check("page_role", None, needs="pages_show_list")
    return _check("page_role", any(t in can for t in tasks), tasks=tasks or ["—"], need=" / ".join(can), **detail)


# ------------------------------------------------------------------ accounts: each brand's ids and tokens

AD_STATUS = {1: "ACTIVE", 2: "DISABLED", 3: "UNSETTLED", 7: "PENDING_RISK_REVIEW", 8: "PENDING_SETTLEMENT",
             9: "IN_GRACE_PERIOD", 100: "PENDING_CLOSURE", 101: "CLOSED", 201: "ANY_ACTIVE", 202: "ANY_CLOSED"}


def _token_check(env: Env, cid: str, var: str) -> Dict[str, Any]:
    """Does the token in `var` open Meta's API at all, whose it is, and until when (when Meta says)."""
    token = str(env.get(var) or "")
    if not token:
        return _check(cid, False, var=var, error="not set")
    try:
        me = _get(env, token, "me", fields="id,username" if token.startswith("IG") else "id,name")
    except MetaError as exc:
        return _failed(cid, exc, var=var)
    expires, kind, scopes = "", "", []
    if not token.startswith("IG"):
        try:
            info = _get(env, token, "debug_token", input_token=token).get("data") or {}
            at = _num(info.get("expires_at"))
            expires = "never" if not at else datetime.fromtimestamp(
                at, tz=timezone.get_current_timezone()).strftime("%Y-%m-%d")
            kind = str(info.get("type") or "")
            scopes = [str(s) for s in info.get("scopes") or []]
        except (MetaError, TypeError, ValueError, OSError, OverflowError):
            expires = ""                                  # Meta did not say: the token still works
    return _check(cid, True, var=var, who=str(me.get("username") or me.get("name") or ""), expires=expires, kind=kind,
                  scopes=scopes)


def _no_permission(exc: Exception) -> bool:
    e = str(exc).lower()
    return "permission" in e or "unsupported get request" in e


def _discover(env: Env, ig: str, token: str, fields: str) -> Dict[str, Any]:
    """Business discovery (competitors) exists only on graph.facebook.com: an Instagram-login account borrows the
    firm's Facebook token for it, with the same Instagram account."""
    if token.startswith("IG"):
        fb = str(env.get(MAIN) or "")
        if not fb or fb.startswith("IG"):
            raise MetaError("competitors are read through Instagram business discovery, which needs a Facebook (Meta "
                            "Business) token with instagram_basic: this brand has an Instagram-login token only")
        token = fb
    return _get(env, token, ig, fields=fields).get("business_discovery") or {}


def _discover_elsewhere(env: Env, mine: str, fields: str) -> Optional[Tuple[Dict[str, Any], str]]:
    """Business discovery reads public numbers: another brand's account can look a competitor up when this one's
    token cannot. (the answer, that account's username), or None."""
    for key, b in brands(env).items():
        ig = b.get("ig_user_id", "")
        if not ig or ig == mine:
            continue
        token = str(env.get(b.get("ig_token") or MAIN) or "")
        if not token:
            continue
        try:
            data = _discover(env, ig, token, fields)
        except MetaError as exc:
            if _no_permission(exc):
                continue
            raise
        return data, (b.get("instagram") or b.get("name") or key).lstrip("@")
    return None


def _account_one(env: Env, key: str, b: Dict[str, str], shared: List[str], same_act: List[str]) -> Dict[str, Any]:
    name = b.get("name") or key
    handle = str(b.get("instagram") or "").lstrip("@")
    ig, page, act = b.get("ig_user_id", ""), b.get("page_id", ""), str(b.get("ad_account_id", "")).replace("act_", "")
    ig_var = b.get("ig_token") or MAIN
    ads_var = b.get("ads_token") or MAIN
    rivals = listed(raw_brands(env).get(key, {}).get("competitors"))
    checks: List[Dict[str, Any]] = [_check("ig_user_id", bool(ig), value=ig), _check("page_id", bool(page), value=page),
                                    _check("ad_account_id", bool(act), value=act)]
    if act:                                               # another brand's ad account: its spend would be counted twice
        checks.append(_check("ad_account_own", not same_act, also=", ".join(same_act)))
    checks.append(_token_check(env, "ig_token", ig_var))
    ig_token = str(env.get(ig_var) or "")
    fb_token = ig_token if not ig_token.startswith("IG") else str(env.get(MAIN) or "")
    if ig and ig_token:                                   # the account, read with the brand's own token
        try:
            got = _get(env, ig_token, ig if not ig_token.startswith("IG") else "me", fields="id,username")
            user = str(got.get("username") or "")
            same = not handle or plain(user) == plain(handle)
            checks.append(_check("ig_account", same, username=user, want=handle if not same else ""))
        except MetaError as exc:
            checks.append(_failed("ig_account", exc))
    if page and fb_token:                                 # the page and the Instagram account linked to it
        try:
            got = _get(env, fb_token, page, fields="id,name,instagram_business_account{id,username}")
            linked = got.get("instagram_business_account") or {}
            own = bool(ig) and str(linked.get("id") or "") == ig
            checks.append(_check("page_ig", own, page=str(got.get("name") or ""),
                                 linked=str(linked.get("username") or ""), shared=shared))
        except MetaError as exc:
            checks.append(_failed("page_ig", exc, shared=shared))
    elif page:
        checks.append(_check("page_ig", None, needs=MAIN))
    if ads_var != ig_var:
        checks.append(_token_check(env, "ads_token", ads_var))
    ads_token = str(env.get(ads_var) or "")
    if act and ads_token:                                 # the ad account: its state, the brand's Instagram in it
        try:
            got = _get(env, ads_token, f"act_{act}", fields="name,account_status,currency")
            status = AD_STATUS.get(_num(got.get("account_status")), str(got.get("account_status") or ""))
            checks.append(_check("ad_account", status == "ACTIVE", name=str(got.get("name") or ""), status=status,
                                 currency=str(got.get("currency") or ""), var=ads_var))
        except MetaError as exc:
            checks.append(_failed("ad_account", exc, var=ads_var))
        if ig:
            try:
                rows = _get(env, ads_token, f"act_{act}/instagram_accounts", fields="id,username",
                            limit=50).get("data") or []
                added = any(str(r.get("id")) == ig for r in rows)
                by_page = any(c["id"] == "page_ig" and c["ok"] is True for c in checks)
                checks.append(_check("ad_account_ig", added or by_page,
                                     via="ad_account" if added else ("page" if by_page else ""),
                                     accounts=[str(r.get("username") or r.get("id")) for r in rows][:10]))
            except MetaError as exc:
                checks.append(_check("ad_account_ig", None, error=str(exc)[:200]))
    if rivals and ig and ig_token:                        # each competitor, as the analytics finds it
        found, lost, via, limited = [], [], "", ""
        for user in rivals[:10]:
            fields = f"business_discovery.username({user}){{username}}"
            try:
                try:
                    got = _discover(env, ig, ig_token, fields)
                except MetaError as exc:
                    if not _no_permission(exc):
                        raise
                    elsewhere = _discover_elsewhere(env, ig, fields)
                    if elsewhere is None:
                        raise
                    got, via = elsewhere
                (found if got.get("username") else lost).append(user)
            except MetaError as exc:
                if _limited(exc):                         # Meta's call limit: the rest are not known, not lost
                    limited = str(exc)[:200]
                    break
                lost.append(user)
        if limited:
            checks.append(_check("competitors", None, limited=True, error=limited, found=found, via=via))
        else:
            checks.append(_check("competitors", not lost, found=found, missing=lost, via=via))
    missing = [c["id"] for c in checks if c["ok"] is False and c["id"] != "competitors"]
    return {"brand": name, "key": key, "instagram": handle, "ready": not missing, "missing": missing, "checks": checks}


def account_check(env: Env, brand: str = "") -> Dict[str, Any]:
    """Every brand's ids and tokens: each works and is the brand's own. Reads only."""
    all_brands = brands(env)
    pages: Dict[str, List[str]] = {}
    acts: Dict[str, List[str]] = {}
    for k, b in all_brands.items():
        if b.get("page_id"):
            pages.setdefault(b["page_id"], []).append(b.get("name") or k)
        if b.get("ad_account_id"):
            acts.setdefault(str(b["ad_account_id"]).replace("act_", "").strip(), []).append(b.get("name") or k)

    def others(table: Dict[str, List[str]], value: str, name: str) -> List[str]:
        return [n for n in table.get(value, []) if n != name]
    rows = [_account_one(env, k, b, others(pages, b.get("page_id", ""), name),
                         others(acts, str(b.get("ad_account_id", "")).replace("act_", "").strip(), name))
            for k, name, b in _pairs(env, brand)]
    return {"mode": "real", "brands": rows, "as_of": _stamp()}


# ------------------------------------------------------------------ posts: can it publish, and which formats

PUBLISH_KINDS = {"can": ["photo", "reel", "story", "carousel"], "cannot": []}
PUBLISH_BLOCKING = ("ig_user_id", "token", "account", "publish_permission", "page_role", "quota")
FORMATS = ("photo", "carousel", "reel", "story")         # a Story is published for a business account only
PAGE_CAN_POST = ("CREATE_CONTENT", "MANAGE")             # the page's tasks that post to its Instagram: Content, or Admin
PAGE_CAN_MESSAGE = ("MESSAGING", "MANAGE")               # … that answer its Instagram's Direct: Messages, or Admin


def _publish_one(env: Env, name: str, b: Dict[str, str]) -> Dict[str, Any]:
    var = b.get("ig_token") or MAIN
    token = str(env.get(var) or "")
    ig = b.get("ig_user_id", "")
    checks: List[Dict[str, Any]] = []

    def add(cid: str, ok: Optional[bool], **detail: Any) -> None:
        checks.append(_check(cid, ok, **detail))
    add("ig_user_id", bool(ig))
    add("token", bool(token), var=var, kind=("instagram" if token.startswith("IG") else "facebook") if token else None)
    out: Dict[str, Any] = {"brand": name, "instagram": b.get("instagram", "").lstrip("@")}
    live = bool(token) and bool(ig)
    if live:
        try:
            me = _get(env, token, ig, fields="username")
            out["instagram"] = me.get("username") or out["instagram"]
            add("account", True, username=me.get("username"))
        except MetaError as exc:
            add("account", False, error=str(exc)[:200])
        if token.startswith("IG"):                       # an Instagram-login token: Meta says it only on posting
            add("publish_permission", None, kind="instagram")
        else:
            try:
                granted = _granted(env, token)
                add("publish_permission", "instagram_content_publish" in granted,
                    missing=[] if "instagram_content_publish" in granted else ["instagram_content_publish"])
            except MetaError as exc:
                add("publish_permission", None, error=str(exc)[:200])
            # a Facebook token posts as its user through the page: the user's role there (Content), not only the permission
            checks.append(_page_role(env, token, b.get("page_id", ""), ig, PAGE_CAN_POST))
        try:
            got = (_get(env, token, f"{ig}/content_publishing_limit", fields="config,quota_usage").get("data") or [{}])[0]
            used, total = _num(got.get("quota_usage")), _num((got.get("config") or {}).get("quota_total"))
            add("quota", used < total if total else None, used=used, total=total or None)
        except MetaError as exc:
            add("quota", None, error=str(exc)[:200], limited=_limited(exc) or None)
        if token.startswith("IG"):                       # a creator's account cannot get a Story
            try:
                kind_of = str(_get(env, token, "me", fields="account_type").get("account_type") or "")
                add("account_type", kind_of != "MEDIA_CREATOR" if kind_of else None, type=kind_of)
            except MetaError as exc:
                add("account_type", None, error=str(exc)[:200], limited=_limited(exc) or None)
    blocking = [c for c in checks if c["id"] in PUBLISH_BLOCKING]
    ready = live and all(c["ok"] is not False for c in blocking) and all(c["ok"] for c in blocking if c["id"] == "account")
    missing = [c["id"] for c in blocking if c["ok"] is False]
    creator = any(c["id"] == "account_type" and c["ok"] is False for c in checks)
    formats: Dict[str, Dict[str, Any]] = {}
    for kind in FORMATS:
        why = list(missing) + (["account_type"] if kind == "story" and creator else [])
        formats[kind] = {"ok": False, "why": why} if why else {"ok": True if ready else None, "why": []}
    out.update(checks=checks, ready=bool(ready), missing=missing, goals=formats)
    return out


def publish_readiness(env: Env, brand: str = "") -> Dict[str, Any]:
    """Whether each brand's Instagram account can be posted to — photos, reels, stories, carousels of 2–10 — from
    public https links. Reads only: nothing is posted."""
    return {"mode": "real", "brands": [{**_publish_one(env, name, b), "key": k} for k, name, b in _pairs(env, brand)],
            "kinds": PUBLISH_KINDS, "media": "a public https:// link (Instagram fetches it from there)", "as_of": _stamp()}


# ------------------------------------------------------------------ Direct: can the brand be written to

DIRECT_FB_PERMISSIONS = ("instagram_manage_messages", "pages_manage_metadata")
COMPANY_DIRECT = ("app_secret", "verify_token", "webhook_url")      # the firm's, the same for every brand


def _direct_way(env: Env, ig: str, page: str, token: str) -> Dict[str, Any]:
    """One way the brand's Direct can work, with one token, only reading: an Instagram-login token reads and answers as
    the account itself; a Facebook token through the brand's page and its page token."""
    checks: List[Dict[str, Any]] = []
    instagram = token.startswith("IG")
    if not instagram and not page:
        return {"checks": [_check("dm_page", False)], "ready": False, "count": None}
    count: Optional[int] = None
    try:
        got = _get(env, token, f"{ig}/conversations", platform="instagram", limit=25, fields="updated_time")
        count = len(got.get("data") or [])
        checks.append(_check("dm_read", True, conversations=str(count)))
    except MetaError as exc:
        # An account with a heavy inbox: Meta refuses a list of 25 («Please reduce the amount of data…», or no answer
        # in time) and still gives one conversation at once. One read is what this check is about.
        try:
            if _limited(exc):
                raise
            got = _get(env, token, f"{ig}/conversations", platform="instagram", limit=1, fields="id")
            count = len(got.get("data") or [])
            checks.append(_check("dm_read", True, conversations=f"{count}+" if count else "0"))
        except MetaError:
            checks.append(_failed("dm_read", exc))
    if instagram:                                      # the same permission reads and answers
        checks.append(_check("dm_send", True if count is not None else None))
    else:
        try:
            granted = _granted(env, token)
            lack = [p for p in DIRECT_FB_PERMISSIONS if p not in granted]
            checks.append(_check("dm_send", not lack, missing=", ".join(lack)))
        except MetaError as exc:
            checks.append(_failed("dm_send", exc))
        checks.append(_page_role(env, token, page, ig, PAGE_CAN_MESSAGE))
    try:                                                 # the account's (or its page's) messages sent to the app
        if instagram:
            data = _get(env, token, f"{ig}/subscribed_apps", fields="subscribed_fields")
        else:
            page_token = str(_get(env, token, page, fields="access_token").get("access_token") or "")
            if not page_token:
                raise MetaError("the token does not manage the brand's Facebook page (no page token)")
            data = _get(env, page_token, f"{page}/subscribed_apps")
        fields = sorted({str(f) for a in data.get("data") or [] for f in a.get("subscribed_fields") or []})
        checks.append(_check("dm_webhook", "messages" in fields, fields=", ".join(fields)))
    except MetaError as exc:
        checks.append(_failed("dm_webhook", exc))
    known = [c for c in checks if not (c["id"] == "page_role" and c["ok"] is None)]
    return {"checks": checks, "ready": all(c["ok"] is True for c in known), "count": count}


def _company_direct(env: Env) -> List[Dict[str, Any]]:
    """What every brand's Direct needs of the firm: the app secret Meta signs the webhooks with (checked against the
    Meta app of the main token), the verify token, and the webhook reachable from the internet (a wrong verify token
    must get its 403)."""
    out: List[Dict[str, Any]] = []
    secret = str(env.get("META_APP_SECRET") or "").strip()
    app_id = str(env.get("META_APP_ID") or "").strip()
    main = str(env.get(MAIN) or "")
    if not secret:
        out.append(_check("app_secret", False, error="not set"))
    elif app_id:                                          # the pair itself: Meta gives the app's token only to both
        try:
            got = graph.call("GET", "oauth/access_token", None, env, host=graph.base("", env), client_id=app_id,
                             client_secret=secret, grant_type="client_credentials")
            app_token = str(got.get("access_token") or "")
            app = ""
            if app_token:                                 # the app's name, read with its token (never kept)
                try:
                    app = str(graph.call("GET", app_id, app_token, env, fields="name").get("name") or "")
                except MetaError:
                    app = ""
            out.append(_check("app_secret", bool(app_token), app=app or app_id, matches="meta_app" if app_token else ""))
        except MetaError as exc:
            out.append(_failed("app_secret", exc) if _limited(exc)
                       else _check("app_secret", False, app=app_id, error=str(exc)))
    elif not main or main.startswith("IG"):
        out.append(_check("app_secret", None, set="yes"))
    else:
        try:
            info = _get(env, main, "debug_token", input_token=main).get("data") or {}
            app_id, app = str(info.get("app_id") or ""), str(info.get("application") or "")
            try:                                          # the app token itself is never kept
                got = graph.call("GET", "oauth/access_token", None, env, host=graph.base("", env), client_id=app_id,
                                 client_secret=secret, grant_type="client_credentials")
                matches = bool(got.get("access_token"))
            except MetaError as exc:
                if _limited(exc):
                    raise
                matches = False
            out.append(_check("app_secret", True if matches else None, app=app, matches="meta_app" if matches else "other",
                              error=None if matches else "not the Meta app's secret: right only if the messages come "
                                                         "through Instagram login (the Instagram app's secret)"))
        except MetaError as exc:
            out.append(_failed("app_secret", exc) if _limited(exc) else _check("app_secret", None, set="yes"))
    out.append(_check("verify_token", bool(str(env.get("META_VERIFY_TOKEN") or "").strip())))
    url = str(env.get("META_WEBHOOK_URL") or "").strip()
    if not url:
        out.append(_check("webhook_url", None, error="no public address"))
    else:
        try:
            status = graph.status_of(url, {"hub.mode": "subscribe", "hub.verify_token": "rentcar-check",
                                           "hub.challenge": "1"})
            out.append(_check("webhook_url", status == 403, url=url, status=str(status)))
        except OSError as exc:
            out.append(_check("webhook_url", False, url=url, error=type(exc).__name__))
    return out


def _direct_one(env: Env, name: str, b: Dict[str, str], company: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One brand's Direct, both ways: the account's own token (Instagram login) and the firm's Meta app (the main token,
    through the brand's page). Ready when one way reads, answers and is subscribed, and the firm's settings hold."""
    card_var = b.get("ig_token") or MAIN
    card, main = str(env.get(card_var) or ""), str(env.get(MAIN) or "")
    ig, page = b.get("ig_user_id", ""), b.get("page_id", "")
    checks = [_check("ig_user_id", bool(ig)),
              _check("token", bool(card), var=card_var,
                     kind=("instagram" if card.startswith("IG") else "facebook") if card else None)]
    ways: Dict[str, Dict[str, Any]] = {}
    if ig:
        if card.startswith("IG"):
            ways["card"] = _direct_way(env, ig, page, card)
        if main and not main.startswith("IG"):
            ways["meta"] = _direct_way(env, ig, page, main)
        elif card and not card.startswith("IG"):
            ways["meta"] = _direct_way(env, ig, page, card)
    for way, got in ways.items():
        for c in got["checks"]:
            checks.append({**c, "id": f"{way}_{c['id']}"})
    for c in company:                                    # the app secret is right for the way that works
        line = dict(c)
        if c["id"] == "app_secret" and c.get("matches") == "other":
            line["ok"] = False if ways.get("meta", {}).get("ready") and not ways.get("card", {}).get("ready") else None
        checks.append(line)
    working = [w for w, got in ways.items() if got["ready"]]
    company_ok = all(c["ok"] is not False for c in checks if c["id"] in COMPANY_DIRECT)
    blocking = [c for c in checks if c["id"] in ("ig_user_id", "token") or c["id"] in COMPANY_DIRECT]
    missing = [c["id"] for c in blocking if c["ok"] is False]
    if not working:                                      # neither way works: what each lacks
        missing += [c["id"] for c in checks if c["id"].startswith(("card_", "meta_")) and c["ok"] is False]
    return {"brand": name, "instagram": b.get("instagram", "").lstrip("@"),
            "ready": bool(working) and company_ok and not missing, "missing": missing, "ways": working, "checks": checks}


def direct_readiness(env: Env, brand: str = "") -> Dict[str, Any]:
    """Whether each brand's Instagram Direct can be read and answered. Reads only: no message is sent. Answers go out
    within 24 hours of the customer's last message (Instagram's rule)."""
    pairs = _pairs(env, brand)
    company = _company_direct(env) if pairs else []
    return {"mode": "real", "brands": [{**_direct_one(env, name, b, company), "key": k} for k, name, b in pairs],
            "as_of": _stamp()}


# ------------------------------------------------------------------ ads: what it lacks to launch ads

ADS_PERMISSIONS = ("ads_management", "ads_read", "instagram_basic")   # without instagram_basic Meta hides the accounts
LEAD_PERMISSIONS = ("leads_retrieval", "pages_manage_ads")
LEAST_DAILY = {"UZS": 10000.0}          # a daily limit under this (in that currency) refuses every campaign
WHOLE_UNITS = {"CLP", "COP", "CRC", "HUF", "ISK", "IDR", "JPY", "KRW", "PYG", "TWD", "VND"}   # Meta takes no cents
BLOCKING = ("ad_account_id", "account_own", "page_id", "page_own", "ig_user_id", "token", "token_kind", "permissions",
            "account", "account_active", "payment", "daily_limit", "account_role", "app_live", "policy", "page",
            "page_role", "page_ig", "ad_account_ig")
CAN_ADVERTISE = ("ADVERTISE", "MANAGE")              # the ad account's tasks that make ads: Advertiser, or Admin
PAGE_CAN_ADVERTISE = ("ADVERTISE", "MANAGE")         # the page's tasks that make ads in its name
MUST_KNOW = ("permissions", "account", "account_active", "page", "page_ig")
# The campaign kinds (Agentic's create_campaign goals): how Meta builds each.
LAUNCH: Dict[str, Dict[str, Any]] = {
    "link_clicks": {"objective": "OUTCOME_TRAFFIC", "optimization_goal": "LINK_CLICKS", "destination_type": None,
                    "promote_page": False},
    "messages": {"objective": "OUTCOME_ENGAGEMENT", "optimization_goal": "CONVERSATIONS",
                 "destination_type": "INSTAGRAM_DIRECT", "promote_page": True},
    "profile_visits": {"objective": "OUTCOME_TRAFFIC", "optimization_goal": "PROFILE_VISIT",
                       "destination_type": "INSTAGRAM_PROFILE", "promote_page": True},
    "engagement": {"objective": "OUTCOME_ENGAGEMENT", "optimization_goal": "POST_ENGAGEMENT", "destination_type": None,
                   "promote_page": False},
    "reach": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "REACH", "destination_type": None,
              "promote_page": True},
    "video_views": {"objective": "OUTCOME_AWARENESS", "optimization_goal": "THRUPLAY", "destination_type": None,
                    "promote_page": True},
    "lead_form": {"objective": "OUTCOME_LEADS", "optimization_goal": "LEAD_GENERATION", "destination_type": "ON_AD",
                  "promote_page": True},
}
POLICY_GOALS = ("video_views", "reach", "engagement", "link_clicks", "messages", "profile_visits", "lead_form")
DEV_MODE = re.compile(r"development mode|in development|режиме разработки|общедоступн|must be public", re.I)
APP_LIVE_FIX = ("the Meta app whose token runs the ads is in development mode, and Meta makes no ad from a post with it: "
                "make the app Live (developers.facebook.com → the app → Publish; Meta asks for the business portfolio's "
                "verification first), or run the ads with the token of a system user of an app that is Live")
UNCERTIFIED = re.compile(r"certification required|non-discrimination|недискриминац", re.I)
POLICY_FIX = ("Meta makes no ad for this business until one of its admins has accepted Meta's non-discrimination policy: "
              "business.facebook.com → Settings → Users → System users → the notice at the top of the page → review and "
              "accept")


def _cap(env: Env) -> float:
    try:
        return float(env.get("ADS_MAX_DAILY_BUDGET") or 50)
    except ValueError:
        return 50.0


def _minor(amount: float, cur: str) -> int:
    return int(round(float(amount) * (1 if cur in WHOLE_UNITS else 100)))


def _validated(env: Env, token: str, path: str, fields: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Meta's own check of one new object (validate_only: Meta checks it and creates nothing; an id it should ever hand
    back is deleted at once): ok true, false with Meta's words, or null with `limited`."""
    try:
        said = _post(env, token, path, **fields(), execution_options=["validate_only"])
    except MetaError as exc:
        limited = _limited(exc)
        return {"ok": None if limited else False, "error": str(exc)[:300], **({"limited": True} if limited else {})}
    if said.get("id"):
        try:
            _post(env, token, str(said["id"]), status="DELETED")
        except MetaError:
            pass
    return {"ok": bool(said.get("success", True))}


def _creative(page: str, ig: str, media_id: str) -> Dict[str, Any]:
    """An ad made from our Instagram post itself (the engagement kind: no button)."""
    return {"object_id": page, "instagram_user_id": ig, "source_instagram_media_id": str(media_id)}


def _creative_check(env: Env, token: str, act: str, page: str, ig: str, media_id: str) -> Dict[str, Any]:
    """Meta's own check of an ad creative made from our newest post (nothing made): is the token's app Live."""
    said = _validated(env, token, f"{act}/adcreatives", lambda: dict(name="check", **_creative(page, ig, media_id)))
    out: Dict[str, Any] = {"ok": said["ok"], "error": said.get("error"), "limited": said.get("limited")}
    if not said["ok"] and DEV_MODE.search(str(said.get("error") or "")):
        out.update(app_live=False, fix=APP_LIVE_FIX)
    return out


def _policy_check(env: Env, token: str, act: str, page: str, ig: str, media_id: str,
                  currency: str) -> Optional[Dict[str, Any]]:
    """Whether a Business admin has accepted Meta's non-discrimination policy: Meta says it only for an ad with its ad
    set, so one is checked (validate_only, nothing made) under a campaign already in the account — three tries at
    most. None when there was no campaign to ask under or Meta refused for another reason: not known, never a no."""
    try:
        campaigns = _get(env, token, f"{act}/campaigns", fields="id,objective,daily_budget,lifetime_budget",
                         effective_status=["ACTIVE", "PAUSED"], limit=100).get("data", [])
    except MetaError:
        return None
    under = [(g, str(c["id"])) for g in POLICY_GOALS
             for c in [next((c for c in campaigns if c.get("objective") == LAUNCH[g]["objective"]
                             and not c.get("daily_budget") and not c.get("lifetime_budget")), None)] if c][:3]
    for goal, camp in under:
        spec = LAUNCH[goal]

        def fields(spec: Dict[str, Any] = spec, camp: str = camp) -> Dict[str, Any]:
            adset: Dict[str, Any] = {
                "name": "check", "campaign_id": camp, "status": "PAUSED", "billing_event": "IMPRESSIONS",
                "daily_budget": _minor(max(1.0, LEAST_DAILY.get(currency, 1.0) * 2), currency),
                "optimization_goal": spec["optimization_goal"], "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
                "end_time": int(time.time()) + 5 * 86400,
                "targeting": {"geo_locations": {"countries": ["UZ"]}, "age_min": 18,
                              "publisher_platforms": ["instagram"], "instagram_positions": ["stream"]}}
            if spec["destination_type"]:
                adset["destination_type"] = spec["destination_type"]
            if spec["promote_page"]:
                adset["promoted_object"] = {"page_id": page}
            return dict(name="check", status="PAUSED", adset_spec=adset, creative=_creative(page, ig, media_id))
        said = _validated(env, token, f"{act}/ads", fields)
        if said["ok"]:
            return {"ok": True}
        if UNCERTIFIED.search(str(said.get("error") or "")):
            return {"ok": False, "error": said.get("error"), "fix": POLICY_FIX}
        if said.get("limited"):
            return {"ok": None, "error": said.get("error"), "limited": True}
    return None


def _role(env: Env, token: str, act: str) -> Tuple[Optional[bool], Dict[str, Any]]:
    """Whether the token's own user may make ads in this ad account (Advertiser or Admin): reading needs no role, so an
    account can read as «ready» while Meta refuses every new ad. Unknown for an ad account of no business."""
    me = str(_get(env, token, "me", fields="id").get("id") or "")
    business = str((_get(env, token, act, fields="business{id}").get("business") or {}).get("id") or "")
    if not me or not business:
        return None, {}
    users: List[Dict[str, Any]] = []
    after: Optional[str] = None
    for _ in range(5):
        got = _get(env, token, f"{act}/assigned_users", business=business, fields="tasks", limit=100,
                   **({"after": after} if after else {}))
        users += got.get("data") or []
        paging = got.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after") if paging.get("next") else None
        if not after:
            break
    tasks = next((list(u.get("tasks") or []) for u in users if str(u.get("id") or "") == me), None)
    return any(t in CAN_ADVERTISE for t in tasks or []), {"tasks": tasks or []}


def _lead_access(env: Env, token: str, page: str) -> Tuple[bool, str]:
    """Whether a lead form can be made: a privacy page for it, the token's lead permissions, and the page's one-time
    acceptance of Meta's Lead Ads terms."""
    if not str(env.get("META_LEADFORM_PRIVACY_URL") or "").strip():
        return False, "META_LEADFORM_PRIVACY_URL is not set (Meta requires a privacy policy link on the form)"
    try:
        granted = _granted(env, token)
    except MetaError as exc:
        return False, f"the token's permissions could not be read ({exc})"
    missing = [x for x in LEAD_PERMISSIONS if x not in granted]
    if missing:
        return False, "the Meta token lacks " + ", ".join(missing)
    try:
        page_token = str(_get(env, token, page, fields="access_token").get("access_token") or "")
        if not page_token:
            raise MetaError("the Facebook page gave no access token: the system user needs the page assigned")
        accepted = _get(env, page_token, page, fields="leadgen_tos_accepted").get("leadgen_tos_accepted")
    except MetaError as exc:
        return False, f"the page's Lead Ads terms could not be checked ({exc})"
    if not accepted:
        return False, (f"the Facebook page has not accepted Meta's Lead Ads terms: a page admin opens "
                       f"https://www.facebook.com/ads/leadgen/tos?page_id={page} once and taps Accept")
    return True, ""


def _ads_one(env: Env, name: str, b: Dict[str, str], shares_page: List[str], shares_account: List[str]) -> Dict[str, Any]:
    """One brand's checks: what its settings hold, then what Meta says: ok true, false, or null when it could not be
    told. Ids, never words: the page says them in the person's language."""
    var = b.get("ads_token") or MAIN
    token = str(env.get(var) or "")
    act_id, page, ig = b.get("ad_account_id", ""), b.get("page_id", ""), b.get("ig_user_id", "")
    act = act_id if act_id.startswith("act_") else f"act_{act_id}"
    checks: List[Dict[str, Any]] = []

    def add(cid: str, ok: Optional[bool], **detail: Any) -> None:
        checks.append(_check(cid, ok, **detail))
    add("ad_account_id", bool(act_id))
    if act_id:                                           # one ad account per brand: its spend and results its own
        add("account_own", not shares_account, also=", ".join(shares_account))
    add("page_id", bool(page))
    if page:                                             # one Facebook page stands for one Instagram account
        add("page_own", not shares_page, also=", ".join(shares_page))
    add("ig_user_id", bool(ig))
    add("token", bool(token), var=var)
    if token:
        add("token_kind", not token.startswith("IG"))   # an Instagram-login token cannot run ads
    out: Dict[str, Any] = {"brand": name, "instagram": b.get("instagram", "").lstrip("@"), "ad_account": None}
    live = bool(token) and not token.startswith("IG") and bool(act_id)
    if live:
        granted: set = set()
        try:
            granted = _granted(env, token)
            add("permissions", all(p in granted for p in ADS_PERMISSIONS),
                missing=[p for p in ADS_PERMISSIONS if p not in granted])
        except MetaError as exc:
            add("permissions", None, error=str(exc)[:200], limited=_limited(exc) or None)
        a: Dict[str, Any] = {}
        try:
            paid: Optional[bool]
            try:
                a = _get(env, token, act, fields="name,account_status,disable_reason,currency,funding_source_details")
                paid = bool(a.get("funding_source_details"))
            except MetaError as exc:
                if "field" not in str(exc).lower() and "permission" not in str(exc).lower():
                    raise
                a, paid = _get(env, token, act, fields="name,account_status,disable_reason,currency"), None
            status = AD_STATUS.get(_num(a.get("account_status")), a.get("account_status"))
            out["ad_account"] = {"id": act, "name": a.get("name"), "currency": a.get("currency"), "status": status}
            add("account", True, name=a.get("name"), currency=a.get("currency"))
            add("account_active", _num(a.get("account_status")) == 1, status=status)
            add("payment", paid)
            cap, cur = _cap(env), str(a.get("currency") or "")
            add("daily_limit", cap >= LEAST_DAILY.get(cur, 1.0), cap=cap, currency=cur)
        except MetaError as exc:
            add("account", None if _limited(exc) else False, error=str(exc)[:200], limited=_limited(exc) or None)
        try:                                             # the token's own role in this ad account
            role, detail = _role(env, token, act)
            add("account_role", role, **detail)
        except MetaError as exc:
            add("account_role", None, error=str(exc)[:200], limited=_limited(exc) or None)
        try:                                             # an ad from our newest post, checked by Meta (nothing made)
            newest = ((_get(env, token, f"{ig}/media", fields="id", limit=1).get("data") or [{}])[0].get("id")
                      if ig else None)
            if newest:
                made = _creative_check(env, token, act, page, ig, newest)
                add("app_live", True if made["ok"] else False if made.get("app_live") is False else None,
                    error=None if made["ok"] else made.get("error"), fix=made.get("fix"), limited=made.get("limited"))
                said = _policy_check(env, token, act, page, ig, newest, str(a.get("currency") or "")) if made["ok"] else None
                if said:                                 # the non-discrimination policy, accepted by a Business admin
                    add("policy", said["ok"], error=said.get("error"), fix=said.get("fix"), limited=said.get("limited"))
        except MetaError as exc:
            add("app_live", None, error=str(exc)[:200], limited=_limited(exc) or None)
        if page:
            try:
                got = _get(env, token, page, fields="name,instagram_business_account{id,username}")
                linked = got.get("instagram_business_account") or {}
                add("page", True, name=got.get("name"))
                if linked:
                    add("page_ig", str(linked.get("id") or "") == ig, linked=linked.get("username"))
                elif "instagram_basic" not in granted:  # Meta hides it without that permission
                    add("page_ig", None, needs="instagram_basic")
                else:
                    add("page_ig", False)
            except MetaError as exc:
                add("page", None if _limited(exc) else False, error=str(exc)[:200], limited=_limited(exc) or None)
            tasks, _ = _page_tasks(env, token, page)    # the token's own role on the page: an ad in its name needs one
            if tasks is None:
                add("page_role", None, needs="pages_show_list")
            else:
                add("page_role", any(t in PAGE_CAN_ADVERTISE for t in tasks), tasks=tasks or ["—"],
                    need=" / ".join(PAGE_CAN_ADVERTISE))
        try:
            ours = {str(x.get("id")) for x in _get(env, token, f"{act}/instagram_accounts", fields="id,username",
                                                   limit=100).get("data") or []}
            by_page = any(c["id"] == "page_ig" and c["ok"] is True for c in checks)
            if ig in ours or by_page:                    # added to the ad account, or linked to the ads' page
                add("ad_account_ig", True, via="ad_account" if ig in ours else "page")
            elif not ours and "instagram_basic" not in granted:
                add("ad_account_ig", None, needs="instagram_basic")
            else:
                add("ad_account_ig", False)
        except MetaError:
            add("ad_account_ig", None)
        ok, why = _lead_access(env, token, page) if page else (False, "page_id")
        limited = _limited(why)
        add("lead_form", None if limited else ok, why=why, limited=limited or None)
    own_page = next((c for c in checks if c["id"] == "page_own"), None)
    linked_ig = next((c for c in checks if c["id"] == "page_ig"), None)
    if own_page and own_page["ok"] is False and linked_ig and linked_ig["ok"] is True:
        own_page["ok"] = True                            # the page is linked to THIS brand's Instagram: it is its own
        own_page["typed_also_for"] = own_page.pop("also", "")
    blocking = [c for c in checks if c["id"] in BLOCKING]
    known = all(c["ok"] is True for c in blocking if c["id"] in MUST_KNOW)
    missing = [c["id"] for c in blocking if c["ok"] is False]
    ready = live and known and not missing
    lead = next((c for c in checks if c["id"] == "lead_form"), None)
    goals: Dict[str, Dict[str, Any]] = {}
    for goal in LAUNCH:
        why = list(missing) + (["lead_form"] if goal == "lead_form" and not (lead and lead["ok"]) else [])
        goals[goal] = {"ok": False, "why": why} if why else {"ok": True if ready else None, "why": []}
    out.update(checks=checks, ready=bool(ready), missing=missing, goals=goals)
    return out


def ads_readiness(env: Env, brand: str = "") -> Dict[str, Any]:
    """What each brand lacks to launch ads. Reads only; nothing is created, changed or spent."""
    every = _pairs(env, "")
    pages: Dict[str, List[str]] = {}
    acts: Dict[str, List[str]] = {}
    for _, name, b in every:
        if b.get("page_id"):
            pages.setdefault(b["page_id"], []).append(name)
        if b.get("ad_account_id"):
            acts.setdefault(str(b["ad_account_id"]).replace("act_", "").strip(), []).append(name)

    def others(table: Dict[str, List[str]], value: str, name: str) -> List[str]:
        return [o for o in table.get(value, []) if o != name] if value else []
    rows = [{**_ads_one(env, name, b, others(pages, b.get("page_id", ""), name),
                        others(acts, str(b.get("ad_account_id", "")).replace("act_", "").strip(), name)), "key": k}
            for k, name, b in _pairs(env, brand)]
    return {"mode": "real", "brands": rows, "limits": {"max_daily_budget": _cap(env)}, "as_of": _stamp()}


SECTIONS: Dict[str, Callable[[Env, str], Dict[str, Any]]] = {
    "accounts": account_check, "ads": ads_readiness, "posts": publish_readiness, "direct": direct_readiness,
}
