"""The team's notes keep what they hold: a short report saved into a long note changes its own part only.

    python plugins/test_content.py"""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["CONTENT_DB"] = str(Path(TMP.name) / "content.db")
os.environ["MARKETOLOG_TEAM_ENV"] = str(Path(TMP.name) / "none")

shared = types.ModuleType("shared")                    # shared/ is a part of each plugin's package, not one of its own
shared.__path__ = [str(Path(__file__).resolve().parent / "shared")]
sys.modules["shared"] = shared

from shared.content import store  # noqa: E402

AUDIT = ("# Akkaunt auditi\n\n## Umumiy holat\n" + "Uch oylik qamrov va obunachilar. " * 30 +
         "\n\n## Nima ishlayapti\n" + "Eng yaxshi uchta Reels va sababi. " * 30 +
         "\n\n## Nima ishlamayapti\n" + "Mavhum sarlavhalar, tanaffus. " * 20 + "\n")


def new_note(body: str = AUDIT) -> int:
    return store.save_note({"kind": "account_audit", "client": "Test", "title": "Audit", "body": body})["note"]["id"]


class Sections(unittest.TestCase):
    def test_a_report_is_added_above_the_audit_and_the_audit_stays(self):
        note = new_note()
        got = store.save_note({"note_id": note, "section": "Oxirgi hisobot",
                               "body": "## Oxirgi hisobot (15.12 – 22.12)\n+7 obunachi."})["note"]["body"]
        self.assertTrue(got.startswith("# Akkaunt auditi\n\n## Oxirgi hisobot (15.12 – 22.12)\n+7 obunachi.\n\n## Umumiy holat"))
        for kept in ("## Nima ishlayapti", "## Nima ishlamayapti", "Mavhum sarlavhalar"):
            self.assertIn(kept, got)

    def test_the_next_report_replaces_only_the_last_one(self):
        note = new_note()
        store.save_note({"note_id": note, "section": "Oxirgi hisobot", "body": "## Oxirgi hisobot (15.12 – 22.12)\nEski."})
        got = store.save_note({"note_id": note, "section": "oxirgi hisobot",
                               "body": "## Oxirgi hisobot (22.12 – 29.12)\nYangi."})["note"]["body"]
        self.assertEqual(got.count("## Oxirgi hisobot"), 1)
        self.assertIn("Yangi.", got)
        self.assertNotIn("Eski.", got)
        self.assertEqual(got.count("## "), 4)

    def test_a_section_in_the_middle_and_one_without_its_heading(self):
        note = new_note()
        got = store.save_note({"note_id": note, "section": "Nima ishlayapti", "body": "Gentra narxi haqidagi Reels."})["note"]["body"]
        self.assertIn("## Nima ishlayapti\nGentra narxi haqidagi Reels.\n\n## Nima ishlamayapti", got)
        self.assertNotIn("Eng yaxshi uchta", got)
        self.assertIn("Uch oylik qamrov", got)

    def test_a_new_note_with_a_section_gets_the_heading(self):
        got = store.save_note({"kind": "competitor", "client": "Test", "title": "Raqobatchilar",
                               "section": "Kontent 24.12", "body": "Besh akkaunt."})["note"]["body"]
        self.assertEqual(got, "## Kontent 24.12\nBesh akkaunt.\n")


class Shrinking(unittest.TestCase):
    def test_a_much_shorter_body_is_refused_and_the_note_is_as_it_was(self):
        note = new_note()
        with self.assertRaises(ValueError) as refused:
            store.save_note({"note_id": note, "body": "# 7 kunlik tahlil\n+7 obunachi."})
        self.assertIn("section", str(refused.exception))
        kept = store.find({"note_id": note})["note"]
        self.assertEqual((kept["body"], kept["version"]), (AUDIT.strip(), 1))

    def test_on_purpose_or_with_a_text_of_the_same_size_it_is_saved(self):
        note = new_note()
        self.assertEqual(store.save_note({"note_id": note, "body": "Qisqa.", "replace": True})["note"]["body"], "Qisqa.")
        note = new_note()
        longer = AUDIT + "\n## Auditoriya\n25–54 yosh.\n"
        self.assertEqual(store.save_note({"note_id": note, "body": longer})["note"]["version"], 2)

    def test_a_short_note_may_be_rewritten(self):
        note = new_note("Uch qator.\nIkki.\nBir.")
        self.assertEqual(store.save_note({"note_id": note, "body": "Bir."})["note"]["body"], "Bir.")


class Assumptions(unittest.TestCase):
    """A plan says what was decided for the client: it cannot be saved without that, and the client is shown it."""
    PLAN = {"title": "Yanvar", "period_start": "2027-01-01", "period_end": "2027-01-31",
            "items": [{"date": "2027-01-04", "format": "reels", "topic": "Gentra"}]}

    def test_a_new_plan_without_them_is_refused(self):
        with self.assertRaises(ValueError) as refused:
            store.save_plan(dict(self.PLAN))
        self.assertIn("assumptions", str(refused.exception))
        self.assertEqual(store.find({"kind": "plan"})["plans"], [])

    def test_they_open_the_plans_notes_and_the_answer_must_carry_them(self):
        import json
        from shared.content import tools
        got = json.loads(tools.content_plan_save({**self.PLAN, "notes": "Haftasiga 3 ta Reels.",
                                                  "assumptions": "kadrda asoschi chiqadi deb oldim"}))
        self.assertTrue(got["success"])
        self.assertEqual(got["plan"]["notes"], "Taxminlar: kadrda asoschi chiqadi deb oldim\n\nHaftasiga 3 ta Reels.")
        self.assertIn('"Taxminlar: kadrda asoschi chiqadi deb oldim"', got["next_step"])
        changed = json.loads(tools.content_plan_save({"plan_id": got["plan"]["id"], "goal": "Murojaatlar"}))
        self.assertTrue(changed["success"])                          # a change needs none
        self.assertNotIn("Taxminlar", changed["next_step"])

    def test_nothing_assumed_is_said_and_adds_no_line(self):
        import json
        from shared.content import tools
        got = json.loads(tools.content_plan_save({**self.PLAN, "title": "Fevral", "assumptions": "Yo'q."}))
        self.assertTrue(got["success"])
        self.assertNotIn("Taxminlar", (got["plan"].get("notes") or "") + got["next_step"])


if __name__ == "__main__":
    unittest.main()
