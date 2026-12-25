"""The ads' button lock and what an ad is made of, against a stand-in for Meta (nothing leaves the machine, nothing is spent):

    python plugins/test_ads.py"""

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["ADS_DB"] = str(Path(TMP.name) / "ads.db")
os.environ["MARKETOLOG_TEAM_ENV"] = str(Path(TMP.name) / "none")
os.environ["TIMEZONE"] = "Asia/Tashkent"

shared = types.ModuleType("shared")                    # shared/ is a part of each plugin's package, not one of its own
shared.__path__ = [str(Path(__file__).resolve().parent / "shared")]
sys.modules["shared"] = shared

from shared.ads import boost, store  # noqa: E402

BOOST = {"campaign_id": "1", "adset_id": "2", "ad_id": "3", "days": 5, "daily": 3, "currency": "USD",
         "total_text": "$15.00", "post": {"url": "https://www.instagram.com/p/x/"}}


class Activate(unittest.TestCase):
    def setUp(self):
        boost._approvals.clear()
        self.id = store.create(BOOST)
        self.post = mock.Mock(return_value={"success": True})
        for target, name, value in ((boost.api, "require", mock.Mock()), (boost.api, "post", self.post),
                                    (boost.api, "get", mock.Mock(return_value={"effective_status": "PENDING_REVIEW"})),
                                    (boost, "verify_before_start", mock.Mock(return_value="")),
                                    (boost, "summary", mock.Mock(return_value="$15.00"))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def start(self):
        return json.loads(boost.ads_activate({"boost_id": self.id}))

    def tap(self, choice="once", by="user"):
        gate = boost.pre_tool_call("ads_activate", {"boost_id": self.id})
        self.assertEqual(gate["action"], "approve")
        boost.post_approval_response(pattern_key="plugin_rule:" + gate["rule_key"], choice=choice, decided_by=by)

    def refused(self):
        out = self.start()
        self.assertFalse(out.get("success"))
        self.post.assert_not_called()
        self.assertEqual(store.get(self.id)["status"], "prepared")

    def test_no_tap_nothing_starts(self):
        self.refused()

    def test_deny_nothing_starts(self):
        self.tap("deny")
        self.refused()

    def test_model_approval_is_not_a_tap(self):
        self.tap(by="aux_llm")
        self.refused()

    def test_changed_in_ads_manager_nothing_starts(self):
        self.tap()
        boost.verify_before_start.return_value = "byudjet o'zgargan"
        self.refused()

    def test_tap_starts_it_and_the_answer_says_so(self):
        self.tap()
        out = self.start()
        self.assertTrue(out["success"])
        self.assertIn("ALREADY tapped", out["next"])
        try:
            ZoneInfo("Asia/Tashkent")
        except ZoneInfoNotFoundError:                                          # Windows without tzdata: UTC is said
            self.assertEqual(out["ends_local"], out["ends"])
        else:
            self.assertIn("Asia/Tashkent", out["ends_local"])
        self.assertEqual([c.args[0] for c in self.post.call_args_list], ["2", "3", "2", "1"])
        self.assertFalse(self.start().get("success"))                          # one tap starts one ad once


class Creative(unittest.TestCase):
    def test_direct_button_of_a_post_and_of_a_file(self):
        s, ig = {"page": "9"}, {"id": "8", "username": "firm"}
        goal = boost.GOALS["messages"]
        post = boost._creative("messages", goal, s, ig, None, {"id": "7"}, {})
        file = boost._creative("messages", goal, s, ig, {"kind": "image", "image_hash": "h"}, {}, {"text": "t"})
        for cta in (post["call_to_action"], file["object_story_spec"]["link_data"]["call_to_action"]):
            self.assertEqual(cta["type"], "INSTAGRAM_MESSAGE")
            self.assertEqual(cta["value"]["app_destination"], "INSTAGRAM_DIRECT")


class Retarget(unittest.TestCase):
    def test_only_the_chosen_people(self):
        t, _ = boost._targeting({}, {"countries": ["UZ"]}, ["instagram"], [{"id": "5"}], "90 kun")
        self.assertEqual(t["targeting_relaxation_types"], {"lookalike": 0, "custom_audience": 0})
        self.assertEqual(t["targeting_automation"], {"advantage_audience": 0})

    def test_not_started_when_meta_would_go_wider(self):
        def read(wider):
            return {n: {"status": "PAUSED"} for n in ("campaign", "ad")} | {"adset": {"status": "PAUSED", "targeting": {
                "custom_audiences": [{"id": "5"}], "targeting_relaxation_types": {"custom_audience": wider}}}}
        for wider in (1, 0):
            with mock.patch.object(boost, "_read", return_value=read(wider)):
                why = boost.verify_before_start({"snapshot": boost._settings(read(wider))})
            self.assertEqual("kengaytirish" in why, bool(wider), why)


class Plan(unittest.TestCase):
    """Nothing is made in the ad account before the user's button; after it all of it, or nothing."""

    def setUp(self):
        boost._approvals.clear()
        self.made, self.deleted, self.refuse, self.budget = [], [], "", "600"
        self.checked, self.busy, self.now = [], 0, 1_800_000_000.0             # busy: how many calls Meta's limit refuses

        def post(path, **p):
            if p.get("execution_options"):
                self.checked.append(path)
                if self.refuse == "validate":
                    raise boost.api.ApiError(400, 100, "no")
                return {"success": True}
            if self.busy and path.endswith(self.busy_at):
                self.busy -= 1
                raise boost.api.ApiError(400, 17, "limit")
            self.made.append((path, p))
            if self.refuse and path.endswith(self.refuse):
                raise boost.api.ApiError(400, 100, "no")
            return {"id": path.rsplit("/", 1)[-1]} if "/" in path else {"success": True}

        def get(path, **p):
            if path.endswith(("/customaudiences", "/campaigns")):
                return {"data": []}
            return {"status": "PAUSED", "effective_status": "PENDING_REVIEW", "lifetime_budget": self.budget,
                    "creative": {"id": "adcreatives"}}
        s = {"account": "act_1", "page": "9", "ig": "8", "token": "t", "secret": ""}
        api = boost.api
        for target, name, value in (
                (api.time, "sleep", self.sleep), (api.time, "time", lambda: self.now),
                (api, "require", lambda *a: s), (api, "settings", lambda: s), (api, "post", post), (api, "get", get),
                (api, "delete", self.deleted.append),
                (api, "account", lambda: {"active": True, "currency": "USD", "min_daily_budget": 1}),
                (api, "instagram_account", lambda page: {"id": "8", "username": "firm"}),
                (boost, "_find_media", lambda post, ig: {"id": "7", "media_type": "VIDEO", "permalink": "https://x/"})):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def sleep(self, seconds):
        self.now += seconds

    def plan(self, **more):
        return json.loads(boost.ads_boost_prepare({"goal": "messages", "post": "https://www.instagram.com/p/x/",
                                                   "daily_budget": 2, "days": 3, "cities": ["Tashkent"], "radius_km": 15,
                                                   "retarget": {"who": "engaged", "days": 90}, **more}))

    def confirm(self, boost_id, start="active"):
        gate = boost.pre_tool_call("ads_activate", {"boost_id": boost_id, "start": start})
        boost.post_approval_response(pattern_key="plugin_rule:" + gate["rule_key"], choice="once", decided_by="user")
        return json.loads(boost.ads_activate({"boost_id": boost_id, "start": start}))

    def statuses(self):
        return {path.rsplit("/", 1)[-1]: p.get("status") for path, p in self.made if "status" in p and "/" in path}

    def test_the_user_says_active_or_paused_not_the_model(self):
        boost_id = self.plan()["boost_id"]
        self.assertIsNone(boost.pre_tool_call("ads_activate", {"boost_id": boost_id}))           # no button yet
        out = json.loads(boost.ads_activate({"boost_id": boost_id}))
        self.assertIn("ask the user", out["error"])
        self.assertEqual((self.made, store.get(boost_id)["status"]), ([], "prepared"))

    def test_made_paused_nothing_runs_until_the_user_says_so(self):
        boost_id = self.plan()["boost_id"]
        gate = boost.pre_tool_call("ads_activate", {"boost_id": boost_id, "start": "paused"})
        self.assertIn("PAUZADA", gate["message"])
        self.assertNotIn("YOQISH", gate["message"])
        done = self.confirm(boost_id, "paused")
        self.assertTrue(done["success"], done)
        self.assertEqual(self.statuses(), {"campaigns": "PAUSED", "adsets": "PAUSED", "ads": "PAUSED"})
        self.assertNotIn("ACTIVE", [p.get("status") for _, p in self.made])                     # nothing switched on
        b = store.get(boost_id)
        self.assertEqual((b["status"], b["payload"]["campaign_id"]), ("prepared", "campaigns"))
        self.assertTrue(b["payload"]["snapshot"])
        made = len(self.made)
        for args in ({"boost_id": boost_id}, {"boost_id": boost_id, "start": "active"}):          # no new tap: stays off
            self.assertIn("BLOCKED", json.loads(boost.ads_activate(args))["error"])
        self.assertFalse(json.loads(boost.ads_activate({"boost_id": boost_id, "start": "paused"})).get("success"))
        self.assertEqual(len(self.made), made)
        gate = boost.pre_tool_call("ads_activate", {"boost_id": boost_id})
        self.assertIn("Pauzadagi kampaniyani YOQISH", gate["message"])
        with mock.patch.object(boost, "verify_before_start", return_value=""):
            on = self.confirm(boost_id, "active")
        self.assertTrue(on["success"], on)
        self.assertEqual([(p, q) for p, q in self.made[made:] if q.get("status")],
                         [("ads", {"status": "ACTIVE"}), ("adsets", {"status": "ACTIVE"}),
                          ("campaigns", {"status": "ACTIVE"})])
        self.assertEqual(store.get(boost_id)["status"], "active")

    def test_a_tap_for_paused_cannot_switch_it_on(self):
        boost_id = self.plan()["boost_id"]
        gate = boost.pre_tool_call("ads_activate", {"boost_id": boost_id, "start": "paused"})
        boost.post_approval_response(pattern_key="plugin_rule:" + gate["rule_key"], choice="once", decided_by="user")
        out = json.loads(boost.ads_activate({"boost_id": boost_id, "start": "active"}))
        self.assertIn("BLOCKED", out["error"])
        self.assertEqual(self.made, [])

    def test_made_paused_and_changed_in_ads_manager_is_not_switched_on(self):
        boost_id = self.plan()["boost_id"]
        self.assertTrue(self.confirm(boost_id, "paused")["success"])
        self.budget, made = "900", len(self.made)
        self.assertIn("NOT STARTED", self.confirm(boost_id, "active")["error"])
        self.assertEqual(len(self.made), made)

    def test_a_plan_makes_nothing_and_a_yes_makes_and_starts_it(self):
        out = self.plan()
        self.assertTrue(out["success"], out)
        self.assertEqual(self.made, [])
        self.assertFalse(json.loads(boost.ads_activate({"boost_id": out["boost_id"]})).get("success"))   # no tap
        self.assertEqual(self.made, [])
        done = self.confirm(out["boost_id"])
        self.assertTrue(done["success"], done)
        paths = [p for p, _ in self.made]
        self.assertEqual(paths[:5], ["act_1/customaudiences", "act_1/campaigns", "act_1/adsets", "act_1/adcreatives",
                                     "act_1/ads"])
        adset = dict(self.made)["act_1/adsets"]
        self.assertEqual((adset["lifetime_budget"], adset["status"]), (600, "ACTIVE"))
        self.assertEqual(dict(self.made)["act_1/campaigns"]["status"], "PAUSED")       # nothing runs under it yet
        self.assertEqual(adset["targeting"]["custom_audiences"], [{"id": "customaudiences"}])
        self.assertEqual((paths[5:], self.made[-1][1]), (["campaigns"], {"status": "ACTIVE"}))   # the last, one call
        self.assertEqual(store.get(out["boost_id"])["status"], "active")
        self.assertFalse(json.loads(boost.ads_activate({"boost_id": out["boost_id"]})).get("success"))

    def test_a_refusal_while_making_leaves_nothing(self):
        boost_id, self.refuse = self.plan()["boost_id"], "/ads"
        self.assertFalse(self.confirm(boost_id).get("success"))
        self.assertEqual(self.deleted, ["campaigns", "adcreatives"])
        self.assertNotIn("campaigns", [p for p, _ in self.made])
        self.assertEqual(store.get(boost_id)["status"], "failed")

    def test_another_budget_in_meta_is_not_started(self):
        boost_id, self.budget = self.plan()["boost_id"], "900"
        self.assertIn("another budget", self.confirm(boost_id)["error"])
        self.assertEqual(self.deleted, ["campaigns", "adcreatives"])
        self.assertNotIn("campaigns", [p for p, _ in self.made])

    def test_a_full_call_limit_is_waited_out(self):
        for at in ("act_1/ads", "campaigns"):
            boost_id, self.busy, self.busy_at = self.plan()["boost_id"], 3, at
            self.assertTrue(self.confirm(boost_id).get("success"), at)
            self.assertEqual((self.busy, self.deleted), (0, []))

    def test_a_limit_that_stays_full_keeps_the_plan(self):
        boost_id, self.busy, self.busy_at = self.plan()["boost_id"], 99, "act_1/ads"
        self.assertIn("plan is kept", self.confirm(boost_id)["error"])
        self.assertEqual(self.deleted, ["campaigns", "adcreatives"])
        self.assertEqual(store.get(boost_id)["status"], "prepared")
        self.assertIsNone(store.get(boost_id)["payload"].get("campaign_id"))
        self.busy = 0
        self.assertTrue(self.confirm(boost_id)["success"])

    def test_what_meta_would_refuse_is_not_planned(self):
        self.refuse = "validate"
        self.assertFalse(self.plan().get("success"))

    def test_a_form_question_that_would_be_cut_is_not_planned(self):
        with mock.patch.object(boost.creative, "lead_access", lambda: (True, "")):
            long = self.plan(goal="lead_form", retarget=None, form_question="Qaysi byudjet? (" + "300–500 ming / " * 6 + ")")
            short = self.plan(goal="lead_form", retarget=None, form_question="Qaysi mashina kerak?")
        self.assertFalse(long.get("success"))
        self.assertIn("80", long["error"])
        self.assertFalse(any("leadgen_forms" in path for path, _ in self.made))     # nothing was made for either
        self.assertTrue(short.get("success"), short)

    def test_a_changed_setting_replaces_the_plan(self):
        old = self.plan()["boost_id"]
        new = self.plan(daily_budget=3, replaces=old)
        self.assertEqual((new["total_limit"], store.get(old)["status"]), ("9.00 USD", "discarded"))
        self.assertEqual(self.checked, ["act_1/campaigns", "act_1/adcreatives"])       # not checked a second time
        self.assertIsNone(boost.pre_tool_call("ads_activate", {"boost_id": old}))
        gone = json.loads(boost.ads_activate({"boost_id": new["boost_id"], "action": "discard"}))
        self.assertTrue(gone["success"])
        self.assertEqual((self.made, self.deleted), ([], []))


if __name__ == "__main__":
    unittest.main()
