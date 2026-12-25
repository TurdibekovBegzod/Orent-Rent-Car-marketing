"""The bot run by Hermes (hermes.py): Hermes takes the bot's messages, but asks this server at every message whether
the sender has access on Bot users — nothing is restarted — and hands over what it answered."""

from __future__ import annotations

import json
from typing import Any, Dict

from django.test import override_settings

from .models import BotMessage, BotUser
from .test_bot_users import BotTestCase, update
from .test_telegram import TOKEN

HERMES_KEY = "h" * 64


def said(uid: int = 7001, text: str = "Salom", mid: int = 1, **more: Any) -> Dict[str, Any]:
    return {"telegram_id": uid, "chat_type": "dm", "message_id": mid, "date": 1_797_000_000 + mid, "kind": "text",
            "text": text, "username": "nodira_m", "first_name": "Nodira", "last_name": "M", "language": "uz",
            "bot": "marketolog", **more}


@override_settings(HERMES_KEY=HERMES_KEY)
class HermesTests(BotTestCase):
    def call(self, path: str, body: Any, key: str = HERMES_KEY):
        self.client.logout()                                         # Hermes' plugin has no panel session
        data = body if isinstance(body, str) else json.dumps(body)
        return self.client.post(f"/api/hermes/{path}", data, content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {key}")

    def staff(self, path: str, body: Dict[str, Any]):
        self.client.force_login(self.staff_user)
        return self.post(path, body)

    def setUp(self) -> None:
        super().setUp()
        from django.contrib.auth import get_user_model

        self.staff_user = get_user_model().objects.get(username="staff")

    def test_only_with_the_key(self) -> None:
        self.assertEqual(self.call("message", said(), key="wrong").status_code, 403)
        self.assertEqual(self.call("message", said(), key="").status_code, 403)
        self.assertEqual(self.call("answer", {"telegram_id": 7001, "text": "x"}, key="wrong").status_code, 403)
        self.assertFalse(BotUser.objects.exists())
        self.assertEqual(self.call("message", "not json").status_code, 400)
        self.assertEqual(self.call("message", [1]).status_code, 400)

    def test_hermes_is_told_which_bot_is_saved(self) -> None:
        self.assertEqual(self.call("bot", {}).json(), {"ok": True, "token": "", "id": None, "username": ""})      # none saved
        self.assertEqual(self.staff("/api/marketing/telegram/save", {"token": TOKEN}).status_code, 200)
        got = self.call("bot", {}).json()
        self.assertEqual((got["ok"], got["token"], bool(got["username"])), (True, TOKEN, True))
        self.assertEqual(self.call("bot", {}, key="wrong").status_code, 403)
        self.client.force_login(self.staff_user)                     # a panel session is not the key
        self.assertEqual(self.client.post("/api/hermes/bot", "{}", content_type="application/json").status_code, 403)

    def test_hermes_is_told_the_brands_competitors_and_nothing_else_of_it(self) -> None:
        from .models import SavedBrand

        self.assertEqual(self.call("competitors", {}).json(), {"ok": True, "competitors": [], "brand": ""})   # no brand
        for key, name, handle, rivals in (("b1", "Aurora", "aurora.law", "@rival_one, rival.two"),
                                          ("b2", "Second", "second.law", ["third_firm"])):
            row = SavedBrand(key=key)
            row.data = {"name": name, "instagram": handle, "competitors": rivals, "token": "EAA" + "x" * 40,
                        "ig_user_id": "17841400001"}
            row.save()
        first = self.call("competitors", {}).json()
        self.assertEqual(first, {"ok": True, "competitors": ["rival_one", "rival.two"], "brand": "Aurora"})
        self.assertEqual(self.call("competitors", {"instagram": "@Second.Law"}).json()["competitors"], ["third_firm"])
        self.assertEqual(self.call("competitors", {"instagram": "unknown"}).json()["brand"], "Aurora")
        self.assertEqual(self.call("competitors", {}, key="wrong").status_code, 403)

    def test_off_without_a_key(self) -> None:
        with override_settings(HERMES_KEY=""):
            self.assertEqual(self.call("message", said(), key="").status_code, 404)
            self.assertEqual(self.call("answer", {"telegram_id": 7001, "text": "x"}).status_code, 404)
        self.assertFalse(BotUser.objects.exists())

    def test_a_stranger_waits_and_is_not_allowed(self) -> None:
        got = self.call("message", said(text="Assalomu alaykum"))
        self.assertEqual(got.json(), {"ok": True, "allowed": False})
        row = BotUser.objects.get(telegram_id=7001)
        self.assertEqual((row.status, row.messages), (BotUser.WAITING, 1))
        self.assertEqual(row.data["first_name"], "Nodira")
        kept = row.conversation.get()
        self.assertEqual((kept.direction, kept.kind, kept.data["text"]), (BotMessage.IN, "text", "Assalomu alaykum"))
        self.assertNotIn("Assalomu", kept.sealed)
        self.assertEqual(self.ai.chats, [])                          # this server's own agent answers nobody
        self.assertEqual(self.sent_texts(), [])

    def test_access_given_and_taken_on_bot_users_counts_at_the_next_message(self) -> None:
        self.assertFalse(self.call("message", said()).json()["allowed"])
        self.assertEqual(self.staff("/api/people/grant", {"telegram_id": 7001, "name": "Nodira"}).status_code, 200)
        self.assertTrue(self.call("message", said(mid=2)).json()["allowed"])
        self.assertEqual(self.staff("/api/people/remove", {"telegram_id": 7001}).status_code, 200)
        self.assertFalse(self.call("message", said(mid=3)).json()["allowed"])
        self.assertEqual(BotUser.objects.get(telegram_id=7001).messages, 3)

    def test_a_message_sent_twice_is_kept_once(self) -> None:
        self.call("message", said())
        self.staff("/api/people/grant", {"telegram_id": 7001, "name": "Nodira"})
        self.assertTrue(self.call("message", said()).json()["allowed"])
        self.assertEqual(BotMessage.objects.count(), 1)

    def test_what_hermes_cannot_tell_of_the_sender_stays(self) -> None:
        self.call("message", said())
        self.call("message", said(mid=2, username="", first_name="", last_name="", language=""))
        info = BotUser.objects.get(telegram_id=7001).data
        self.assertEqual((info["username"], info["first_name"], info["language"]), ("nodira_m", "Nodira", "uz"))

    def test_a_voice_message_is_kept_as_one(self) -> None:
        self.call("message", said(kind="voice", text=""))
        kept = BotMessage.objects.get()
        self.assertEqual((kept.kind, kept.data["text"]), ("voice", ""))

    def test_in_a_group_only_access_is_looked_up(self) -> None:
        self.assertFalse(self.call("message", said(chat_type="group")).json()["allowed"])
        self.assertFalse(BotUser.objects.exists())
        self.call("message", said())
        self.staff("/api/people/grant", {"telegram_id": 7001, "name": "Nodira"})
        self.assertTrue(self.call("message", said(chat_type="group", mid=5)).json()["allowed"])
        self.assertEqual(BotMessage.objects.count(), 1)

    def test_no_sender_is_not_allowed(self) -> None:
        for bad in (None, "abc", 0, -5):
            self.assertEqual(self.call("message", said(uid=bad)).json(), {"ok": True, "allowed": False})
        self.assertFalse(BotUser.objects.exists())

    def test_the_answer_is_kept_in_the_conversation(self) -> None:
        self.call("message", said(text="Narxi qancha?"))
        self.staff("/api/people/grant", {"telegram_id": 7001, "name": "Nodira"})
        got = self.call("answer", {"telegram_id": 7001, "text": "Jamoaga topshirdim.", "model": "claude-sonnet-5-5",
                                   "prompt_tokens": 5200, "completion_tokens": 140, "seconds": 7.5, "cost": None})
        self.assertEqual(got.json(), {"ok": True, "kept": True})
        out = BotMessage.objects.get(direction=BotMessage.OUT)
        self.assertEqual((out.model, out.prompt_tokens, out.completion_tokens, out.seconds, out.cost, out.ok),
                         ("claude-sonnet-5-5", 5200, 140, 7.5, None, True))
        self.assertNotIn("Jamoaga", out.sealed)
        self.client.force_login(self.staff_user)
        shown = self.client.get("/api/people/conversation", {"telegram_id": 7001}).json()["messages"]
        self.assertEqual([(m["direction"], m["text"]) for m in shown],
                         [("in", "Narxi qancha?"), ("out", "Jamoaga topshirdim.")])
        self.assertEqual(shown[1]["model"], "claude-sonnet-5-5")

    def test_an_answer_for_nobody_or_without_words_is_not_kept(self) -> None:
        self.assertEqual(self.call("answer", {"telegram_id": 7001, "text": "Salom"}).json(), {"ok": True, "kept": False})
        self.call("message", said())
        self.assertEqual(self.call("answer", {"telegram_id": 7001, "text": "  "}).json(), {"ok": True, "kept": False})
        self.assertEqual(self.call("answer", {"telegram_id": 7001, "text": "x", "prompt_tokens": -3, "seconds": "7",
                                              "completion_tokens": True}).json()["kept"], True)
        out = BotMessage.objects.get(direction=BotMessage.OUT)
        self.assertEqual((out.prompt_tokens, out.completion_tokens, out.seconds), (None, None, None))

    def test_a_failed_answer_is_kept_as_failed(self) -> None:
        self.call("message", said())
        self.call("answer", {"telegram_id": 7001, "text": "", "error": "model did not answer"})
        out = BotMessage.objects.get(direction=BotMessage.OUT)
        self.assertEqual((out.kind, out.ok, out.data["error"]), ("failed", False, "model did not answer"))

    def test_the_webhook_is_not_connected_here(self) -> None:
        self.staff("/api/marketing/telegram/save", {"token": "123456789:AAH" + "x" * 32})
        got = self.staff("/api/marketing/telegram/connect", {})
        self.assertEqual((got.status_code, got.json()["code"]), (409, "tg.hermes"))
        self.assertEqual([m for m, _ in self.tg.sent if m == "setWebhook"], [])
        self.assertIs(self.client.get("/api/marketing/telegram").json()["hermes"], True)
        self.assertNotIn("notice", self.client.get("/api/people").json())


class OwnAgentTests(BotTestCase):
    def test_without_hermes_the_page_says_so(self) -> None:
        self.assertIs(self.client.get("/api/marketing/telegram").json()["hermes"], False)

    def test_a_webhook_left_from_before_is_not_answered_once_hermes_runs_the_bot(self) -> None:
        secret = self.connect_bot()
        self.connect_ai()
        self.hook(update(), secret)
        self.post("/api/people/grant", {"telegram_id": 7001, "name": "Nodira"})
        with override_settings(HERMES_KEY=HERMES_KEY):
            self.assertEqual(self.hook(update(mid=2, text="Yana savol"), secret).status_code, 200)
        self.assertEqual(self.ai.chats, [])
        self.assertEqual(BotMessage.objects.filter(direction=BotMessage.IN).count(), 2)

class LocalBotApiTests(BotTestCase):
    def test_calls_go_to_the_local_server_when_set(self) -> None:
        with override_settings(TELEGRAM_API_URL="http://127.0.0.1:8081/"):
            self.post("/api/marketing/telegram/save", {"token": "123456789:AAH" + "x" * 32})
        self.assertTrue(self.tg.urls)
        self.assertTrue(all(u.startswith("http://127.0.0.1:8081/bot") for u in self.tg.urls), self.tg.urls)

    def test_the_cloud_by_default(self) -> None:
        self.post("/api/marketing/telegram/save", {"token": "123456789:AAH" + "x" * 32})
        self.assertTrue(all(u.startswith("https://api.telegram.org/bot") for u in self.tg.urls), self.tg.urls)
