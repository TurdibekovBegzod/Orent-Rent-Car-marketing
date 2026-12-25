"""Marketing → Connections → Bitrix24 (bitrix.py). Bitrix24 is stood in for: nothing leaves the machine."""

import json
import urllib.error
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from . import bitrix
from .models import Bitrix

CODE = "abc123def456ghi7"
HOOK = f"https://orient.bitrix24.kz/rest/1/{CODE}/"
STAGES = {"DEAL_STAGE": [("NEW", "Yangi lid"), ("WON", "Yutildi")], "DEAL_STAGE_5": [("C5:NEW", "Boshi")]}


class BitrixTests(TestCase):
    def setUp(self) -> None:
        self.asked: list = []
        self.answer: Any = None
        p = mock.patch.object(bitrix, "_post", self._post)
        p.start()
        self.addCleanup(p.stop)
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))

    def _post(self, url: str, params: Dict[str, Any]):
        self.asked.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer:
            return self.answer
        if url.endswith("crm.category.list.json"):
            return 200, json.dumps({"result": {"categories": [{"id": 0, "name": "ORIENT"}, {"id": 5, "name": "Boshqa ish"}]}}).encode()
        rows = STAGES.get(params["filter"]["ENTITY_ID"], [])
        return 200, json.dumps({"result": [{"STATUS_ID": i, "NAME": n} for i, n in rows]}).encode()

    def post(self, what: str, body: Dict[str, Any] = {}):
        return self.client.post(f"/api/marketing/bitrix/{what}", json.dumps(body), content_type="application/json")

    def save(self, url: str = HOOK, category: Any = "0", stage: str = "NEW"):
        return self.post("save", {"webhook_url": url, "category_id": category, "stage_id": stage})

    def test_the_three_values_are_kept_sealed_and_the_url_never_comes_back(self) -> None:
        got = self.save()
        self.assertEqual(got.status_code, 200, got.content)
        page = self.client.get("/api/marketing/bitrix")
        self.assertEqual({k: page.json()[k] for k in ("set", "ok", "portal", "category_id", "stage_id", "stage_name")},
                         {"set": True, "ok": True, "portal": "orient.bitrix24.kz", "category_id": "0", "stage_id": "NEW",
                          "stage_name": "Yangi lid"})
        for text in (got.content.decode(), page.content.decode(), Bitrix.objects.get().sealed):
            self.assertNotIn(CODE, text)
        self.assertEqual(bitrix.saved()["webhook_url"], HOOK)
        self.assertEqual(self.asked, [f"{HOOK}crm.status.list.json", f"{HOOK}crm.category.list.json"])      # only reading
        self.assertEqual([bitrix.funnel_name(bitrix.saved(), n) for n in (0, 5, 9)], ["ORIENT", "Boshqa ish", ""])

    def test_an_empty_url_keeps_the_saved_one(self) -> None:
        self.save()
        self.assertEqual(self.save(url="", category=5, stage="C5:NEW").json()["stage_name"], "Boshi")
        self.assertEqual((bitrix.saved()["webhook_url"], Bitrix.objects.count()), (HOOK, 1))

    def test_telegram_may_have_a_funnel_and_a_stage_of_its_own(self) -> None:
        def tga(**more: Any) -> Dict[str, Any]:
            return self.post("save", {"webhook_url": "", "category_id": "0", "stage_id": "NEW", **more}).json()
        self.save()
        self.assertEqual(bitrix.target(bitrix.saved(), True), (0, "NEW"))            # none of its own: with the others
        got = tga(tga_category_id="5", tga_stage_id="C5:NEW")
        self.assertEqual((got["tga_category_id"], got["tga_stage_id"], got["tga_stage_name"]), ("5", "C5:NEW", "Boshi"))
        self.assertEqual((bitrix.target(bitrix.saved(), True), bitrix.target(bitrix.saved())), ((5, "C5:NEW"), (0, "NEW")))
        self.assertEqual(tga()["tga_stage_id"], "C5:NEW")                            # not sent: what is saved stays
        self.assertTrue(self.post("check").json()["ok"])
        for bad, code in (({"tga_category_id": "5"}, "bx.tga"), ({"tga_stage_id": "C5:NEW"}, "bx.tga"),
                          ({"tga_category_id": "9", "tga_stage_id": "C9:NEW"}, "bx.no_category"),
                          ({"tga_category_id": "5", "tga_stage_id": "NEW"}, "bx.no_stage")):
            self.assertEqual(tga(**{"tga_category_id": "", "tga_stage_id": "", **bad})["code"], code)
        self.assertEqual(bitrix.target(bitrix.saved(), True), (5, "C5:NEW"))         # a refused one changes nothing
        got = tga(tga_category_id="", tga_stage_id="")
        self.assertEqual((got["tga_category_id"], got["tga_stage_id"], bitrix.target(bitrix.saved(), True)), ("", "", (0, "NEW")))

    def test_what_is_wrong_is_said_and_not_kept(self) -> None:
        def code(**kw: Any) -> str:
            return self.save(**kw).json()["code"]
        for bad in ("http://orient.bitrix24.kz/rest/1/abc123def456/", "https://evil.uz/rest/1/abc123def456/", "salom",
                    "https://orient.bitrix24.kz.evil.uz/rest/1/abc123def456/", "https://x@evil.uz/a.bitrix24.kz/rest/1/abcdefgh/"):
            self.assertEqual(code(url=bad), "bx.url")
        self.assertEqual(code(url=""), "bx.url_missing")
        self.assertEqual(code(category="ORIENT"), "bx.category")
        self.assertEqual(code(stage=""), "bx.stage")
        self.assertEqual(self.asked, [])
        self.assertEqual(code(category="9"), "bx.no_category")
        r = self.save(stage="YANGI").json()
        self.assertEqual(r["code"], "bx.no_stage")
        self.assertIn("NEW (Yangi lid)", r["error"])
        self.assertFalse(Bitrix.objects.exists())

    def test_a_refusal_is_told_without_the_url(self) -> None:
        self.answer = 401, json.dumps({"error": "INVALID_CREDENTIALS", "error_description": f"Bad {CODE}"}).encode()
        r = self.save()
        self.assertEqual((r.status_code, r.json()["code"]), (400, "bx.refused"))
        self.assertNotIn(CODE, r.content.decode())
        self.answer = 302, b""                                                     # a redirect is a refusal
        self.assertEqual(self.save().json()["code"], "bx.refused")
        self.answer = urllib.error.URLError(HOOK)
        r = self.save()
        self.assertEqual((r.status_code, r.json()["code"]), (502, "bx.unreachable"))
        self.assertNotIn(CODE, r.content.decode())

    def test_check_and_remove(self) -> None:
        self.assertEqual(self.post("check").json()["code"], "bx.none")
        self.save()
        self.answer = 401, b'{"error": "INVALID_CREDENTIALS"}'
        got = self.post("check").json()
        self.assertEqual((got["set"], got["ok"], got["error"]), (True, False, "INVALID_CREDENTIALS"))
        self.answer = None
        self.assertTrue(self.post("check").json()["ok"])
        self.assertFalse(self.post("remove").json()["set"])
        self.assertFalse(Bitrix.objects.exists())

    def test_only_staff(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get("/api/marketing/bitrix").status_code, 401)
        self.assertEqual(self.save().status_code, 401)
        self.assertEqual(self.asked, [])
