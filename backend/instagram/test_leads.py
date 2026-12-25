"""Meta lead forms' entries (leads.py): pulled from every form and named by the webhook, kept once and sealed, listed on
the Leads tab with their form's own questions, and handled there."""

from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import override_settings, Client, TestCase

from marketing import graph
from marketing.meta_app import store
from marketing.tests import ORIENT, PAGE_TOKEN, keep_brand

from . import leads
from .models import Lead, WebhookEvent
from .services import process_event

PAGE = ORIENT["page_id"]


def lead(lid: str, phone: str = "+998901234567", at: str = "2026-12-16T09:00:00+0000") -> Dict[str, Any]:
    return {"id": lid, "created_time": at, "form_id": "F1", "ad_id": "120001", "ad_name": "Aliment reklama",
            "adset_name": "Toshkent", "campaign_name": "Dekabr", "platform": "ig", "is_organic": False,
            "field_data": [{"name": "full_name", "values": ["Vali Valiyev"]}, {"name": "phone_number", "values": [phone]},
                           {"name": "qaysi_masala", "values": ["Aliment"]}, {"name": "city", "values": ["Toshkent"]}]}


class FakeMeta:
    def __init__(self) -> None:
        self.leads: List[Dict[str, Any]] = [lead("L1"), lead("L2", "+998907654321", "2026-12-16T10:00:00+0000")]
        self.asked: List[Dict[str, Any]] = []

    def __call__(self, method, path, token, env, **p):
        self.asked.append({"path": path, "token": token, **p})
        if path == PAGE and p.get("fields") == "access_token":
            return {"access_token": PAGE_TOKEN}
        if path == f"{PAGE}/leadgen_forms":
            return {"data": [{"id": "F1", "name": "Bepul maslahat"}]}
        if path == "F1":
            return {"name": "Bepul maslahat", "questions": [{"key": "qaysi_masala", "label": "Qaysi masala?"}]}
        if path == "F1/leads":
            return {"data": self.leads}
        if path == "120001":
            return {"creative": {"instagram_permalink_url": "https://www.instagram.com/p/AD1/"}}
        one = next((x for x in self.leads if x["id"] == path), None)
        if one:
            return one
        raise graph.MetaError(f"unexpected {method} {path}")


class LeadTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.client = Client()
        self.client.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        self.meta = FakeMeta()
        leads._forms.clear()

    def test_the_forms_leads_are_pulled_once_and_sealed(self) -> None:
        with mock.patch.object(graph, "call", self.meta):
            self.assertEqual(leads.sync(), 2)
            self.assertEqual(leads.sync(), 0)                                   # kept once
        x = Lead.objects.get(leadgen_id="L1")
        self.assertEqual((x.form_name, x.campaign_name, x.ad_name, x.brand, x.status),
                         ("Bepul maslahat", "Dekabr", "Aliment reklama", "Orient Rent", "new"))
        self.assertNotIn("Valiyev", x.sealed)                                    # who it is: sealed
        self.assertNotIn("998901234567", x.sealed)
        self.assertEqual(x.data["phone"], "+998901234567")
        since = [a for a in self.meta.asked if a["path"] == "F1/leads"][-1]
        self.assertIn("filtering", since)                                        # the second pull: only newer ones
        self.assertTrue(all(a["token"] == PAGE_TOKEN for a in self.meta.asked if a["path"].startswith("F1")))

    def test_leads_written_before_the_first_day_are_not_taken(self) -> None:
        """The owner had the earlier leads deleted: Meta would give them again for 90 days."""
        with override_settings(LEADS_SINCE="2026-12-20"), mock.patch.object(graph, "call", self.meta):
            self.assertEqual(leads.sync(), 0)                                   # both are of 16 December
            self.assertEqual(Lead.objects.count(), 0)
            asked = [a for a in self.meta.asked if a["path"] == "F1/leads"][-1]
            self.assertIn("filtering", asked)                                    # and Meta is asked only for newer ones
        with override_settings(LEADS_SINCE="2026-12-10"), mock.patch.object(graph, "call", self.meta):
            self.assertEqual(leads.sync(), 2)

    def test_the_leads_tab(self) -> None:
        with mock.patch.object(graph, "call", self.meta):
            leads.sync()
        page = self.client.get("/api/seller/orders", {"kind": "lead", "status": "all"}).json()
        self.assertEqual((page["counts"], page["brands"]), ({"lead": 2}, [{"brand": "Orient Rent", "n": 2}]))
        first = page["items"][0]
        self.assertEqual((first["name"], first["phone"], first["channel"], first["status"]),
                         ("Vali Valiyev", "+998907654321", "form", "new"))
        self.assertEqual(first["summary"], "Qaysi masala?: Aliment\nShahar: Toshkent")
        self.assertEqual(first["source"], "form:Bepul maslahat · Dekabr · Aliment reklama · #120001")
        self.assertEqual(first["link"], "https://www.instagram.com/p/AD1/")
        self.assertEqual(self.client.get("/api/seller/overview").json()["orders_open"], {"lead": 2})

        r = self.client.post(f"/api/seller/orders/{first['id']}/status", {"status": "done"}, content_type="application/json")
        self.assertEqual(r.json(), {"ok": True, "status": "done"})
        done = Lead.objects.get(pk=first["id"])
        self.assertEqual((done.status, done.handled_by), ("done", "owner"))
        self.assertEqual(self.client.get("/api/seller/overview").json()["orders_open"], {"lead": 1})
        bad = self.client.post(f"/api/seller/orders/{first['id']}/status", {"status": "x"}, content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.get("/api/seller/orders", {"kind": "order"}).json()["items"], [])
        self.assertEqual(self.client.get("/api/seller/lead-notify").json()["set"], False)   # the bar: nobody chosen yet

    def test_the_webhook_names_a_lead(self) -> None:
        event = WebhookEvent.objects.create(payload={"object": "page", "entry": [{"id": PAGE, "time": 1797400000,
            "changes": [{"field": "leadgen", "value": {"leadgen_id": "L2", "page_id": PAGE, "form_id": "F1"}}]}]})
        with mock.patch("instagram.leads.receive_later") as later, self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(process_event(event))
        later.assert_called_once_with("L2", PAGE)
        with mock.patch.object(graph, "call", self.meta):
            got = leads.receive("L2", PAGE)
            self.assertIsNone(leads.receive("L2", PAGE))                         # Meta again: kept once
        self.assertEqual((got.leadgen_id, got.data["name"]), ("L2", "Vali Valiyev"))
        self.assertIsNone(leads.receive("L3", "someone-elses-page"))

    def test_staff_only(self) -> None:
        self.assertEqual(Client().get("/api/seller/orders", {"kind": "lead"}).status_code, 401)
