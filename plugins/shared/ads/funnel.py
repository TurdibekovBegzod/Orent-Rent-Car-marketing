"""sales_funnel — what the client's ads brought in money, read from the client's panel (which counts it from the
operations centre's own rentals): the #target funnel between two days — the requests written, where each stands, the
rentals sold and called off — the revenue, ROMI and what is left once the ad spend is taken off. Numbers only: the
panel gives no customer's name or phone, and nothing is changed anywhere.

POST {PANEL_URL}/api/hermes/funnel with `Authorization: Bearer PANEL_KEY` (both in the team's data/.env)."""

import json
import urllib.error
import urllib.request

from ..common.env import team_env

TIMEOUT = 60                      # the panel reads Meta for those days (a few seconds; ten minutes kept)


def _fail(error: str, **more) -> str:
    return json.dumps({"success": False, "error": error, **more}, ensure_ascii=False)


def _ask(path: str, body: dict, how: str) -> str:
    url, key = team_env("PANEL_URL").strip().rstrip("/"), team_env("PANEL_KEY").strip()
    if not (url.startswith("http") and key):
        return _fail("The client's panel is not connected (PANEL_URL / PANEL_KEY): it cannot be read.", connected=False)
    req = urllib.request.Request(f"{url}/api/hermes/{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            got = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return _fail(f"The panel refused ({exc.code}).")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return _fail(f"The panel did not answer ({type(exc).__name__}). Say so; do not guess the numbers.")
    if not got.get("found"):
        return _fail(str(got.get("error") or "The panel has nothing for this."))
    got.pop("ok", None)
    got.pop("found", None)
    return json.dumps({"success": True, **got, "how_to_read": how}, ensure_ascii=False)


def sales_funnel(args: dict, **kwargs) -> str:
    args = args or {}
    return _ask("funnel", {k: args[k] for k in ("since", "until", "days") if args.get(k)}, HOW)


def idle_cars(args: dict, **kwargs) -> str:
    """The fleet's cars that stand idle — what to advertise. Read-only; no plate, owner or customer."""
    args = args or {}
    return _ask("idle", {"min_days": args["min_days"]} if args.get("min_days") else {}, HOW_IDLE)


HOW_IDLE = ("One row per model, the longest-standing first. cars = how many of the model work in the fleet; "
            "rented_now = out on a rental now; idle = not rented and standing min_days or more; idle_days = days "
            "since each idle car's last rental ended; never_rented = cars with no rental at all; all_idle = every "
            "car of the model stands; booked_ahead = idle cars with a rental booked ahead; rentals_30d = the "
            "model's rentals in the last 30 days; daily_rate is so'm a day. Only the operations centre's rentals "
            "are known: a car kept back, lent another way or under repair without its status changed still reads "
            "as idle — say so. Never state money lost; idle days x daily price is at most what it could have earned. "
            "A car counts as idle only when it has no rental AND its GPS tracker shows it standing. "
            "`driven_without_rental` lists the cars that have no rental written for min_days or more but drive (10 "
            "or more days moving, or 500 km and more, in the last 30 days: km_30d, moved_days_30d): they are in use "
            "without a rental in the system — NOT idle, never advised for an ad; report them apart, as cars whose "
            "use the owner should check. no_tracker = idle cars with no tracker data (their standing is by rentals "
            "alone).")


HOW = ("Only what is known to be the ads' is counted, found by #target: '#target #instagram' = the customer wrote in "
       "Instagram Direct from an ad; '#target #lead' = a lead form; '#target' = the seller marked the rental's channel "
       "Target. Counting starts on `counted_from`; before it everything is zero by the owner's decision, not because "
       "nothing was sold. `ad_spend_counted` is the ad spend of the counted days only (ROMI and net are against it); "
       "`ad_account_whole_span` is the whole span's. revenue is in so'm; revenue_money, net, cost_per_sale and "
       "avg_check are in `currency` at `usd_rate`. romi_pct = (revenue_money - ad_spend_counted) / ad_spend_counted "
       "x 100; net = revenue_money - ad_spend_counted; null = cannot be told (no spend or no rate), never zero. "
       "funnel.stages are the requests' stages in the operations centre: new, contacted, offer, booked, won, lost. "
       "`rentals_without_target` rentals of the span carry no #target and are counted nowhere. There is no split by "
       "campaign or ad: a rental does not say which ad its customer came from.")
