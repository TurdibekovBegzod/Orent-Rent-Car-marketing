"""The queue against a real Redis and stand-ins for the panel, Hermes and Telegram (nothing leaves the machine):

    docker run -d --name support-test-redis redis:7.4-alpine
    docker run --rm --link support-test-redis:redis -e REDIS_URL=redis://redis:6379/9 marketolog-support python /app/test_support.py"""

import asyncio
import json
import os
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SUPPORT_DIR", tempfile.mkdtemp())
os.environ.setdefault("SUPPORT_API_KEY", "k")
os.environ["SUPPORT_MIN_GAP"] = "0"

import bridge  # noqa: E402
import hermes  # noqa: E402
import instagram  # noqa: E402
import store  # noqa: E402
import tasks  # noqa: E402

ITEM = {"contact": 5, "message": 9, "name": "Ali", "username": "ali", "staff": ["Ertaga keling"],
        "messages": [{"text": "Salom", "attachments": [{"kind": "photo", "name": "", "url": "https://evil.example/a"}]}]}


class Base(unittest.TestCase):
    def setUp(self):
        if not store.URL.endswith("/9"):
            raise SystemExit("tests empty the database: REDIS_URL must end with /9")
        store.r.flushdb()
        store.set_wait(5)
        self.calls, self.panel = [], {"begin": {"ai": True, "guide": "QOIDA"}, "lead": {"told": "none"}, "message": {}, "answer": {},
                                     "ig_take": {"item": ITEM, "guide": "QOIDA"}, "ig_answer": {"result": "sent"}}
        self.asked, self.reply, self.queued = [], "Javob", []

        def panel(method, path, body=None, params=None, timeout=15):
            self.calls.append((path, body))
            got = self.panel.get(path)
            return {"ok": True, **got} if got is not None else None

        def post(url, body, headers, timeout):
            self.asked.append((body, headers))
            if isinstance(self.reply, Exception):
                raise self.reply
            return {"choices": [{"message": {"content": self.reply}}]}, {}

        self.carded = []
        for target, name, new in ((hermes, "panel", panel), (bridge, "panel", panel), (hermes, "_post_json", post),
                                  (tasks.answer, "apply_async", lambda args, countdown=None: self.queued.append((*args, countdown))),
                                  (tasks.card, "apply_async", lambda args: self.carded.append(tuple(args)))):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    def write(self, text="Salom", chat=7, n=1, ago=10, **more):
        store.push(chat, {"id": n, "at": time.time() - ago, "head": "[Telegram: Ali]",
                          "parts": [{"type": "text", "text": text}], **more})

    def out(self):
        return [json.loads(x) for x in store.r.lrange("out:tg", 0, -1)]


class Telegram(Base):
    def test_quick_messages_get_one_answer(self):
        self.write("Salom", ago=9)
        self.write("Qarz bo'yicha", n=2, ago=1)
        self.assertAlmostEqual(tasks.look("tg", 7), 4, delta=0.5)               # still writing
        self.assertEqual(self.asked, [])
        store.r.delete("pending:tg:7")
        self.write("Salom", ago=9)
        self.write("Qarz bo'yicha", n=2, ago=6)
        self.assertIsNone(tasks.look("tg", 7))
        (body, headers), = self.asked
        self.assertEqual([p["text"] for p in body["messages"][1]["content"]], ["[Telegram: Ali]", "Salom", "Qarz bo'yicha"])
        self.assertTrue(body["messages"][0]["content"].startswith("QOIDA"))
        self.assertEqual(headers["X-Hermes-Session-Key"], "tg-firm-7")
        self.assertEqual([(o["chat"], o["text"], o["last"]) for o in self.out()], [(7, "Javob", 2)])
        self.assertEqual((store.pending(7), store.who_types()), ([], []))
        self.assertIsNone(tasks.look("tg", 7))                                 # a second task finds nothing to do
        self.assertEqual(len(self.asked), 1)

    def test_the_same_transcript_next_time(self):
        for n in (1, 2):
            self.write(n=n)
            tasks.look("tg", 7)
        ids = [h["X-Hermes-Session-Id"] for _, h in self.asked]
        self.assertEqual(ids[0], ids[1])
        self.assertTrue(ids[0].startswith("tg-firm-7-"))

    def test_written_on_meanwhile_one_answer_to_it_all(self):
        self.write()
        old = hermes._post_json
        with mock.patch.object(hermes, "_post_json", lambda *a: (self.write("Yana", n=2, ago=6), old(*a))[1]):
            self.assertEqual(tasks.look("tg", 7), 0)
        self.assertEqual(([i["id"] for i in store.pending(7)], self.out()), ([1, 2], []))     # held back, not sent
        self.assertIsNone(tasks.look("tg", 7))
        said = [p["text"] for p in self.asked[1][0]["messages"][1]["content"]]
        self.assertEqual(said, ["[Telegram: Ali]", hermes.HELD, "Yana"])                      # the first it has read
        self.assertEqual(([(o["text"], o["last"]) for o in self.out()], store.pending(7), store.held(7)), ([("Javob", 2)], [], {}))
        self.assertEqual((store.r.zcard("sent:tg:7"), store.r.zcard("sent:tg")), (1, 1))      # what went out is counted, once

    def test_who_keeps_writing_is_answered_all_the_same(self):
        self.write()
        old, n = hermes._post_json, [1]

        def more(*a):
            n[0] += 1
            self.write(f"Yana {n[0]}", n=n[0], ago=6)
            return old(*a)
        with mock.patch.object(hermes, "_post_json", more):
            self.assertEqual([tasks.look("tg", 7) for _ in range(store.HOLDS + 1)], [0] * (store.HOLDS + 1))
        self.assertEqual((len(self.out()), [i["id"] for i in store.pending(7)]), (1, [store.HOLDS + 2]))
        self.assertEqual(store.r.zcard("sent:tg:7"), 1)                         # the answers held back used up nothing

    def test_staff_write_there_the_ai_waits_and_then_reads_it(self):
        now = time.time()
        self.write("Hujjatlar mana", ago=20)
        self.panel["begin"] = {"ai": True, "guide": "QOIDA", "staff_at": now - 600, "wait": 1200}
        self.assertEqual(tasks.look("tg", 7), 1200)                             # 30 minutes for staff to answer it
        self.assertEqual((self.asked, len(store.pending(7)), self.out()), ([], 1, []))
        self.assertEqual(self.calls[-1], ("begin", {"telegram_id": 7, "ids": [1], "fresh": True}))
        self.panel["begin"] = {"ai": True, "guide": "QOIDA", "staff_at": now - 2400, "missed": [
            {"who": "staff", "at": "24.12 13:00", "text": "Hujjatlarni tashlang"}, {"who": "customer", "at": "24.12 13:01", "text": "Xo'p"}]}
        self.assertIsNone(tasks.look("tg", 7))
        said = [p["text"] for p in self.asked[0][0]["messages"][1]["content"]]
        self.assertEqual((said[0], said[2]), ("[Telegram: Ali]", "Hujjatlar mana"))
        self.assertIn("[24.12 13:00] Firma xodimi: Hujjatlarni tashlang\n[24.12 13:01] Mijoz: Xo'p", said[1])
        self.assertTrue(said[1].startswith(hermes.MISSED_HEAD) and said[1].endswith(hermes.MISSED_FOOT))
        self.assertEqual(len(self.out()), 1)

    def test_what_staff_answered_is_not_the_ais_and_the_card_follows(self):
        now = time.time()
        self.write("Salom", ago=60)
        self.write("Qachon kelay?", n=2, ago=40)
        self.panel["begin"] = {"ai": True, "staff_at": now - 30, "wait": 1770}
        self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual((self.asked, store.pending(7), [c[0] for c in self.calls]), ([], [], ["begin", "lead"]))
        self.write("Rahmat", n=3, ago=10)                                       # after staff's answer: waits for them
        self.assertEqual(tasks.look("tg", 7), 1770)
        self.assertEqual(([i["id"] for i in store.pending(7)], [c[0] for c in self.calls].count("lead")), ([3], 1))

    def test_a_failure_is_tried_again_and_nothing_is_lost(self):
        self.write()
        self.reply = OSError("down")
        self.assertEqual([tasks.look("tg", 7) for _ in range(3)], list(tasks.RETRY[:3]))
        self.assertEqual((len(store.pending(7)), store.r.zcard("sent:tg")), (1, 0))
        self.reply = "Javob"
        self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual((len(self.out()), store.r.exists("fail:tg:7")), (1, 0))

    def test_without_the_panel_nothing_is_answered(self):
        self.write()
        self.panel["begin"] = None
        self.assertEqual(tasks.look("tg", 7), 10)
        self.assertEqual((self.asked, len(store.pending(7))), ([], 1))

    def test_after_the_last_try_it_is_left_to_staff(self):
        self.write()
        self.reply = ""
        got = [tasks.look("tg", 7) for _ in range(len(tasks.RETRY) + 1)]
        self.assertEqual((got[-1], store.pending(7), self.out()), (None, [], []))

    def test_who_is_not_answered(self):
        self.panel["begin"] = {"ai": False}
        self.write()
        self.assertIsNone(tasks.look("tg", 7))
        self.panel["begin"] = {"ai": True}
        self.write(ago=store.STALE + 5)
        self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual((self.asked, store.pending(7)), ([], []))
        store.human_took_over(7)                                               # staff wrote there this minute:
        self.write()
        self.assertEqual(tasks.look("tg", 7), 10)                               # the panel is asked once it knows
        self.assertEqual((self.asked, len(store.pending(7)), self.calls[-1][0]), ([], 1, "begin"))
        self.assertLessEqual(store.r.ttl("human:7"), store.HUMAN)

    def test_staff_stepped_in_while_it_was_written(self):
        self.write()
        old = hermes._post_json
        with mock.patch.object(hermes, "_post_json", lambda *a: (store.human_took_over(7), old(*a))[1]):
            self.assertEqual(tasks.look("tg", 7), 5)
        self.assertEqual((self.out(), len(store.pending(7))), ([], 1))          # not sent; theirs once the panel says so
        self.assertEqual(store.r.zcard("sent:tg:7"), 0)
        store.r.delete("human:7")
        self.panel["begin"] = {"ai": True, "staff_at": time.time(), "wait": 1800}
        self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual((self.out(), store.pending(7), len(self.asked)), ([], [], 1))

    def test_a_manager_took_the_deal_while_it_was_written(self):
        self.write()
        old = hermes._post_json
        with mock.patch.object(hermes, "_post_json", lambda *a: (self.panel.update(begin={"ai": False}), old(*a))[1]):
            self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual((self.out(), store.pending(7)), ([], []))

    def test_the_hourly_limit_makes_them_wait(self):
        with mock.patch.dict(store.LIMITS, tg=(2, 15)):
            for chat in (1, 2, 3):
                self.write(chat=chat)
                again = tasks.look("tg", chat)
            self.assertAlmostEqual(again, 3600, delta=5)
            self.assertEqual((len(self.out()), len(store.pending(3))), (2, 1))
            self.assertIn("2 ta javob", store.full("tg")[0])
            store.r.zadd("sent:tg", {store.r.zrange("sent:tg", 0, 0)[0]: time.time() - 3601})
            self.assertIsNone(tasks.look("tg", 3))

    def test_telegrams_warning_rests_the_ai(self):
        store.rest("FloodWait", 100)
        self.write()
        self.assertAlmostEqual(tasks.look("tg", 7), 100, delta=2)
        self.assertEqual(len(store.pending(7)), 1)

    def test_a_photo_reaches_the_model_and_is_removed(self):
        path = Path(os.environ["SUPPORT_DIR"]) / "a.jpg"
        path.write_bytes(b"x")
        self.write(parts=[{"type": "photo", "path": str(path)}])
        tasks.look("tg", 7)
        self.assertEqual(self.asked[0][0]["messages"][1]["content"][1]["image_url"]["url"], "data:image/jpeg;base64,eA==")
        self.assertFalse(path.exists())


class LeadLine(unittest.TestCase):
    """What the AI is told of the lead before an answer (hermes.lead_line)."""

    NEW = {"told": "none", "phone": False, "name": False, "full_name": False, "ready": False, "matter": False, "lead": True,
           "asked": 0, "asked_name": 0, "given": 0}

    def test_the_name_and_the_phone_are_asked_for_once_the_customer_said_what_they_want(self):
        said = hermes.lead_line(self.NEW)                                       # the first words: nothing is asked for yet
        self.assertNotIn("yozib qoldirsin", said)
        self.assertIn(f"hali yo'q: uni olmaguningcha {hermes.NO_PROMISE}", said)
        said = hermes.lead_line({**self.NEW, "matter": True})                   # a car, a class or a date was named
        self.assertIn("mijozning ismi (o'zi yozgani; profildagi nom hisobga olinmaydi) va telefon raqami yo'q", said)
        self.assertIn("Shu aniq bo'lmaguncha ismi va telefon raqamini SO'RAMA. Mos kelgani aniq bo'lgach, bitta qisqa jumlada so'ra: bog'lanish uchun ismi va telefon raqamini yozib qoldirsin", said)
        self.assertIn(f"Olmaguningcha {hermes.NO_PROMISE}", said)
        said = hermes.lead_line({**self.NEW, "matter": True, "asked": 3, "asked_name": 1})
        self.assertIn("Avval ham so'ralgan: bu javobda so'rama", said)          # not in every answer
        said = hermes.lead_line({**self.NEW, "matter": True, "name": True})     # a name is enough, no surname is asked for
        self.assertIn("bog'lanish uchun telefon raqamini yozib qoldirsin", said)
        self.assertNotIn("ismi", said)
        said = hermes.lead_line({**self.NEW, "matter": True, "phone": True})
        self.assertIn("bog'lanish uchun ismini yozib qoldirsin.]", said)        # the phone is there
        self.assertIn("mijoz telefon raqamini bergan, qayta so'rama", said)
        self.assertNotIn(hermes.NO_PROMISE, said)

    def test_told_of_a_chat_is_not_a_lead_handed_over(self):
        notice = {**self.NEW, "told": "sent", "told_at": "13:18", "matter": True}   # the customer wanted a person, say
        said = hermes.lead_line(notice)
        self.assertIn("xabardor qilingan (13:18), lekin lid hali TO'LIQ EMAS", said)
        self.assertNotIn("BAJARILDI", said)
        self.assertIn("telefon raqamini yozib qoldirsin", said)
        done = hermes.lead_line({**notice, "phone": True, "name": True, "full_name": True, "ready": True})
        self.assertIn("BAJARILDI: mijoz ma'lumoti menejerlarga yetkazilgan (13:18)", done)
        self.assertNotIn("yozib qoldirsin", done)

    def test_nothing_is_asked_of_who_is_no_lead_or_by_an_older_panel(self):
        self.assertEqual(hermes.lead_line({**self.NEW, "lead": False, "matter": True}), "[Tizim: menejerga hali xabar yuborilmagan.]")
        self.assertEqual(hermes.lead_line({"told": "sent", "phone": True, "told_at": "10:00"}).count("[Tizim:"), 2)
        self.assertIn("BAJARILDI", hermes.lead_line({"told": "sent", "phone": True}))
        self.assertIn("2 marta so'ralgan, bu javobda so'rama", hermes.lead_line({"told": "none", "asked": 2}))
        self.assertIn("YUBORILMADI", hermes.lead_line(None))
        self.assertIn("hali yo'q: uni olmaguningcha", hermes.lead_line({**self.NEW, "name": True, "full_name": True}))


class Queue(Base):
    def test_one_worker_a_conversation(self):
        self.write()
        with store.lock("tg", 7) as mine:
            self.assertTrue(mine)
            self.assertEqual(tasks.look("tg", 7), 3)
        self.assertIsNone(tasks.look("tg", 7))
        self.assertEqual(store.r.exists("lock:tg:7"), 0)

    def test_asked_often_queued_once(self):
        for _ in range(5):
            tasks.schedule("tg", 7, 5)
        self.assertEqual(self.queued, [("tg", 7, 5)])
        self.write(ago=0)
        tasks.answer("tg", 7)                                                    # it comes: still quiet to wait for
        self.assertEqual(len(self.queued), 2)
        tasks.schedule("tg", 8, 99999)
        self.assertEqual(self.queued[-1], ("tg", 8, tasks.AT_MOST))

    def test_the_old_state_is_taken_over_once(self):
        d = Path(tempfile.mkdtemp())
        now = time.time()
        (d / "state.json").write_text(json.dumps({"human": {"7": now + 1000, "8": now - 5}, "sessions": {"7": {"id": "old", "t": now - 60}}}))
        (d / "state-instagram.json").write_text(json.dumps({"sessions": {"5": {"id": "oldig", "t": now}}}))
        store.import_old(d)
        self.assertEqual((store.human(7), store.human(8), store.session("tg-firm-7"), store.session("ig-firm-5")), (True, False, "old", "oldig"))
        store.r.delete("human:7")
        store.import_old(d)
        self.assertFalse(store.human(7))


class Instagram(Base):
    def test_answered_through_the_panel(self):
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual([c[0] for c in self.calls], ["ig_take", "lead", "ig_answer"])
        self.assertEqual((self.calls[2][1]["message"], self.calls[2][1]["text"]), (9, "Javob"))
        self.assertEqual([p["text"] for p in self.asked[0][0]["messages"][1]["content"]],
                         ["[Instagram: Ali, @ali]", "[Firma xodimi mijozga yozgan: Ertaga keling]", "[Rasm yubordi, ochilmadi]", "Salom"])
        self.assertEqual(self.asked[0][1]["X-Hermes-Session-Key"], "ig-firm-5")
        self.assertIsNone(store.item(5))

    def test_what_was_written_without_the_ai_is_read_first(self):
        self.panel["ig_take"] = {"item": {**ITEM, "missed": [{"who": "customer", "at": "24.12 10:00", "text": "Narxi qancha?"},
                                                                 {"who": "staff", "at": "24.12 10:05", "text": "Ertaga keling"}]}, "guide": "QOIDA"}
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual(self.calls[0], ("ig_take", {"contact": 5, "fresh": True}))
        said = [p["text"] for p in self.asked[0][0]["messages"][1]["content"]]
        self.assertEqual((said[0], said[2:]), ("[Instagram: Ali, @ali]", ["[Rasm yubordi, ochilmadi]", "Salom"]))
        self.assertIn("[24.12 10:00] Mijoz: Narxi qancha?\n[24.12 10:05] Firma xodimi: Ertaga keling", said[1])
        self.panel["ig_take"] = {"item": {**ITEM, "missed": []}, "guide": "QOIDA"}
        tasks.look("ig", 5)
        self.assertEqual([p["text"] for p in self.asked[1][0]["messages"][1]["content"]][:2], ["[Instagram: Ali, @ali]", "[Rasm yubordi, ochilmadi]"])
        self.assertEqual(self.calls[-3], ("ig_take", {"contact": 5, "fresh": False}))          # it has a transcript now

    def test_the_card_of_a_chat_staff_answer_is_read_now_and_then(self):
        for _ in range(3):
            tasks.schedule_card("ig", 5)
        tasks.schedule_card("tg", 7)
        self.assertEqual(self.carded, [("ig", 5), ("tg", 7)])
        tasks.card("ig", 5)
        tasks.card("tg", 7)
        self.assertEqual(self.calls, [("lead", {"contact": 5}), ("lead", {"telegram_id": 7})])

    def test_a_deal_taken_by_a_manager(self):
        self.panel["ig_take"] = {"item": None}
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual(self.asked, [])

    def test_the_written_answer_is_not_written_twice(self):
        self.panel["ig_answer"] = None
        self.assertEqual(tasks.look("ig", 5), 10)
        self.panel["ig_answer"] = {"result": "sent"}
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual((len(self.asked), [c[0] for c in self.calls].count("ig_take")), (1, 1))

    def test_put_off_by_metas_warning(self):
        self.panel["ig_answer"] = {"result": "limited", "seconds": 900}
        self.assertEqual([tasks.look("ig", 5) for _ in range(9)], [900] * 9)    # not a failure, however often
        self.panel["ig_answer"] = {"result": "sent"}
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual((len(self.asked), self.calls[-1][1]["text"], store.item(5)), (1, "Javob", None))

    def test_put_off_too_long_it_is_left_to_staff(self):
        store.keep_item(5, {"item": ITEM, "guide": "", "began": time.time() - store.STALE - 5, "reply": "Javob"})
        self.assertIsNone(tasks.look("ig", 5))
        self.assertEqual((self.calls, store.item(5)), ([], None))

    def test_only_metas_files(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("asked")):
            for u in ("http://x.fbsbx.com/a", "https://fbsbx.com.evil.io/a", "https://127.0.0.1/", "file:///etc/passwd", ""):
                self.assertEqual(instagram.fetch(u, 10), b"")


class Bridge(Base):
    def client(self, *effects):
        sends = mock.AsyncMock(side_effect=list(effects) or None, return_value=types.SimpleNamespace(id=100))
        return types.SimpleNamespace(send_message=sends, send_read_acknowledge=mock.AsyncMock())

    def send(self, client):
        async def go():
            raw, item = store.next_reply(1)
            with mock.patch("asyncio.sleep", mock.AsyncMock()):
                await bridge.send_one(client, raw, item)
            await asyncio.gather(*bridge._jobs)
        asyncio.run(go())

    def test_an_answer_is_sent_and_kept(self):
        self.write()
        tasks.look("tg", 7)
        c = self.client()
        self.send(c)
        c.send_message.assert_awaited_once_with(7, "Javob", link_preview=False)
        self.assertTrue(store.ours(7, 100))
        self.assertEqual(self.calls[-1], ("answer", {"telegram_id": 7, "message_id": 100, "text": "Javob", "model": "hermes/support"}))
        self.assertEqual(store.r.llen("out:tg") + store.r.llen("out:tg:sending"), 0)

    def test_the_line_drops_and_the_rest_is_sent_later(self):
        store.reply(7, 0, "a" * 4000 + "b", 1)
        self.send(self.client(types.SimpleNamespace(id=100), ConnectionError()))
        self.assertEqual([o["text"] for o in self.out()], ["b"])
        self.assertEqual(store.r.llen("out:tg:sending"), 0)

    def test_stopped_while_sending(self):
        store.reply(7, 0, "Javob", 1)
        store.next_reply(1)
        self.assertEqual((store.recover(), len(self.out())), (1, 1))

    def test_a_person_writes_there_or_it_is_old(self):
        store.reply(7, 0, "Javob", 1)
        store.human_took_over(7)
        c = self.client()
        self.send(c)
        c.send_message.assert_not_awaited()
        self.assertEqual(self.out(), [])

    def test_a_message_is_taken_in_once(self):
        user = types.SimpleNamespace(id=7, username="ali", first_name="Ali", last_name=None)
        msg = types.SimpleNamespace(id=3, message="Salom", date=types.SimpleNamespace(timestamp=time.time), voice=None, audio=None, photo=None,
                                    video=None, video_note=None, document=None, sticker=None, geo=None, contact=None)

        async def go():
            bridge._turns.clear()
            await asyncio.gather(*(bridge.take_in(None, 7, user, msg) for _ in range(3)))
        asyncio.run(go())
        self.assertEqual([i["head"] for i in store.pending(7)], ["[Telegram: Ali, @ali]"])
        self.assertEqual((self.calls[0][1]["text"], self.queued), ("Salom", [("tg", 7, 5.0)]))




class Memory(Base):
    """The notes of a long conversation: rewritten by the AI when the panel says they are due, kept on the panel, and
    the transcript begun anew (hermes.remember)."""

    def test_the_notes_are_rewritten_kept_and_the_transcript_begins_anew(self):
        store.keep_session("ig-firm-5", "old-transcript")
        asked, kept = [], []
        notes = "Ism: Ali\nMashina: Malibu, 3 kunga\nSana: ertadan"
        with mock.patch.object(hermes, "ask_hermes", side_effect=lambda ch, who, content, guide, lead: asked.append(
                (content[0]["text"], lead)) or notes), \
                mock.patch.object(hermes, "panel", side_effect=lambda m, path, body=None, *a: kept.append((path, body)) or {"ok": True}):
            tasks._remember("ig", 5, "QOIDA", {"memory": "Ism: Ali", "memory_due": False})      # not due: nothing
            self.assertEqual(asked, [])
            tasks._remember("ig", 5, "QOIDA", {"memory": "Ism: Ali", "memory_due": True})
        self.assertIn("Avvalgi eslatma:\nIsm: Ali", asked[0][0])                 # the old notes are rewritten, not lost
        self.assertEqual(asked[0][1]["memory"], "")                              # … and not shown twice
        self.assertEqual(kept, [("memory", {"contact": 5, "text": notes})])
        self.assertEqual(store.session("ig-firm-5"), "")                         # a clean transcript next
        store.keep_session("tg-firm-7", "t")
        with mock.patch.object(hermes, "ask_hermes", return_value="?"), mock.patch.object(hermes, "panel") as panel:
            tasks._remember("tg", 7, "", {"memory_due": True})                   # no notes came: nothing is lost
        panel.assert_not_called()
        self.assertEqual(store.session("tg-firm-7"), "t")

    def test_the_notes_come_before_what_the_ai_is_told_of_the_lead(self):
        line = hermes.lead_line({"told": "none", "memory": "Mashina: Malibu"})
        self.assertTrue(line.startswith("[Suhbat eslatmasi"))
        self.assertIn("Mashina: Malibu", line)
        self.assertNotIn("Suhbat eslatmasi", hermes.lead_line({"told": "none", "memory": ""}))


class Videos(unittest.TestCase):
    """A video the customer sent (a Reels, a post, a clip): frames of it and what is said in it reach the model."""

    def test_a_reel_is_shown_as_frames_and_its_speech(self):
        seen = [{"type": "text", "text": "[Mijoz Reels yubordi (12 soniya). Undan 2 ta kadr:]"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,eA=="}},
                {"type": "text", "text": "[Videoda aytilgan gap] Malibu kuniga 500 ming"}]
        with mock.patch.object(instagram, "fetch", return_value=b"video-bytes") as fetch, \
                mock.patch.object(hermes, "watch", return_value=seen) as watch:
            content = instagram.to_content({"name": "Ali", "messages": [
                {"text": "manabuni olmoqchiman", "attachments": [{"kind": "video", "name": "Reels", "url": "https://x.fbsbx.com/v"}]}]})
        self.assertEqual(fetch.call_args.args, ("https://x.fbsbx.com/v", hermes.MAX_VIDEO))
        self.assertEqual(watch.call_args.args[1], "Reels")
        self.assertFalse(watch.call_args.args[0].exists())                    # the file is not kept
        self.assertEqual(content[1:], seen + [{"type": "text", "text": "manabuni olmoqchiman"}])

    def test_a_video_sent_without_a_word_is_opened_only_when_the_customer_speaks(self):
        """The owner: a Reels alone is not looked at — the seller asks what it is for; with the customer's next words
        it is opened."""
        store.r.flushdb()
        seen = [{"type": "text", "text": "[Mijoz Reels yubordi (9 soniya). Undan 1 ta kadr:]"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,eA=="}}]
        alone = {"contact": 5, "message": 9, "name": "Ali", "messages": [
            {"text": "", "attachments": [{"kind": "video", "name": "Reels", "url": "https://x.fbsbx.com/v"}]}]}
        with mock.patch.object(instagram, "fetch") as fetch, mock.patch.object(hermes, "watch") as watch:
            content = instagram.to_content(alone)
        fetch.assert_not_called()
        watch.assert_not_called()
        self.assertIn("OCHILMADI", content[-1]["text"])
        self.assertEqual(store.video(5)["url"], "https://x.fbsbx.com/v")
        words = {"contact": 5, "message": 10, "name": "Ali", "messages": [{"text": "manabuni olmoqchiman", "attachments": []}]}
        with mock.patch.object(instagram, "fetch", return_value=b"v"), mock.patch.object(hermes, "watch", return_value=seen):
            content = instagram.to_content(words)
            again = instagram.to_content(words)                               # the same batch tried again
        self.assertEqual(content[1:], [{"type": "text", "text": "[Mijoz oldinroq yuborgan videosi, endi ochildi:]"}] + seen
                         + [{"type": "text", "text": "manabuni olmoqchiman"}])
        self.assertEqual(again, content)
        later = {"contact": 5, "message": 11, "name": "Ali", "messages": [{"text": "rahmat", "attachments": []}]}
        with mock.patch.object(instagram, "fetch") as fetch:
            self.assertEqual(len(instagram.to_content(later)), 2)             # not shown a second time
        fetch.assert_not_called()
        self.assertIsNone(store.video(5))

    def test_a_video_that_cannot_be_opened_is_only_named(self):
        with mock.patch.object(instagram, "fetch", return_value=b""), mock.patch.object(hermes, "watch") as watch:
            got = instagram.part({"kind": "video", "name": "Reels", "url": "https://x.fbsbx.com/v"})
        self.assertEqual(got, {"type": "text", "text": "[Mijoz video yubordi: Reels]"})
        watch.assert_not_called()
        with mock.patch.object(instagram, "fetch", return_value=b"v"), mock.patch.object(hermes, "watch", return_value=[]):
            self.assertEqual(instagram.part({"kind": "video", "url": "https://x.fbsbx.com/v"})["text"], "[Mijoz video yubordi]")

    def test_frames_are_taken_across_the_video_and_its_speech_is_heard(self):
        path = Path(os.environ["SUPPORT_DIR"]) / "v.mp4"
        path.write_bytes(b"v")
        calls = []

        def run(args, timeout=60):
            calls.append(args)
            if args[0] == "ffprobe":
                return b"12.0\n"
            if "image2pipe" in args:
                return b"\xff\xd8jpeg"
            Path(args[-1]).write_bytes(b"s" * 4000)                              # the sound taken out
            return b""

        with mock.patch.object(hermes, "_run", side_effect=run), \
                mock.patch.object(hermes, "transcribe", return_value="Gentra kuniga 450 ming") as heard:
            parts = hermes.watch(path, "Reels")
        self.assertEqual([p["type"] for p in parts], ["text"] + ["image_url"] * hermes.FRAMES + ["text"])
        self.assertIn("Reels", parts[0]["text"])
        self.assertTrue(parts[-1]["text"].endswith("] Gentra kuniga 450 ming"))
        self.assertEqual([a[a.index("-ss") + 1] for a in calls if "image2pipe" in a], ["1.50", "4.50", "7.50", "10.50"])
        self.assertFalse(Path(heard.call_args.args[0]).exists())                 # and removed
        with mock.patch.object(hermes, "_run", return_value=b""):               # no ffmpeg, or not a video
            self.assertEqual(hermes.watch(path), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
