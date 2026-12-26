"""ads_report — results of the team's own Meta ad account, computed here so the agent only interprets them:
the account, period totals against the previous period of the same length, one row per campaign / ad set / ad
(settings + spend, reach, frequency, link CTR, CPM, the result of its optimization goal and its cost, change against
the previous period), factual signals (frequency bands, CTR down, CPM up, no results, learning, review problems),
an optional breakdown (age and gender, placement, region, country) and the boosts prepared through ads_boost_prepare.
Signals are facts for the decision rules of the ads-analysis skill, never verdicts."""

import json
from datetime import date, datetime, timedelta

from ..common.apify import clip, fail
from . import api, store

INSIGHT_FIELDS = ("campaign_id,campaign_name,adset_id,adset_name,ad_id,ad_name,objective,spend,impressions,reach,"
                  "clicks,inline_link_clicks,actions")
CAMPAIGN_FIELDS = "id,name,status,effective_status,objective,daily_budget,lifetime_budget,start_time,stop_time"
CAMPAIGN_MIN = "id,name,status,effective_status,objective"
ADSET_FIELDS = ("id,name,campaign_id,status,effective_status,optimization_goal,destination_type,daily_budget,"
                "lifetime_budget,start_time,end_time,learning_stage_info,targeting")
ADSET_MIN = "id,name,campaign_id,status,effective_status,optimization_goal"
AD_FIELDS = ("id,name,adset_id,campaign_id,status,effective_status,ad_review_feedback,"
             "creative{id,title,body,thumbnail_url,instagram_permalink_url,effective_instagram_media_id}")
AD_MIN = "id,name,adset_id,campaign_id,status,effective_status"

# optimization goal → (exact action types, in order of preference; a substring for renamed types; the result's name)
RESULTS = {
    "CONVERSATIONS": (["onsite_conversion.messaging_conversation_started_7d"], "messaging_conversation_started",
                      "messaging conversations started"),
    "POST_ENGAGEMENT": (["post_engagement"], None, "post engagements"),
    "PROFILE_VISIT": ([], "profile_visit", "Instagram profile visits"),
    "VISIT_INSTAGRAM_PROFILE": ([], "profile_visit", "Instagram profile visits"),
    "LINK_CLICKS": (["link_click"], None, "link clicks"),
    "LANDING_PAGE_VIEWS": (["landing_page_view"], None, "landing page views"),
    "LEAD_GENERATION": (["lead", "onsite_conversion.lead_grouped", "leadgen_grouped"], None, "leads"),
    "QUALITY_LEAD": (["lead", "onsite_conversion.lead_grouped", "leadgen_grouped"], None, "leads"),
    "OFFSITE_CONVERSIONS": (["offsite_conversion.fb_pixel_purchase", "purchase", "offsite_conversion.fb_pixel_lead",
                             "lead"], None, "website conversions"),
    "PAGE_LIKES": (["like"], None, "page likes"),
}
BREAKDOWNS = {"age_gender": "age,gender", "placement": "publisher_platform,platform_position", "region": "region",
              "country": "country", "hour": "hourly_stats_aggregated_by_advertiser_time_zone"}
LIVE = {"ACTIVE", "IN_PROCESS", "WITH_ISSUES", "PENDING_REVIEW", "PENDING_BILLING_INFO", "PREAPPROVED"}
PROBLEM = {"DISAPPROVED": "disapproved by Meta review", "WITH_ISSUES": "delivery issues",
           "PENDING_BILLING_INFO": "billing problem — payment method", "PENDING_REVIEW": "in Meta review"}
MIN_IMPRESSIONS = 1000          # below this a CTR / CPM change is noise
MIN_SEGMENT_RESULTS = 3         # fewer leads / conversations in a segment say nothing about its cost
# the people an ad brought, counted in every breakdown segment whatever the campaigns optimize for
PEOPLE = (("leads", "lead", RESULTS["LEAD_GENERATION"][0]),
          ("conversations", "conversation", RESULTS["CONVERSATIONS"][0]))
MAX_DAYS = 90


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _change(cur, prev):
    if cur is None or not prev:
        return None
    return round((cur - prev) / prev * 100, 1)


def _actions(row: dict) -> dict:
    return {a.get("action_type"): _num(a.get("value")) for a in row.get("actions") or [] if a.get("action_type")}


def _result(goal, actions: dict, impressions: float, reach: float):
    """(count, name) of the result the goal optimizes for, or (None, None) when it can't be told."""
    if goal == "REACH":
        return reach, "people reached"
    if goal == "IMPRESSIONS":
        return impressions, "impressions"
    exact, part, name = RESULTS.get(goal or "", ([], None, None))
    if not name:
        return None, None
    for key in exact:
        if key in actions:
            return actions[key], name
    if part:
        values = [v for k, v in actions.items() if part in k]
        if values:
            return max(values), name
    return 0.0, name


def _metrics(row: dict, goal) -> dict:
    spend, imp = _num(row.get("spend")), _num(row.get("impressions"))
    reach, clicks = _num(row.get("reach")), _num(row.get("inline_link_clicks"))
    out = {"spend": round(spend, 2), "impressions": int(imp), "reach": int(reach),
           "frequency": round(imp / reach, 2) if reach else None, "link_clicks": int(clicks),
           "ctr_link_pct": round(clicks / imp * 100, 2) if imp else None,
           "cpm": round(spend / imp * 1000, 2) if imp else None,
           "cpc_link": round(spend / clicks, 2) if clicks else None}
    count, name = _result(goal, _actions(row), imp, reach)
    if name:
        out["result"] = {"name": name, "count": int(count),
                         "cost_per_result": round(spend / count, 2) if count else None}
    return out


def _compare(cur: dict, prev: dict | None) -> dict:
    if not prev or not prev.get("impressions"):
        return {}
    keep = {"spend": prev["spend"], "ctr_link_pct": prev["ctr_link_pct"], "cpm": prev["cpm"],
            "frequency": prev["frequency"]}
    change = {k: _change(cur.get(k), prev.get(k)) for k in ("spend", "ctr_link_pct", "cpm", "frequency")}
    if cur.get("result") and prev.get("result"):
        keep["results"] = prev["result"]["count"]
        keep["cost_per_result"] = prev["result"]["cost_per_result"]
        change["results"] = _change(cur["result"]["count"], prev["result"]["count"])
        change["cost_per_result"] = _change(cur["result"]["cost_per_result"], prev["result"]["cost_per_result"])
    return {"previous": keep, "change_pct": {k: v for k, v in change.items() if v is not None}}


def _flags(m: dict, cmp: dict, status, learning, cur: str) -> list:
    flags = []
    if status in PROBLEM:
        flags.append(f"status {status}: {PROBLEM[status]}")
    if learning == "LEARNING":
        flags.append("ad set still in the learning phase — don't judge it or edit it yet")
    elif learning == "FAIL":
        flags.append("learning limited — too few results per week to exit learning (budget too small for the goal, "
                     "or the audience / ad set too narrow)")
    freq, imp = m.get("frequency"), m.get("impressions", 0)
    if freq and imp >= MIN_IMPRESSIONS:
        if freq > 4:
            flags.append(f"frequency {freq} — above 4: the critical fatigue band for cold audiences")
        elif freq >= 2.5:
            flags.append(f"frequency {freq} — 2.5-4: the warning fatigue band for cold audiences")
    prev, change = cmp.get("previous") or {}, cmp.get("change_pct") or {}
    if imp >= MIN_IMPRESSIONS and prev:
        if (change.get("ctr_link_pct") or 0) <= -20:
            flags.append(f"link CTR {change['ctr_link_pct']}% against the previous period")
        if (change.get("cpm") or 0) >= 30:
            flags.append(f"CPM +{change['cpm']}% against the previous period")
        if (change.get("cost_per_result") or 0) >= 50 and (m.get("result") or {}).get("count", 0) >= 5:
            flags.append(f"cost per result +{change['cost_per_result']}% against the previous period")
    result = m.get("result")
    if result and m.get("spend", 0) > 0 and not result["count"]:
        flags.append(f"{api.money(m['spend'], cur)} spent, 0 {result['name']} in the period")
    return flags


def _budget(obj: dict, cur: str):
    if str(obj.get("daily_budget") or "0") != "0":
        return f"{api.money(api.major(obj['daily_budget'], cur), cur)} / day"
    if str(obj.get("lifetime_budget") or "0") != "0":
        return f"{api.money(api.major(obj['lifetime_budget'], cur), cur)} total"
    return None


def _day(value) -> str | None:
    """YYYY-MM-DD, or None for no date — Meta gives a campaign that was never scheduled the epoch (1969 / 1970)."""
    day = str(value)[:10] if value else ""
    return day if day and day[:4] not in ("1969", "1970") else None


def _targeting(t: dict) -> str | None:
    if not t:
        return None
    geo = t.get("geo_locations") or {}
    places = [c.get("name") or c.get("key") for c in geo.get("cities") or []]
    places += [r.get("name") or r.get("key") for r in geo.get("regions") or []]
    places += geo.get("countries") or []
    parts = [", ".join(str(p) for p in places if p) or None,
             f"{t.get('age_min', 18)}-{t.get('age_max', 65)}",
             {1: "men", 2: "women"}.get((t.get("genders") or [0])[0], "all genders")]
    if t.get("custom_audiences"):
        parts.append(f"{len(t['custom_audiences'])} custom audience(s)")
    interests = sum(len(spec.get("interests") or []) for spec in t.get("flexible_spec") or [])
    if interests:
        parts.append(f"{interests} interest(s)")
    if (t.get("targeting_automation") or {}).get("advantage_audience") == 1:
        parts.append("Advantage+ audience on")
    if t.get("publisher_platforms"):
        parts.append("placements: " + ", ".join(t["publisher_platforms"]))
    return " · ".join(p for p in parts if p)


def _window(args: dict, tz) -> tuple:
    today = datetime.now(tz).date()
    if args.get("since"):
        since = date.fromisoformat(str(args["since"]))
        until = date.fromisoformat(str(args["until"])) if args.get("until") else today
    else:
        try:
            days = max(1, min(int(args.get("days") or 7), MAX_DAYS))
        except (TypeError, ValueError):
            days = 7
        until = today if args.get("include_today") else today - timedelta(days=1)
        since = until - timedelta(days=days - 1)
    if until < since:
        raise ValueError("until is before since")
    length = (until - since).days + 1
    prev_until = since - timedelta(days=1)
    return (since, until), (prev_until - timedelta(days=length - 1), prev_until)


def _insights(act: str, level: str, rng: tuple, ids: list, breakdowns: str | None = None) -> list:
    # Meta gives no reach by the hour of the day
    params = {"level": level, "fields": INSIGHT_FIELDS if not breakdowns else
              "spend,impressions,inline_link_clicks,actions" if breakdowns == BREAKDOWNS["hour"] else
              "spend,impressions,reach,inline_link_clicks,actions",
              "time_range": {"since": rng[0].isoformat(), "until": rng[1].isoformat()}, "limit": 500}
    if ids:
        params["filtering"] = [{"field": "campaign.id", "operator": "IN", "value": ids}]
    if breakdowns:
        params["breakdowns"] = breakdowns
    return api.get_all(f"{act}/insights", pages=4, **params)


def _hours(items: list) -> dict:
    """The hours of the day read for "when to run an ad" (the ad account's time zone): the people the ads brought
    (leads and Direct conversations) in each hour, the hours that hold most of them, the cheapest run of hours and
    the hours that spend with nothing coming. Facts for the decision, not a schedule."""
    rows = []
    for i in items:
        hour = str(i.get("segment") or "")[:2]
        if not hour.isdigit():
            continue
        people = sum(int(i.get(label) or 0) for label, _one, _types in PEOPLE)
        rows.append({"hour": int(hour), "spend": float(i.get("spend") or 0), "people": people})
    total, spent = sum(r["people"] for r in rows), sum(r["spend"] for r in rows)
    out = {"time_zone": "the ad account's", "people_total": total,
           "by_hour": [{"hour": f"{r['hour']:02d}:00", "people": r["people"], "spend": round(r["spend"], 2),
                        "cost_per_person": round(r["spend"] / r["people"], 2) if r["people"] else None} for r in rows]}
    if total < 30:
        out["note"] = (f"only {total} people in these days: too few to choose hours by — take 30-90 days, or run the "
                       "ad all day and read this again")
        return out
    best = sorted(rows, key=lambda r: -r["people"])
    top, held = [], 0
    for r in best:                                   # the fewest hours that hold 60% of the people
        top.append(r["hour"])
        held += r["people"]
        if held >= total * 0.6:
            break
    out["busiest_hours"] = [f"{h:02d}:00" for h in sorted(top)]
    out["busiest_share_pct"] = round(held / total * 100)
    out["first_to_last_busy"] = f"{min(top):02d}:00-{max(top) + 1:02d}:00"
    usual = spent / total if total else 0
    out["dead_hours"] = [f"{r['hour']:02d}:00" for r in rows
                         if r["spend"] >= spent * 0.02 and (not r["people"] or r["spend"] / r["people"] > usual * 2)]
    out["note"] = ("busiest_hours hold busiest_share_pct of the people the ads brought; dead_hours spent at least 2% "
                   "of the money with nobody coming or at over twice the usual cost. An hour is when the person saw "
                   "the ad and wrote, in the ad account's time zone. Meta spreads a daily budget by itself: a schedule "
                   "by hours needs a lifetime budget — the targetolog decides.")
    return out


def _objects(act: str, edge: str, full: str, minimal: str) -> dict:
    try:
        rows = api.get_all(f"{act}/{edge}", pages=3, fields=full, limit=200)
    except api.ApiError as exc:
        if exc.code != 100 or "field" not in str(exc).lower():
            raise
        rows = api.get_all(f"{act}/{edge}", pages=3, fields=minimal, limit=200)
    return {r["id"]: r for r in rows if r.get("id")}


def _zone(name: str):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        from datetime import timezone
        return timezone.utc


def ads_report(args: dict, **kwargs) -> str:
    args = args or {}
    try:
        s = api.require("token", "account")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    level = args.get("level") if args.get("level") in ("campaign", "adset", "ad") else "campaign"
    ids = [str(i).strip() for i in args.get("campaign_ids") or [] if str(i).strip()]
    try:
        limit = max(1, min(int(args.get("limit") or 20), 50))
    except (TypeError, ValueError):
        limit = 20
    try:
        acct = api.account()
        cur = acct.get("currency", "USD")
        rng, prev_rng = _window(args, _zone(acct.get("timezone", "UTC")))
        act = s["account"]
        campaigns = _objects(act, "campaigns", CAMPAIGN_FIELDS, CAMPAIGN_MIN)
        adsets = _objects(act, "adsets", ADSET_FIELDS, ADSET_MIN)
        ads = _objects(act, "ads", AD_FIELDS, AD_MIN) if level == "ad" else {}
        rows_now = _insights(act, level, rng, ids)
        rows_prev = _insights(act, level, prev_rng, ids) if args.get("compare", True) else []
        totals_now = _insights(act, "account", rng, ids)
        totals_prev = _insights(act, "account", prev_rng, ids) if args.get("compare", True) else []
        breakdown = None
        if args.get("breakdown") in BREAKDOWNS:
            breakdown = (args["breakdown"], _insights(act, "account", rng, ids, BREAKDOWNS[args["breakdown"]]))
    except ValueError as exc:
        return fail(f"Bad date: {exc} (use YYYY-MM-DD)")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    except api.ApiError as exc:
        return fail(api.explain(exc))

    goals_by_campaign = {}
    for a in adsets.values():
        goals_by_campaign.setdefault(a.get("campaign_id"), set()).add(a.get("optimization_goal"))

    def goal_of(row_id: str):
        if level == "campaign":
            goals = goals_by_campaign.get(row_id) or set()
            return next(iter(goals)) if len(goals) == 1 else None
        adset = adsets.get(row_id) if level == "adset" else adsets.get((ads.get(row_id) or {}).get("adset_id"))
        return (adset or {}).get("optimization_goal")

    def over(oid: str, obj: dict) -> bool:
        """Switched on in Meta, but its days are over: Meta keeps ACTIVE on a campaign whose ad sets all ended."""
        if obj.get("effective_status") != "ACTIVE":
            return False
        now = datetime.now().astimezone()
        def past(text) -> bool:
            try:
                return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%S%z") <= now
            except (TypeError, ValueError):
                return False
        if level == "campaign":
            if past(obj.get("stop_time")):
                return True
            sets = [a for a in adsets.values() if a.get("campaign_id") == oid and a.get("effective_status") == "ACTIVE"]
            return bool(sets) and all(past(a.get("end_time")) for a in sets)
        adset = obj if level == "adset" else adsets.get(obj.get("adset_id")) or {}
        return past(adset.get("end_time"))

    key = {"campaign": "campaign_id", "adset": "adset_id", "ad": "ad_id"}[level]
    objects = {"campaign": campaigns, "adset": adsets, "ad": ads}[level]
    now_by_id = {r.get(key): r for r in rows_now}
    prev_by_id = {r.get(key): r for r in rows_prev}
    wanted = set(now_by_id)
    for oid, obj in objects.items():
        in_scope = not ids or obj.get("campaign_id", oid) in ids
        if in_scope and ((obj.get("effective_status") in LIVE and not over(oid, obj)) or args.get("include_paused")):
            wanted.add(oid)

    rows = []
    for oid in wanted:
        obj, ins = objects.get(oid) or {}, now_by_id.get(oid) or {}
        goal = goal_of(oid)
        m = _metrics(ins, goal)
        cmp = _compare(m, _metrics(prev_by_id[oid], goal) if oid in prev_by_id else None)
        adset = adsets.get(oid) if level == "adset" else adsets.get(obj.get("adset_id")) if level == "ad" else None
        learning = ((adset or {}).get("learning_stage_info") or {}).get("status")
        status = obj.get("effective_status")
        if over(oid, obj):                       # never reported as running: nothing of it is shown any more
            status = "ENDED"
        row = {"id": oid, "name": obj.get("name") or ins.get(f"{level}_name"), "status": status,
               "goal": goal or (", ".join(sorted(g for g in goals_by_campaign.get(oid, []) if g)) or None),
               "objective": (campaigns.get(obj.get("campaign_id", oid)) or {}).get("objective") or ins.get("objective"),
               **m, **cmp}
        if level == "campaign":
            row["budget"] = _budget(obj, cur) or "ad set budgets"
            row["dates"] = f"{_day(obj.get('start_time')) or '?'} → {_day(obj.get('stop_time')) or 'ongoing'}"
        else:
            row["campaign"] = (campaigns.get(obj.get("campaign_id")) or {}).get("name") or ins.get("campaign_name")
        if level == "adset":
            row["budget"] = _budget(obj, cur)
            row["dates"] = f"{_day(obj.get('start_time')) or '?'} → {_day(obj.get('end_time')) or 'ongoing'}"
            row["audience"] = _targeting(obj.get("targeting") or {})
            row["learning"] = learning
        if level == "ad":
            creative = obj.get("creative") or {}
            row["adset"] = (adsets.get(obj.get("adset_id")) or {}).get("name") or ins.get("adset_name")
            row["creative"] = {k: v for k, v in {"title": clip(creative.get("title"), 100),
                                                 "text": clip(creative.get("body"), 250),
                                                 "instagram_post": creative.get("instagram_permalink_url"),
                                                 "thumbnail": creative.get("thumbnail_url")}.items() if v}
            if obj.get("ad_review_feedback"):
                row["review_feedback"] = obj["ad_review_feedback"]
        row["flags"] = _flags(m, cmp, status, learning, cur)
        rows.append({k: v for k, v in row.items() if v not in (None, "", [], {})})
    rows.sort(key=lambda r: (-r.get("spend", 0), r.get("name") or ""))

    # one result for the totals only when everything that spent in the period optimizes for the same goal
    spent_goals = {r.get("goal") for r in rows if r.get("spend", 0) > 0}
    total_goal = next(iter(spent_goals)) if len(spent_goals) == 1 else None
    if total_goal not in RESULTS and total_goal not in ("REACH", "IMPRESSIONS"):
        total_goal = None
    totals = _metrics(totals_now[0] if totals_now else {}, total_goal)
    totals.update(_compare(totals, _metrics(totals_prev[0], total_goal) if totals_prev else None))

    out = {"success": True, "account": acct, "currency": cur,
           "period": {"since": rng[0].isoformat(), "until": rng[1].isoformat(), "days": (rng[1] - rng[0]).days + 1,
                      "previous": {"since": prev_rng[0].isoformat(), "until": prev_rng[1].isoformat()}},
           "totals": totals, "level": level, "rows_total": len(rows), "rows": rows[:limit]}
    if ids:
        out["campaign_ids"] = ids
    if breakdown:
        name, brows = breakdown
        spend_all = sum(_num(r.get("spend")) for r in brows) or 0
        dims = BREAKDOWNS[name].split(",")
        items = []
        # the hours of the day: all 24 in their order (the ad account's time zone); the rest: the 15 that spent most
        ordered = sorted(brows, key=lambda r: str(r.get(dims[0]) or "")) if name == "hour" else \
            sorted(brows, key=lambda r: -_num(r.get("spend")))[:15]
        for r in ordered:
            m = _metrics(r, total_goal)
            m["segment"] = " · ".join(str(r.get(d)) for d in dims if r.get(d))
            m["spend_share_pct"] = round(_num(r.get("spend")) / spend_all * 100, 1) if spend_all else None
            acts = _actions(r)
            for label, one, types in PEOPLE:
                count = next((acts[t] for t in types if t in acts), 0)
                if count:
                    m[label] = int(count)
                    m[f"cost_per_{one}"] = round(m["spend"] / count, 2)
            items.append({k: v for k, v in m.items() if v is not None})
        out["breakdown"] = {"by": name, "segments": items}
        cheapest = {}
        for label, one, _ in PEOPLE:            # the segments where one cost least, with enough of them to trust
            enough = sorted((i for i in items if i.get(label, 0) >= MIN_SEGMENT_RESULTS),
                            key=lambda i: i[f"cost_per_{one}"])
            if enough:
                cheapest[label] = [{"segment": i["segment"], label: i[label], f"cost_per_{one}": i[f"cost_per_{one}"]}
                                   for i in enough[:3]]
        if name == "hour":                       # when the people the ads bring write: the hours to run an ad in
            out["breakdown"]["hours"] = _hours(items)
        if cheapest:
            out["breakdown"]["cheapest"] = cheapest
            out["breakdown"]["note"] = (f"cheapest: segments with at least {MIN_SEGMENT_RESULTS} leads or "
                                        "conversations; a segment without the number has none Meta counted (Meta "
                                        "does not split Direct conversations by region) — unknown, not 0.")
    boosts = store.recent(10)
    if boosts:
        out["boosts"] = boosts
    out["notes"] = ["Results use Meta's own attribution (by default 7-day click / 1-day view) and the account's "
                    "time zone; today's partial day is excluded unless include_today.",
                    "flags are facts for the ads-analysis decision rules, not verdicts."]
    if acct.get("amount_spent_lifetime") == 0:
        out["never_spent"] = True
        out["notes"].insert(0, "This ad account has never spent anything (lifetime spend 0): no ad has ever run in "
                               "it, whatever the period — say so at once, a longer period shows nothing more. Earlier "
                               "ads, if the client ran any, were in another ad account or made with Instagram's own "
                               "Boost button, and are not visible here.")
    if not total_goal and len(spent_goals) > 1:
        out["notes"].append("Campaigns optimize for different goals, so the totals have no single result — read the "
                            "result of each row.")
    return json.dumps(out, ensure_ascii=False)


def ads_pause(args: dict, **kwargs) -> str:
    """Pause one campaign, ad set or ad. Stops spending; pausing does not reset learning (editing does)."""
    args = args or {}
    oid = str(args.get("id") or "").strip()
    if not oid.isdigit():
        return fail("Give id — the campaign, ad set or ad id from ads_report.")
    try:
        api.require("token", "account")
        obj = api.get(oid, fields="name,status,effective_status")
        if obj.get("status") == "PAUSED":
            return json.dumps({"success": True, "id": oid, "name": obj.get("name"), "status": "PAUSED",
                               "note": "It was already paused."}, ensure_ascii=False)
        api.post(oid, status="PAUSED")
        after = api.get(oid, fields="status,effective_status")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    except api.ApiError as exc:
        return fail(api.explain(exc))
    store.log_action("pause", oid, {"name": obj.get("name"), "was": obj.get("effective_status"),
                                    "reason": clip(args.get("reason"), 300)})
    return json.dumps({"success": True, "id": oid, "name": obj.get("name"), "was": obj.get("effective_status"),
                       "now": after.get("effective_status") or after.get("status"),
                       "note": "Spending stopped. Resuming is done in Ads Manager (this team has no resume tool)."},
                      ensure_ascii=False)


def ads_audiences(args: dict, **kwargs) -> str:
    """The ad account's custom and lookalike audiences (read-only)."""
    try:
        s = api.require("token", "account")
        rows = api.get(f"{s['account']}/customaudiences", limit=200,
                       fields="name,subtype,approximate_count_lower_bound,approximate_count_upper_bound,time_updated"
                       ).get("data") or []
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    except api.ApiError as exc:
        return fail(api.explain(exc))
    kinds = {"IG_BUSINESS": "Instagram'da ta'sir qilganlar", "ENGAGEMENT": "faollik", "CUSTOM": "mijozlar ro'yxati",
             "LOOKALIKE": "o'xshash auditoriya", "WEBSITE": "sayt tashrifchilari", "VIDEO": "video ko'rganlar"}
    out = [{"id": r["id"], "name": r.get("name"), "kind": kinds.get(r.get("subtype"), r.get("subtype")),
            "size_from": r.get("approximate_count_lower_bound"), "size_to": r.get("approximate_count_upper_bound")}
           for r in rows]
    return json.dumps({"success": True, "audiences": out,
                       "note": "size -1 = Meta is still counting or the audience is too small to show"},
                      ensure_ascii=False)
