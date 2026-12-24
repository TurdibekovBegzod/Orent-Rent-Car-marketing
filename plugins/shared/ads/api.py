"""Meta Marketing API client for the team's own ad account (graph.facebook.com, a Facebook-login / System User
token). The Instagram token in data/.env (Instagram login, graph.instagram.com) cannot reach ads — this needs its own
keys, kept only in the main data/.env (apply-env.sh does not copy META_* into the workers' .env):

  META_ADS_ACCESS_TOKEN   System User token (Business Settings → System users; never expires), with ads_read,
                          ads_management, pages_show_list, pages_read_engagement, instagram_basic and the ad account,
                          the Facebook page and the Instagram account assigned to that system user
  META_AD_ACCOUNT_ID      the ad account, with or without "act_"
  META_PAGE_ID            the Facebook page linked to the Instagram account (needed to boost a post)
  META_IG_ACCOUNT_ID      optional — the Instagram account id; by default read from the page
  META_APP_SECRET         optional — only if the Meta app requires appsecret_proof
  META_GRAPH_VERSION      optional — default v25.0

The token never appears in a result or an error."""

import hashlib
import hmac
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from ..common.env import team_env

DEFAULT_VERSION = "v25.0"
# Meta's currencies without minor units in budgets ("offset 1"); every other currency counts in cents
ZERO_DECIMAL = {"CLP", "COP", "CRC", "HUF", "ISK", "IDR", "JPY", "KRW", "PYG", "TWD", "VND"}
ACCOUNT_STATUS = {1: "active", 2: "disabled", 3: "unsettled — an unpaid balance", 7: "pending risk review",
                  8: "pending settlement", 9: "in grace period", 100: "pending closure", 101: "closed",
                  201: "any active", 202: "any closed"}
ACCOUNT_FIELDS = ("name,account_status,disable_reason,currency,timezone_name,amount_spent,spend_cap,balance,"
                  "min_daily_budget,business_name")


class NotConnected(RuntimeError):
    pass


class ApiError(RuntimeError):
    def __init__(self, status: int, code, message: str, subcode=None, wait: int = 0):
        super().__init__(message)
        self.status, self.code, self.subcode = status, code, subcode
        self.wait = wait                        # minutes until Meta takes calls again, when it said so


def settings() -> dict:
    account = team_env("META_AD_ACCOUNT_ID").strip().removeprefix("act_")
    return {"token": team_env("META_ADS_ACCESS_TOKEN").strip(),
            "account": f"act_{account}" if account else "",
            "page": team_env("META_PAGE_ID").strip(),
            "ig": team_env("META_IG_ACCOUNT_ID").strip(),
            "secret": team_env("META_APP_SECRET").strip(),
            "version": team_env("META_GRAPH_VERSION").strip() or DEFAULT_VERSION}


def require(*keys: str) -> dict:
    """The settings, or NotConnected naming what is missing ("token", "account", "page")."""
    s = settings()
    names = {"token": "META_ADS_ACCESS_TOKEN", "account": "META_AD_ACCOUNT_ID", "page": "META_PAGE_ID"}
    missing = [names[k] for k in keys if not s.get(k)]
    if missing:
        raise NotConnected(
            f"The Meta ad account is not connected (missing in data/.env: {', '.join(missing)}). Tell the client in "
            "one line (\"Meta reklama kabineti ulanmagan\") and what it gives: results of running ads, boosting a post "
            "with a confirmation button. Setup: README → \"Meta reklama kabineti\". Until then results can be read "
            "from screenshots or an Ads Manager export the client sends.")
    return s


def call(method: str, path: str, params: dict | None = None, token: str = "") -> dict:
    """One Graph API request with the System User token — or `token` (a page token, for the page's lead forms)."""
    s = settings()
    token = token or s["token"]
    data = {k: (json.dumps(v) if isinstance(v, (dict, list, bool)) else v)
            for k, v in (params or {}).items() if v is not None}
    data["access_token"] = token
    if s["secret"]:
        data["appsecret_proof"] = hmac.new(s["secret"].encode(), token.encode(), hashlib.sha256).hexdigest()
    url = path if path.startswith("https://") else f"https://graph.facebook.com/{s['version']}/{path}"
    body = urllib.parse.urlencode(data)
    if method == "POST":
        request = urllib.request.Request(url, data=body.encode(), method="POST")
    else:
        request = urllib.request.Request(f"{url}?{body}", method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode("utf-8", "replace")).get("error") or {}
        except ValueError:
            err = {}
        parts = [err.get("message") or f"HTTP {exc.code}", err.get("error_user_title"), err.get("error_user_msg")]
        message = " — ".join(p for p in parts if p)
        raise ApiError(exc.code, err.get("code"), message.replace(token, "<token>") if token else message,
                       err.get("error_subcode"), _regain(exc.headers)) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ApiError(0, None, f"network error: {getattr(exc, 'reason', exc)}") from None


def _regain(headers) -> int:
    """Minutes until the ad account's call limit lets us in again (X-Business-Use-Case-Usage), 0 when not said."""
    try:
        usage = json.loads(headers.get("x-business-use-case-usage") or "{}")
        return max(int(u.get("estimated_time_to_regain_access") or 0) for rows in usage.values() for u in rows)
    except (AttributeError, TypeError, ValueError):
        return 0


def patient(fn, *args, until: float = 0, **kwargs):
    """fn(...), waiting out Meta's call limit until the time `until`: a call refused for the limit was not carried
    out, so it is safe to send again. The limit of a development-tier app fills in a minute of work and opens again
    within about five."""
    while True:
        try:
            return fn(*args, **kwargs)
        except ApiError as exc:
            if not limited(exc) or time.time() + LIMIT_PAUSE > until:
                raise
            time.sleep(LIMIT_PAUSE)


def get(path: str, **params) -> dict:
    return call("GET", path, params)


def post(path: str, **params) -> dict:
    return call("POST", path, params)


def delete(path: str) -> dict:
    return call("DELETE", path)


def get_all(path: str, pages: int = 5, **params) -> list:
    """Every row of a list edge, following `paging.next` for at most `pages` pages."""
    rows, data = [], get(path, **params)
    for _ in range(pages):
        rows += data.get("data") or []
        nxt = (data.get("paging") or {}).get("next")
        if not nxt:
            break
        base, _, query = nxt.partition("?")
        data = call("GET", base, dict(urllib.parse.parse_qsl(query)))
    return rows


def get_fields(path: str, full: str, minimal: str, **params):
    """GET with the full field list, falling back to the minimal one when Meta rejects a field (code 100)."""
    try:
        return get(path, fields=full, **params)
    except ApiError as exc:
        if exc.code != 100 or "field" not in str(exc).lower():
            raise
        return get(path, fields=minimal, **params)


LIMIT_PAUSE = 30           # seconds between two tries while the limit is full
LIMIT_CODES = (4, 17, 32, 613, 80000, 80001, 80002, 80003, 80004)
# Meta makes no ad from a post while the token's app is not Live: every read works, the campaign and the ad set are
# made, and the ad itself is refused — in the language of the token's user
DEV_MODE = re.compile(r"development mode|in development|режиме разработки|общедоступн|must be public", re.I)
APP_LIVE_FIX = ("The Meta app whose token runs the ads is in development mode, and Meta makes no ad with it: make the "
                "app Live (developers.facebook.com → the app → Publish; Meta may ask for the business's verification "
                "first), or put the token of a system user of an app that is Live in data/.env as "
                "META_ADS_ACCESS_TOKEN, then sh apply-env.sh.")


# Meta makes no ad at all until a Business admin has accepted its non-discrimination policy (subcode 2859024,
# "Certification Required"): reads, the campaign, the ad set and the creative pass — the ad itself is refused
UNCERTIFIED = re.compile(r"certification required|non-discrimination|недискриминац", re.I)
POLICY_FIX = ("Meta makes no ad for this business until one of its admins has accepted Meta's non-discrimination "
              "policy. Only a person with full control of the client's Meta business can do it, once, in their own "
              "Facebook login: business.facebook.com → Settings → Users → System users → the notice at the top of the "
              "page → review and accept (Meta's help page about it only explains, nothing is accepted there). Nobody "
              "in the team can do it for them, and trying again before it is accepted is refused the same way.")


def uncertified(exc: Exception) -> bool:
    """Meta refused the ad because the business has not accepted its non-discrimination policy."""
    return getattr(exc, "subcode", None) == 2859024 or bool(UNCERTIFIED.search(str(exc)))


def limited(exc: Exception) -> bool:
    """Meta refused only for its call limit: the answer is not known, never a no."""
    return getattr(exc, "code", None) in LIMIT_CODES


def explain(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    if DEV_MODE.search(str(exc)):
        return f"{APP_LIVE_FIX} (Meta: {exc})"
    if uncertified(exc):
        return f"{POLICY_FIX} (Meta: {exc})"
    if code == 190:
        return ("The Meta ads token is invalid or expired. Create a System User token (Business Settings → System "
                "users → Generate token) and put it in data/.env as META_ADS_ACCESS_TOKEN, then sh apply-env.sh.")
    if code in LIMIT_CODES:
        return (f"Meta API rate limit reached — it opens again in about {getattr(exc, 'wait', 0) or 5} minutes "
                "(never say an hour)")
    if code in (10, 200, 294) or (isinstance(code, int) and 200 <= code < 300):
        return (f"The Meta token lacks a permission or an asset ({exc}). Needed: ads_read, ads_management, "
                "pages_show_list, pages_read_engagement, instagram_basic, and the ad account, the page and the "
                "Instagram account assigned to the system user.")
    if code == 2635:
        return f"The Meta API version is no longer supported ({exc}) — set META_GRAPH_VERSION in data/.env."
    return f"Meta API: {exc}"


# --- money and the account ----------------------------------------------------

def offset(currency: str) -> int:
    return 1 if (currency or "").upper() in ZERO_DECIMAL else 100


def minor(amount: float, currency: str) -> int:
    """5.5 USD → 550 (Meta budgets are in the currency's minor units)."""
    return int(round(float(amount) * offset(currency)))


def major(value, currency: str):
    try:
        return round(float(value) / offset(currency), 2)
    except (TypeError, ValueError):
        return None


def money(amount, currency: str) -> str:
    return f"{amount:,.2f} {currency}" if isinstance(amount, (int, float)) else "—"


def account() -> dict:
    """The ad account in readable units: name, currency, time zone, status, lifetime spend, cap, balance owed."""
    s = require("token", "account")
    a = get_fields(s["account"], ACCOUNT_FIELDS, "name,account_status,currency,timezone_name,amount_spent")
    cur = a.get("currency") or "USD"
    status = a.get("account_status")
    out = {"id": s["account"], "name": a.get("name"), "business": a.get("business_name"), "currency": cur,
           "timezone": a.get("timezone_name") or "UTC",
           "status": ACCOUNT_STATUS.get(status, status), "active": status == 1,
           "amount_spent_lifetime": major(a.get("amount_spent"), cur),
           "spend_cap": major(a.get("spend_cap"), cur) if str(a.get("spend_cap") or "0") != "0" else None,
           "balance_owed": major(a.get("balance"), cur),
           "min_daily_budget": major(a.get("min_daily_budget"), cur) if a.get("min_daily_budget") else None}
    if a.get("disable_reason"):
        out["disable_reason"] = a.get("disable_reason")
    return {k: v for k, v in out.items() if v is not None}


def instagram_account(page: str) -> dict:
    """{id, username} of the Instagram account that ads run from: META_IG_ACCOUNT_ID, else the page's linked one."""
    s = settings()
    if s["ig"]:
        return {"id": s["ig"]}
    data = get(page, fields="instagram_business_account{id,username}")
    ig = data.get("instagram_business_account") or {}
    if not ig.get("id"):
        raise ApiError(400, None, "the Facebook page META_PAGE_ID has no linked Instagram business account — link it "
                                  "in Meta Business Suite or set META_IG_ACCOUNT_ID")
    return {"id": ig["id"], "username": ig.get("username")}
