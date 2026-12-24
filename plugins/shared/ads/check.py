"""ads_check — can the team launch an ad on the client's Meta ad account now? A real test, answered by Meta itself:
only reads and Meta's own validate_only checks (Meta checks the object and creates nothing). Nothing is created,
changed or spent, so it needs no approval and runs anywhere ads_report does.

Without a goal — readiness: what the account lacks to launch anything, and which goals of ads_boost_prepare it can run.
  settings       META_ADS_ACCESS_TOKEN, META_AD_ACCOUNT_ID, META_PAGE_ID in data/.env
  token_kind     a Facebook-login / System User token (an Instagram-login token cannot run ads)
  permissions    ads_management, ads_read, instagram_basic
  account        the ad account can be read; account_active — Meta has not stopped it (an unpaid balance, disabled)
  payment        it has a payment method
  budget_limit   the team's META_ADS_MAX_TOTAL is not below Meta's daily minimum
  account_role   the token's user may make ads there (Advertiser or Admin): reading needs no role, so an account can
                 read well and still refuse every new ad
  page, page_ig  the Facebook page, and the Instagram account the ads run from linked to it (or in the ad account)
  app_live       Meta makes an ad from our newest post (validate_only): while the token's app is in development mode
                 the campaign and the ad set are made and the ad itself is refused — only after the user's approval
  policy         a Business admin has accepted Meta's non-discrimination policy: until then every ad is refused at
                 the very last step. Meta says it only for an ad with its ad set, so it is tested under a campaign
                 already in the account (validate_only); with no campaign there it is listed in not_tested
  lead_form      a lead form can run (privacy link, lead permissions, the page's Lead Ads terms)

With a goal — a launch check of this exact ad, the same arguments as ads_boost_prepare (what is not known yet — the
post, the budget, the days — may be left out and is assumed): the blocking checks above, then budget, post / media
(a file found, a video or picture, not narrower than 500 px — Meta makes such an ad and never shows it),
ad (Meta's check of the very creative), place (each city as Meta names it), meta_campaign and, under a campaign of the
same goal already in the account, meta_adset (place, people, placements, budget).

Each check: {id, ok: true | false | null (could not be told), fix?}. can: true, false (missing) or null (unknown)."""

import json
import time

from ..common.apify import clip, fail
from ..common.env import team_env
from . import api, boost, creative

ADS_PERMISSIONS = ("ads_management", "ads_read", "instagram_basic")   # without instagram_basic Meta hides the
CAN_ADVERTISE = ("ADVERTISE", "MANAGE")                               # Instagram accounts: no ad can show as one
BLOCKING = ("settings", "token_kind", "permissions", "account", "account_active", "payment", "budget_limit",
            "account_role", "page", "page_ig", "app_live", "policy")
MUST_KNOW = ("permissions", "account", "account_active", "page", "page_ig")
NOTE = "a test: nothing was created, changed or spent"
NOT_TESTED = ("the ad set (place, people, placements, budget): the account has no campaign of this goal for Meta to "
              "check it under — Meta checks it when the ad is prepared (paused, nothing spent)")
POLICY_NOT_TESTED = ("whether the business has accepted Meta's non-discrimination policy: Meta says it only for an ad "
                     "under a campaign, and none in the account could be tested under — it shows when the ad is "
                     "prepared (paused, nothing spent)")
POLICY_GOALS = ("video_views", "video_views_2s", "reach", "impressions", "ad_recall", "engagement", "link_clicks", "messages", "profile_visits", "lead_form")
FIX = {
    "settings": "Put the missing keys in data/.env (README → Meta reklama kabineti), then sh apply-env.sh.",
    "token_kind": "META_ADS_ACCESS_TOKEN is an Instagram-login token; ads need a System User token (Business "
                  "Settings → System users → Generate token).",
    "permissions": "Generate the System User token again with the missing permissions and put it in data/.env.",
    "account_active": "The client settles it in Ads Manager (Billing / Account quality); until then Meta runs no ad, "
                      "though campaigns may still say ACTIVE.",
    "payment": "The ad account has no payment method: the client adds a card in Ads Manager → Billing & payments.",
    "budget_limit": "META_ADS_MAX_TOTAL in data/.env is below Meta's daily minimum for this account — raise it.",
    "account_role": "The token's system user can only read this ad account. In Business Settings → Ad accounts → the "
                    "account → People / System users, give it 'Manage campaigns' (Advertiser) or full control.",
    "page": "The token cannot read the Facebook page META_PAGE_ID: assign the page to the system user in Business "
            "Settings.",
    "page_ig": "The Facebook page is not linked to the Instagram account the ads run from: link them in Meta "
               "Business Suite → Settings → Linked accounts, or correct META_IG_ACCOUNT_ID.",
    "app_live": api.APP_LIVE_FIX,
    "policy": api.POLICY_FIX,
}


def _add(checks: list, cid: str, ok, **detail) -> None:
    row = {"id": cid, "ok": ok, **{k: v for k, v in detail.items() if v not in (None, "", [], False)}}
    if ok is False and cid in FIX:
        row.setdefault("fix", FIX[cid])
    checks.append(row)


def _error(checks: list, cid: str, exc: Exception, known: bool = True) -> None:
    """Meta refused the question itself: unknown when only its call limit stopped it (or the check has no plain no)."""
    limited = api.limited(exc)
    _add(checks, cid, None if limited or not known else False, error=clip(api.explain(exc), 300), limited=limited)


def validated(path: str, **params) -> dict:
    """Meta's own check of one new object (execution_options validate_only: checked, never made) → {ok, error?,
    limited?, dev?}; an id Meta should ever hand back is deleted at once."""
    try:
        said = api.post(path, **params, execution_options=["validate_only"])
    except api.ApiError as exc:
        limited = api.limited(exc)
        return {"ok": None if limited else False, "error": clip(str(exc), 300), "limited": limited,
                "dev": bool(api.DEV_MODE.search(str(exc))), "uncertified": api.uncertified(exc)}
    if said.get("id"):
        try:
            api.delete(str(said["id"]))
        except api.ApiError:
            pass
    return {"ok": True}


def _role(act: str) -> tuple:
    """Whether the token's own user may make ads in the ad account (ADVERTISE or MANAGE among its tasks). Unknown
    (None) for an account of no business: Meta lists the assigned users only within one."""
    me = str(api.get("me", fields="id").get("id") or "")
    business = str((api.get(act, fields="business{id}").get("business") or {}).get("id") or "")
    if not me or not business:
        return None, []
    users = api.get_all(f"{act}/assigned_users", pages=5, business=business, fields="tasks", limit=100)
    tasks = next((list(u.get("tasks") or []) for u in users if str(u.get("id") or "") == me), [])
    return any(t in CAN_ADVERTISE for t in tasks), tasks


def readiness() -> tuple:
    """(checks, what was read: account, ig {id, username}) — what the ad account lacks to launch anything."""
    checks, ctx = [], {}
    s = api.settings()
    names = {"token": "META_ADS_ACCESS_TOKEN", "account": "META_AD_ACCOUNT_ID", "page": "META_PAGE_ID"}
    missing = [names[k] for k in names if not s[k]]
    _add(checks, "settings", not missing, missing=missing)
    if s["token"]:
        _add(checks, "token_kind", not s["token"].startswith("IG"))
    if missing or s["token"].startswith("IG"):
        return checks, ctx
    act, granted = s["account"], set()
    try:
        granted = {p.get("permission") for p in api.get("me/permissions").get("data") or []
                   if p.get("status") == "granted"}
        _add(checks, "permissions", all(p in granted for p in ADS_PERMISSIONS),
             missing=[p for p in ADS_PERMISSIONS if p not in granted])
    except api.ApiError as exc:
        _error(checks, "permissions", exc, known=False)
    try:
        acct = ctx["account"] = api.account()
        cur = acct.get("currency", "USD")
        _add(checks, "account", True, name=acct.get("name"), currency=cur)
        _add(checks, "account_active", bool(acct.get("active")), status=acct.get("status"),
             balance_owed=acct.get("balance_owed"))
        try:
            paid = bool(api.get(act, fields="funding_source_details").get("funding_source_details"))
        except api.ApiError:
            paid = None                               # Meta hides it from some tokens: unknown is not "no card"
        _add(checks, "payment", paid)
        try:
            cap = float(team_env("META_ADS_MAX_TOTAL") or 0)
        except ValueError:
            cap = 0
        if cap:
            _add(checks, "budget_limit", cap >= (acct.get("min_daily_budget") or 0), limit=api.money(cap, cur),
                 min_daily=acct.get("min_daily_budget"))
    except api.ApiError as exc:
        _error(checks, "account", exc)
    try:
        role, tasks = _role(act)
        _add(checks, "account_role", role, tasks=tasks)
    except api.ApiError as exc:
        _error(checks, "account_role", exc, known=False)
    ig = {}
    try:
        page = api.get(s["page"], fields="name,instagram_business_account{id,username}")
        linked = page.get("instagram_business_account") or {}
        _add(checks, "page", True, name=page.get("name"))
        ig = {"id": s["ig"] or str(linked.get("id") or ""), "username": linked.get("username")}
        if linked and (not s["ig"] or s["ig"] == str(linked.get("id"))):
            _add(checks, "page_ig", True, linked=linked.get("username"))
        else:                                         # not the page's own: an account added to the ad account runs too
            ours = {str(x.get("id")) for x in api.get(f"{act}/instagram_accounts", fields="id",
                                                      limit=100).get("data") or []}
            if s["ig"] and s["ig"] in ours:
                _add(checks, "page_ig", True, via="ad_account")
            elif "instagram_basic" not in granted:
                _add(checks, "page_ig", None, needs="instagram_basic")
            else:
                _add(checks, "page_ig", False, linked=linked.get("username"))
    except api.ApiError as exc:
        _error(checks, "page", exc)
    if ig.get("id"):
        ctx["ig"] = ig
        try:
            newest = (api.get(f"{ig['id']}/media", fields="id,permalink", limit=1).get("data") or [{}])[0]
            if newest.get("id"):
                made = validated(f"{act}/adcreatives", name="check", object_id=s["page"],
                                 instagram_user_id=ig["id"], source_instagram_media_id=newest["id"])
                _add(checks, "app_live", True if made["ok"] else False if made.get("dev") else None,
                     error=made.get("error"), limited=made.get("limited"), tested_with=newest.get("permalink"))
            else:
                _add(checks, "app_live", None, needs="an Instagram post to test an ad with")
            if newest.get("id") and ctx.get("account"):
                _policy(checks, ctx, act, {"object_id": s["page"], "instagram_user_id": ig["id"],
                                           "source_instagram_media_id": newest["id"]})
        except api.ApiError as exc:
            _error(checks, "app_live", exc, known=False)
    ok, why = creative.lead_access()
    _add(checks, "lead_form", ok, why=why)
    return checks, ctx


def _policy(checks: list, ctx: dict, act: str, shows: dict) -> None:
    """The non-discrimination policy: an ad from our newest post with its ad set (adset_spec), validated under a
    campaign already in the account. A row only when Meta gave a plain answer — accepted, not accepted, or its call
    limit; anything else (no campaign to test under, another refusal) goes to not_tested."""
    acct, said = ctx["account"], None
    cur, daily = acct.get("currency", "USD"), max(1, acct.get("min_daily_budget") or 0)
    places = {"geo_locations": {"countries": ["UZ"]}, "age_min": 18, "publisher_platforms": ["instagram"],
              "instagram_positions": ["stream"]}
    rows = ctx["campaigns"] = _campaigns(act)
    under = [(k, c) for k in POLICY_GOALS for c in [_campaign_of(act, boost.GOALS[k], rows)] if c][:3]  # three tries
    for key, campaign in under:
        said = validated(f"{act}/ads", name="check", status="PAUSED", creative=shows,
                         adset_spec=boost.adset_spec("check", campaign, boost.GOALS[key], daily, 5, cur, places,
                                                     api.settings()["page"], int(time.time()) + 3600))
        if said["ok"] or said.get("uncertified") or said.get("limited"):
            return _add(checks, "policy", False if said.get("uncertified") else said["ok"],
                        error=said.get("error"), limited=said.get("limited"))
    ctx["not_tested"] = [POLICY_NOT_TESTED]


def goals(checks: list) -> dict:
    """Each goal of ads_boost_prepare: {ok: true | false | null, what, why: the checks that stop it}."""
    have = {c["id"]: c["ok"] for c in checks}
    stops = [c for c in BLOCKING if have.get(c) is False]
    unknown = [c for c in BLOCKING if c in have and have[c] is None and c != "payment"]
    ready = not stops and all(have.get(c) is True for c in MUST_KNOW)
    out = {}
    for key, spec in boost.GOALS.items():
        why = stops + (["lead_form"] if key == "lead_form" and have.get("lead_form") is not True else [])
        row = {"ok": False if why else True if ready and not unknown else None, "what": spec["label"]}
        if why:
            row["why"] = why
        elif unknown:
            row["unknown"] = unknown
        if key == "lead_form" and why == ["lead_form"]:
            row["note"] = "ads_boost_prepare would prepare it with the messages goal instead and say why"
        out[key] = row
    return out


def _campaigns(act: str) -> list:
    try:
        return api.get(f"{act}/campaigns", effective_status=["ACTIVE", "PAUSED"], limit=100,
                       fields="id,objective,daily_budget,lifetime_budget,adsets.limit(50){optimization_goal}"
                       ).get("data") or []
    except api.ApiError:
        return []


def _campaign_of(act: str, goal: dict, rows: list | None = None) -> str:
    """A campaign of this goal already in the account, for Meta to check the ad set under: the same objective, no
    budget of its own, and no ad set of another optimization (Meta keeps one in a lowest-cost campaign)."""
    for c in _campaigns(act) if rows is None else rows:
        inside = {x.get("optimization_goal") for x in ((c.get("adsets") or {}).get("data") or [])}
        if (c.get("objective") == goal["objective"] and not c.get("daily_budget") and not c.get("lifetime_budget")
                and inside <= {goal["optimization_goal"]}):
            return str(c["id"])
    return ""


def _verdict(out: dict, rows: list) -> None:
    """can / missing / unknown from the checks that decide it, and what to do with the answer."""
    stops = [c["id"] for c in rows if c["ok"] is False]
    unknown = [c["id"] for c in rows if c["ok"] is None]
    out.update(can=False if stops else None if unknown else True, missing=stops, unknown=unknown, checks=rows,
               note=NOTE)
    if any(c.get("limited") for c in rows):           # not a no: Meta stopped answering for a few minutes
        out["limited"] = True
        out["say"] = ("Meta's request limit for this ad account is used up for now: the test could not finish; it "
                      "opens again in about 5 minutes, test again then.")
    out["next"] = ("can true: it can be launched as asked — prepare it with ads_boost_prepare (the same arguments). "
                   "can false: tell the user plainly what stops it and who fixes it (each failed check's fix), in "
                   "their words, not the check's id — never say the ad is on or will be. can null: say what could "
                   "not be told and why.")


def ads_check(args: dict, **kwargs) -> str:
    a = args or {}
    key = str(a.get("goal") or "").strip().lower()
    if key:
        try:
            q = boost.parse(a, test=True)
        except ValueError as exc:
            return fail(str(exc))
    try:
        checks, ctx = readiness()
    except api.ApiError as exc:
        return fail(api.explain(exc))
    out = {"success": True}
    if ctx.get("account"):
        out["account"] = {k: ctx["account"].get(k) for k in ("name", "currency", "status", "min_daily_budget")
                          if ctx["account"].get(k) is not None}
    if ctx.get("not_tested"):
        out["not_tested"] = list(ctx["not_tested"])
    if key:
        _launch(out, a, q, checks, ctx)
    else:               # can: launching anything at all; a lead form that cannot run stops only its own goal (goals)
        out["goals"] = goals(checks)
        _verdict(out, [c for c in checks if c["id"] in BLOCKING])
        out["checks"] = checks
    return json.dumps(out, ensure_ascii=False)


def _launch(out: dict, a: dict, q: dict, checks: list, ctx: dict) -> None:
    key, goal, s = q["key"], q["goal"], api.settings()
    rows = [c for c in checks if c["id"] in BLOCKING or (c["id"] == "lead_form" and key == "lead_form")]
    out.update(goal=key, goal_text=goal["label"])
    acct, ig = ctx.get("account"), ctx.get("ig")
    if not acct or not ig:                            # the account or its Instagram could not be read: nothing to test on
        return _verdict(out, rows)
    act, cur, daily, days = s["account"], acct.get("currency", "USD"), q["daily"], q["days"]
    if acct.get("active"):
        stop = boost.budget_error(acct, daily, days)
        _add(rows, "budget", not stop, error=stop)
    shown = None
    if q["post"]:
        try:
            shown = boost._find_media(q["post"], ig["id"])
            video = shown.get("media_type") == "VIDEO" or shown.get("media_product_type") == "REELS"
            if key in boost.VIDEO_GOALS and not video:
                _add(rows, "post", False, error=f"{key} needs a video — a Reels / video post")
                shown = None
            else:
                _add(rows, "post", True, link=shown.get("permalink"), date=(shown.get("timestamp") or "")[:10],
                     type=shown.get("media_product_type") or shown.get("media_type"))
        except (ValueError, LookupError) as exc:
            _add(rows, "post", False, error=str(exc))
        except api.ApiError as exc:
            _error(rows, "post", exc)
    elif q["media"]:
        try:
            path, what = creative.local(q["media"])
            narrow = creative.too_narrow(path)
            if key in boost.VIDEO_GOALS and what != "video":
                _add(rows, "media", False, error=f"{key} needs a video file")
            elif narrow:
                _add(rows, "media", False, error=narrow)
            else:
                _add(rows, "media", True, file=path.name, type=what,
                     tested="the file is found; it is uploaded to Meta, and the ad itself checked, only when the ad "
                            "is prepared")
        except ValueError as exc:
            _add(rows, "media", False, error=str(exc))
        if not str(a.get("text") or "").strip():
            _add(rows, "text", False, error="An ad from a file needs text — the words shown above it")
    else:
        _add(rows, "creative", None, needs="post or media — what the ad shows is not known yet")
    if shown:                                         # the ad itself, as Meta would make it from this post
        as_goal = "engagement" if key == "lead_form" else key        # the form's button needs a form: made at prepare
        made = validated(f"{act}/adcreatives", name="check",
                         **boost._creative(as_goal, boost.GOALS[as_goal], s, ig, None, shown, a))
        _add(rows, "ad", made["ok"], error=made.get("error"), limited=made.get("limited"),
             fix=api.APP_LIVE_FIX if made.get("dev") else None)
    geo, audience = None, ""
    try:
        geo, places = boost._place(a, q["countries"], q["cities"])
        custom, custom_text, aud_size = ([], "", None)
        if a.get("retarget") or a.get("audience_ids"):
            custom, custom_text, aud_size = boost.audiences(act, ig["id"] if ig else "", a, create=False)
            if a.get("retarget") and not custom:
                _add(rows, "audience", None, note="the retargeting audience is made when the ad is prepared")
        targeting, audience = boost._targeting(a, geo, q["placements"], custom, custom_text)
        warns = boost.warnings(key, a, geo, q.get("daily"), q.get("days"), aud_size)
        if warns:
            out["warnings"] = warns
        _add(rows, "place", True, found=", ".join(places))
    except (ValueError, LookupError) as exc:
        _add(rows, "place", False, error=str(exc))
    except api.ApiError as exc:
        _error(rows, "place", exc)
    made = validated(f"{act}/campaigns", name="check", objective=goal["objective"], status="PAUSED",
                     special_ad_categories=[], is_adset_budget_sharing_enabled=False)
    _add(rows, "meta_campaign", made["ok"], error=made.get("error"), limited=made.get("limited"),
         fix=FIX["account_role"] if made["ok"] is False and not made.get("dev") else None)
    role = next((c for c in rows if c["id"] == "account_role"), None)
    if role and role["ok"] is None and made["ok"]:
        role.update(ok=True, by="meta_campaign")      # Meta itself took a new campaign here: the role is enough
    if geo:
        under = _campaign_of(act, goal, ctx.get("campaigns"))
        if under:
            made = validated(f"{act}/adsets", **boost.adset_spec("check", under, goal, daily, days, cur, targeting,
                                                                 s["page"], int(time.time()) + 3600))
            _add(rows, "meta_adset", made["ok"], error=made.get("error"), limited=made.get("limited"))
        else:
            out.setdefault("not_tested", []).append(NOT_TESTED)
        out["preview"] = (f"{goal['label']} · kuniga {api.money(daily, cur)} × {days} kun = jami "
                          f"{api.money(round(daily * days, 2), cur)} dan oshmaydi · {', '.join(places)} · {audience} · "
                          + " + ".join(p.capitalize() for p in q["placements"]))
    if q["assumed"]:
        out["assumed"] = q["assumed"]
    if key == "lead_form" and any(c["id"] == "lead_form" and c["ok"] is not True for c in rows):
        out["fallback"] = "ads_boost_prepare would prepare this ad with the messages goal instead and say why"
    _verdict(out, rows)
