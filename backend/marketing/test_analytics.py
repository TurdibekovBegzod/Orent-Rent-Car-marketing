"""Marketing → Analytics read from Meta (analytics.py), with Meta answered by a fake: nothing reaches Meta."""

from datetime import timedelta
from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from . import analytics, graph, vault
from .graph import MetaError
from .models import AnalyticsSnapshot, SavedBrand
from .tests import ORIENT, MAIN_TOKEN, keep_brand
from .views import settings_env

IG = ORIENT["ig_user_id"]
ACT = "act_" + ORIENT["ad_account_id"]


def _stamp(days_ago: float) -> str:
    return (timezone.now() - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S+0000")


MEDIA_1 = [
    {"id": "r1", "caption": "Aliment miqdori", "media_type": "VIDEO", "media_product_type": "REELS",
     "timestamp": _stamp(2), "like_count": 40, "comments_count": 4, "permalink": "https://www.instagram.com/reel/r1/"},
    {"id": "p1", "caption": "Meros", "media_type": "IMAGE", "media_product_type": "FEED",
     "timestamp": _stamp(5), "like_count": 20, "comments_count": 2, "permalink": "https://www.instagram.com/p/p1/"},
]
MEDIA_2 = [
    {"id": "r2", "caption": "Sud oldidan", "media_type": "VIDEO", "media_product_type": "REELS",
     "timestamp": _stamp(12), "like_count": 30, "comments_count": 1, "permalink": "https://www.instagram.com/reel/r2/"},
    {"id": "r3", "caption": "Old reel", "media_type": "VIDEO", "media_product_type": "REELS",
     "timestamp": _stamp(200), "like_count": 9, "comments_count": 0, "permalink": "https://www.instagram.com/reel/r3/",
     "is_shared_to_feed": False},
]


def rebrand(**fields: Any) -> None:
    """The brand changed on the page (the same key, new fields or token)."""
    SavedBrand.objects.filter(key="orient").delete()
    keep_brand("orient", **fields)


class FakeGraph:
    """Meta's answers to the calls analytics.py makes; every call is noted."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def __call__(self, method: str, path: str, token: Any, env: Any, *, host: str = "", **p: Any) -> Dict[str, Any]:
        self.calls.append({"method": method, "path": path, "token": token, **p})
        assert method == "GET", "analytics only reads"
        day = lambda n: (timezone.now() - timedelta(days=n)).strftime("%Y-%m-%dT07:00:00+0000")  # noqa: E731
        if path == IG and "business_discovery" in str(p.get("fields")):
            return {"business_discovery": {"username": "legal_partners.uz", "followers_count": 3000, "media": {
                "data": [{"caption": "Rival post", "like_count": 90, "timestamp": _stamp(3),
                          "permalink": "https://www.instagram.com/p/x/"}]}}}
        if path == IG:
            return {"username": "orientrentcar", "followers_count": 1200, "media_count": 4}
        if path == f"{IG}/insights":
            metric = p.get("metric")
            if metric == "follower_demographics":
                rows = {"age": [["25-34", 60], ["18-24", 40]], "gender": [["F", 70], ["M", 30]],
                        "city": [["Tashkent, Uzbekistan", 80], ["Samarkand, Uzbekistan", 20]]}[p["breakdown"]]
                return {"data": [{"total_value": {"breakdowns": [{"results": [
                    {"dimension_values": [k], "value": v} for k, v in rows]}]}}]}
            if p.get("metric_type") == "total_value":
                return {"data": [{"total_value": {"value": {"reach": 5000, "views": 9000}[metric]}}]}
            values = {"reach": [300, 400, 500], "follower_count": [5, 7, 3]}[metric]
            return {"data": [{"values": [{"value": v, "end_time": day(3 - i)} for i, v in enumerate(values)]}]}
        if path == f"{IG}/media":
            if p.get("after") == "c1":
                return {"data": MEDIA_2, "paging": {"cursors": {"after": "c2"}}}
            return {"data": MEDIA_1, "paging": {"cursors": {"after": "c1"}, "next": "https://graph.facebook.com/next"}}
        if path == "r1/insights":
            return {"data": [{"name": n, "values": [{"value": v}]} for n, v in
                             (("views", 1500), ("reach", 1100), ("likes", 41), ("comments", 4), ("saved", 12),
                              ("shares", 6), ("ig_reels_avg_watch_time", 9400))]}
        if path == "r2/insights":
            if p["metric"] != "ig_reels_avg_watch_time":
                raise MetaError("(#100) metric views is not supported")
            return {"data": [{"name": "ig_reels_avg_watch_time", "values": [{"value": 5000}]}]}
        if path == "r3/insights":
            raise MetaError("(#10) Media posted before business account conversion")
        if path == ACT:
            return {"currency": "USD", "name": "ORIENT"}
        if path == f"{ACT}/campaigns":
            return {"data": [
                {"id": "c1", "name": "Lead form", "effective_status": "ACTIVE", "objective": "OUTCOME_LEADS",
                 "daily_budget": "1500"},
                {"id": "c2", "name": "Direct", "effective_status": "ACTIVE", "objective": "OUTCOME_ENGAGEMENT"},
                {"id": "c3", "name": "Old", "effective_status": "PAUSED", "objective": "OUTCOME_TRAFFIC"},
            ]}
        if path == f"{ACT}/insights":
            if p.get("level") == "campaign":
                return {"data": [{"campaign_id": "c1", "campaign_name": "Lead form", "spend": "60.00",
                                  "impressions": "9000", "clicks": "200", "reach": "4000", "ctr": "2.2",
                                  "frequency": "3.4", "actions": [{"action_type": "lead", "value": "12"}]}]}
            if p.get("time_increment"):
                return {"data": [{"date_start": (timezone.localdate() - timedelta(days=3)).isoformat(), "spend": "2.00",
                                  "actions": [{"action_type": "lead", "value": "1"}]}]}
            return {"data": [{"spend": "60.00", "impressions": "9000", "clicks": "200", "reach": "4000", "ctr": "2.2",
                              "actions": [{"action_type": "lead", "value": "12"}, {"action_type": "link_click", "value": "90"},
                                          {"action_type": analytics.CONVERSATIONS, "value": "3"}]}]}
        raise AssertionError(f"unexpected call {path} {p}")


class AnalyticsTests(TestCase):
    def setUp(self) -> None:
        self.meta = FakeGraph()
        p = mock.patch.object(graph, "call", self.meta)
        p.start()
        self.addCleanup(p.stop)
        keep_brand("orient")

    def test_everything_is_read_from_meta_with_the_brands_own_token(self) -> None:
        data = analytics.read_now(settings_env(), "orient")
        self.assertTrue(data["sync"]["ok"], data["sync"])
        self.assertEqual({c["token"] for c in self.meta.calls}, {MAIN_TOKEN})
        t = data["tiles"]
        self.assertEqual((t["followers"], t["account"], t["reach"], t["views"]), (1200, "@orientrentcar", 5000, 9000))
        self.assertEqual(t["posts"], 3)                      # the posts of the last 30 days
        self.assertEqual(data["reach_days"][-1]["value"], 500)
        self.assertEqual(data["followers_days"][-1], {"day": timezone.localdate().isoformat(), "value": 1200,
                                                      "measured": True})
        self.assertEqual(data["audience"]["city"][0], ["Tashkent", 80])
        self.assertEqual([a["username"] for a in data["competition"]["accounts"]], ["legal_partners.uz", "orientrentcar"])

    def test_every_reel_is_listed_with_its_own_numbers(self) -> None:
        data = analytics.read_now(settings_env(), "orient")
        reels = {r["link"].split("/")[-2]: r for r in data["reels"]}
        self.assertEqual(set(reels), {"r1", "r2", "r3"})     # the second page and a reel of 200 days ago too
        self.assertEqual((reels["r1"]["value"], reels["r1"]["views"], reels["r1"]["saved"]), (9.4, 1500, 12))
        self.assertEqual((reels["r2"]["value"], reels["r2"]["views"]), (5.0, None))   # Meta gave only the watch time
        self.assertEqual((reels["r3"]["measured"], reels["r3"]["likes"]), (False, 9))  # no insights: still listed
        self.assertEqual((reels["r1"]["feed"], reels["r3"]["feed"]), (True, False))   # r3 is off the profile's grid
        self.assertEqual((data["tiles"]["reels"], data["tiles"]["reels_watch"]), (2, 7.2))

    def test_every_campaign_switched_on_is_analysed(self) -> None:
        ads = analytics.read_now(settings_env(), "orient")["ads"]
        rows = {c["id"]: c for c in ads["campaigns"]}
        self.assertEqual(set(rows), {"c1", "c2"})            # c2 spent nothing but is on; c3 is paused and idle
        self.assertEqual((rows["c1"]["results"], rows["c1"]["cost_per_result"], rows["c1"]["daily_budget"]),
                         (12, 5.0, 15.0))
        self.assertIn("frequency:3.4", rows["c1"]["warnings"])
        self.assertEqual(rows["c2"]["warnings"], ["idle"])
        self.assertEqual((ads["currency"], ads["totals"]["leads"], ads["totals"]["active"]), ("USD", 12, 2))

    def test_people_from_ads_are_those_who_came_not_those_who_saw(self) -> None:
        ads = analytics.read_now(settings_env(), "orient")["ads"]
        t = ads["totals"]
        self.assertEqual((t["people"], t["cost_per_person"], t["reach"]), (15, 4.0, 4000))   # 12 leads + 3 wrote
        self.assertEqual((t["clicks"], t["ctr_pct"]), (90, 1.0))                              # link clicks only
        self.assertEqual(len(ads["days"]), 30)                # the days without ads are there, as zeros
        self.assertEqual([(d["spend"], d["leads"]) for d in ads["days"] if d["spend"]], [(2.0, 1)])

    def test_kept_sealed_and_the_page_gets_it_without_asking_meta_again(self) -> None:
        analytics.read_now(settings_env(), "orient")
        row = AnalyticsSnapshot.objects.get(key="orient")
        self.assertNotIn("orientrentcar", row.sealed)
        self.assertNotIn(MAIN_TOKEN, vault.unseal(row.sealed))
        asked = len(self.meta.calls)
        with mock.patch.object(analytics, "start") as start:
            page = analytics.page(settings_env(), "Orient Rent")
        start.assert_not_called()
        self.assertEqual(len(self.meta.calls), asked)
        self.assertEqual((page["brand"], page["reading"], page["tiles"]["followers"]), ("Orient Rent", False, 1200))
        self.assertNotIn("fingerprint", page)

    def test_an_old_read_or_a_new_token_reads_again(self) -> None:
        analytics.read_now(settings_env(), "orient")
        AnalyticsSnapshot.objects.update(read_at=timezone.now() - timedelta(hours=2))
        with mock.patch.object(analytics, "start", return_value=True) as start:
            self.assertTrue(analytics.page(settings_env())["reading"])
        start.assert_called_once()
        AnalyticsSnapshot.objects.update(read_at=timezone.now())
        rebrand(token="EAAanotherToken0123456789")
        with mock.patch.object(analytics, "start", return_value=True) as start:
            analytics.page(settings_env())
        start.assert_called_once()

    def test_a_part_meta_refuses_keeps_its_last_numbers(self) -> None:
        first = analytics.read_now(settings_env(), "orient")
        real = self.meta.__call__

        def refuse_ads(method, path, token, env, **p):
            if path.startswith(ACT):
                raise MetaError("(#200) Ad account owner has NOT grant ads_management or ads_read permission")
            return real(method, path, token, env, **p)

        with mock.patch.object(graph, "call", refuse_ads):
            again = analytics.read_now(settings_env(), "orient")
        self.assertTrue(again["sync"]["ok"])                 # Instagram was read
        self.assertEqual(again["sync"]["counts"]["failed"], ["ads"])
        self.assertFalse(again["ads"]["sync"]["ok"])
        self.assertEqual(again["ads"]["campaigns"], first["ads"]["campaigns"])

    def test_refresh_reads_again_at_once_but_not_twice_in_a_minute(self) -> None:
        analytics.read_now(settings_env(), "orient")
        with mock.patch.object(analytics, "start", return_value=True) as start:
            done = analytics.refresh(settings_env(), "Orient Rent")
        start.assert_not_called()                            # read a moment ago
        self.assertFalse(done["refreshed"])
        self.assertEqual(done["tiles"]["followers"], 1200)
        AnalyticsSnapshot.objects.update(read_at=timezone.now() - timedelta(minutes=2))
        with mock.patch.object(analytics, "start", return_value=True) as start:
            self.assertTrue(analytics.refresh(settings_env(), "Orient Rent")["refreshed"])
        start.assert_called_once()                           # two minutes on: read again, though under an hour

    def test_a_read_under_way_is_said_and_not_started_again(self) -> None:
        analytics.read_now(settings_env(), "orient")
        AnalyticsSnapshot.objects.update(read_at=timezone.now() - timedelta(minutes=2), reading_at=timezone.now())
        with mock.patch.object(analytics, "start", return_value=True) as start:
            done = analytics.refresh(settings_env())
            self.assertTrue(analytics.page(settings_env())["reading"])
        start.assert_not_called()
        self.assertEqual((done["refreshed"], done["reading"]), (False, True))

    def test_a_brand_without_its_ids_says_what_it_lacks(self) -> None:
        rebrand(ig_user_id="", ad_account_id="")
        with mock.patch.object(analytics, "start") as start:
            page = analytics.page(settings_env())
        start.assert_not_called()
        self.assertEqual(page["missing"], {"instagram": ["ig_user_id"], "ads": ["ad_account_id"]})


class AnalyticsViewTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        self.user = get_user_model().objects.create_user("owner", password="Long-test-pass-42", is_staff=True)
        self.client = Client()

    def test_staff_only(self) -> None:
        self.assertEqual(self.client.get("/api/marketing/analytics").status_code, 401)

    def test_the_page_starts_a_read_and_says_so(self) -> None:
        self.client.force_login(self.user)
        with mock.patch.object(analytics, "start", return_value=True):
            r = self.client.get("/api/marketing/analytics", {"brand": "Orient Rent"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["brand"], r.json()["brands"], r.json()["reading"]), ("Orient Rent", ["Orient Rent"], True))

    def test_the_refresh_button(self) -> None:
        self.assertEqual(self.client.post("/api/marketing/analytics/refresh", {}, content_type="application/json")
                         .status_code, 401)
        self.client.force_login(self.user)
        with mock.patch.object(analytics, "start", return_value=True) as start:
            r = self.client.post("/api/marketing/analytics/refresh", {"brand": "Orient Rent"},
                                 content_type="application/json")
        start.assert_called_once()
        self.assertEqual((r.status_code, r.json()["refreshed"], r.json()["brand"]), (200, True, "Orient Rent"))
        self.assertEqual(self.client.get("/api/marketing/analytics/refresh").status_code, 405)

    def test_removing_the_brand_forgets_its_analytics(self) -> None:
        AnalyticsSnapshot.objects.create(key="orient", sealed="")
        self.client.force_login(self.user)
        r = self.client.post("/api/marketing/brands/remove", {"key": "orient"}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(AnalyticsSnapshot.objects.exists())
