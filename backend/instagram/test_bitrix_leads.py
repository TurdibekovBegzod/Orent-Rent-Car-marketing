"""New leads to Bitrix24 (bitrix_leads.py). A small Bitrix24 stands in: nothing leaves the machine."""

import json
from datetime import timedelta
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from marketing import bitrix
from marketing.bitrix import BitrixError

from . import bitrix_leads, chat_stats, ig_ai, leads, seller, tga
from .models import BitrixDeal, Contact, Lead, Message, SellerState, TgaCard, WebhookEvent
from .services import process_event


class Portal:
    def __init__(self) -> None:
        self.contacts: Dict[int, Dict[str, Any]] = {}
        self.deals: Dict[int, Dict[str, Any]] = {}
        self.down = self.lose_answer = False
        self.methods: list = []
        self.comments: list = []

    def call(self, hook: str, method: str, p: Dict[str, Any], **limit: float) -> Any:
        self.methods.append(method)
        if self.down:
            raise BitrixError("Bitrix24 did not answer (URLError)", unreachable=True)
        if method == "crm.status.list":
            ids = {"SOURCE": [("P", "Wakil platforma"), ("CALL", "Target reklama"), ("STORE", "Instagram"), ("WEBFORM", "Telegram")]}
            ids["DEAL_STAGE_15"] = [("C15:NEW", "Yangi lid")]
            return [{"STATUS_ID": i, "NAME": n} for i, n in ids.get(p["filter"]["ENTITY_ID"], [("NEW", "Yangi lid")])]
        if method == "crm.category.list":
            return {"categories": [{"id": 0, "name": "ORIENT"}, {"id": 15, "name": "Kusherbaev AI"}]}
        if method == "crm.timeline.comment.add":
            self.comments.append((p["fields"]["ENTITY_ID"], p["fields"]["COMMENT"]))
            return len(self.comments)
        if method == "crm.deal.list" and "@ID" in p["filter"]:
            return [{"ID": str(i), "CLOSED": "N", **d} for i, d in self.deals.items() if i in p["filter"]["@ID"]]
        if method == "crm.deal.list":
            return [{"ID": str(i), **d} for i, d in self.deals.items() if d["ORIGIN_ID"] == p["filter"]["=ORIGIN_ID"]]
        if method == "crm.duplicate.findbycomm":
            got = [i for i, c in self.contacts.items() if c.get("PHONE") and c["PHONE"][0]["VALUE"] in p["values"]]
            return {"CONTACT": got} if got else []
        box = {"crm.contact.add": self.contacts, "crm.deal.add": self.deals}[method]
        box[len(box) + 1] = p["fields"]
        if method == "crm.deal.add" and self.lose_answer:
            self.lose_answer = False
            raise BitrixError("Bitrix24 did not answer (TimeoutError)", unreachable=True)
        return len(box)


class BitrixLeadsTests(TestCase):
    def setUp(self) -> None:
        self.portal = Portal()
        p = mock.patch.object(bitrix, "_call", self.portal.call)
        p.start()
        self.addCleanup(p.stop)

    def connect(self) -> None:
        bitrix.save({"webhook_url": "https://orient.bitrix24.kz/rest/1/abc123def456/", "category_id": "0", "stage_id": "NEW"}, "uz")

    def form(self, n: int = 1, phone: str = "+998901112233", **more: Any) -> Lead:
        lead = Lead(leadgen_id=str(n), form_name="Qarz undirish", campaign_name="Dekabr", ad_name="Video 1",
                    platform="ig", created_at=more.pop("created_at", timezone.now() + timedelta(seconds=2)))
        lead.data = {"name": "Dilnoza", "phone": phone, "email": "d@x.uz",
                     "answers": [{"key": "savol", "label": "Savol", "value": "Qarz [b]qaytmadi"}]}
        lead.save()
        bitrix_leads.queue_form(lead)
        return lead

    def chat(self, **card: Any) -> Contact:
        c = Contact.objects.create(igsid="tga:7", channel="tga", username="dil", name="D", phone="901112233")
        t = TgaCard(contact=c)
        t.data = {"card": {"ism": "Dilnoza", "telefon": "901112233", "avtomobil": "Chevrolet Malibu", "xulosa": "Uch kunga.", "klass": "A",
                           "ball": {"jami": 8}, "olish_joyi": "Aeroport", **card}}
        t.save()
        bitrix_leads.queue_chat(c)
        return c

    def due(self) -> None:
        BitrixDeal.objects.update(due_at=timezone.now())

    def test_a_form_becomes_a_contact_and_a_deal(self) -> None:
        self.connect()
        self.form()
        call_command("push_bitrix", verbosity=0)
        d, c = self.portal.deals[1], self.portal.contacts[1]
        self.assertEqual((c["NAME"], c["PHONE"][0]["VALUE"], c["EMAIL"][0]["VALUE"]), ("Dilnoza", "+998901112233", "d@x.uz"))
        self.assertEqual((d["CATEGORY_ID"], d["STAGE_ID"], d["CONTACT_ID"], d["SOURCE_ID"], d["UTM_CAMPAIGN"]),
                         (0, "NEW", 1, "CALL", "Dekabr"))
        self.assertIn("Savol: Qarz (b)qaytmadi", d["COMMENTS"])
        row = BitrixDeal.objects.get()
        self.assertEqual((row.status, row.deal_id), ("sent", 1))
        self.assertEqual(bitrix_leads.push(), 0)

    def test_a_lead_the_webhook_missed_is_read_and_sent(self) -> None:
        self.connect()
        got = {"id": "77", "form_id": "5", "created_time": (timezone.now() + timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%S%z"),
               "field_data": [{"name": "full_name", "values": ["Ali Valiyev"]}, {"name": "phone_number", "values": ["+998935554433"]},
                              {"name": "need", "values": ["Sudlanganlik"]}]}
        env = {"b": {"page_id": "9", "name": "ORIENT"}}
        with mock.patch.object(leads, "settings_env", dict), mock.patch.object(leads, "brands", lambda e: env), \
                mock.patch.object(leads, "_page_token", lambda e, b: "t"), \
                mock.patch.object(leads, "_form", lambda e, t, f: {"name": "Forma", "labels": {"need": "Qanday muammo?"}}), \
                mock.patch.object(leads, "_all", lambda e, t, path, **k: [{"id": "5"}] if "forms" in path else [got]):
            call_command("sync_leads", verbosity=0)
            call_command("sync_leads", verbosity=0)
        self.assertEqual((bitrix_leads.push(), len(self.portal.deals)), (1, 1))
        c, d = self.portal.contacts[1], self.portal.deals[1]
        self.assertEqual((c["NAME"], c["PHONE"][0]["VALUE"]), ("Ali Valiyev", "+998935554433"))
        self.assertIn("Qanday muammo?: Sudlanganlik", d["COMMENTS"])
        self.assertNotIn("+998935554433", d["COMMENTS"])

    def test_nothing_before_it_is_connected(self) -> None:
        self.form(1)
        self.connect()
        self.form(2, created_at=timezone.now() - timedelta(days=2))
        self.assertFalse(BitrixDeal.objects.exists())

    def test_a_telegram_chat_waits_until_it_is_quiet(self) -> None:
        self.connect()
        c = self.chat(shoshilinch=True, shoshilinch_sababi="Bugun kerak")
        self.assertEqual(bitrix_leads.push(), 0)
        BitrixDeal.objects.update(created_at=timezone.now() - timedelta(hours=1))
        bitrix_leads.queue_chat(c)                                      # still talking after LONGEST: now
        self.assertEqual(bitrix_leads.push(), 1)
        d = self.portal.deals[1]
        self.assertEqual(d["SOURCE_ID"], "WEBFORM")
        self.assertEqual(d["TITLE"], "SHOSHILINCH: Dilnoza — Chevrolet Malibu")
        for said in ("Klass: A (8/10 ball)", "Bugun kerak", "Olish joyi: Aeroport", "@dil"):
            self.assertIn(said, d["COMMENTS"])
        self.assertEqual(self.portal.contacts[1]["IM"], [{"VALUE": "dil", "VALUE_TYPE": "TELEGRAM"}])
        bitrix_leads.queue_chat(c)
        self.due()
        self.assertEqual((bitrix_leads.push(), len(self.portal.deals)), (0, 1))

    def test_the_card_is_in_the_deals_history_too_where_the_managers_read(self) -> None:
        self.connect()
        self.chat()
        self.due()
        bitrix_leads.push()
        self.assertEqual(self.portal.comments, [(1, self.portal.deals[1]["COMMENTS"])])
        self.assertIn("Xulosa: Uch kunga.", self.portal.comments[0][1])
        self.form(2, phone="+998935554433")                             # a history that is refused: the deal is made
        with mock.patch.object(self.portal, "comments", mock.Mock(append=mock.Mock(side_effect=BitrixError("refused")))):
            self.assertEqual(bitrix_leads.push(), 1)
        self.assertEqual((len(self.portal.deals), BitrixDeal.objects.filter(status="sent").count()), (2, 2))

    def test_two_numbers_left_are_two_phones_not_one_long_one(self) -> None:
        self.connect()
        self.chat(telefon="90 111 55 66, 91 222 77 88")
        self.due()
        bitrix_leads.push()
        self.assertEqual([p["VALUE"] for p in self.portal.contacts[1]["PHONE"]], ["+998901115566", "+998912227788"])
        self.assertEqual(bitrix_leads.numbers("+998 90 111-55-66 va 912227788"), ["998901115566", "998912227788"])
        self.assertEqual(bitrix_leads.numbers("901115566 912227788"), ["998901115566", "998912227788"])
        self.assertEqual(bitrix_leads.numbers("+7 701 123 45 67; +7 702 765 43 21"), ["77011234567", "77027654321"])
        self.assertEqual((bitrix_leads.numbers("90 111 55 66"), bitrix_leads.numbers("")), (["998901115566"], []))

    def test_the_same_phone_is_one_contact(self) -> None:
        self.connect()
        self.portal.contacts[1] = {"NAME": "Eski", "PHONE": [{"VALUE": "901112233"}]}
        self.form()
        bitrix_leads.push()
        self.assertEqual((self.portal.deals[1]["CONTACT_ID"], self.portal.contacts[1]["NAME"], len(self.portal.contacts)),
                         (1, "Eski", 1))

    def test_a_lost_answer_does_not_make_a_second_deal(self) -> None:
        self.connect()
        self.form()
        self.portal.lose_answer = True
        self.assertEqual(bitrix_leads.push(), 0)
        self.due()
        self.assertEqual((bitrix_leads.push(), len(self.portal.deals)), (1, 1))
        self.assertEqual(BitrixDeal.objects.get().deal_id, 1)

    def test_what_fails_is_kept_and_tried_again(self) -> None:
        self.connect()
        self.form(1)
        self.form(2, phone="+998935554433")
        self.portal.down = True
        self.assertEqual(bitrix_leads.push(), 0)
        self.assertEqual(sorted(BitrixDeal.objects.values_list("tries", flat=True)), [0, 1])     # the rest are not tried
        BitrixDeal.objects.update(tries=bitrix_leads.TRIES - 1, due_at=timezone.now())
        bitrix_leads.push()
        got = bitrix.page()["leads"]
        self.assertEqual((got["failed"], got["waiting"]), (1, 1))
        self.assertIn("did not answer", got["error"])
        self.portal.down = False
        self.assertTrue(bitrix.check("uz")["ok"])
        self.due()
        self.assertEqual(bitrix_leads.push(), 2)
        self.assertEqual(bitrix.page()["leads"], {"sent": 2, "waiting": 0, "failed": 0, "error": ""})

    def test_instagram_direct_with_a_phone(self) -> None:
        self.connect()

        def said(mid: str, text: str) -> None:
            event = WebhookEvent.objects.create(payload={"entry": [{"id": "9", "messaging": [{
                "sender": {"id": "55"}, "recipient": {"id": "9"}, "timestamp": 1766000000000,
                "message": {"mid": mid, "text": text}}]}]})
            self.assertTrue(process_event(event))
        said("a", "Salom, qarz bo'yicha")
        self.assertFalse(BitrixDeal.objects.exists())
        said("b", "raqamim 93 555 44 33")
        self.due()
        self.assertEqual(bitrix_leads.push(), 1)
        d = self.portal.deals[1]
        self.assertEqual((d["SOURCE_ID"], self.portal.contacts[1]["PHONE"][0]["VALUE"]), ("STORE", "+998935554433"))
        self.assertIn("Salom, qarz bo'yicha", d["COMMENTS"])

    def test_telegram_leads_go_to_their_own_funnel(self) -> None:
        bitrix.save({"webhook_url": "https://orient.bitrix24.kz/rest/1/abc123def456/", "category_id": "0", "stage_id": "NEW",
                     "tga_category_id": "15", "tga_stage_id": "C15:NEW"}, "uz")
        self.form()
        bitrix_leads.queue_chat(Contact.objects.create(igsid="1", phone="901112244"))
        self.chat()
        self.due()
        self.assertEqual(bitrix_leads.push(), 3)
        where = {d["SOURCE_DESCRIPTION"].split(" (")[0]: (d["CATEGORY_ID"], d["STAGE_ID"]) for d in self.portal.deals.values()}
        self.assertEqual(where, {"Meta lid-forma": (0, "NEW"), "Instagram Direct": (0, "NEW"),
                                 "Telegram akkaunt": (15, "C15:NEW")})
        self.assertEqual(sorted(BitrixDeal.objects.exclude(home="").values_list("home", flat=True)), ["0:NEW", "15:C15:NEW"])
        tg = BitrixDeal.objects.get(home="15:C15:NEW")
        Contact.objects.filter(pk=tg.contact_id).update(last_message_at=timezone.now())
        self.portal.deals[tg.deal_id].update(CATEGORY_ID="15", STAGE_ID="C15:NEW")       # as Bitrix24 says it back
        bitrix_leads.look()
        self.assertFalse(bitrix_leads.held().exists())                               # still in its column: nobody took it
        self.portal.deals[tg.deal_id]["STAGE_ID"] = "C15:UC_TN9W22"
        bitrix_leads.look()
        self.assertEqual(list(bitrix_leads.held().values_list("pk", flat=True)), [tg.pk])

    def test_the_list_and_the_analytics_tell_which_conversations_became_leads(self) -> None:
        bitrix.save({"webhook_url": "https://orient.bitrix24.kz/rest/1/abc123def456/", "category_id": "0", "stage_id": "NEW",
                     "tga_category_id": "15", "tga_stage_id": "C15:NEW"}, "uz")
        tg = self.chat()                                                # Telegram: a phone, its deal is due
        ig = Contact.objects.create(igsid="1", name="Ali")              # Instagram: only wrote
        old = Contact.objects.create(igsid="2", phone="901112255")      # a phone alone, no deal: not a lead
        for c, days in ((tg, 1), (ig, 2), (old, 40)):
            Message.objects.create(contact=c, direction="in", text="salom", sent_at=timezone.now() - timedelta(days=days))
        Message.objects.create(contact=Contact.objects.create(igsid="3"), direction="in", kind="comment", text="narxi?",
                               sent_at=timezone.now())                  # a comment under a post is not a conversation
        self.assertEqual(bitrix_leads.shown([tg, ig, old]), {
            tg.pk: {"state": "waiting", "funnel": "Kusherbaev AI", "funnel_id": "15"}})
        self.due()
        self.assertEqual(bitrix_leads.push(), 1)
        self.assertEqual(bitrix_leads.shown([tg])[tg.pk], {"state": "sent", "funnel": "Kusherbaev AI", "funnel_id": "15"})
        Message.objects.create(contact=tg, direction="out", text="Qo'ng'iroq qilamiz", sent_at=timezone.now())      # answered
        Message.objects.create(contact=ig, direction="out", text="Salom", sent_at=timezone.now(), error="ig_refused: x")
        got = chat_stats.numbers()                                      # an answer Meta refused is not an answer
        self.assertEqual((got["days"], got["ig"], got["tga"], got["total"]), (
            30, {"chats": 1, "leads": 0, "unanswered": 1, "all_chats": 2},
            {"chats": 1, "leads": 1, "unanswered": 0, "all_chats": 1},
            {"chats": 2, "leads": 1, "unanswered": 1, "all_chats": 3}))
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))
        Contact.objects.update(last_message_at=timezone.now())
        rows = {r["id"]: r for r in self.client.get("/api/seller/conversations").json()["items"]}
        self.assertEqual((rows[tg.pk]["leads"], rows[tg.pk]["lead"]["funnel"], rows[ig.pk]["leads"], rows[ig.pk]["lead"]),
                         (1, "Kusherbaev AI", 0, None))
        self.assertEqual(self.client.get("/api/marketing/analytics").json()["chats"]["total"]["leads"], 1)

    def test_direct_from_an_ad_is_the_ads_lead(self) -> None:
        self.connect()
        for n, (ad, ref, source) in enumerate([("123", {"source": "ADS", "ads_context_data": {"ad_title": "Video 1"}}, "CALL"),
                                               ("", {"source": "SHORTLINK", "ref": "bio"}, "STORE")], 1):
            c = Contact.objects.create(igsid=str(n), phone=f"90111223{n}", source_ad_id=ad, source_referral=ref)
            bitrix_leads.queue_chat(c)
            self.due()
            self.assertEqual(bitrix_leads.push(), 1)
            self.assertEqual(self.portal.deals[n]["SOURCE_ID"], source)
        self.assertEqual((self.portal.deals[1]["UTM_CAMPAIGN"], self.portal.deals[1]["SOURCE_DESCRIPTION"]),
                         ("Video 1", "Instagram Direct (reklamadan)"))

    # ------------------------------------------------------------- after the deal is made

    def made(self) -> Contact:
        """A Telegram customer with a deal, and the AI on."""
        self.connect()
        c = self.chat()
        SellerState.objects.create(pk=1, tga_on=True)
        self.write(c, "qarz", 600)
        self.due()
        self.assertEqual(bitrix_leads.push(), 1)
        return c

    def write(self, c: Contact, text: str, ago: int = 360, **more: Any) -> Message:
        at = timezone.now() - timedelta(seconds=ago)
        Contact.objects.filter(pk=c.pk).update(last_message_at=at, last_inbound_at=at)
        return Message.objects.create(contact=c, direction="in", text=text, sent_at=at, **more)

    def test_new_words_become_a_comment_once_quiet(self) -> None:
        c = self.made()
        self.assertEqual(bitrix_leads.follow(), 0)                      # what the deal has is not said again
        self.write(c, "U odamning ismi [b]Alisher", 330)
        self.write(c, "Tilxat ham bor", 60)
        self.assertEqual(bitrix_leads.follow(), 0)                      # still writing
        Message.objects.filter(text="Tilxat ham bor").update(sent_at=timezone.now() - timedelta(seconds=310))
        TgaCard.objects.get().save()                                    # the card read again since
        self.assertEqual((bitrix_leads.follow(), bitrix_leads.follow()), (1, 0))
        (_, first), (deal, text) = self.portal.comments              # the card when the deal was made, then the news
        self.assertEqual((deal, first), (1, self.portal.deals[1]["COMMENTS"]))
        for x in ("U odamning ismi (b)Alisher\nTilxat ham bor", "Lid kartasi hozir:", "Olish joyi: Aeroport"):
            self.assertIn(x, text)
        self.assertEqual(len(self.portal.deals), 1)

    def test_thanks_are_no_news(self) -> None:
        c = self.made()
        self.write(c, "Xo'p, rahmat!")
        self.write(c, "", attachments=[{"type": "template", "payload": {}}])
        self.assertEqual(bitrix_leads.follow(), 0)
        self.write(c, "", attachments=[{"type": "image", "payload": {"url": "https://x"}}])
        self.assertEqual(bitrix_leads.follow(), 1)
        self.assertIn("rasm yoki fayl", self.portal.comments[-1][1])

    def test_a_comment_not_written_is_tried_again(self) -> None:
        c = self.made()
        self.write(c, "Ismi Alisher")
        self.portal.down = True
        self.assertEqual(bitrix_leads.follow(), 0)
        self.portal.down = False
        self.assertEqual(bitrix_leads.follow(), 1)

    def test_a_moved_deal_silences_the_ai_until_it_is_closed(self) -> None:
        c = self.made()
        ai = lambda: seller.answers()(c)
        bitrix_leads.look()
        self.assertTrue(ai())
        for move, answered in (({"STAGE_ID": "UC_1"}, False), ({"STAGE_ID": "NEW"}, True),
                               ({"CATEGORY_ID": 13, "STAGE_ID": "C13:NEW"}, False), ({"STAGE_ID": "C13:WON", "CLOSED": "Y"}, True)):
            self.portal.deals[1].update(move)
            bitrix_leads.look()
            self.assertEqual(ai(), answered, move)
        self.portal.deals[1].update(CLOSED="N", STAGE_ID="C13:UC_2")
        bitrix_leads.look()
        self.assertFalse(ai())
        self.portal.down = True
        bitrix_leads.follow()
        self.assertFalse(ai())                                          # Bitrix24 silent: as last known
        self.portal.down = False
        m = self.write(c, "Menejerga yozgandim")
        del self.portal.deals[1]
        bitrix_leads.look()
        self.assertTrue(ai())                                           # deleted there
        c.refresh_from_db()
        self.assertEqual(c.bot_upto, m.pk)                              # written to the manager: not answered now

    def test_a_message_after_the_deal_came_back_is_answered(self) -> None:
        c = self.made()
        self.portal.deals[1]["STAGE_ID"] = "UC_1"
        bitrix_leads.look()
        old = self.write(c, "menejerga", 60)
        self.portal.deals[1].update(STAGE_ID="NEW", MOVED_TIME=(timezone.now() - timedelta(seconds=30)).isoformat())
        self.write(c, "salom", 10)                                      # before the minute's run saw the move
        bitrix_leads.look()
        c.refresh_from_db()
        self.assertEqual(c.bot_upto, old.pk)
        self.assertTrue(seller.answers()(c))

    def test_the_deal_is_looked_at_when_a_telegram_customer_writes(self) -> None:
        self.made()

        def wrote(n: int) -> bool:
            tga.message({"telegram_id": 7, "message_id": n, "text": "salom", "date": int(timezone.now().timestamp())})
            return tga.begin({"telegram_id": 7})["ai"]
        self.assertTrue(wrote(1))
        self.portal.deals[1]["STAGE_ID"] = "UC_1"
        self.assertFalse(wrote(2))
        self.portal.down = True
        self.assertFalse(wrote(3))
        self.portal.down = False
        self.portal.deals[1]["STAGE_ID"] = "NEW"
        self.assertTrue(wrote(4))

    def test_a_deal_taken_while_the_ai_writes_stops_the_answer(self) -> None:
        c = self.made()
        Contact.objects.filter(pk=c.pk).update(channel="ig")
        SellerState.objects.update(ig_on=True)
        m = self.write(c, "salom", 10)
        self.portal.deals[1]["STAGE_ID"] = "UC_1"
        self.assertEqual(ig_ai.ig_answer({"contact": c.pk, "message": m.pk, "text": "Eshitaman"}), {"result": "off"})

    def test_the_deal_is_looked_at_before_the_ai_starts_writing(self) -> None:
        c = self.made()
        Contact.objects.filter(pk=c.pk).update(channel="ig")
        SellerState.objects.update(ig_on=True, wait_seconds=5)
        self.portal.deals[1]["STAGE_ID"] = "UC_1"                       # moved, not seen by the minute's run yet
        m = self.write(c, "salom", 10)
        self.assertEqual(ig_ai.ig_next({})["due"], [c.pk])
        self.assertIsNone(ig_ai.ig_take({"contact": c.pk})["item"])
        c.refresh_from_db(), m.refresh_from_db()
        self.assertFalse(ig_ai.writing(c, m))
        self.portal.deals[1]["STAGE_ID"] = "NEW"
        bitrix_leads.look()
        Contact.objects.update(bot_upto=0)
        self.assertFalse(ig_ai.writing(c, m))                           # not given to the AI yet
        self.assertTrue(ig_ai.ig_take({"contact": c.pk})["item"])
        m.refresh_from_db()
        self.assertTrue(ig_ai.writing(c, m))
        self.portal.deals[1]["STAGE_ID"] = "UC_1"
        bitrix_leads.look()
        self.assertFalse(ig_ai.writing(c, m))                           # taken meanwhile

    def test_only_that_customer_is_silenced(self) -> None:
        self.made()
        self.portal.deals[1]["STAGE_ID"] = "UC_1"
        bitrix_leads.look()
        self.assertTrue(seller.answers()(Contact.objects.create(igsid="tga:8", channel="tga")))

    def test_a_deleted_customer_leaves_the_queue(self) -> None:
        self.connect()
        self.chat().delete()
        self.assertFalse(BitrixDeal.objects.exists())


class PhoneTests(SimpleTestCase):
    def test_phones(self) -> None:
        for text in ("901112233", "tel: +998 (90) 111-22-33", "998901112233 Jasur", "+7 916 123 45 67"):
            self.assertTrue(bitrix_leads.phone_in(text), text)
        for text in ("STIR 301234567", "60 000 000 so'm", "2026-12-23 15:00", "8600123412341234", "ish 1234-5678/2026"):
            self.assertFalse(bitrix_leads.phone_in(text), text)
