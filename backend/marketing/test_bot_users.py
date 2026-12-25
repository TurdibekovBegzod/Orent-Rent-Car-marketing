"""The bot's webhook, Bot users, the agent (telegram.py, agent.py) and OpenRouter (openrouter.py): whoever writes waits;
only people given access are answered, through OpenRouter; every message both ways is kept, sealed."""

from __future__ import annotations

import io
import json
import urllib.error
from typing import Any, Dict, Optional
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from . import openrouter, telegram
from .models import BotMessage, BotUser, OpenRouter, TelegramBot
from .test_telegram import TOKEN, FakeTelegram

KEY = "sk-or-v1-" + "a" * 64
MODEL = "anthropic/claude-test"


class FakeOpenRouter:
    """Answers urlopen as OpenRouter would: the key's info, the models, a chat completion — or a refusal."""

    def __init__(self, reply: str = "Salom! Qanday yordam beray?", refuse_key: bool = False, refuse_chat: str = ""):
        self.reply, self.refuse_key, self.refuse_chat = reply, refuse_key, refuse_chat
        self.chats: list = []

    def __call__(self, req, timeout: Optional[float] = None):
        url = req.full_url
        if url.endswith("/key"):
            if self.refuse_key:
                raise self._error(url, 401, f"No auth credentials found {KEY}")
            return self._ok({"data": {"label": "rentcar", "limit": 10, "limit_remaining": 8.5, "usage": 1.5,
                                      "usage_monthly": 1.5, "is_free_tier": False}})
        if url.endswith("/models"):
            return self._ok({"data": [{"id": MODEL, "name": "Claude test", "pricing": {"prompt": "0.000003",
                                                                                     "completion": "0.000015"}},
                                      {"id": "openai/gpt-test", "name": "GPT test", "pricing": {}}]})
        body = json.loads(req.data)
        self.chats.append({"body": body, "headers": dict(req.header_items())})
        if self.refuse_chat:
            raise self._error(url, 402, self.refuse_chat)
        return self._ok({"model": body["model"], "choices": [{"message": {"role": "assistant", "content": self.reply}}],
                         "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150, "cost": 0.00081}})

    @staticmethod
    def _ok(body: Dict[str, Any]):
        return io.BytesIO(json.dumps(body).encode())

    @staticmethod
    def _error(url: str, code: int, message: str):
        body = json.dumps({"error": {"code": code, "message": message}}).encode()
        return urllib.error.HTTPError(url, code, "error", {}, io.BytesIO(body))


class Net:
    """One urlopen for both: Telegram's calls to the fake Telegram, OpenRouter's to the fake OpenRouter."""

    def __init__(self, tg: FakeTelegram, ai: FakeOpenRouter):
        self.tg, self.ai = tg, ai

    def __call__(self, req, timeout: Optional[float] = None):
        return (self.ai if "openrouter.ai" in req.full_url else self.tg)(req, timeout)


def update(uid: int = 7001, text: Optional[str] = "Salom", mid: int = 1, chat: str = "private", **more: Any):
    msg: Dict[str, Any] = {"message_id": mid, "date": 1_797_000_000 + mid, "chat": {"id": uid, "type": chat},
                           "from": {"id": uid, "is_bot": False, "first_name": "Nodira", "last_name": "M",
                                    "username": "nodira_m", "language_code": "uz"}, **more}
    if text is not None:
        msg["text"] = text
    return {"update_id": 9000 + mid, "message": msg}


class BotTestCase(TestCase):
    def setUp(self) -> None:
        self.tg, self.ai = FakeTelegram(), FakeOpenRouter()
        net = mock.patch("urllib.request.urlopen", Net(self.tg, self.ai))
        net.start()
        self.addCleanup(net.stop)
        inline = mock.patch("marketing.agent.submit", lambda fn, *a: fn(*a))
        inline.start()
        self.addCleanup(inline.stop)
        openrouter._models.update(at=0.0, list=[])
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))

    def post(self, path: str, body: Dict[str, Any]):
        return self.client.post(path, json.dumps(body), content_type="application/json")

    def connect_bot(self) -> str:
        self.post("/api/marketing/telegram/save", {"token": TOKEN})
        got = self.post("/api/marketing/telegram/connect", {}).json()
        self.assertTrue(got["bot"]["webhook"]["ours"])
        return telegram.saved()["secret"]

    def connect_ai(self) -> None:
        r = self.post("/api/marketing/openrouter/save", {"api_key": KEY, "model": MODEL, "instructions": ""})
        self.assertEqual(r.status_code, 200, r.content)

    def hook(self, body: Dict[str, Any], secret: str):
        return self.client.post("/api/telegram/webhook/", json.dumps(body), content_type="application/json",
                                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret)

    def sent_texts(self) -> list:
        return [p["text"] for m, p in self.tg.sent if m == "sendMessage"]


class WebhookTests(BotTestCase):
    def test_connect_writes_the_webhook_here_with_a_secret(self) -> None:
        secret = self.connect_bot()
        (method, params), = [x for x in self.tg.sent if x[0] == "setWebhook"]
        self.assertEqual(params["url"], telegram.hook_url())
        self.assertEqual(params["secret_token"], secret)
        self.assertEqual(params["allowed_updates"], ["message"])
        page = self.client.get("/api/marketing/telegram").content.decode()
        self.assertNotIn(secret, page)
        self.assertNotIn(secret, TelegramBot.objects.get().sealed)

    def test_only_telegram_with_the_secret(self) -> None:
        secret = self.connect_bot()
        self.assertEqual(self.hook(update(), "").status_code, 403)
        self.assertEqual(self.hook(update(), "wrong").status_code, 403)
        self.assertFalse(BotUser.objects.exists())
        self.assertEqual(self.hook(update(), secret).status_code, 200)
        self.assertEqual(self.client.post("/api/telegram/webhook/", "x", content_type="application/json",
                                          HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret).status_code, 400)

    def test_no_bot_refuses(self) -> None:
        self.assertEqual(self.hook(update(), "").status_code, 403)

    def test_whoever_writes_waits_unanswered(self) -> None:
        secret = self.connect_bot()
        self.connect_ai()
        self.hook(update(text="Salom, men Nodiraman"), secret)
        self.hook(update(text="Salom, men Nodiraman"), secret)                 # Telegram sent it again: kept once
        self.hook(update(text="Yana", mid=2), secret)
        person = BotUser.objects.get()
        self.assertEqual((person.status, person.messages), (BotUser.WAITING, 2))
        self.assertNotIn("Nodira", person.sealed)
        self.assertEqual(self.sent_texts(), [])                                # no access: never answered
        self.assertEqual(self.ai.chats, [])
        msgs = list(BotMessage.objects.all())
        self.assertEqual([(m.direction, m.data["text"]) for m in msgs], [("in", "Salom, men Nodiraman"), ("in", "Yana")])
        self.assertNotIn("Salom", msgs[0].sealed)
        got = self.client.get("/api/people").json()
        (row,) = got["waiting"]
        self.assertEqual((row["telegram_id"], row["tg_name"], row["username"], row["messages"]),
                         (7001, "Nodira M", "nodira_m", 2))
        self.assertNotIn("notice", got)

    def test_groups_and_bots_are_not_kept(self) -> None:
        secret = self.connect_bot()
        self.hook(update(chat="group"), secret)
        bot = update(mid=3)
        bot["message"]["from"]["is_bot"] = True
        self.hook(bot, secret)
        self.assertFalse(BotUser.objects.exists())

    def test_removing_the_bot_takes_the_webhook_off(self) -> None:
        self.connect_bot()
        self.post("/api/marketing/telegram/remove", {})
        self.assertIn("deleteWebhook", [m for m, _ in self.tg.sent])
        self.assertFalse(TelegramBot.objects.exists())


class AccessTests(BotTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.secret = self.connect_bot()
        self.hook(update(text="Salom"), self.secret)

    def grant(self, **more: Any):
        return self.post("/api/people/grant", {"telegram_id": 7001, "name": "Nodira", "role": "Menejer", "can_ask": "*",
                                               "fronts": None, "approver_for": [], "auto_approve": [], "notify": False,
                                               **more})

    def test_grant_then_answered(self) -> None:
        self.connect_ai()
        r = self.grant(notify=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Nodiraga ruxsat berildi va botda xabar qilindi", r.json()["message"])
        self.assertEqual(self.sent_texts(), ["Assalomu alaykum! Sizga bu botdan foydalanishga ruxsat berildi."])
        (member,) = r.json()["page"]["members"]
        self.assertEqual((member["name"], member["role"], member["ask"]["everyone"]), ("Nodira", "Menejer", True))

        self.hook(update(text="Bugungi reach qancha?", mid=5), self.secret)
        (chat,) = self.ai.chats
        msgs = chat["body"]["messages"]
        self.assertEqual(chat["body"]["model"], MODEL)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("Nodira (Menejer)", msgs[0]["content"])
        self.assertEqual(msgs[1:], [{"role": "user", "content": "Salom"},
                                    {"role": "user", "content": "Bugungi reach qancha?"}])
        self.assertEqual(chat["headers"].get("Authorization"), f"Bearer {KEY}")
        self.assertEqual(self.sent_texts()[-1], "Salom! Qanday yordam beray?")
        out = BotMessage.objects.get(direction="out")
        self.assertEqual((out.model, out.prompt_tokens, out.completion_tokens, float(out.cost), out.ok),
                         (MODEL, 120, 30, 0.00081, True))
        self.assertIsNotNone(out.seconds)
        self.assertNotIn("Qanday", out.sealed)

        conv = self.client.get("/api/people/conversation?telegram_id=7001").json()
        self.assertEqual([(m["direction"], m["text"]) for m in conv["messages"]],
                         [("in", "Salom"), ("in", "Bugungi reach qancha?"), ("out", "Salom! Qanday yordam beray?")])
        self.assertEqual(conv["messages"][-1]["model"], MODEL)
        self.assertNotIn(KEY, json.dumps(conv))

        self.hook(update(text="Rahmat", mid=6), self.secret)                     # the history goes with it
        self.assertEqual(self.ai.chats[-1]["body"]["messages"][-2:],
                         [{"role": "assistant", "content": "Salom! Qanday yordam beray?"},
                          {"role": "user", "content": "Rahmat"}])

    def test_answered_once(self) -> None:
        from . import agent

        self.connect_ai()
        self.grant()
        self.hook(update(text="Salom?", mid=5), self.secret)
        agent.reply(7001)                                   # another worker, or Telegram sending it again
        self.assertEqual(len(self.ai.chats), 1)
        self.assertEqual(BotMessage.objects.filter(direction="out").count(), 1)

    def test_no_ai_yet(self) -> None:
        self.grant()
        got = self.client.get("/api/people").json()
        self.assertIn("OpenRouter", got["notice"])
        self.hook(update(text="Salom?", mid=5), self.secret)
        self.assertEqual(self.sent_texts(), ["Kechirasiz, hozir javob bera olmadim. Birozdan keyin qayta yozing."])
        out = BotMessage.objects.get(direction="out")
        self.assertEqual(out.kind, "failed")
        self.assertIn("not connected", out.data["error"])

    def test_the_ai_refuses(self) -> None:
        self.connect_ai()
        self.ai.refuse_chat = "Insufficient credits"
        self.grant()
        self.hook(update(text="Salom?", mid=5), self.secret)
        out = BotMessage.objects.get(direction="out")
        self.assertEqual(out.kind, "failed")
        self.assertIn("Insufficient credits", out.data["error"])

    def test_not_text(self) -> None:
        self.connect_ai()
        self.grant()
        self.hook(update(text=None, mid=5, voice={"file_id": "x"}), self.secret)
        self.assertEqual(self.sent_texts(), ["Hozircha faqat matnli xabarlarga javob bera olaman."])
        self.assertEqual(BotMessage.objects.filter(direction="in").last().kind, "voice")
        self.assertEqual(self.ai.chats, [])

    def test_a_long_answer_in_pieces(self) -> None:
        self.connect_ai()
        self.ai.reply = ("Birinchi qism. " * 200).strip() + "\n\n" + ("Ikkinchi qism. " * 200).strip()
        self.grant()
        self.hook(update(text="Uzun yoz", mid=5), self.secret)
        parts = self.sent_texts()
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(len(p) <= 4096 for p in parts))

    def test_access_taken_away(self) -> None:
        self.connect_ai()
        self.grant()
        r = self.post("/api/people/remove", {"key": "7001"})
        self.assertEqual(r.json()["page"]["counts"], {"waiting": 1, "members": 0, "hidden": 0})
        self.hook(update(text="Salom?", mid=5), self.secret)
        self.assertEqual(self.ai.chats, [])
        self.assertEqual(self.sent_texts(), [])

    def test_hide_and_show(self) -> None:
        got = self.post("/api/people/hide", {"telegram_id": 7001}).json()
        self.assertEqual(got["page"]["counts"], {"waiting": 0, "members": 0, "hidden": 1})
        self.assertEqual(got["page"]["hidden"][0]["hidden_by"], "staff")
        got = self.post("/api/people/show", {"telegram_id": 7001}).json()
        self.assertEqual(got["page"]["counts"], {"waiting": 1, "members": 0, "hidden": 0})

    def test_change(self) -> None:
        self.grant()
        got = self.post("/api/people/change", {"key": "7001", "role": "Advokat", "can_ask": "*", "fronts": None,
                                                "approver_for": [], "auto_approve": []}).json()
        self.assertEqual(got["page"]["members"][0]["role"], "Advokat")

    def test_refused(self) -> None:
        self.assertEqual(self.grant(name=" ").json()["code"], "people.name")
        self.assertEqual(self.post("/api/people/grant", {"telegram_id": 1, "name": "X"}).status_code, 404)
        self.assertEqual(self.post("/api/people/change", {"key": "7001"}).status_code, 404)    # not a member
        self.assertEqual(self.post("/api/people/owner", {"telegram_id": 7001}).status_code, 409)
        self.assertEqual(self.client.get("/api/people/conversation?telegram_id=1").status_code, 404)

    def test_signed_in_staff_only(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get("/api/people").status_code, 401)
        self.assertEqual(self.client.get("/api/people/conversation?telegram_id=7001").status_code, 401)
        self.assertEqual(self.grant().status_code, 401)


class OpenRouterTests(BotTestCase):
    def test_saved_sealed_and_never_shown(self) -> None:
        r = self.post("/api/marketing/openrouter/save", {"api_key": f" {KEY} ", "model": MODEL,
                                                          "instructions": "Qisqa javob ber."})
        self.assertEqual(r.status_code, 200)
        got = r.json()
        self.assertEqual((got["set"], got["model"], got["instructions"], got["key"]["label"], got["key"]["limit"]),
                         (True, MODEL, "Qisqa javob ber.", "rentcar", 10.0))
        self.assertNotIn(KEY, r.content.decode())
        self.assertNotIn(KEY, OpenRouter.objects.get().sealed)
        self.assertNotIn(KEY, self.client.get("/api/marketing/openrouter").content.decode())
        self.assertEqual(openrouter.instructions(), "Qisqa javob ber.")

    def test_the_key_stays_when_left_empty(self) -> None:
        self.post("/api/marketing/openrouter/save", {"api_key": KEY, "model": MODEL})
        r = self.post("/api/marketing/openrouter/save", {"api_key": "", "model": "openai/gpt-test"})
        self.assertEqual(r.json()["model"], "openai/gpt-test")
        self.assertEqual(openrouter.saved()["api_key"], KEY)
        self.assertEqual(openrouter.instructions(), openrouter.DEFAULT_INSTRUCTIONS)

    def test_refused(self) -> None:
        def code(body):
            return self.post("/api/marketing/openrouter/save", body).json()["code"]

        self.assertEqual(code({"api_key": "abc", "model": MODEL}), "or.key")
        self.assertEqual(code({"api_key": "", "model": MODEL}), "or.key_missing")
        self.assertEqual(code({"api_key": KEY, "model": "nope"}), "or.model")
        self.assertEqual(code({"api_key": KEY, "model": "someone/unknown"}), "or.model")
        self.assertEqual(code({"api_key": KEY, "model": MODEL, "instructions": "x" * 8001}), "or.instructions")
        self.ai.refuse_key = True
        r = self.post("/api/marketing/openrouter/save", {"api_key": KEY, "model": MODEL})
        self.assertEqual(r.json()["code"], "or.refused")
        self.assertNotIn(KEY, r.content.decode())
        self.assertFalse(OpenRouter.objects.exists())

    def test_check_and_remove(self) -> None:
        self.post("/api/marketing/openrouter/save", {"api_key": KEY, "model": MODEL})
        self.ai.refuse_key = True
        got = self.post("/api/marketing/openrouter/check", {}).json()
        self.assertFalse(got["ok"])
        self.assertNotIn(KEY, got["error"])
        self.assertFalse(self.post("/api/marketing/openrouter/remove", {}).json()["set"])
        self.assertFalse(OpenRouter.objects.exists())

    def test_models(self) -> None:
        got = self.client.get("/api/marketing/openrouter/models").json()["models"]
        self.assertEqual([m["id"] for m in got], [MODEL, "openai/gpt-test"])

    def test_signed_in_staff_only(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get("/api/marketing/openrouter").status_code, 401)
        self.assertEqual(self.post("/api/marketing/openrouter/save", {"api_key": KEY, "model": MODEL}).status_code, 401)
