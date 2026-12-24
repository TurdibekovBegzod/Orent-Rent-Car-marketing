"""The numbers the analitik's skills rest on, computed offline (nothing is asked of Meta):

    python plugins/test_analytics.py"""

import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
for name, path in (("mk", ROOT), ("mk.common", ROOT / "shared" / "common"), ("mk.social_media", ROOT / "shared" / "social_media")):
    module = types.ModuleType(name)              # deploy.sh puts shared/ inside the plugin's package: the same here
    module.__path__ = [str(path)]
    sys.modules[name] = module
try:
    import fcntl  # noqa: F401
except ImportError:                              # Windows
    sys.modules["fcntl"] = types.ModuleType("fcntl")

from mk.social_media import instagram_api  # noqa: E402


class Totals(unittest.TestCase):
    """Meta's account totals that cannot all be right are marked, so that no answer is built on them."""
    def test_totals_that_contradict_each_other_are_left_out(self):
        got = instagram_api._drop_conflicting({
            "reach": 1000, "accounts_engaged": 2000, "views": 310000, "likes": 50, "new_followers": 24,
            "reach_by_format": {"reels": 700}, "views_by_format": {"posts": 250000, "reels": 60000}})
        self.assertEqual({k: v for k, v in got.items() if k != "data_conflict"}, {"likes": 50, "new_followers": 24})
        self.assertNotRegex(got["data_conflict"], r"\d")
        self.assertTrue(instagram_api._conflict({"reach": 5000, "accounts_engaged": 10, "reach_by_format": {"reels": 700},
                                                 "views_by_format": {"posts": 250000}}))

    def test_normal_or_missing_totals_stay(self):
        row = {"reach": 5000, "accounts_engaged": 300, "reach_by_format": {"reels": 5000},
               "views_by_format": {"reels": 9000, "stories": 200}}
        self.assertEqual(instagram_api._drop_conflicting(dict(row)), row)
        self.assertEqual(instagram_api._drop_conflicting({}), {})

    def test_the_share_bought_with_ads_is_said(self):
        row = {"reach": 36527, "reach_by_format": {"ads": 31047, "reels": 5717, "stories": 448, "carousel_container": 160},
               "views_by_format": {"ads": 93256, "reels": 478415, "posts": 133705}}
        instagram_api._paid(row)
        self.assertEqual((row["paid_reach_pct"], row["organic_reach"], row["paid_views_pct"]), (83.1, 6325, 13.2))
        plain = {"reach": 900, "reach_by_format": {"reels": 900}}
        instagram_api._paid(plain)
        self.assertEqual(plain, {"reach": 900, "reach_by_format": {"reels": 900}})          # no ads: nothing added
        hidden = instagram_api._drop_conflicting({"reach": 10, "accounts_engaged": 20, "paid_reach_pct": 50.0,
                                                  "organic_reach": 5, "paid_views_pct": 1.0})
        self.assertEqual(set(hidden), {"data_conflict"})                # built on totals that are left out


class Pace(unittest.TestCase):
    """How often an account posts is counted up to today: a month of silence shows."""
    def rows(self, days_ago):
        from datetime import datetime, timedelta
        tz = instagram_api._local()
        return [{"kind": "reel", "url": f"u{d}", "views": 100 + d,
                 "posted_local": (datetime.now(tz) - timedelta(days=d)).strftime("%Y-%m-%d 12:00")} for d in days_ago], tz

    def test_a_pause_lowers_the_pace(self):
        rows, tz = self.rows([26, 33, 40, 47, 54])                  # weekly until 26 days ago, then nothing
        got = instagram_api._summary(rows, tz)
        self.assertEqual((got["days_since_last_post"], got["posts_per_week"], got["posts_last_30_days"]), (26, 0.6, 1))

    def test_a_list_that_does_not_reach_a_month_back_gives_no_month_count(self):
        rows, tz = self.rows([1, 3, 5, 8])
        got = instagram_api._summary(rows, tz)
        self.assertEqual(got["posts_per_week"], 3.5)
        self.assertNotIn("posts_last_30_days", got)


class HomeCity(unittest.TestCase):
    """Where the followers live is put next to where the client works."""
    CITIES = [{"name": "Kokan, Fergana Region", "pct": 12.7}, {"name": "Salar, Tashkent Region", "pct": 8.8},
              {"name": "Bukhara, Bukhara Region", "pct": 8.4}, {"name": "Tashkent, Tashkent", "pct": 5.0},
              {"name": "Urtaaul, Tashkent Region", "pct": 3.1}]

    def test_the_share_in_the_city_and_its_region_is_counted(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"CLIENT_CITY": "Tashkent"}):
            got = instagram_api._home_city(self.CITIES)
        self.assertEqual((got["followers_pct_in_city"], got["followers_pct_in_city_and_region"], got["elsewhere_pct"]),
                         (5.0, 16.9, 83.1))
        self.assertEqual(got["largest_city"], "Kokan, Fergana Region — 12.7%")
        self.assertIn("REQUIRED", got["finding"])

    def test_without_the_setting_nothing_is_said(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"CLIENT_CITY": ""}):
            self.assertEqual(instagram_api._home_city(self.CITIES), {})


class Watching(unittest.TestCase):
    """The tool itself says a reason needs the video watched."""
    def test_the_step_names_the_videos_to_watch(self):
        got = instagram_api._watch_step(["https://www.instagram.com/reel/A/", None, "https://www.instagram.com/reel/A/",
                                         "https://www.instagram.com/reel/B/"])
        self.assertTrue(got.startswith("REQUIRED"))
        self.assertEqual(got.count("video_watch("), 2)
        self.assertIn('taxmin (matnidan)', got)
        self.assertEqual(instagram_api._watch_step([None]), "")


class Duplicates(unittest.TestCase):
    """A video uploaded twice is an upload slip: its weak copy is not the account's weakest content."""
    def test_the_copy_with_fewer_views_is_marked_and_left_out_of_the_weakest(self):
        tz = instagram_api._local()
        rows = [{"url": "a", "kind": "reel", "views": 2634, "posted_local": "2026-11-17 22:04", "caption": "Yuqori instansiyalarda oqlangan fuqarolar bormi?"},
                {"url": "b", "kind": "reel", "views": 145, "posted_local": "2026-11-17 22:07", "caption": "Yuqori  instansiyalarda oqlangan fuqarolar bormi?"},
                {"url": "c", "kind": "reel", "views": 315, "posted_local": "2026-11-13 20:00", "caption": "Ogoh bo'ling!"},
                {"url": "d", "kind": "reel", "views": 9300, "posted_local": "2026-11-19 22:42", "caption": "Jamoaviy muhit! Yaxshi dam mehnatga hamdam!"},
                {"url": "e", "kind": "reel", "views": 5100, "posted_local": "2026-11-14 20:00", "caption": "Yuzlashtirish jarayoni qanday o'tadi?"},
                {"url": "f", "kind": "reel", "views": 400, "posted_local": "2026-10-01 20:00", "caption": "Yuqori instansiyalarda oqlangan fuqarolar bormi?"}]
        instagram_api._mark_duplicates(rows)
        self.assertEqual([r["url"] for r in rows if r.get("duplicate_upload")], ["b"])       # f is weeks apart: its own post
        got = instagram_api._summary(rows, tz)
        self.assertEqual((got["weakest_by_views"], got["duplicate_uploads"]), (["f", "c"], ["b"]))
        self.assertEqual(got["best_by_views"], ["d", "e"])


class Against(unittest.TestCase):
    """Competitors come with our own account by the same public numbers; boosted posts stay out of both."""
    def test_our_account_stands_next_to_theirs(self):
        def media(views_likes):
            return {"data": [{"media_type": "VIDEO", "media_product_type": "REELS", "timestamp": f"2026-12-{d:02d}T10:00:00+0000",
                              "permalink": f"https://www.instagram.com/reel/R{d}/", "caption": f"Reels number {d} of the test",
                              "view_count": v, "like_count": n, "comments_count": 1}
                             for d, (v, n) in enumerate(views_likes, 1)]}
        them = [(3000, 90), (3200, 95), (2800, 85), (3100, 90), (90000, 60)]
        accounts = {"rival": (2000, them), "ours": (10000, [(1000, 20)] * 5)}

        class Client:
            me = "1"

            def get(self, path, fields=""):
                name = fields.split("username(")[1].split(")")[0]
                return {"business_discovery": {"username": name, "followers_count": accounts[name][0],
                                               "media": media(accounts[name][1])}}
        with mock.patch.object(instagram_api, "_Client", Client), \
                mock.patch.object(instagram_api, "connected_username", lambda: "ours"):
            got = json.loads(instagram_api.instagram_discovery({"usernames": ["rival"]}))
        rival = got["accounts"][0]["posts_summary"]
        self.assertEqual([p["views"] for p in rival["paid_reach_likely"]], [90000])
        self.assertEqual((rival["median_views"], rival["median_views_pct_of_followers"]), (3050, 152.5))
        self.assertEqual(got["own_account"]["posts_summary"]["median_views_pct_of_followers"], 10.0)


if __name__ == "__main__":
    unittest.main()
