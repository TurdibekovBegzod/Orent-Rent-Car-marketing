"""Marketing → Connections → Telegram bot (telegram.py): the token is asked of Telegram, kept sealed and never shown."""

from __future__ import annotations

import io
import json
import urllib.error
from typing import Any, Dict, Optional
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from . import telegram
from .models import TelegramBot

TOKEN = "123456789:AAH" + "x" * 32
OTHER = "987654321:BBQ" + "y" * 32


class FakeTelegram:
    """Answers urlopen as the Bot API would: getMe, getWebhookInfo, setWebhook, deleteWebhook, sendMessage and
    sendChatAction — or a refusal, or no answer at all. What was sent is in `sent` ([(method, params)])."""

    def __init__(self, refuse: str = "", down: bool = False, hook: str = "", refuse_send: str = ""):
        self.refuse, self.down, self.hook, self.refuse_send = refuse, down, hook, refuse_send
        self.urls: list = []
        self.sent: list = []
        self.next_id = 500

    def _refusal(self, url: str, said: str):
        body = json.dumps({"ok": False, "error_code": 400, "description": f"{said} {TOKEN}"}).encode()
        return urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(body))

    def __call__(self, req, timeout: Optional[float] = None):
        url = req.full_url
        method = url.rsplit("/", 1)[1]
        self.urls.append(url)
        if self.down:
            raise urllib.error.URLError("no route")
        if self.refuse:
            raise self._refusal(url, self.refuse)
        params = json.loads(req.data) if req.data else None
        if params is not None:
            self.sent.append((method, params))
        result: Any = True
        if method == "getMe":
            result = {"id": 123456789, "is_bot": True, "first_name": "Orient Rent Car yordamchi",
                      "username": "rentcar_test_bot", "can_join_groups": True,
                      "can_read_all_group_messages": False}
        elif method == "getWebhookInfo":
            result = {"url": self.hook, "pending_update_count": 3 if self.hook else 0,
                      "last_error_message": "Connection timed out" if self.hook and "example" in self.hook else ""}
        elif method == "setWebhook":
            self.hook = params["url"]
        elif method == "deleteWebhook":
            self.hook = ""
        elif method == "sendMessage":
            if self.refuse_send:
                raise self._refusal(url, self.refuse_send)
            self.next_id += 1
            result = {"message_id": self.next_id, "chat": {"id": params["chat_id"]}, "text": params["text"]}
        return io.BytesIO(json.dumps({"ok": True, "result": result}).encode())


class TelegramBotTests(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user("staff", is_staff=True)
        self.client.force_login(self.user)

    def post(self, path: str, body: Dict[str, Any], fake: Optional[FakeTelegram] = None):
        with mock.patch("marketing.telegram.urllib.request.urlopen", fake or FakeTelegram()):
            return self.client.post(f"/api/marketing/telegram{path}", json.dumps(body), content_type="application/json")

    def test_signed_in_staff_only(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get("/api/marketing/telegram").status_code, 401)
        self.assertEqual(self.post("/save", {"token": TOKEN}).status_code, 401)
        self.assertFalse(TelegramBot.objects.exists())

    def test_nothing_saved(self) -> None:
        got = self.client.get("/api/marketing/telegram").json()
        self.assertEqual(got, {"set": False, "locked": False, "bot": None, "hook_url": telegram.hook_url(),
                               "hermes": False})

    def test_saved_sealed_and_never_shown(self) -> None:
        fake = FakeTelegram(hook="https://example.org/hook/secret-path")
        r = self.post("/save", {"token": f"  {TOKEN} "}, fake)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(TOKEN, r.content.decode())
        bot = r.json()["bot"]
        self.assertEqual((bot["username"], bot["name"], bot["id"], bot["ok"]),
                         ("rentcar_test_bot", "Orient Rent Car yordamchi", 123456789, True))
        self.assertEqual(bot["webhook"], {"set": True, "host": "example.org", "ours": False, "pending": 3,
                                          "last_error": "Connection timed out"})   # the host only, not the path
        self.assertEqual([u.rsplit("/", 1)[1] for u in fake.urls], ["getMe", "getWebhookInfo"])   # only reading

        row = TelegramBot.objects.get()
        self.assertNotIn(TOKEN, row.sealed)
        self.assertNotIn("rentcar_test_bot", row.sealed)        # all of it sealed, not only the token
        self.assertEqual(telegram.token(), TOKEN)
        page = self.client.get("/api/marketing/telegram")
        self.assertNotIn(TOKEN, page.content.decode())
        self.assertNotIn("xxxxxxxx", page.content.decode())

    def test_a_second_token_replaces_the_first(self) -> None:
        self.post("/save", {"token": TOKEN})
        self.post("/save", {"token": OTHER})
        self.assertEqual(TelegramBot.objects.count(), 1)
        self.assertEqual(telegram.token(), OTHER)

    def test_badly_shaped_token_refused_without_asking(self) -> None:
        fake = FakeTelegram()
        for typed in ("", "abc", "123456789", "123456789:short", f"{TOKEN} extra"):
            r = self.post("/save", {"token": typed}, fake)
            self.assertEqual((r.status_code, r.json()["code"]), (400, "tg.token"), typed)
        self.assertEqual(fake.urls, [])
        self.assertFalse(TelegramBot.objects.exists())

    def test_refused_by_telegram(self) -> None:
        r = self.post("/save", {"token": TOKEN}, FakeTelegram(refuse="Unauthorized"))
        self.assertEqual((r.status_code, r.json()["code"]), (400, "tg.refused"))
        self.assertIn("Unauthorized", r.json()["error"])
        self.assertNotIn(TOKEN, r.content.decode())                 # Telegram's words, with the token masked
        self.assertFalse(TelegramBot.objects.exists())

    def test_telegram_down(self) -> None:
        r = self.post("/save", {"token": TOKEN}, FakeTelegram(down=True))
        self.assertEqual((r.status_code, r.json()["code"]), (502, "tg.unreachable"))
        self.assertFalse(TelegramBot.objects.exists())

    def test_check(self) -> None:
        self.assertEqual(self.post("/check", {}).json()["code"], "tg.none")
        self.post("/save", {"token": TOKEN})
        bot = self.post("/check", {}, FakeTelegram(refuse="Unauthorized")).json()["bot"]
        self.assertFalse(bot["ok"])
        self.assertIn("Unauthorized", bot["error"])
        self.assertNotIn(TOKEN, bot["error"])
        self.assertEqual(bot["username"], "rentcar_test_bot")    # what was known stays
        self.assertEqual(telegram.token(), TOKEN)                    # a refusal does not drop the token
        self.assertTrue(self.post("/check", {}).json()["bot"]["ok"])

    def test_remove(self) -> None:
        self.post("/save", {"token": TOKEN})
        got = self.post("/remove", {}).json()
        self.assertEqual((got["ok"], got["set"]), (True, False))
        self.assertFalse(TelegramBot.objects.exists())
        self.assertEqual(telegram.token(), "")

    def test_sealed_under_another_key(self) -> None:
        TelegramBot.objects.create(sealed="gAAAAAnot-a-real-sealed-value")
        got = self.client.get("/api/marketing/telegram").json()
        self.assertEqual((got["set"], got["locked"]), (False, True))
        self.assertEqual(telegram.token(), "")
