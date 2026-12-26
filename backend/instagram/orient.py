"""The company's operations centre (orient-agent: the cars, the bookings, the «Murojaatlar» window) as the seller sees
it. Another system on the same server, a working one: nothing of it is changed from here and its database is never
opened. Everything goes through its own web API, signed in as an ordinary account of its own with the seller's role
(made there by the owner: Xodimlar → role «Sotuvchi»), so its checks, its history and its «Yangi murojaat» notice all
work as for a person:

    GET  /api/catalog       the working fleet by model — never archived, never a car that is not in work — with the
                            class, the daily price, the deposit and the terms. No plate, no car's id, not where a car
                            is nor whether it is free (the owner's rule for what a customer is told, 2026-12-01).
                            Before it, the same rows from a snapshot (ORIENT_CATALOG_FILE: deploy/fleet-snapshot.py
                            reads that system's database every minute, never writes), so the search works with no
                            account at all.
    POST /api/leads         a new request in «Murojaatlar», once the customer has given a name and a phone number.
    GET  /api/leads?q=      the request as it stands now, and
    PATCH /api/leads/<id>   its note, only while nobody there has changed what was written from here.

Settings (the panel's .env): ORIENT_URL (http://127.0.0.1:8300), ORIENT_LOGIN, ORIENT_PASSWORD. Without them nothing
here is on: the search says so and the seller names no car and no price. Whatever fails here is logged and swallowed:
an answer to a customer never waits for, or breaks on, the other system.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from difflib import SequenceMatcher
from typing import Any, Dict, List, Mapping, Optional

from django.conf import settings

logger = logging.getLogger(__name__)

TIMEOUT = 6
SNAPSHOT_FOR = 15 * 60                 # a snapshot of the fleet older than this is not trusted
CATALOG_FOR = 60                       # seconds the price list is remembered: a search does not ask for it every time
SHOWN = 8                              # models one search gives the seller
NEAR = 3                               # the nearest by price, when nothing fits
CLASSES = ("Ekonom", "Komfort", "Biznes", "Premium")
SOURCES = {"ig": "Instagram", "tga": "Telegram"}
# The source («Manba») of a request whose conversation began from an ad (Meta's referral on the contact), as the
# owner asked (2026-12-26): tags, so every request of the ads is found by #target. The centre takes any text there
# (40 characters); its own lead-form requests come as «Target» and are read as #target #lead (marketing/sales.py).
AD_SOURCE = "#target #instagram"
NOTE_MAX = 3900                        # a request's note there takes 4000

_lock = threading.Lock()
_session = {"token": "", "at": 0.0}
_catalog: Dict[str, Any] = {"at": 0.0, "cars": []}


class OrientError(Exception):
    pass


def _conf() -> Optional[Dict[str, str]]:
    url = str(getattr(settings, "ORIENT_URL", "") or "").rstrip("/")
    login, password = str(getattr(settings, "ORIENT_LOGIN", "") or ""), str(getattr(settings, "ORIENT_PASSWORD", "") or "")
    return {"url": url, "login": login, "password": password} if url.startswith("http") and login and password else None


def on() -> bool:
    return _conf() is not None


def _http(method: str, path: str, body: Any = None, token: str = "") -> Any:
    conf = _conf()
    if conf is None:
        raise OrientError("not connected")
    headers = {"Content-Type": "application/json", "X-OA": "1"}        # X-OA: that system's own guard on a change
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(conf["url"] + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:        # noqa: S310 — the company's own server
            raw, cookies = r.read(), r.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as exc:
        said = ""
        try:
            said = str(json.loads(exc.read() or b"{}").get("error") or "")[:200]
        except ValueError:
            pass
        raise OrientError(f"{exc.code} {said}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OrientError(type(exc).__name__) from None
    try:
        got = json.loads(raw or b"{}")
    except ValueError:
        raise OrientError("not JSON") from None
    if path == "/api/auth/login":
        found = next((m.group(1) for c in cookies for m in [re.match(r"oa_sid=([\w-]{20,})", c)] if m), "")
        return {"token": found, **(got if isinstance(got, dict) else {})}
    return got


def _signed_in(fresh: bool = False) -> str:
    """The session there: kept for an hour, asked for again when it is refused."""
    with _lock:
        if _session["token"] and not fresh and time.time() - _session["at"] < 3600:
            return _session["token"]
        conf = _conf() or {}
        got = _http("POST", "/api/auth/login", {"login": conf.get("login"), "password": conf.get("password"), "remember": True})
        if not got.get("token"):                     # a code sent to Telegram, say: an account for a person, not this one
            raise OrientError("sign-in did not give a session" + (" (a Telegram code is asked)" if got.get("need_code") else ""))
        _session.update(token=got["token"], at=time.time())
        return _session["token"]


def _call(method: str, path: str, body: Any = None) -> Any:
    try:
        return _http(method, path, body, _signed_in())
    except OrientError as exc:
        if not str(exc).startswith("401"):
            raise
    return _http(method, path, body, _signed_in(fresh=True))          # the session ended there: once more, signed in anew


# --------------------------------------------------------------------------------------------- the cars and their prices

CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
       "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
       "х": "h", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
       "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h"}
# what people call a make or a model, as the fleet writes it (the left side already in plain Latin, see _plain)
ALIASES = {"mers": "mercedes", "mersedes": "mercedes", "merc": "mercedes", "merin": "mercedes", "benz": "mercedes",
           "bmv": "bmw", "bmve": "bmw", "beemve": "bmw", "shevrole": "chevrolet", "shevrolet": "chevrolet", "chevy": "chevrolet",
           "gelik": "g700", "gelendvagen": "g700", "gelandewagen": "g700", "gwagon": "g700", "kruzer": "cruiser",
           "kruzak": "cruiser", "lamba": "lamborghini", "porshe": "porsche", "porsh": "porsche",
           "ekvinoks": "equinox", "ekvinox": "equinox", "treker": "tracker", "trekker": "tracker", "kobolt": "cobalt",
           "onyx": "onix", "oniks": "onix", "lacheti": "lacetti", "lachetti": "lacetti", "jentra": "gentra",
           "leksus": "lexus", "kiya": "kia", "tayota": "toyota", "toyta": "toyota", "ziker": "zeekr", "zikr": "zeekr",
           "lisyan": "lixiang", "lisyang": "lixiang", "lishyan": "lixiang", "lisian": "lixiang", "li": "lixiang",
           "rendj": "range", "reynj": "range", "karnival": "carnival",
           "bid": "byd", "biyd": "byd", "hongchi": "hongqi", "xongchi": "hongqi", "elektro": "", "elektr": "",
           "mashina": "", "moshina": "", "avto": "", "avtomobil": "", "kerak": "", "bormi": "", "bor": "", "narxi": "",
           "qancha": "", "ijara": "", "ijaraga": ""}
# a model as people say it → as the fleet's card has it (both in plain letters, see _plain)
PHRASES = {"amg gts": "mercedes gts", "amg gt s": "mercedes gts", "gt s": "gts", "gt 43": "gt43", "amg 43": "amg gt",
           "li auto": "lihiang", "li avto": "lihiang", "g klass": "g700", "g class": "g700", "g vagen": "g700",
           "land kruzer": "land cruiser", "lend kruzer": "land cruiser", "s klass 500": "s500"}
CLASS_WORDS = {"ekon": "Ekonom", "arzo": "Ekonom", "oddi": "Ekonom", "komf": "Komfort", "comf": "Komfort",
               "bizn": "Biznes", "busi": "Biznes", "prem": "Premium", "lyuk": "Premium",
               "luks": "Premium", "lux": "Premium", "vip": "Premium", "elit": "Premium"}
# a name mistyped on the car's card there, as it is shown to a customer (the card itself is theirs to correct)
SPELLED = {"lomborghini urus": "Lamborghini Urus"}
JUNK = re.compile(r"noma ?lum|unknown|^test\b|sinov")     # a card nobody named: not a car to offer
CLOSE = 0.8                            # how alike a mistyped word and a word of a car's name must be


def _plain(text: Any) -> str:
    """Words as they are compared: lower case, Cyrillic as Latin, x as h (the Uzbek «x» and the Russian «х» are one
    sound: «taxo», «тахо», «tahoe»), nothing but letters, digits and spaces."""
    out = "".join(CYR.get(ch, ch) for ch in str(text or "").casefold())
    out = out.replace("ks", "x").replace("x", "h").replace("ph", "f").replace("dj", "j")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", out).split())


ALIASES = {_plain(k): _plain(v) for k, v in ALIASES.items()}


def _same_car(a: str, b: str) -> bool:
    """Two spellings of one model («Lamborghini Urus», «LOMBORGHINI URUS»): as long, the same digits, at most two
    letters apart. «Malibu» and «Malibu 2», «Malibu» and «Malibu XL» are different cars."""
    if len(a) != len(b) or re.sub(r"\D", "", a) != re.sub(r"\D", "", b):
        return False
    return sum(1 for x, y in zip(a, b) if x != y) <= 2


def _models(cars: List[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The catalog (a row per model and colour) as a row per model: the colours together, the lowest price, two
    spellings of one model as one."""
    out: Dict[str, Dict[str, Any]] = {}
    for c in cars:
        name = " ".join(f"{c.get('make') or ''} {c.get('model') or ''}".split())
        rate = c.get("daily_rate")
        if not name or not isinstance(rate, (int, float)) or rate <= 0 or JUNK.search(_plain(name)):
            continue
        name = SPELLED.get(name.casefold(), name)
        if name.isupper():                                 # «CHEVROLET LACETTI» as people write it; BMW, BYD, GLS stay
            name = " ".join(w.capitalize() if len(w) > 3 and w.isalpha() else w for w in name.split())
        key = _plain(name).replace(" ", "")
        key = next((k for k in out if k == key or (_same_car(k, key) and out[k]["kunlik_narx"] == int(rate))), key)
        m = out.setdefault(key, {"nom": name, "klass": c.get("class") or "", "kunlik_narx": int(rate),
                                 "garov": None, "ranglar": [], "yil": "", "orindiq": None,
                                 "uzatma": c.get("transmission") or "", "yoqilgi": c.get("fuel") or "",
                                 "kunlik_km": c.get("km_limit"), "ortiqcha_km_narxi": None,
                                 "eng_kam_kun": c.get("min_days")})
        if m["nom"].isupper() and not name.isupper():           # the spelling a person typed with care is the one shown
            m["nom"] = name
        m["klass"] = m["klass"] or c.get("class") or ""
        m["kunlik_narx"] = min(m["kunlik_narx"], int(rate))
        if isinstance(c.get("deposit"), (int, float)) and c["deposit"] > 0:
            m["garov"] = int(c["deposit"]) if m["garov"] is None else min(m["garov"], int(c["deposit"]))
        colour = str(c.get("color") or "").strip().capitalize()            # «QORA», «qora», «Qora»: one colour
        if colour and colour not in m["ranglar"]:
            m["ranglar"].append(colour)
        seats = c.get("seats")
        if isinstance(seats, int) and 2 <= seats <= 9:                     # «55» on a card is a slip of the hand
            m["orindiq"] = max(seats, m["orindiq"] or 0)
        over = c.get("extra_km_price")                     # a kilometre over the daily limit, as the car's card has it
        if isinstance(over, (int, float)) and over > 0:
            m["ortiqcha_km_narxi"] = int(over) if m["ortiqcha_km_narxi"] is None else min(m["ortiqcha_km_narxi"], int(over))
        years = [y for y in (c.get("year_from"), c.get("year_to"), c.get("year")) if isinstance(y, int)]
        if years:
            was = [int(y) for y in re.findall(r"\d{4}", m["yil"])]
            lo, hi = min(years + was), max(years + was)
            m["yil"] = str(lo) if lo == hi else f"{lo}-{hi}"
    return sorted(out.values(), key=lambda m: (m["kunlik_narx"], m["nom"]))


def _from_file() -> Optional[List[Mapping[str, Any]]]:
    """The fleet as the snapshot keeps it (deploy/fleet-snapshot.py: the operations centre's database, only read, every
    minute): the rows of its cars in work. None when there is no snapshot or it is older than SNAPSHOT_FOR."""
    path = str(getattr(settings, "ORIENT_CATALOG_FILE", "") or "")
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            kept = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(kept, dict) or time.time() - float(kept.get("at") or 0) > SNAPSHOT_FOR:
        return None
    return kept.get("cars") if isinstance(kept.get("cars"), list) else None


def catalog() -> List[Dict[str, Any]]:
    """The working fleet by model — never an archived car, never one that is not in work: from the snapshot of the
    operations centre's database, else from its own catalog for a customer's login. Remembered for a minute."""
    if time.time() - _catalog["at"] < CATALOG_FOR and _catalog["cars"]:
        return _catalog["cars"]
    rows = _from_file()
    if rows is None:
        if _conf() is None:
            raise OrientError("no snapshot and no account")
        got = _call("GET", "/api/catalog")
        rows = got.get("cars") or [] if isinstance(got, dict) else []
    cars = _models(rows)
    _catalog.update(at=time.time(), cars=cars)
    return cars


def _sum(value: Any) -> Optional[int]:
    """A price as the model may write it: 500000, "500 000", "1.200.000", "500 ming", "1.2 mln", "1,5 млн", "3 million";
    a bare "500" or "1200" is thousands of so'm, as people say a daily price."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = "".join(CYR.get(ch, ch) for ch in str(value).casefold()).replace(",", ".").replace("\u00a0", " ")
        text = re.sub(r"so['‘’`]?m|sum|uzs", "", re.sub(r"(?<=\d)\s+(?=\d)", "", text)).strip(" .")
        found = re.fullmatch(r"(\d+(?:\.\d+)*)\s*(ming|mln|million|milion|m|k|tis\w*)?", text)
        if not found:
            return None
        digits, unit = found.group(1), found.group(2) or ""
        try:
            number = float(digits) if unit else float(digits.replace(".", ""))
        except ValueError:
            return None
        number *= 1e6 if unit in ("mln", "million", "milion", "m") else 1e3 if unit else 1
    if 0 < number < 100_000:               # «500», «1200»: thousands of so'm
        number *= 1_000
    return int(number) if number > 0 else None


def _class(value: Any) -> str:
    """The class a word names («ekonom», «эконом», «arzonroq», «biznes klass», «lyuks», «VIP»), or ""."""
    for word in _plain(value).split():
        if word[:4] in CLASS_WORDS or word[:3] in CLASS_WORDS:
            return CLASS_WORDS.get(word[:4]) or CLASS_WORDS[word[:3]]
    return ""


COLOURS = {"oq": "oq", "bel": "oq", "white": "oq", "qor": "qora", "cher": "qora", "black": "qora", "kul": "kulrang",
           "ser": "kulrang", "grey": "kulrang", "gray": "kulrang", "kum": "kumush", "silver": "kumush", "yash": "yashil",
           "zel": "yashil", "green": "yashil", "sal": "salatoviy", "qiz": "qizil", "kras": "qizil", "red": "qizil",
           "ko k": "ko k", "sin": "ko k", "blue": "ko k", "sar": "sariq", "jel": "sariq", "yellow": "sariq"}
FUELS = {"elek": "elektr", "elec": "elektr", "tok": "elektr", "gibr": "gibrid", "hybr": "gibrid", "gybr": "gibrid",
         "benz": "benzin", "petr": "benzin", "gas": "benzin", "diz": "dizel", "dies": "dizel", "soly": "dizel"}


def _named(value: Any, table: Mapping[str, str]) -> str:
    """A colour or a fuel as the fleet writes it («белый», «white», «oq» → oq; «электро», «tok» → elektr), or ""."""
    said = _plain(value)
    return next((v for k, v in table.items() if said.startswith(k) or f" {k}" in f" {said}"), "")


def _wanted(text: Any) -> List[str]:
    """The words of a name looked for: plain, without the words of a question («bormi», «narxi»), a nickname as the
    fleet writes it."""
    out = []
    plain = f" {_plain(text)} "
    for said, meant in PHRASES.items():                  # a name people say in other words than the fleet writes it
        plain = plain.replace(f" {said} ", f" {meant} ")
    plain = re.sub(r"\b([a-z]) (\d{1,4})\b", r"\1\2", plain.strip())        # «e 200», «s 500», «x 7»: one word
    for w in plain.split():
        w = ALIASES.get(w, w)
        if w and (len(w) > 1 or w.isdigit()) and w not in out:
            out.append(w)
    return out


def _has(word: str, name: str) -> bool:
    """Whether a car's name has this word: as it is, as part of the name, or mistyped («jentra», «malibuu»,
    «lamborgini», «кобальт»). A word with a digit in it («l9», «s500», «911») must be there exactly: an «L7» is not
    an «L9»."""
    joined, parts = name.replace(" ", ""), name.split()
    if word in joined:
        return not word.isdigit() or any(p == word or re.fullmatch(rf"[a-z]*{word}[a-z]*", p) for p in parts)
    if any(ch.isdigit() for ch in word) or len(word) < 4:
        return False
    def alike(p: str) -> bool:
        if SequenceMatcher(None, word, p).ratio() >= CLOSE:
            return True                                    # two letters swapped («malubi»): the same letters, two places off
        return len(p) == len(word) and sorted(p) == sorted(word) and sum(1 for x, y in zip(p, word) if x != y) <= 2

    return any(alike(p) for p in parts if len(p) >= 3 and not p.isdigit())


def _series(letter: str, name: str) -> bool:
    """Whether a car is of Mercedes' «S klass», «E klass», «V klass»…: the letter and its number in a Mercedes' name."""
    return "mercedes" in name and bool(re.search(rf"\b{letter} ?\d{{2,3}}\b", name))


def search(args: Mapping[str, Any]) -> Dict[str, Any]:
    """The seller's car search: {"klass", "nom", "narx_dan", "narx_gacha"} — any of them, all of those given must hold.
    {"holat": "TOPILDI" | "TOPILMADI" | "XATO", "soni", "mashinalar": [...], "yaqinlari": [...], "izoh"}: the cars in
    work now with their daily price and deposit in so'm; when nothing fits, the nearest by price."""
    try:
        cars = catalog()
    except OrientError as exc:
        logger.warning("Avtomobillar ro'yxati olinmadi: %s", exc)
        return {"holat": "XATO", "izoh": "Avtomobillar ro'yxati hozir ochilmadi. Model ham, narx ham aytma: menejer aytishini ayt."}
    klass, low, high = _class(args.get("klass")), _sum(args.get("narx_dan")), _sum(args.get("narx_gacha"))
    colour, fuel = _named(args.get("rang"), COLOURS), _named(args.get("yoqilgi"), FUELS)
    seats = args.get("orindiq") if isinstance(args.get("orindiq"), int) and 2 <= args.get("orindiq") <= 9 else None
    words = _wanted(args.get("nom"))
    if not klass:                                        # «biznes klass mashina» typed as the name
        klass = _class(args.get("nom"))
        words = [w for w in words if not _class(w)] if klass else words
    words = [w for w in words if w not in ("klass", "class", "klas")]
    letter = re.search(r"\b([a-z]) ?(?:klass|class|klas)\b", _plain(args.get("nom")))     # «s klass», «е класс»
    series = letter.group(1) if letter else ""
    if low and high and low > high:
        low, high = high, low
    plain = {id(m): _plain(m["nom"]) for m in cars}

    def fits(m: Mapping[str, Any], priced: bool = True, named: bool = True) -> bool:
        if named and series and not _series(series, plain[id(m)]):
            return False                                   # an «S klass» is an S500, not every Mercedes
        if colour and colour not in [_plain(x) for x in m["ranglar"]]:
            return False
        if fuel and not _plain(m["yoqilgi"]).startswith(fuel[:4]):
            return False
        if seats and not (m["orindiq"] and m["orindiq"] >= seats):         # a car whose seats nobody wrote is not promised
            return False
        return ((not klass or m["klass"] == klass) and (not named or all(_has(w, plain[id(m)]) for w in words))
                and (not priced or ((not low or m["kunlik_narx"] >= low) and (not high or m["kunlik_narx"] <= high))))

    found = [m for m in cars if fits(m)]
    if high and not low:                                 # «3 mln so'mga nima bor»: what that sum buys, the dearest first
        found.sort(key=lambda m: (-m["kunlik_narx"], m["nom"]))
    asked = {k: v for k, v in (("rang", colour), ("yoqilgi", fuel), ("orindiq", seats), ("klass", klass), ("nom", " ".join(words + ([f"{series} klass"] if series else []))), ("narx_dan", low), ("narx_gacha", high)) if v}
    if found:
        return {"holat": "TOPILDI", "soni": len(found), "mashinalar": found[:SHOWN], "sorov": asked,
                "izoh": ("Narxlar bir kunga, so'mda; garov (mijozga «zalog» deb aytiladi) alohida. Faqat shu ro'yxatdagini ayt. Bo'sh-bo'shmasligini "
                         "menejer tasdiqlaydi: «bo'sh» dema."
                         + (f" Jami {len(found)} ta model, bu yerda {'shu summaga eng yaqin' if high and not low else 'eng arzon'} {SHOWN} tasi: mijoz aniqroq aytsa, qayta qidir."
                            if len(found) > SHOWN else ""))}
    near: List[Dict[str, Any]] = []
    why = "Shu shartga mos mashina yo'q."
    named = [m for m in cars if fits(m, priced=False) or (all(_has(w, plain[id(m)]) for w in words)
                                                           and (not series or _series(series, plain[id(m)])))] \
        if (words or series) else []
    if named:                                            # the car is there, only in another class or at another price
        near = sorted(named, key=lambda m: m["kunlik_narx"])[:NEAR]
        why = "Bunday mashina bor, lekin aytilgan klass yoki narxda emas: haqiqiy klassi va narxi «yaqinlari» da, shuni ayt."
    elif len(words) > 1 and any(_has(w, plain[id(m)]) for m in cars for w in words):
        # not all the words are in one name («amg gts»): the cars with the most of them, for the customer to choose
        most = max(sum(_has(w, plain[id(m)]) for w in words) for m in cars)
        near = sorted((m for m in cars if sum(_has(w, plain[id(m)]) for w in words) == most), key=lambda m: m["kunlik_narx"])[:NEAR]
        why = ("Aynan shunday nomli mashina yo'q. Nomi eng yaqinlari «yaqinlari» da: qaysi biri kerakligini mijozdan "
               "so'ra, o'zing tanlab javob berma.")
    elif words or series:                                # no such car at all: the same class or price, without the name
        near = sorted((m for m in cars if fits(m, named=False)), key=lambda m: m["kunlik_narx"])[:NEAR] if (klass or low or high) else []
        why = ("Bunday nomli mashina bizda yo'q: «yo'q» de, o'ylab topma."
               + (" Shu klass yoki narxdagi boshqalari «yaqinlari» da: taklif qil." if near else " Qaysi klass yoki narx kerakligini so'ra."))
    elif low or high:                                    # the same class without the price: the nearest by price
        target = ((low or high or 0) + (high or low or 0)) // 2
        near = sorted((m for m in cars if fits(m, priced=False)), key=lambda m: abs(m["kunlik_narx"] - target))[:NEAR]
        why = "Shu narx oralig'ida mashina yo'q." + (" Narxi bo'yicha eng yaqinlari «yaqinlari» da: shularni taklif qil." if near else "")
    return {"holat": "TOPILMADI", "soni": 0, "mashinalar": [], "yaqinlari": near, "sorov": asked, "izoh": why}


# ----------------------------------------------------------------------------------------- the request in «Murojaatlar»

def _note(card: Mapping[str, Any], username: str, channel: str) -> str:
    rows = [("Avtomobil", card.get("avtomobil")), ("Ijara sanasi", card.get("ijara_sanasi")),
            ("Ijara muddati", card.get("ijara_muddati")), ("Byudjet", card.get("byudjet")),
            ("Olish joyi", card.get("olish_joyi")), ("Hujjatlar", card.get("hujjatlar")),
            ("Qulay vaqt", card.get("qulay_vaqt")),
            ("Shoshilinch", card.get("shoshilinch_sababi") if card.get("shoshilinch") else ""),
            (SOURCES.get(channel, "Suhbat"), f"@{username}" if username else "")]
    body = "\n".join(f"{k}: {v}" for k, v in rows if v)
    return (f"{body}\n\nXulosa: {card.get('xulosa') or '-'}\n(AI sotuvchi suhbatidan)")[:NOTE_MAX]


def _source(contact: Any, channel: str) -> str:
    """Where the request is from, as «Murojaatlar» names it: «#target #instagram» when the customer's conversation
    began from an ad, else the channel. Marketing's ROMI counts the rental of a request with #target in its source and
    leaves one of an «Instagram» request (the customer wrote by themselves) out (marketing/sales.py)."""
    return AD_SOURCE if str(getattr(contact, "source_ad_id", "") or "") else SOURCES.get(channel, "Suhbat")


def push(contact: Any, card: Mapping[str, Any], kept: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """The customer's request in the operations centre's «Murojaatlar»: made once, when the name and the phone are
    known; its note follows the card afterwards, but only while it still reads as it was written from here (someone
    there may have added to it). `kept`: what was kept of it last time ({"id", "note"}); what to keep now, or None when
    nothing was done or it failed (then it is tried again with the next answer)."""
    if not on() or not (card.get("telefon") and card.get("ism")) or card.get("lid_emas"):
        return None
    channel = str(getattr(contact, "channel", "") or "")
    note = _note(card, str(getattr(contact, "username", "") or ""), channel)
    klass = _class(card.get("avtomobil")) or _class(card.get("klass_soralgan"))
    if kept.get("left"):                                # someone there took the request over: it is theirs
        return dict(kept)
    try:
        if not kept.get("id"):
            made = _call("POST", "/api/leads", {"name": str(card["ism"])[:120], "phone": str(card["telefon"]).split(",")[0].strip(),
                                                "source": _source(contact, channel), "note": note,
                                                **({"car_class": klass} if klass else {})})
            logger.info("Murojaat operatsion markazga yozildi: #%s", made.get("id"))
            return {"id": made.get("id"), "note": note}
        if note == kept.get("note"):
            return dict(kept)
        phone = re.sub(r"\D", "", str(card["telefon"]).split(",")[0])[-9:]
        rows = _call("GET", f"/api/leads?q={phone}") if phone else []
        now = next((r for r in rows if isinstance(r, dict) and r.get("id") == kept["id"]), None) if isinstance(rows, list) else None
        if now is None or (now.get("note") or "") != (kept.get("note") or ""):
            return {"id": kept["id"], "note": kept.get("note"), "left": True}      # changed or gone there: theirs now
        _call("PATCH", f"/api/leads/{kept['id']}", {"note": note, **({"car_class": klass} if klass else {})})
        return {"id": kept["id"], "note": note}
    except OrientError as exc:
        logger.warning("Murojaat operatsion markazga yozilmadi: %s", exc)
        return None
