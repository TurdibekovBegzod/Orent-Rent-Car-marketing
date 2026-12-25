"""The "we and them" part of the analytics page (compare.py): when Hermes gets a job, and what the page shows of it."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from . import analytics, compare
from .models import CompetitorComparison, SavedBrand

KEY = "k" * 64


def post(who: str, code: str, ago: int, **more: Any) -> Dict[str, Any]:
    return {"username": who, "link": f"https://www.instagram.com/reel/{code}/", "views": 100, "likes": 5, "caption": "c",
            "date": (timezone.localdate() - timedelta(days=ago)).isoformat(), "watched": True, **more}


TOPICS = [
    {"topic": "Meros", "what": "Merosni qanday olish", "idea": "Meros haqida reel", "ours": [],
     "theirs": [post("rival_one", "A1", 3), post("rival_two", "A2", 20)]},
    {"topic": "Aliment", "what": "Aliment undirish", "idea": "", "ours": [post("aurora.law", "B1", 2)],
     "theirs": [post("rival_one", "B2", 15)]},
    {"topic": "Jamoa", "what": "Jamoa bilan tanishuv", "idea": "", "ours": [post("aurora.law", "C1", 5)], "theirs": []},
]


@override_settings(HERMES_KEY=KEY)
class CompareTests(TestCase):
    def setUp(self) -> None:
        row = SavedBrand(key="b1")
        row.data = {"name": "Aurora", "instagram": "aurora.law", "competitors": "@rival_one, rival_two"}
        row.save()
        self.user = get_user_model().objects.create_user("owner", password="Long-test-pass-42", is_staff=True)

    def call(self, path: str, body: Dict[str, Any], key: str = KEY):
        return self.client.post(f"/api/hermes/compare/{path}", json.dumps(body), content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {key}")

    def job(self) -> Any:
        return self.call("next", {"instagram": "aurora.law"}).json()["job"]

    def test_only_with_the_key(self) -> None:
        self.assertEqual(self.call("next", {}, key="wrong").status_code, 403)
        self.assertEqual(self.call("save", {}, key="wrong").status_code, 403)

    def test_a_job_goes_out_once_and_again_after_a_week_or_the_button(self) -> None:
        self.assertEqual(self.job(), {"key": "b1", "competitors": ["rival_one", "rival_two"], "days": 30})
        self.assertIsNone(self.job())                                        # being made
        self.assertTrue(compare.page("b1")["working"])
        self.assertFalse(compare.ask("b1"))
        self.assertTrue(self.call("save", {"key": "b1", "topics": TOPICS, "watched": 4}).json()["kept"])
        self.assertIsNone(self.job())                                        # fresh
        self.assertTrue(compare.ask("b1"))
        self.assertIsNotNone(self.job())
        self.call("save", {"key": "b1", "topics": TOPICS})
        CompetitorComparison.objects.update(made_at=timezone.now() - timedelta(days=8))
        self.assertIsNotNone(self.job())

    def test_no_competitors_no_job(self) -> None:
        row = SavedBrand.objects.get()
        row.data = {"name": "Aurora", "instagram": "aurora.law"}
        row.save()
        self.assertIsNone(self.job())

    def test_the_two_periods(self) -> None:
        self.job()
        self.call("save", {"key": "b1", "topics": TOPICS, "watched": 3, "remembered": 2, "unwatched": 1})
        got = compare.page("b1")
        self.assertEqual((got["watched"], got["remembered"], got["unwatched"], got["working"]), (3, 2, 1, False))
        month, week = got["periods"]["30"], got["periods"]["7"]
        self.assertEqual([(t["topic"], t["count"], t["accounts"]) for t in month["they_only"]],
                         [("Meros", 2, ["rival_one", "rival_two"])])
        self.assertEqual([t["topic"] for t in month["we_only"]], ["Jamoa"])
        self.assertEqual([(t["topic"], t["count"]) for t in week["they_only"]], [("Meros", 1)])
        self.assertEqual(sorted(t["topic"] for t in week["we_only"]), ["Aliment", "Jamoa"])
        self.assertNotIn("Meros", CompetitorComparison.objects.get().sealed)

    def test_a_failure_keeps_the_last_comparison_and_is_not_repeated_at_once(self) -> None:
        self.job()
        self.call("save", {"key": "b1", "topics": TOPICS})
        compare.ask("b1")
        self.job()
        self.call("save", {"key": "b1", "error": "no answer from the model"})
        got = compare.page("b1")
        self.assertEqual((got["error"], got["working"]), ("no answer from the model", False))
        self.assertTrue(got["periods"]["30"]["they_only"])
        CompetitorComparison.objects.update(made_at=None)
        self.assertIsNone(self.job())
        CompetitorComparison.objects.update(tried_at=timezone.now() - timedelta(hours=7))
        self.assertIsNotNone(self.job())

    def test_only_instagram_links_are_kept(self) -> None:
        self.job()
        bad = [post("x", "Z", 1, link=link) for link in
               ("javascript:alert(1)", "https://evil.example/instagram.com/reel/Z/", "https://www.instagram.com/reel/Z/\" x")]
        self.call("save", {"key": "b1", "topics": [{"topic": "T", "ours": [], "theirs": bad + ["x"]}, "x"]})
        self.assertEqual(compare.page("b1")["periods"]["30"]["topics"], [])

    def test_the_button(self) -> None:
        url = "/api/marketing/analytics/compare"
        self.assertEqual(self.client.post(url, {}, content_type="application/json").status_code, 401)
        self.client.force_login(self.user)
        with mock.patch.object(analytics, "start", return_value=True):
            got = self.client.post(url, {"brand": "Aurora"}, content_type="application/json").json()
            self.assertEqual((got["asked"], got["comparison"]["working"]), (True, True))
            self.assertFalse(self.client.post(url, {}, content_type="application/json").json()["asked"])
        analytics.forget("b1")
        self.assertFalse(CompetitorComparison.objects.exists())
