"""The seller's car search and the request in the operations centre's «Murojaatlar» (orient.py), against a pretend API:
nothing here reaches the real system."""

from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from . import orient

CATALOG = {"cars": [
    {"make": "Chevrolet", "model": "Gentra", "color": "oq", "class": "Ekonom", "daily_rate": 450000, "deposit": 2000000,
     "year_from": 2020, "year_to": 2023, "seats": 5, "transmission": "avtomat", "fuel": "benzin", "km_limit": 250, "min_days": 1},
    {"make": "Chevrolet", "model": "Gentra", "color": "qora", "class": "Ekonom", "daily_rate": 450000, "deposit": 2000000,
     "year_from": 2022, "year_to": 2022},
    {"make": "Chevrolet", "model": "Malibu", "color": "qora", "class": "Komfort", "daily_rate": 1200000, "deposit": 3000000,
     "year_from": 2020, "year_to": 2022},
    {"make": "BMW", "model": "i5", "color": "kulrang", "class": "Biznes", "daily_rate": 2200000, "deposit": 7000000,
     "year_from": 2024, "year_to": 2024},
    {"make": "Mercedes-Benz", "model": "S500", "color": "qora", "class": "Premium", "daily_rate": 5000000, "deposit": 10000000},
    {"make": "Kia", "model": "K5", "color": "oq", "class": "Komfort", "daily_rate": None, "deposit": 3000000},   # no price yet
]}
ON = {"ORIENT_URL": "http://127.0.0.1:8300", "ORIENT_LOGIN": "bot", "ORIENT_PASSWORD": "pass"}


class Api:
    """The operations centre: its sign-in, its catalog and its requests."""

    def __init__(self):
        self.calls, self.leads, self.fail, self.sessions = [], {}, None, 0

    def __call__(self, method, path, body=None, token=""):
        self.calls.append((method, path, body))
        if path == "/api/auth/login":
            self.sessions += 1
            return {"token": f"session-{self.sessions}-" + "x" * 20}
        if self.fail:
            raise orient.OrientError(self.fail)
        if token == "session-1-" + "x" * 20 and self.sessions == 1 and getattr(self, "expire", False):
            self.expire = False
            raise orient.OrientError("401 Kirish kerak")
        if path == "/api/catalog":
            return CATALOG
        if method == "POST" and path == "/api/leads":
            row = {"id": len(self.leads) + 1, "stage": "new", **body}
            self.leads[row["id"]] = row
            return row
        if method == "GET" and path.startswith("/api/leads?q="):
            return list(self.leads.values())
        if method == "PATCH":
            row = self.leads[int(path.rsplit("/", 1)[1])]
            row.update(body)
            return row
        raise AssertionError(path)


@override_settings(**ON)
class OrientTests(SimpleTestCase):
    def setUp(self):
        self.api = Api()
        orient._session.update(token="", at=0.0)
        orient._catalog.update(at=0.0, cars=[])
        patch = mock.patch.object(orient, "_http", self.api)
        patch.start()
        self.addCleanup(patch.stop)

    def names(self, **args):
        got = orient.search(args)
        return got["holat"], [m["nom"] for m in got["mashinalar"]]

    def test_the_working_fleet_by_model_with_its_price(self):
        got = orient.search({})
        self.assertEqual((got["holat"], got["soni"]), ("TOPILDI", 4))                 # the one without a price is left out
        gentra = got["mashinalar"][0]
        self.assertEqual((gentra["nom"], gentra["kunlik_narx"], gentra["garov"], gentra["ranglar"], gentra["yil"]),
                         ("Chevrolet Gentra", 450000, 2000000, ["Oq", "Qora"], "2020-2023"))
        self.assertNotIn("plate", str(got))

    def test_by_class_by_name_and_by_price(self):
        self.assertEqual(self.names(klass="Komfort"), ("TOPILDI", ["Chevrolet Malibu"]))
        self.assertEqual(self.names(klass="biznes"), ("TOPILDI", ["BMW i5"]))
        self.assertEqual(self.names(nom="malibu"), ("TOPILDI", ["Chevrolet Malibu"]))
        self.assertEqual(self.names(nom="CHEVROLET"), ("TOPILDI", ["Chevrolet Gentra", "Chevrolet Malibu"]))
        self.assertEqual(self.names(narx_dan=1000000, narx_gacha=2500000), ("TOPILDI", ["Chevrolet Malibu", "BMW i5"]))
        self.assertEqual(self.names(narx_gacha="500 ming"), ("TOPILDI", ["Chevrolet Gentra"]))
        self.assertEqual(self.names(narx_dan="3 mln"), ("TOPILDI", ["Mercedes-Benz S500"]))
        self.assertEqual(self.names(narx_dan=2500000, narx_gacha=1000000)[1], ["Chevrolet Malibu", "BMW i5"])   # swapped
        self.assertEqual(self.names(klass="Ekonom", nom="gentra", narx_gacha=600000), ("TOPILDI", ["Chevrolet Gentra"]))

    def test_mistyped_cyrillic_and_nicknames_find_the_car(self):
        for said, want in (("jentra", "Chevrolet Gentra"), ("Gentira", "Chevrolet Gentra"), ("жентра", "Chevrolet Gentra"),
                           ("малибу", "Chevrolet Malibu"), ("malibuu", "Chevrolet Malibu"), ("malubi", "Chevrolet Malibu"),
                           ("shevrole malibu bormi", "Chevrolet Malibu"), ("bmv i5", "BMW i5"), ("БМВ", "BMW i5"),
                           ("mers s500", "Mercedes-Benz S500"), ("мерседес", "Mercedes-Benz S500"), ("S 500", "Mercedes-Benz S500")):
            self.assertEqual(self.names(nom=said), ("TOPILDI", [want]), said)
        self.assertEqual(self.names(nom="i7")[0], "TOPILMADI")                        # an i5 is not an i7
        self.assertEqual(self.names(nom="s600")[0], "TOPILMADI")
        self.assertEqual(self.names(nom="spark")[0], "TOPILMADI")

    def test_a_class_or_a_price_said_in_words(self):
        self.assertEqual(self.names(nom="biznes klass mashina"), ("TOPILDI", ["BMW i5"]))
        self.assertEqual(self.names(klass="эконом"), ("TOPILDI", ["Chevrolet Gentra"]))
        self.assertEqual(self.names(klass="VIP"), ("TOPILDI", ["Mercedes-Benz S500"]))
        self.assertEqual(self.names(narx_gacha="500"), ("TOPILDI", ["Chevrolet Gentra"]))      # thousands of so'm
        self.assertEqual(self.names(narx_dan="1,5 млн", narx_gacha="2.5 mln"), ("TOPILDI", ["BMW i5"]))
        self.assertEqual(self.names(narx_gacha="1.200.000"), ("TOPILDI", ["Chevrolet Malibu", "Chevrolet Gentra"]))   # what the sum buys first

    def test_by_colour_fuel_and_seats(self):
        rows = [{"make": "Chevrolet", "model": "Tracker", "class": "Komfort", "daily_rate": 600000, "color": "Oq", "fuel": "Benzin", "seats": 5},
                {"make": "Chevrolet", "model": "Tracker", "class": "Komfort", "daily_rate": 600000, "color": "QORA", "fuel": "Benzin", "seats": 55},
                {"make": "BYD", "model": "Han", "class": "Biznes", "daily_rate": 1400000, "color": "qora", "fuel": "Elektr", "seats": 5},
                {"make": "BMW", "model": "X7", "class": "Premium", "daily_rate": 4500000, "color": "Qora", "fuel": "Benzin", "seats": 7},
                {"make": "Kia", "model": "Carnival", "class": "Biznes", "daily_rate": 1300000, "color": "Qora", "fuel": "Dizel"}]
        with mock.patch.object(orient, "catalog", lambda: orient._models(rows)):
            self.assertEqual(self.names(rang="oq"), ("TOPILDI", ["Chevrolet Tracker"]))
            self.assertEqual(self.names(rang="белый"), ("TOPILDI", ["Chevrolet Tracker"]))
            self.assertEqual(self.names(rang="qizil")[0], "TOPILMADI")
            self.assertEqual(self.names(yoqilgi="elektr"), ("TOPILDI", ["BYD Han"]))
            self.assertEqual(self.names(yoqilgi="электро"), ("TOPILDI", ["BYD Han"]))
            self.assertEqual(self.names(orindiq=7), ("TOPILDI", ["BMW X7"]))             # the Carnival's seats are not written
            self.assertEqual(self.names(rang="qora", narx_gacha=1500000), ("TOPILDI", ["BYD Han", "Kia Carnival", "Chevrolet Tracker"]))
            tracker = orient.search({"nom": "tracker"})["mashinalar"][0]
            self.assertEqual((tracker["ranglar"], tracker["orindiq"]), (["Oq", "Qora"], 5))    # «QORA» and «55» set right

    def test_the_car_is_there_but_not_at_that_price_or_class(self):
        got = orient.search({"nom": "malibu", "narx_gacha": 500000})                  # «Malibu 500 mingga bormi?»
        self.assertEqual((got["holat"], [m["nom"] for m in got["yaqinlari"]], got["yaqinlari"][0]["kunlik_narx"]),
                         ("TOPILMADI", ["Chevrolet Malibu"], 1200000))
        self.assertIn("haqiqiy", got["izoh"])
        got = orient.search({"nom": "gentra", "klass": "Premium"})
        self.assertEqual([m["klass"] for m in got["yaqinlari"]], ["Ekonom"])
        got = orient.search({"nom": "tesla", "klass": "Biznes"})                      # no such car: the class's others
        self.assertEqual(([m["nom"] for m in got["yaqinlari"]], "yo'q" in got["izoh"]), (["BMW i5"], True))

    def test_a_name_said_in_other_words_and_a_name_only_partly_there(self):
        rows = [{"make": "Mercedes-Benz", "model": "GTS", "class": "Premium", "daily_rate": 12000000},
                {"make": "Mercedes-Benz", "model": "AMG GT 43 4-Door", "class": "Premium", "daily_rate": 5000000},
                {"make": "Porsche", "model": "911 Targa 4 GTS", "class": "Premium", "daily_rate": 18000000},
                {"make": "LiXiang", "model": "L9", "class": "Biznes", "daily_rate": 2200000}]
        with mock.patch.object(orient, "catalog", lambda: orient._models(rows)):
            self.assertEqual(self.names(nom="AMG GTS"), ("TOPILDI", ["Mercedes-Benz GTS"]))       # not the GT 43
            self.assertEqual(self.names(nom="amg gt 43"), ("TOPILDI", ["Mercedes-Benz AMG GT 43 4-Door"]))
            self.assertEqual(self.names(nom="Li Auto L9"), ("TOPILDI", ["LiXiang L9"]))
            got = orient.search({"nom": "porsche cayenne"})                                   # a Porsche, but not that one
            self.assertEqual((got["holat"], [m["nom"] for m in got["yaqinlari"]]), ("TOPILMADI", ["Porsche 911 Targa 4 GTS"]))
            self.assertIn("mijozdan", got["izoh"])

    def test_two_spellings_of_one_model_are_one(self):
        rows = [{"make": "Lamborghini", "model": "Urus", "class": "Premium", "daily_rate": 25000000, "color": "sariq"},
                {"make": "LOMBORGHINI", "model": "URUS", "class": "Premium", "daily_rate": 25000000, "color": "qora"},
                {"make": "Chevrolet", "model": "Malibu", "class": "Komfort", "daily_rate": 1200000},
                {"make": "Chevrolet", "model": "Malibu 2", "class": "Komfort", "daily_rate": 1200000},
                {"make": "Chevrolet", "model": "Malibu XL", "class": "Komfort", "daily_rate": 1200000},
                {"make": "BYD", "model": "CHAMPION", "class": "Komfort", "daily_rate": 1200000},
                {"make": "BYD", "model": "Champion", "class": "Komfort", "daily_rate": 1200000}]
        models = orient._models(rows)
        self.assertEqual(sorted(m["nom"] for m in models),
                         ["BYD Champion", "Chevrolet Malibu", "Chevrolet Malibu 2", "Chevrolet Malibu XL", "Lamborghini Urus"])
        self.assertEqual(next(m for m in models if "Urus" in m["nom"])["ranglar"], ["Sariq", "Qora"])

    def test_the_snapshot_is_read_before_the_account_and_not_when_it_is_old(self):
        import json, tempfile, time
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump({"at": time.time(), "cars": CATALOG["cars"][:2]}, f)
        with override_settings(ORIENT_CATALOG_FILE=f.name, ORIENT_LOGIN=""):
            self.assertEqual(self.names(), ("TOPILDI", ["Chevrolet Gentra"]))
            self.assertEqual(self.api.calls, [])
            orient._catalog["at"] = 0.0
            with open(f.name, "w", encoding="utf-8") as g:
                json.dump({"at": time.time() - 3600, "cars": CATALOG["cars"][:2]}, g)
            self.assertEqual(orient.search({})["holat"], "XATO")                      # an hour old: not trusted

    def test_nothing_fits_the_nearest_by_price_are_given(self):
        got = orient.search({"narx_dan": 2800000, "narx_gacha": 3200000})
        self.assertEqual((got["holat"], got["mashinalar"]), ("TOPILMADI", []))
        self.assertEqual([m["nom"] for m in got["yaqinlari"]][:2], ["BMW i5", "Chevrolet Malibu"])
        self.assertEqual(orient.search({"nom": "tesla"})["yaqinlari"], [])

    def test_the_list_is_asked_for_once_a_minute_and_a_session_that_ended_is_renewed(self):
        orient.search({})
        orient.search({"klass": "Ekonom"})
        self.assertEqual([p for _, p, _ in self.api.calls], ["/api/auth/login", "/api/catalog"])
        orient._catalog["at"] = 0.0
        self.api.expire = True
        self.assertEqual(orient.search({})["holat"], "TOPILDI")
        self.assertEqual(self.api.sessions, 2)

    def test_a_failure_there_is_an_answer_here_not_an_error(self):
        self.api.fail = "URLError"
        got = orient.search({"klass": "Ekonom"})
        self.assertEqual(got["holat"], "XATO")
        self.assertIn("aytma", got["izoh"])
        card = {"ism": "Ali Valiyev", "telefon": "+998901112233"}
        self.assertIsNone(orient.push(SimpleNamespace(channel="ig", username="ali"), card, {}))

    def test_not_connected_nothing_is_called(self):
        with override_settings(ORIENT_LOGIN=""):
            self.assertEqual(orient.search({})["holat"], "XATO")
            self.assertIsNone(orient.push(SimpleNamespace(channel="ig", username="ali"), {"ism": "Ali", "telefon": "1"}, {}))
        self.assertEqual(self.api.calls, [])

    def test_a_customer_who_came_from_an_ad_is_written_as_target(self):
        """A Direct conversation that began from an ad (Meta's referral on the contact): the request's source is
        «Target», so Marketing's ROMI counts its rental; one who wrote by themselves stays «Instagram»."""
        card = {"ism": "Ali", "telefon": "+998901112233", "xulosa": "-"}
        ad = orient.push(SimpleNamespace(channel="ig", username="a", source_ad_id="120200000000000"), card, {})
        own = orient.push(SimpleNamespace(channel="ig", username="b", source_ad_id=""), {**card, "telefon": "+998935556677"}, {})
        self.assertEqual((self.api.leads[ad["id"]]["source"], self.api.leads[own["id"]]["source"]), ("#target #instagram", "Instagram"))

    def test_a_lead_is_written_once_and_its_note_follows_the_card(self):
        c = SimpleNamespace(channel="ig", username="ali_v")
        card = {"ism": "Ali Valiyev", "telefon": "+998901112233, +998935556677", "avtomobil": "Komfort, Malibu",
                "ijara_sanasi": "ertadan", "ijara_muddati": "3 kun", "xulosa": "Malibu so'radi."}
        self.assertIsNone(orient.push(c, {**card, "telefon": ""}, {}))                # no phone: no request yet
        self.assertIsNone(orient.push(c, {**card, "lid_emas": True}, {}))
        kept = orient.push(c, card, {})
        lead = self.api.leads[kept["id"]]
        self.assertEqual((lead["name"], lead["phone"], lead["source"], lead["car_class"]),
                         ("Ali Valiyev", "+998901112233", "Instagram", "Komfort"))
        for said in ("Avtomobil: Komfort, Malibu", "Ijara muddati: 3 kun", "Instagram: @ali_v", "Xulosa: Malibu so'radi."):
            self.assertIn(said, lead["note"])
        self.assertEqual(orient.push(c, card, kept), kept)                           # the same card: nothing is sent
        self.assertEqual(len(self.api.leads), 1)
        again = orient.push(c, {**card, "byudjet": "1.2 mln"}, kept)
        self.assertIn("Byudjet: 1.2 mln", self.api.leads[kept["id"]]["note"])
        self.api.leads[kept["id"]]["note"] += "\nMenejer: qo'ng'iroq qilindi"         # someone there added to it
        left = orient.push(c, {**card, "byudjet": "9 mln"}, again)
        self.assertTrue(left["left"])
        self.assertIn("Menejer: qo'ng'iroq qilindi", self.api.leads[kept["id"]]["note"])
        self.assertNotIn("9 mln", self.api.leads[kept["id"]]["note"])
        self.assertEqual(orient.push(c, {**card, "byudjet": "3 mln"}, left), left)   # theirs from now on
