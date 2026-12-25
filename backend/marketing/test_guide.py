"""Marketing → Guide (guide.py): rules written, changed, switched and removed stay so; files are only read."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from . import guide
from .models import GuideRule

RULE = "# Narxlar\n\nDastlabki konsultatsiya bepul.\nShartnomani tekshirish: 500 000 so'mdan."


def _docx(*paragraphs: str) -> bytes:
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>' for p in paragraphs)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", xml)
    return out.getvalue()


def _xlsx() -> bytes:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="Narxlar" sheetId="1"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}><si><t>Xizmat</t></si><si><t>Narx</t></si>"
                                           "<si><t>Konsultatsiya</t></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>'
                   '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                   '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>300000</v></c></row>'
                   '</sheetData></worksheet>')
    return out.getvalue()


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode()
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


class GuideTests(TestCase):
    def setUp(self) -> None:
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))

    def post(self, path: str, body: Dict[str, Any]):
        return self.client.post(f"/api/marketing/guide/{path}", json.dumps(body), content_type="application/json")

    def upload(self, name: str, data: bytes):
        return self.client.post(f"/api/marketing/guide/extract?name={name}", data, content_type="application/octet-stream")

    def test_starts_empty(self) -> None:
        got = self.client.get("/api/marketing/guide").json()
        self.assertEqual((got["sections"], got["given"], got["on"]), ([], 0, True))
        self.assertIn("pdf", got["types"])

    def test_signed_in_staff_only(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get("/api/marketing/guide").status_code, 401)
        self.assertEqual(self.post("save", {"text": RULE}).status_code, 401)
        self.assertFalse(GuideRule.objects.exists())

    def test_a_new_rule_stays_and_is_sealed(self) -> None:
        r = self.post("save", {"name": "", "title": "", "text": RULE})
        self.assertEqual(r.status_code, 200)
        name = r.json()["name"]
        (line,) = r.json()["sections"]
        self.assertEqual((line["name"], line["title"], line["about"], line["on"]),
                         (name, "Narxlar", "Dastlabki konsultatsiya bepul.", True))   # the title from its own first line
        self.assertNotIn("text", line)                                                  # the list never carries texts
        row = GuideRule.objects.get()
        self.assertNotIn("konsultatsiya", row.sealed.lower())
        got = self.client.get(f"/api/marketing/guide/section?name={name}").json()
        self.assertEqual((got["title"], got["text"]), ("Narxlar", RULE))
        # a second visit reads the same
        self.assertEqual(len(self.client.get("/api/marketing/guide").json()["sections"]), 1)

    def test_the_title_is_not_repeated_under_it(self) -> None:
        line = self.post("save", {"name": "", "title": "ish vaqti", "text": "Ish vaqti\n\nDu–Ju 9:00–18:00."}).json()
        self.assertEqual(line["sections"][0]["about"], "Du–Ju 9:00–18:00.")

    def test_a_typed_title_is_kept(self) -> None:
        line = self.post("save", {"name": "", "title": "  Narxlar   2026 ", "text": RULE}).json()["sections"][0]
        self.assertEqual(line["title"], "Narxlar 2026")

    def test_changed(self) -> None:
        name = self.post("save", {"name": "", "text": RULE}).json()["name"]
        got = self.post("save", {"name": name, "title": "Yangi narxlar", "text": "Konsultatsiya 300 000 so'm."}).json()
        self.assertEqual(GuideRule.objects.count(), 1)
        self.assertEqual((got["name"], got["sections"][0]["title"]), (name, "Yangi narxlar"))
        self.assertEqual(self.client.get(f"/api/marketing/guide/section?name={name}").json()["text"],
                         "Konsultatsiya 300 000 so'm.")

    def test_switched_off_and_on(self) -> None:
        name = self.post("save", {"name": "", "text": RULE}).json()["name"]
        got = self.post("status", {"name": name, "on": False}).json()
        self.assertEqual((got["sections"][0]["on"], got["given"]), (False, 0))
        self.assertFalse(GuideRule.objects.get().on)
        self.assertEqual(self.post("status", {"name": name, "on": True}).json()["given"], len(RULE))

    def test_removed(self) -> None:
        keep = self.post("save", {"name": "", "text": "Ohang: hurmat bilan."}).json()["name"]
        gone = self.post("save", {"name": "", "text": RULE}).json()["name"]
        got = self.post("remove", {"name": gone}).json()
        self.assertEqual([s["name"] for s in got["sections"]], [keep])
        self.assertEqual(self.client.get(f"/api/marketing/guide/section?name={gone}").status_code, 404)
        self.assertEqual(self.post("remove", {"name": gone}).status_code, 404)

    def test_kept_in_order(self) -> None:
        names = [self.post("save", {"name": "", "text": f"Qoida {i}"}).json()["name"] for i in range(3)]
        self.post("save", {"name": names[0], "text": "Qoida 0, o'zgargan"})
        self.assertEqual([s["name"] for s in self.client.get("/api/marketing/guide").json()["sections"]], names)

    def test_refused(self) -> None:
        self.assertEqual(self.post("save", {"name": "", "text": "  "}).json()["code"], "guide.empty")
        self.assertEqual(self.post("save", {"name": "", "text": "x" * (guide.MAX_TEXT + 1)}).json()["code"], "guide.long")
        self.assertEqual(self.post("save", {"name": "", "title": "t" * 121, "text": "x"}).json()["code"], "guide.title")
        self.assertEqual(self.post("save", {"name": "rnope", "text": "x"}).status_code, 404)
        with mock.patch.object(guide, "MAX_RULES", 1):
            self.post("save", {"name": "", "text": "bir"})
            self.assertEqual(self.post("save", {"name": "", "text": "ikki"}).json()["code"], "guide.full")
        self.assertEqual(GuideRule.objects.count(), 1)

    def test_files_read(self) -> None:
        got = self.upload("narxlar_2026.docx", _docx("Narxlar", "Konsultatsiya bepul.")).json()
        self.assertEqual((got["title"], got["text"], got["cut"]), ("Narxlar 2026", "Narxlar\nKonsultatsiya bepul.", False))
        got = self.upload("narx.xlsx", _xlsx()).json()
        self.assertEqual(got["text"], "# Narxlar\nXizmat | Narx\nKonsultatsiya | 300000")
        got = self.upload("qoida.txt", "Salom,\r\n\r\n\r\n\r\nmijoz".encode("cp1251")).json()
        self.assertEqual(got["text"], "Salom,\n\nmijoz")
        got = self.upload("qoida.pdf", _pdf("Narxlar royxati")).json()
        self.assertIn("Narxlar royxati", got["text"])
        self.assertFalse(GuideRule.objects.exists())                          # a file read is not a rule saved

    def test_files_refused(self) -> None:
        self.assertEqual(self.upload("rasm.png", b"\x89PNG").json()["code"], "guide.type")
        self.assertEqual(self.upload("buzilgan.docx", b"not a zip").json()["code"], "guide.file")
        self.assertEqual(self.upload("buzilgan.pdf", b"%PDF-1.4 nothing").json()["code"], "guide.file")
        self.assertEqual(self.upload("bosh.txt", b"  \n ").json()["code"], "guide.no_text")
        with mock.patch.object(guide, "MAX_FILE", 10):
            self.assertEqual(self.upload("katta.txt", b"x" * 11).status_code, 413)
