"""sync_bot.py: Marketolog's bot follows the panel's. The panel is stood in for: nothing leaves the machine.

    python3 -m unittest test_sync_bot
"""

import os
import tempfile
import unittest
from unittest import mock

import sync_bot

OLD = "9284314440:" + "a" * 35
NEW = "9159518053:" + "b" * 35
ENV = ["# kalitlar", f"TELEGRAM_MARKETOLOG_BOT_TOKEN={OLD}", "# apply-env.sh yozadi", f"TELEGRAM_BOT_TOKEN={OLD}",
       "PANEL_URL=https://panel.example", "PANEL_KEY='k'", "TELEGRAM_ALLOWED_USERS="]


class SyncBotTests(unittest.TestCase):
    def run_with(self, lines, panel):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            with mock.patch.object(sync_bot, "asked", lambda url, key: panel), mock.patch("builtins.print") as said:
                code = sync_bot.main(path)
            return code, open(path, encoding="utf-8").read().splitlines(), " ".join(str(c) for c in said.call_args_list)

    def test_the_same_bot_changes_nothing(self):
        self.assertEqual(self.run_with(ENV, OLD)[:2], (0, ENV))
        self.assertEqual(self.run_with(ENV, "")[:2], (0, ENV))             # the panel silent, or it has no bot

    def test_a_changed_bot_is_written_and_reported_without_its_token(self):
        code, lines, said = self.run_with(ENV, NEW)
        self.assertEqual(code, sync_bot.CHANGED)
        self.assertEqual(lines[1], f"TELEGRAM_MARKETOLOG_BOT_TOKEN={NEW}")
        self.assertEqual([l for i, l in enumerate(lines) if i != 1], [l for i, l in enumerate(ENV) if i != 1])
        self.assertIn("9284314440 → 9159518053", said)
        self.assertNotIn("bbbb", said)
        self.assertEqual(self.run_with(lines, NEW)[0], 0)                  # asked again: already there

    def test_an_older_env_with_the_plain_name_only(self):
        code, lines, _ = self.run_with([f'TELEGRAM_BOT_TOKEN="{OLD}"', "PANEL_URL=https://p.example", "PANEL_KEY=k"], NEW)
        self.assertEqual((code, lines[0]), (sync_bot.CHANGED, f"TELEGRAM_BOT_TOKEN={NEW}"))
        code, lines, _ = self.run_with(["TELEGRAM_MARKETOLOG_BOT_TOKEN=", "PANEL_URL=https://p.example", "PANEL_KEY=k"], NEW)
        self.assertEqual((code, lines[0]), (sync_bot.CHANGED, f"TELEGRAM_MARKETOLOG_BOT_TOKEN={NEW}"))

    def test_without_a_panel_nothing_is_asked(self):
        with mock.patch.object(sync_bot, "asked", side_effect=AssertionError("asked")):
            self.assertEqual(sync_bot.main(os.path.join(tempfile.gettempdir(), "no-such-env")), 0)
        self.assertEqual(self.run_with([f"TELEGRAM_BOT_TOKEN={OLD}"], NEW)[0], 0)

    def test_only_a_bot_token_is_taken_from_the_panel(self):
        class Answer:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return self.body

        for body, want in ((b'{"ok": true, "token": "%s"}' % NEW.encode(), NEW), (b'{"ok": false, "token": "%s"}' % NEW.encode(), ""),
                           (b'{"ok": true, "token": "rm -rf /"}', ""), (b"<html>", ""), (b'{"ok": true}', "")):
            with mock.patch("urllib.request.urlopen", return_value=Answer(body)):
                self.assertEqual(sync_bot.asked("https://p.example", "k"), want)


if __name__ == "__main__":
    unittest.main(verbosity=1)
