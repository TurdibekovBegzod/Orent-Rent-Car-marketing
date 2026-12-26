"""What the ads brought in money (sales.py): the operations centre's rentals read from its snapshot file — a made-up
one here; nothing reaches that system, Meta or the Central Bank."""

import json
import os
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.test import SimpleTestCase, override_settings

from . import sales

D = date(2026, 12, 20)
FIRST = (D - timedelta(days=5)).isoformat()             # the day the count starts


def day(n: int) -> str:
    return (D - timedelta(days=n)).isoformat()


# the ad account each day: 50 a day and 10 people; the days before the first one are not set against the sales
ADS = {"currency": "USD", "totals": {"spend": 400.0, "people": 80}, "previous": {"spend": 200.0},
       "days": [{"day": day(n), "spend": 50.0, "leads": 4, "conversations": 6, "clicks": 0} for n in range(7, -1, -1)]}
ROWS = [
    {"day": day(1), "total": 12_000_000, "status": "completed", "channel": "Target", "lead": ""},         # the seller's mark
    {"day": day(2), "total": 24_000_000, "status": "active", "channel": "Instagram", "lead": "instagram"},  # Direct, from an ad
    {"day": day(3), "total": 6_000_000, "status": "completed", "channel": "", "lead": "form"},             # a lead form's
    {"day": day(3), "total": 9_000_000, "status": "cancelled", "channel": "Target", "lead": ""},           # never a sale
    {"day": day(3), "total": 8_000_000, "status": "completed", "channel": "Instagram", "lead": "other"},   # wrote by themselves
    {"day": day(4), "total": 5_000_000, "status": "completed", "channel": "Instagram", "lead": ""},        # nothing says an ad
    {"day": day(4), "total": 7_000_000, "status": "completed", "channel": "Doimiy mijoz", "lead": ""},
    {"day": day(6), "total": 30_000_000, "status": "completed", "channel": "Target", "lead": ""},          # before the first day
]


REQUESTS = [{"day": day(1), "kind": "form", "stage": "new"}, {"day": day(2), "kind": "instagram", "stage": "won"},
            {"day": day(2), "kind": "form", "stage": "lost"}, {"day": day(3), "kind": "form", "stage": "offer"},
            {"day": day(9), "kind": "form", "stage": "new"}]                                   # before the first day


class SalesTests(SimpleTestCase):
    def setUp(self) -> None:
        folder = tempfile.mkdtemp()
        self.path = os.path.join(folder, "sales.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"at": 1.0, "usd_rate": 11800, "sales": ROWS, "requests": REQUESTS}, f)
        sales._file.update(mtime=None, data=None)
        sales._rate.update(at=0.0, value=None)
        p = mock.patch.object(sales, "_fetch_rate", return_value=12000.0)
        self.bank = p.start()
        self.addCleanup(p.stop)

    def block(self, since=D - timedelta(days=7), until=D):
        length = (until - since).days + 1
        with override_settings(ORIENT_SALES_FILE=self.path, USD_RATE="", ROMI_SINCE=FIRST):
            return sales.block(since, until, (since - timedelta(days=length), since - timedelta(days=1)), ADS)

    def test_only_what_is_known_to_be_the_ads_is_counted_by_its_tags(self) -> None:
        got = self.block()
        w = got["ways"]["target"]
        self.assertEqual((w["sales"], w["revenue"], w["revenue_money"]), (3, 42_000_000, 3500.0))
        self.assertEqual([(c["channel"], c["sales"]) for c in w["channels"]],
                         [("#target #instagram", 1), ("#target", 1), ("#target #lead", 1)])
        # set against the spend of the days counted: 6 days from the first one, 50 a day
        self.assertEqual((got["spend"], got["people"], got["since"]), (300.0, 60, FIRST))
        self.assertEqual((w["romi_pct"], w["net"], w["cost_per_sale"], w["share_pct"]), (1067, 3200.0, 100.0, 5.0))
        self.assertEqual((got["all"], got["unmarked"]), (6, 3))             # «Instagram» alone and a regular: not the ads'
        self.assertEqual((got["usd_rate"], got["rate_source"]), (12000.0, "cbu"))
        f = got["funnel"]                                                   # the ads' own requests of those days
        self.assertEqual((f["requests"], f["kinds"]), (4, {"#target #lead": 3, "#target #instagram": 1}))
        self.assertEqual({s["key"]: s["count"] for s in f["stages"] if s["count"]}, {"new": 1, "offer": 1, "won": 1, "lost": 1})
        self.assertEqual((f["sales"], f["cancelled"], f["cancelled_sum"]), (3, 1, 9_000_000))

    def test_before_the_first_day_it_is_zero(self) -> None:
        got = self.block(D - timedelta(days=20), D - timedelta(days=6))     # all of it before the first day
        w = got["ways"]["target"]
        self.assertEqual((w["sales"], w["revenue"], w["romi_pct"], w["net"]), (0, 0, None, None))
        self.assertEqual((got["spend"], got["people"], got["all"]), (None, 0, 0))

    def test_the_rate_set_on_the_panel_comes_first_and_the_centres_last(self) -> None:
        with override_settings(ORIENT_SALES_FILE=self.path, USD_RATE="12 500"):
            self.assertEqual(sales.rate({"usd_rate": 11800}), (12500.0, "set"))
        self.bank.return_value = None
        sales._rate.update(at=0.0, value=None)
        self.assertEqual(self.block()["rate_source"], "centre")             # the bank did not answer
        self.assertEqual(self.bank.call_count, 1)

    def test_no_rate_or_no_snapshot_is_said_not_guessed(self) -> None:
        self.bank.return_value = None
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"at": 1.0, "usd_rate": None, "sales": ROWS}, f)
        os.utime(self.path, (5, 5))
        w = self.block()["ways"]["target"]
        self.assertEqual((w["sales"], w["revenue"]), (3, 42_000_000))
        self.assertEqual((w["revenue_money"], w["romi_pct"], w["net"]), (None, None, None))
        with override_settings(ORIENT_SALES_FILE=""):
            self.assertIsNone(sales.block(D, D, (D, D), ADS))


class HermesFunnelTests(SimpleTestCase):
    """The analyst's sales_funnel reads this: numbers only, and only with Hermes' key."""

    def test_the_span_asked_is_read_and_shaped(self) -> None:
        from . import analytics, hermes

        way = {"sales": 2, "revenue": 18_000_000, "revenue_money": 1500.0, "romi_pct": 275, "net": 1100.0,
               "cost_per_sale": 200.0, "avg_check": 750.0, "share_pct": 0.4, "channels": [{"channel": "#target", "sales": 2}],
               "previous": {"sales": 1}}
        got = {"brand": "Orient", "since": "2026-12-26", "until": "2026-12-30", "days": 5, "errors": [],
               "ads": {"totals": {"spend": 400.0, "people": 500, "leads": 3}},
               "sales": {"since": "2026-12-26", "currency": "USD", "usd_rate": 12000.0, "rate_source": "cbu", "spend": 400.0,
                         "people": 500, "all": 9, "unmarked": 7, "funnel": {"requests": 4}, "ways": {"target": way}}}
        with mock.patch.object(analytics, "period", return_value=got) as period, \
                mock.patch("marketing.views.settings_env", return_value={}), \
                mock.patch.object(analytics, "_today", return_value=date(2026, 12, 30)):
            out = hermes.funnel({"since": "2026-12-26", "until": "2026-12-30"})
            self.assertEqual(period.call_args.args[2:], (date(2026, 12, 26), date(2026, 12, 30)))
            self.assertEqual(hermes.funnel({"since": "2026-12-30", "until": "2026-12-26"})["found"], False)   # the wrong way round
        self.assertEqual((out["found"], out["counted_from"], out["sales"]["romi_pct"], out["funnel"], out["by_tag"]),
                         (True, "2026-12-26", 275, {"requests": 4}, [{"channel": "#target", "sales": 2}]))
        self.assertEqual((out["rentals_in_span"], out["rentals_without_target"], out["ad_account_whole_span"]["leads"]), (9, 7, 3))
        self.assertNotIn("channels", out["sales"])
        got["sales"] = None
        with mock.patch.object(analytics, "period", return_value=got), mock.patch("marketing.views.settings_env", return_value={}):
            self.assertEqual(hermes.funnel({"days": 7})["found"], False)        # no snapshot: said, not guessed


class IdleTests(SimpleTestCase):
    """The cars that stand idle, a row for each model (sales.idle)."""

    def test_models_with_cars_that_stand_idle(self) -> None:
        car = lambda model, rented, days, rate=500_000, ahead=False: {  # noqa: E731
            "make": "Chevrolet", "model": model, "class": "Komfort", "color": "oq", "year": 2024, "daily_rate": rate,
            "rented": rented, "booked_ahead": ahead, "idle_days": days, "rentals_30d": 0 if days and days > 30 else 2}
        fleet = [car("Gentra", False, 150), car("Gentra", False, 66), car("Gentra", True, 0), car("Gentra", False, 2),
                 car("Monza", False, 109), car("Onix", True, 0), car("Urus", False, None, 25_000_000),
                 # no rental for 90 days, yet its tracker shows it driving 28 days of 30: in use, not standing
                 {**car("Cobalt", False, 90), "km_30d": 1865, "moved_days_30d": 28},
                 {**car("Equinox", False, 48), "km_30d": 21, "moved_days_30d": 0}]
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "sales.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"at": 1.0, "sales": [], "fleet": fleet}, f)
        sales._file.update(mtime=None, data=None)
        with override_settings(ORIENT_SALES_FILE=path):
            got = sales.idle(7)
            month = sales.idle(100)
        self.assertEqual((got["fleet"], got["rented_now"], got["idle_cars"]), (9, 2, 5))
        self.assertNotIn("Cobalt", {m["model"] for m in got["models"]})                      # driven: not idle
        self.assertEqual(got["driven_without_rental"]["cars"], 1)
        self.assertEqual(got["driven_without_rental"]["models"][0]["cars"],
                         [{"no_rental_days": 90, "km_30d": 1865, "moved_days_30d": 28}])
        rows = {m["model"]: m for m in got["models"]}
        self.assertEqual([m["model"] for m in got["models"]], ["Gentra", "Monza", "Equinox", "Urus"])   # the longest first
        self.assertEqual((rows["Gentra"]["cars"], rows["Gentra"]["idle"], rows["Gentra"]["rented_now"],
                          rows["Gentra"]["idle_days"], rows["Gentra"]["all_idle"]), (4, 2, 1, [150, 66], False))
        self.assertEqual((rows["Urus"]["never_rented"], rows["Monza"]["all_idle"]), (1, True))
        self.assertNotIn("Onix", rows)                                                        # out on a rental
        self.assertEqual([m["model"] for m in month["models"]], ["Gentra", "Monza", "Urus"])   # 150 and 109 days, and never
        with override_settings(ORIENT_SALES_FILE=""):
            self.assertIsNone(sales.idle())
