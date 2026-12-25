"""Instagram Direct answered by Hermes' support profile (ig_ai.py): who is handed to its bridge, and the answer sent.
Meta is a stand-in: nothing is sent."""

import json
from datetime import timedelta
from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from marketing import graph, guide, openrouter, telegram
from marketing.graph import MetaError
from marketing.meta_app import store
from marketing.models import BotUser
from marketing.tests import ORIENT, PAGE_TOKEN, keep_brand

from . import ig_ai
from .models import Contact, Message, SellerState, SellerTester, TgaCard

KEY = "k" * 64


@override_settings(HERMES_KEY=KEY)
class IgAiTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.st = SellerState.objects.create(pk=1, ig_on=True, wait_seconds=5)
        self.c = Contact.objects.create(igsid="555", username="ali", name="Ali")
        self.calls: List[Dict[str, Any]] = []
        self.refuse = False
        p = mock.patch.object(graph, "call", self._meta)
        p.start()
        self.addCleanup(p.stop)
        self.slept: List[float] = []
        p = mock.patch.object(ig_ai.time, "sleep", self.slept.append)
        p.start()
        self.addCleanup(p.stop)

    def _meta(self, method, path, token, env, **p):
        if method == "GET":
            return {"access_token": PAGE_TOKEN}
        if self.refuse:
            raise self.refuse if isinstance(self.refuse, MetaError) else MetaError("(#10) Application does not have permission")
        self.calls.append(p)
        return {"recipient_id": "555", "message_id": f"out{len(self.calls)}"}

    def write(self, text: str, ago: float = 10, direction: str = "in", c: Contact = None, **more: Any) -> Message:
        c, at = c or self.c, timezone.now() - timedelta(seconds=ago)
        m = Message.objects.create(contact=c, account_id=ORIENT["ig_user_id"], mid=f"m{Message.objects.count()}",
                                   direction=direction, text=text, sent_at=at, **more)
        Contact.objects.filter(pk=c.pk).update(last_message_at=at, **({"last_inbound_at": at} if direction == "in" else {}))
        return m

    def next(self) -> List[Dict[str, Any]]:
        """Who is due, and what a worker is given for each."""
        due = Client().get("/api/hermes/tga/ig_next", HTTP_AUTHORIZATION=f"Bearer {KEY}").json()["due"]
        taken = [self.post("ig_take", {"contact": pk}).json() for pk in due]
        self.given = taken[0] if taken else {}
        return [t["item"] for t in taken if t["item"]]

    def post(self, action: str, body: Dict[str, Any], key: str = KEY):
        return Client().post(f"/api/hermes/tga/{action}", json.dumps(body), content_type="application/json",
                             HTTP_AUTHORIZATION=f"Bearer {key}")

    def answer(self, m: Message, text: str = "Assalomu alaykum!") -> str:
        return self.post("ig_answer", {"contact": self.c.pk, "message": m.pk, "text": text}).json()["result"]

    def sent(self) -> List[str]:
        return [c["message"]["text"] for c in self.calls]

    # ------------------------------------------------------------- who is handed over

    def test_only_with_the_key(self) -> None:
        self.assertEqual(Client().get("/api/hermes/tga/ig_next").status_code, 403)
        self.assertEqual(self.post("ig_answer", {}, key="x").status_code, 403)

    def test_quick_messages_go_together_once_with_the_guide(self) -> None:
        guide.save({"name": "", "text": "# 1. Qoida\n\nQisqa yoz."}, "uz")
        self.write("Salom", 12)
        last = self.write("Qarz masalasi", 8, attachments=[{"type": "image", "payload": {"url": "https://x.fbsbx.com/a"}}])
        got = self.next()
        self.assertEqual([(i["contact"], i["message"], i["username"]) for i in got], [(self.c.pk, last.pk, "ali")])
        self.assertEqual([m["text"] for m in got[0]["messages"]], ["Salom", "Qarz masalasi"])
        self.assertEqual(got[0]["messages"][1]["attachments"], [{"kind": "photo", "name": "", "url": "https://x.fbsbx.com/a"}])
        self.assertEqual(self.given["guide"], "# 1. Qoida\n\nQisqa yoz.")
        self.assertEqual(self.next(), [])                                       # the bridge has it
        self.assertEqual(self.answer(last), "sent")
        self.assertEqual(self.sent(), ["Assalomu alaykum!"])
        self.assertEqual(self.answer(last), "not_this")                         # never twice
        newer = self.write("Rahmat", 6)
        self.assertEqual([m["text"] for m in self.next()[0]["messages"]], ["Rahmat"])
        self.assertEqual(self.answer(newer), "sent")

    def test_instagrams_own_card_is_no_file(self) -> None:
        card = [{"type": "template", "payload": {"generic": {"elements": []}}}]
        m = self.write("", attachments=card)
        self.assertEqual(self.next(), [])
        self.write("Ali 90 111 22 33", 12)
        got = self.next()[0]
        self.assertEqual((got["message"], [a for x in got["messages"] for a in x["attachments"]]), (m.pk, []))

    def test_the_wait_and_old_messages(self) -> None:
        self.write("hozirgina", 1)
        self.assertEqual(self.next(), [])
        Message.objects.all().delete()
        self.write("kecha yozgan edim", 3 * 3600)
        self.assertEqual(self.next(), [])

    def test_off_nobody(self) -> None:
        m = self.write("Salom")
        SellerState.objects.update(ig_on=False, tga_on=True)
        self.assertEqual(self.next(), [])
        self.assertEqual(self.answer(m), "off")
        self.assertEqual(self.calls, [])

    def test_test_mode_the_testers_alone(self) -> None:
        SellerState.objects.update(ig_on=False, testing=True)
        SellerTester.objects.create(scope="instagram", who="vali")
        SellerTester.objects.create(scope="telegram", who="ali")
        vali = Contact.objects.create(igsid="556", username="Vali")
        self.write("Salom")
        self.write("Salom", c=vali)
        self.assertEqual([i["contact"] for i in self.next()], [vali.pk])

    def at(self, text: str, minutes: float) -> None:
        """The message with these words was written so many minutes ago."""
        Message.objects.filter(text=text).update(sent_at=timezone.now() - timedelta(minutes=minutes))

    def test_staff_wrote_the_ai_is_silent_half_an_hour_and_then_reads_it(self) -> None:
        m = self.write("Salom", 30)
        self.write("Men javob beraman", 20, "out", raw={"panel": "owner"})
        self.assertEqual(self.answer(m), "not_this")
        self.write("Xo'p", 10)
        self.assertEqual(self.next(), [])                                       # staff are there: theirs to answer
        self.at("Salom", 50), self.at("Men javob beraman", 40), self.at("Xo'p", 20)
        self.assertEqual(self.next(), [])                                       # came inside the pause: 30 minutes of its own
        self.at("Xo'p", 31)
        got = self.next()[0]                                                    # staff did not answer it: the seller does
        self.assertEqual((got["staff"], [x["text"] for x in got["messages"]]), (["Men javob beraman"], ["Xo'p"]))
        self.assertEqual([(x["who"], x["text"]) for x in got["missed"]], [("customer", "Salom"), ("staff", "Men javob beraman")])
        self.assertRegex(got["missed"][0]["at"], r"^\d\d\.\d\d \d\d:\d\d$")

    def test_long_after_staff_the_ai_answers_at_once(self) -> None:
        self.write("Ertaga keling", 31 * 60, "out", raw={"panel": "owner"})
        self.write("Manzil qayerda?", 8)
        self.assertEqual([x["text"] for x in self.next()[0]["messages"]], ["Manzil qayerda?"])

    def test_what_the_seller_saw_is_not_told_again_unless_it_remembers_nothing(self) -> None:
        seen = self.write("Salom", 50 * 60)
        self.write("Assalomu alaykum!", 49 * 60, "out", raw={"bot": "hermes"})
        Contact.objects.update(bot_upto=seen.pk)
        self.write("Qarz masalasi", 8)
        self.assertEqual(self.next()[0]["missed"], [])
        Message.objects.filter(text="Qarz masalasi").update(raw={})            # handed over anew
        fresh = self.post("ig_take", {"contact": self.c.pk, "fresh": True}).json()["item"]
        self.assertEqual([(x["who"], x["text"]) for x in fresh["missed"]], [("customer", "Salom"), ("seller", "Assalomu alaykum!")])

    def test_given_back_to_the_seller_before_the_pause_is_over(self) -> None:
        staff = Client()
        staff.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        act = lambda what: staff.post(f"/api/seller/conversations/{self.c.pk}/{what}", {}, content_type="application/json")  # noqa: E731
        shown = lambda: staff.get(f"/api/seller/conversations/{self.c.pk}").json()["customer"]  # noqa: E731
        self.assertEqual(Client().post(f"/api/seller/conversations/{self.c.pk}/release").status_code, 401)
        self.write("Salom", 30)
        self.write("O'zim yozaman", 8, "out", raw={"panel": "owner"})
        self.write("Yana savol", 6)
        self.assertEqual((self.next(), shown()["paused"]), ([], True))
        self.assertEqual(act("take").status_code, 409)                          # nobody is kept from the seller for good
        self.assertEqual(act("release").json(), {"ok": True})                   # though staff wrote a moment ago
        self.assertEqual([x["text"] for x in self.next()[0]["messages"]], ["Yana savol"])
        self.assertEqual((shown()["paused"], shown()["taken_by"]), (False, None))
        Contact.objects.update(released_at=timezone.now() - timedelta(seconds=10))
        self.write("Yana yozaman", 4, "out", raw={"panel": "owner"})            # staff write again: silent again
        self.assertTrue(shown()["paused"])

    def test_the_page_shows_until_when_the_seller_is_silent(self) -> None:
        staff = Client()
        staff.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        self.write("Salom", 30)
        out = self.write("Men javob beraman", 20, "out", raw={"panel": "owner"})
        got = staff.get(f"/api/seller/conversations/{self.c.pk}").json()["customer"]
        self.assertEqual((got["paused"], got["taken_by"]), (True, None))
        self.assertAlmostEqual(got["paused_until"], (out.sent_at + timedelta(minutes=30)).timestamp() * 1000, delta=1000)
        self.assertEqual(staff.get("/api/seller/overview").json()["pause_minutes"], 30)
        self.at("Men javob beraman", 31)
        self.assertFalse(staff.get("/api/seller/conversations").json()["items"][0]["paused"])

    def test_the_card_of_a_customer_staff_answer_is_to_be_read(self) -> None:
        def look():
            got = Client().get("/api/hermes/tga/ig_next", HTTP_AUTHORIZATION=f"Bearer {KEY}").json()
            return {"due": got["due"], "cards": got["cards"]}
        self.write("Qarzim bor, 300 mln", 300)
        self.assertEqual(look(), {"due": [self.c.pk], "cards": []})             # the seller's: it reads the card itself
        self.write("Keling, gaplashamiz", 200, "out", raw={"panel": "owner"})
        self.assertEqual(look(), {"due": [], "cards": [self.c.pk]})
        card = TgaCard(contact=self.c)
        card.data = {"card": {}}
        card.save()
        self.assertEqual(look()["cards"], [])                                   # read since the last message
        TgaCard.objects.update(updated_at=timezone.now() - timedelta(seconds=150))
        self.write("Ertaga boraman", 90)
        self.assertEqual(look()["cards"], [self.c.pk])
        self.write("hozir yozdim", 5)
        self.assertEqual(look()["cards"], [])                                   # not while they are still writing

    def test_an_unanswered_one_is_handed_over_once_more(self) -> None:
        m = self.write("Salom")
        for expected in (1, 1, 0):
            self.assertEqual(len(self.next()), expected)
            m.refresh_from_db()
            m.raw["ai"]["at"] = (timezone.now() - timedelta(minutes=5)).isoformat()
            m.save()

    def test_a_message_written_during_the_answer_is_next(self) -> None:
        first = self.write("Salom", 20)
        self.assertEqual(len(self.next()), 1)
        self.write("Yana bir savol", 8)
        self.assertEqual(self.next(), [])
        self.assertEqual(self.answer(first), "sent")
        self.assertEqual([m["text"] for m in self.next()[0]["messages"]], ["Yana bir savol"])

    # ------------------------------------------------------------- the answer

    def test_a_refusal_is_kept_with_metas_words(self) -> None:
        m = self.write("Salom")
        self.refuse = True
        self.assertEqual(self.answer(m), "refused")
        self.assertTrue(Message.objects.get(direction="out").error.startswith("ig_refused: (#10)"))

    def test_not_outside_the_window(self) -> None:
        self.assertEqual(self.answer(self.write("Salom", 25 * 3600)), "window")
        self.assertEqual(self.calls, [])

    def test_the_echo_that_came_first_is_the_sellers(self) -> None:
        m = self.write("Salom")
        Message.objects.create(contact=self.c, mid="out1", direction="out", text="Assalomu alaykum!",
                               sent_at=timezone.now() - timedelta(days=1))
        self.assertEqual(self.answer(m), "sent")
        self.assertEqual(Message.objects.get(mid="out1").raw["bot"], "hermes")

    def test_a_long_answer_is_cut_as_instagram_takes_it(self) -> None:
        text = "\n\n".join("Ўзбекча гап. " * 30 for _ in range(3))
        got = ig_ai.pieces(text)
        self.assertTrue(all(len(p.encode()) <= 950 for p in got))
        self.assertEqual("".join("".join(got).split()), "".join(text.split()))
        self.assertEqual(ig_ai.pieces("  "), [])

    def test_the_page_says_when_the_bridge_is_silent(self) -> None:
        self.assertEqual(ig_ai.health()["code"], "ig_ai_unreachable")
        self.next()
        self.assertIsNone(ig_ai.health())

    # ------------------------------------------------------------- the account's guard

    def test_two_seconds_between_any_two_messages(self) -> None:
        other = Contact.objects.create(igsid="556", username="vali")
        first, second = self.write("Salom"), self.write("Salom", c=other)
        self.assertEqual(self.answer(first), "sent")
        self.assertEqual(self.slept, [])
        text = "\n\n".join("Gap. " * 150 for _ in range(2))
        got = self.post("ig_answer", {"contact": other.pk, "message": second.pk, "text": text}).json()["result"]
        self.assertEqual((got, len(self.calls), len(self.slept)), ("sent", 3, 2))
        self.assertAlmostEqual(self.slept[0], 2, delta=0.5)
        self.assertAlmostEqual(self.slept[1], 4, delta=0.5)      # sleep is a stand-in here: the clock did not move

    def test_metas_warning_rests_the_ai_and_the_answer_goes_later(self) -> None:
        for refuse, seconds in ((MetaError("(#613) Calls to this api have exceeded the rate limit."), 900),
                                (MetaError("Birozdan keyin urinib ko'ring", 80002), 900),
                                (MetaError("Siz vaqtincha bloklandingiz", 368), 86400)):
            with self.subTest(str(refuse)):
                SellerState.objects.update(ig_limited={}, ig_next_send=None)
                m = self.write("Salom")
                self.assertTrue(self.next())
                self.refuse, sent = refuse, len(self.calls)
                got = self.post("ig_answer", {"contact": self.c.pk, "message": m.pk, "text": "Javob"}).json()
                self.assertEqual(got["result"], "limited")
                self.assertAlmostEqual(got["seconds"], seconds, delta=5)
                self.assertFalse(Message.objects.exclude(error="").exists())
                self.refuse = False
                self.assertEqual(self.answer(m), "limited")                 # Meta is not even asked while it rests
                self.assertEqual(len(self.calls), sent)
                late = Contact.objects.create(igsid=f"9{seconds}{sent}", username="late")
                self.write("Salom", c=late)
                self.assertEqual(self.next(), [])
                self.assertIsNone(self.post("ig_take", {"contact": late.pk}).json()["item"])
                h = ig_ai.health()
                self.assertEqual((h["state"], h["code"]), ("warn", "ig_limited"))
                self.assertIn("gacha", h["detail"])
                SellerState.objects.update(ig_limited={"reason": "x", "until": timezone.now().isoformat()})
                self.assertIsNone(ig_ai.health())
                self.assertEqual([i["contact"] for i in self.next()], [late.pk])
                self.assertEqual(self.answer(m), "sent")
                self.assertEqual(self.answer(m), "not_this")
                late.delete()

    def test_a_refusal_of_one_message_does_not_rest_the_ai(self) -> None:
        self.refuse = True
        self.assertEqual(self.answer(self.write("Salom")), "refused")
        self.assertEqual(SellerState.objects.get().ig_limited, {})

    # ------------------------------------------------------------- the lead, as on Telegram

    def test_an_instagram_lead_reaches_the_managers(self) -> None:
        u = BotUser(telegram_id=1, status="member", first_seen=timezone.now(), last_seen=timezone.now())
        u.data = {}
        u.save()
        self.write("Qarz, 90 111 22 33")
        said = json.dumps({"ism": "Ali", "telefon": "901112233", "ehtiyoj": 2})
        told: list = []
        with mock.patch.object(openrouter, "answer", lambda m, quick=False: {"text": said}), \
                mock.patch.object(openrouter, "saved", lambda: {"model": "m"}), \
                mock.patch.object(telegram, "token", lambda: "t"), \
                mock.patch.object(telegram, "_call", lambda t, m, p=None: told.append(p) or {}):
            self.assertEqual(self.post("lead", {"contact": self.c.pk}).json()["told"], "sent")
            again = self.post("tool", {"key": f"ig-firm-{self.c.pk}", "name": "lid_yangilash", "args": {"byudjet": "5 mln"}})
        self.assertEqual(again.json()["holat"], "BAJARILDI")
        self.assertEqual(len(told), 1)
        self.assertIn("Instagram: @ali", told[0]["text"])
        self.assertEqual(TgaCard.objects.get().data["card"]["byudjet"], "5 mln")
