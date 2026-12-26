"""The lead card of the Telegram account's conversations (tga_lead.py): what the managers are told, once, and what the
AI is told of it. The model and Telegram are stood in for: nothing is sent."""

import json
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from marketing import bitrix, openrouter, telegram
from marketing.models import BotUser

from . import tga_lead
from .models import BitrixDeal, ChatMemory, Contact, Message, TgaCard

KEY = "k" * 64


def card(**more: Any) -> Dict[str, Any]:
    return {"ism": "Dilnoza", "telefon": "", "xulosa": "Qarz qaytmagan.", "byudjet": "60 mln", "ehtiyoj": 2, "tolov": 2,
            "hujjat": 1, "tezlik": 1, "qaror": 0, **more}


@override_settings(HERMES_KEY=KEY)
class TgaLeadTests(TestCase):
    def setUp(self) -> None:
        now = timezone.now()
        for uid, status in ((1, "member"), (2, "waiting"), (3, "member")):
            u = BotUser(telegram_id=uid, status=status, first_seen=now, last_seen=now)
            u.data = {}
            u.save()
        self.said: Any = card()
        self.sent: list = []
        self.refuse = False
        for p in (mock.patch.object(openrouter, "answer", self._model), mock.patch.object(telegram, "token", lambda: "t"),
                  mock.patch.object(openrouter, "saved", lambda: {"model": "m"}),      # a model is connected on the panel
                  mock.patch.object(telegram, "_call", self._send)):
            p.start()
            self.addCleanup(p.stop)
        self.n = 0

    def _model(self, messages, quick=False):
        self.asked = messages
        if isinstance(self.said, Exception):
            raise self.said
        return {"text": self.said if isinstance(self.said, str) else f"```json\n{json.dumps(self.said)}\n```"}

    def _send(self, token, method, params=None):
        if self.refuse:
            raise telegram.TelegramError("blocked")
        self.sent.append(params)
        return {}

    def call(self, action: str, body: Dict[str, Any], key: str = KEY):
        return Client().post(f"/api/hermes/tga/{action}", json.dumps(body), content_type="application/json",
                             HTTP_AUTHORIZATION=f"Bearer {key}")

    def turn(self, text: str) -> Dict[str, Any]:
        self.n += 1
        self.call("message", {"telegram_id": 7001, "message_id": self.n, "text": text, "first_name": "Dilnoza"})
        return self.call("lead", {"telegram_id": 7001}).json()

    def test_only_with_the_key(self) -> None:
        self.assertEqual(self.call("lead", {"telegram_id": 7001}, key="x").status_code, 403)

    def test_the_managers_are_told_once_a_phone_is_left(self) -> None:
        self.assertEqual(self.turn("qarzimni bermayapti")["told"], "none")
        self.assertEqual(self.sent, [])
        self.said = card(telefon="901112233")
        got = self.turn("90 111 22 33")
        self.assertEqual((got["told"], got["phone"]), ("sent", True))
        self.assertEqual([m["chat_id"] for m in self.sent], [1, 3])            # those with access, not who waits
        self.assertIn("901112233", self.sent[0]["text"])
        self.assertIn("B (6/10 ball)", self.sent[0]["text"])
        self.assertEqual(self.turn("rahmat")["told"], "sent")
        self.assertEqual(len(self.sent), 2)                                    # not told twice
        self.assertEqual(Contact.objects.get().phone, "901112233")
        self.assertNotIn("901112233", TgaCard.objects.get().sealed)

    def test_urgent_goes_without_a_phone_and_the_phone_after_it(self) -> None:
        self.said = card(shoshilinch=True, shoshilinch_sababi="ukasi hibsda")
        self.assertEqual(self.turn("ukamni olib ketishdi")["told"], "sent")
        self.assertTrue(self.sent[0]["text"].startswith("🔴 SHOSHILINCH"))
        self.said = card(shoshilinch=True, telefon="975554433", qulay_vaqt="hozir")
        self.turn("97 555 44 33")
        self.assertEqual(len(self.sent), 4)

    # ------------------------------------------------------------- the notes of a long conversation

    def test_the_notes_are_due_every_twenty_messages_and_come_with_the_lead(self) -> None:
        """The owner: after 20 messages the AI rewrites its notes of the conversation; the next 20 are counted from
        there."""
        for n in range(19):
            got = self.direct(f"xabar {n}")
        self.assertEqual((got["memory"], got["memory_due"]), ("", False))
        got = self.direct("yigirmanchi")
        self.assertTrue(got["memory_due"])
        c = Contact.objects.get(igsid="555")
        notes = "Ism: Dilnoza\nMashina: Malibu, 3 kunga"
        self.assertEqual(self.call("memory", {"contact": c.pk, "text": notes}).json()["kept"], True)
        self.assertNotIn("Malibu", ChatMemory.objects.get(contact=c).sealed)             # sealed, like the card
        got = self.direct("yana bitta")
        self.assertEqual((got["memory"], got["memory_due"]), (notes, False))             # 1 message since the notes
        for n in range(19):
            got = self.direct(f"keyingi {n}")
        self.assertTrue(got["memory_due"])                                               # 20 since: due again
        self.call("memory", {"contact": c.pk, "text": notes + "\nSana: ertaga"})
        kept = ChatMemory.objects.get(contact=c).data
        self.assertEqual((kept["rounds"], kept["text"].splitlines()[-1]), (2, "Sana: ertaga"))
        self.assertEqual(self.call("memory", {"contact": c.pk, "text": " "}).json()["kept"], False)   # nothing to keep

    # ------------------------------------------------------------- Instagram: a new lead is Bitrix24's, not Telegram's

    def direct(self, text: str) -> Dict[str, Any]:
        self.n += 1
        c, _ = Contact.objects.get_or_create(channel=Contact.IG, igsid="555", defaults={"name": "Dilnoza"})
        Message.objects.create(contact=c, mid=f"ig{self.n}", direction=Message.Direction.INBOUND, text=text,
                               sent_at=timezone.now())
        return self.call("lead", {"contact": c.pk}).json()

    def connected(self) -> None:
        p = mock.patch.object(bitrix, "saved", lambda: {"connected_at": "2026-01-01T00:00:00+00:00"})
        p.start()
        self.addCleanup(p.stop)

    def test_a_new_lead_from_direct_goes_to_bitrix_only(self) -> None:
        self.connected()
        self.said = card(a_plus=True)
        self.assertEqual(self.direct("qarzimni bermayapti")["told"], "none")   # no phone, no deal: nobody was told
        self.said = card(a_plus=True, telefon="901112233", qulay_vaqt="ertaga 10:00")
        self.assertEqual(self.direct("90 111 22 33, ertaga 10:00")["told"], "sent")
        self.assertEqual(self.sent, [])
        self.assertEqual(BitrixDeal.objects.count(), 1)

    def test_urgent_or_asking_for_a_person_in_direct_is_still_told(self) -> None:
        self.connected()
        self.said = card(shoshilinch=True, shoshilinch_sababi="ukasi hibsda", telefon="901112233")
        self.assertEqual(self.direct("ukamni olib ketishdi 901112233")["told"], "sent")
        self.assertEqual(len(self.sent), 2)
        self.assertTrue(self.sent[0]["text"].startswith("🔴 SHOSHILINCH"))
        self.said = card(shoshilinch=True, telefon="901112233", odam_kerak=True)
        self.direct("odam kerak")
        self.assertEqual(len(self.sent), 4)

    def test_a_lead_from_direct_is_told_in_telegram_without_bitrix(self) -> None:
        self.said = card(telefon="901112233")
        self.assertEqual(self.direct("901112233")["told"], "sent")
        self.assertEqual(len(self.sent), 2)

    def test_a_lead_of_the_telegram_account_is_still_told(self) -> None:
        self.connected()
        self.said = card(telefon="901112233")
        self.turn("901112233")
        self.assertEqual(len(self.sent), 2)

    def test_someone_looking_for_a_job_is_not_called_a_customer(self) -> None:
        self.said = card(lid_emas=True, odam_kerak=True, odam_kerak_sababi="vakansiya")
        self.turn("vakansiya bormi")
        self.assertTrue(self.sent[0]["text"].startswith("ℹ️ Ijara murojaati emas"))

    def test_a_phone_the_customer_did_not_write_is_not_kept(self) -> None:
        self.said = card(telefon="+998 95 109-52-25")
        self.assertEqual(self.turn("salom")["told"], "none")

    def test_what_could_not_be_sent_is_said_and_tried_again(self) -> None:
        self.said, self.refuse = card(telefon="901112233"), True
        self.assertEqual(self.turn("901112233")["told"], "failed")
        self.refuse = False
        self.assertEqual(self.turn("alo")["told"], "sent")
        for bad in (openrouter.OpenRouterError("down"), "uzr", "[1]"):
            self.said = bad
            self.assertEqual(self.turn("alo")["told"], "failed")

    def test_with_no_model_on_the_panel_the_card_is_what_the_ai_wrote_and_nothing_is_called_failed(self) -> None:
        with mock.patch.object(openrouter, "saved", lambda: None):
            first = self.turn("Salom")
            self.assertEqual((first["told"], first["matter"], first["phone"]), ("none", False, False))
            second = self.turn("Malibu kerak, raqamim 90 111 22 33")
            self.assertEqual((second["told"], second["matter"], second["phone"], second["name"]), ("none", True, True, False))
        self.assertEqual(self.sent, [])                                        # nobody is told from a card nobody read
        self.assertFalse(hasattr(self, "asked"))                               # and the model was not asked

    def test_two_numbers_of_the_customer_are_kept_apart(self) -> None:
        self.said = card(telefon="901115566, 912227788")
        self.turn("90 111 55 66 yoki 91 222 77 88 ga qo'ng'iroq qiling")
        self.assertEqual(Contact.objects.get().phone, "+998901115566, +998912227788")
        self.said = card(telefon="901115566, 935550000")                       # the second is not the customer's
        self.turn("rahmat")
        self.assertEqual(TgaCard.objects.get().data["card"]["telefon"], "+998901115566")

    def test_a_phone_and_a_name_given_once_are_not_lost_in_a_long_conversation(self) -> None:
        self.said = card(ism="Dilnoza Karimova", telefon="901112233")
        self.assertTrue(self.turn("Dilnoza Karimova, 90 111 22 33")["ready"])
        self.said = card(ism="", telefon="")                                    # their message is out of what is read
        got = self.turn("yana 20 ta rasm yubordim")
        self.assertEqual([got[k] for k in ("phone", "name", "full_name", "ready")], [True, True, True, True])
        self.assertEqual((TgaCard.objects.get().data["card"]["telefon"], Contact.objects.get().phone), ("901112233", "901112233"))
        self.said = card(ism="Dilnoza Karimova", telefon="935554433")           # another number of theirs: the new one
        self.turn("yangi raqamim 93 555 44 33")
        self.assertEqual(TgaCard.objects.get().data["card"]["telefon"], "935554433")

    def test_the_ai_is_told_what_is_still_needed_to_call_back(self) -> None:
        self.said = card(ism="", xulosa="Salomlashdi.", byudjet="")
        got = self.turn("salom")
        self.assertEqual([got[k] for k in ("lead", "matter", "name", "full_name", "phone", "ready")],
                         [True, False, False, False, False, False])
        self.said = card(avtomobil="iqtisodiy", odam_kerak=True)
        got = self.turn("qarzimni bermayapti, odam bilan gaplashaman")
        self.assertEqual([got[k] for k in ("told", "matter", "name", "full_name", "ready")],
                         ["sent", True, True, False, False])                    # told of it, and still no lead
        self.said = card(ism="Dilnoza Karimova", avtomobil="iqtisodiy", telefon="901112233", odam_kerak=True)
        got = self.turn("Dilnoza Karimova 90 111 22 33")
        self.assertEqual([got[k] for k in ("told", "full_name", "phone", "ready")], ["sent", True, True, True])
        self.said = card(lid_emas=True)
        self.assertFalse(self.turn("reklama taklif qilaman")["lead"])

    def test_numbers_given_and_asked_are_counted(self) -> None:
        self.turn("salom")
        self.call("answer", {"telegram_id": 7001, "message_id": 90, "text": "Telefon raqamingizni yozing. +998 95 109-52-25"})
        got = self.turn("yo'q")
        self.assertEqual((got["given"], got["asked"]), (1, 1))

    def test_the_chosen_account_is_told_and_taken_to_the_customer(self) -> None:
        def notify(what: str = "", **body: Any):
            return self.client.post(f"/api/seller/lead-notify{what}", json.dumps(body), content_type="application/json")
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))
        self.assertEqual(notify("/set", who="salom dunyo").json()["code"], "seller.who")
        got = notify("/set", who="Orientadmin").json()                  # it has not pressed Start in the bot yet
        self.assertEqual((got["notify"]["label"], got["notify"]["chat"], got["reached"]), ("@Orientadmin", "", False))
        self.assertEqual(notify("/test").json()["code"], "seller.unreached")
        self.said = card(telefon="+998 90 111 22 33")
        self.turn("raqamim +998 90 111 22 33")
        self.assertEqual([p["chat_id"] for p in self.sent], [1, 3])     # until then: everyone with access, as before
        u = BotUser(telegram_id=2, status="waiting", first_seen=timezone.now(), last_seen=timezone.now())
        BotUser.objects.filter(telegram_id=2).delete()
        u.data = {"username": "OrientAdmin"}
        u.save()
        self.assertEqual(self.client.get("/api/seller/lead-notify").json()["chat"], "2")
        self.assertTrue(notify("/test").json()["ok"])
        self.sent.clear()
        self.said = card(telefon="+998 90 111 22 33", shoshilinch=True, shoshilinch_sababi="Sud <ertaga>")
        self.turn("ertaga sud")
        told, = self.sent                                               # the chosen account alone
        self.assertEqual((told["chat_id"], told["parse_mode"]), (2, "HTML"))
        self.assertIn('\n👤 Mijozga o\'tish: <a href="tg://user?id=7001">Dilnoza</a>\n\n', told["text"])
        self.assertIn("Sud &lt;ertaga&gt;", told["text"])
        Contact.objects.filter(igsid="tga:7001").update(username="dilnoza_k")
        c = Contact.objects.get(igsid="tga:7001")
        self.assertIn('<a href="https://t.me/dilnoza_k">@dilnoza_k</a>', tga_lead.jump(c, {}))
        self.assertIn('<a href="https://ig.me/m/ali.uz">@ali.uz</a>', tga_lead.jump(Contact(channel="ig", username="ali.uz"), {}))
        self.assertEqual(tga_lead.jump(Contact(channel="ig", igsid="9"), {}), "")
        self.sent.clear()
        self.refuse = True                                              # the chosen account blocked the bot
        self.said = card(telefon="+998 90 111 22 33", shoshilinch=True, odam_kerak=True)
        self.assertEqual(self.turn("odam bilan gaplashaman")["told"], "failed")
        self.assertEqual(notify("/set", who="").json()["notify"]["set"], False)

    def test_the_interest_follows_the_class(self) -> None:
        def after(**more: Any) -> str:
            self.said = card(**more)
            self.turn("qarz bo'yicha")
            return Contact.objects.get(igsid="tga:7001").heat
        self.assertEqual(after(), "warm")                                       # 6 marks: B, choosing
        self.assertEqual(after(ehtiyoj=0, tolov=0, hujjat=0, tezlik=0), "cold")   # C: only came with a matter
        self.assertEqual(after(ehtiyoj=0, tolov=0, hujjat=0, tezlik=0, xulosa=""), "")
        self.assertEqual(after(qaror=2), "hot")                           # 8 marks: A
        self.assertEqual(after(ehtiyoj=0, tolov=0, shoshilinch=True), "hot")
        self.assertEqual(after(a_plus=True, lid_emas=True), "")                 # not a legal matter: not marked
        self.said = card(a_plus=True)
        self.turn("yana")
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))
        pk = Contact.objects.get(igsid="tga:7001").pk
        item = next(i for i in self.client.get("/api/seller/conversations").json()["items"] if i["id"] == pk)
        self.assertEqual((item["heat"], self.client.get(f"/api/seller/conversations/{pk}").json()["customer"]["heat"]),
                         ("hot", "hot"))

    def test_class_is_counted_here(self) -> None:
        self.assertEqual(tga_lead._parse(json.dumps(card(klass="A", ehtiyoj=9)), "")["klass"], "C")
        self.assertEqual(tga_lead._parse(json.dumps(card(a_plus=True)), "")["klass"], "A+")

    # ------------------------------------------------------------- the guide's functions, called by the AI

    def tool(self, name: str, key: str = "tg-firm-7001", **args: Any) -> str:
        return self.call("tool", {"key": key, "name": name, "args": args}).json()["holat"]

    def test_the_ai_sends_a_lead_once(self) -> None:
        self.turn("90 111 22 33 qarz masalasi")                                # the reading missed the phone
        self.assertEqual(self.sent, [])
        self.assertEqual(self.tool("lid_yuborish", telefon="+998 90 111 22 33", avtomobil="Qarz"), "BAJARILDI")
        self.assertEqual(len(self.sent), 2)
        self.assertIn("Avtomobil: Qarz", self.sent[0]["text"])
        self.assertIn("B (6/10 ball)", self.sent[0]["text"])                    # the marks read before stay
        self.assertEqual(self.tool("lid_yangilash", byudjet="60 mln"), "BAJARILDI")
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(TgaCard.objects.get().data["card"]["byudjet"], "60 mln")

    def test_the_ai_cannot_make_up_a_phone(self) -> None:
        self.turn("salom")
        self.assertEqual(self.tool("lid_yuborish", telefon="901112233"), "SAQLANDI")
        self.assertEqual((self.sent, Contact.objects.get().phone), ([], ""))

    def test_the_ai_calls_a_person(self) -> None:
        self.turn("odam kerak")
        self.refuse = True
        self.assertEqual(self.tool("operatorga_otkazish", sabab="odam so'radi"), "XATO")
        self.refuse = False
        self.assertEqual(self.tool("operatorga_otkazish", sabab="odam so'radi"), "BAJARILDI")
        self.assertIn("Nega odam kerak: odam so'radi", self.sent[0]["text"])

    def test_a_function_reaches_only_its_own_conversation(self) -> None:
        self.turn("901112233")
        for key in ("", "tg-firm-7002", "ig-firm-7001", f"ig-firm-{Contact.objects.get().pk}", "7001", "tg-firm-7001 "):
            self.assertEqual(self.tool("lid_yuborish", key=key, telefon="901112233"), "XATO", key)
        self.assertEqual(self.tool("ads_pause"), "XATO")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.call("tool", {"key": "tg-firm-7001", "name": "lid_yuborish"}, key="x").status_code, 403)
