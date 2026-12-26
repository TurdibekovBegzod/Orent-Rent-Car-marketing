"""Calls the support processes share: the firm's panel, Hermes' `support` profile, voice to text."""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import store

DATA = Path(os.environ.get("SUPPORT_DIR", "/opt/data/support"))
INBOX = DATA / "inbox"
API = os.environ.get("HERMES_API", "http://127.0.0.1:8642").rstrip("/")
PROFILE = os.environ.get("SUPPORT_PROFILE", "support")
KEYS = {"tg": "tg-firm", "ig": "ig-firm"}   # a conversation's key: <KEY>-<person>; the plugin's tools act by it
ANSWER_TIMEOUT = 240
MAX_PHOTO = 8 * 1024 * 1024

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s support: %(message)s")
log = logging.getLogger("support")


def env(key: str, file: str = "/opt/data/.env") -> str:
    """The value from the environment, else from a Hermes .env file (keys live there, not in compose): the team's
    data/.env by default; the API key is the support profile's own (Hermes checks /p/<profile>/ calls against it)."""
    value = os.environ.get(key, "")
    if value:
        return value
    try:
        for line in Path(file).read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip() == key:
                return v.strip().strip("'\"")
    except OSError:
        pass
    return ""


def _post_json(url: str, body: dict, headers: dict, timeout: float) -> tuple:
    """(the JSON answer, its headers)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310 — Hermes on localhost
        return json.loads(r.read() or b"{}"), dict(r.headers)


def panel(method: str, path: str, body: dict = None, params: dict = None, timeout: float = 15):
    """One call to the firm's panel (/api/hermes/tga/...): its JSON answer, or None when it did not answer."""
    url, key = env("PANEL_URL").rstrip("/"), env("PANEL_KEY")
    if not (url and key):
        return None
    full = f"{url}/api/hermes/tga/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(full, method=method, headers={"Authorization": f"Bearer {key}",
                                                               "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — the firm's own panel
            got = json.loads(r.read() or b"{}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        log.warning("panel did not answer %s (%s)", path, type(exc).__name__)
        return None
    return got if isinstance(got, dict) and got.get("ok") else None


DAYS = ("dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba")


NO_PROMISE = "«mutaxassis bog'lanadi», «aloqaga chiqadi», «ma'lumotlaringiz yetkazildi» dema"


def lead_line(lead: dict | None) -> str:
    """What happened to the lead before this answer, for the AI: only what the panel confirmed — and what is still
    needed to call the customer back. Their full name and phone are asked for until they are given (the owner,
    2026-12-24: without them nobody can call, and no deal is made): the phone once the matter is known, the name from
    the start. A panel from before that says less: then nothing is asked for here."""
    lead = lead or {"told": "failed"}
    phone = bool(lead.get("phone"))
    named = lead["name"] if "name" in lead else True                 # an older panel: the name is not this line's
    handed = lead["ready"] if "ready" in lead else True              # … and "sent" was all it said
    at = lead.get("told_at") or "hozir"
    if str(lead.get("told")) == "sent" and handed:
        told = (f"lid_yuborish va operatorga_otkazish BAJARILDI: mijoz ma'lumoti menejerlarga yetkazilgan ({at}). "
                "Menejer uni o'qigan-o'qimagani noma'lum.")
    elif str(lead.get("told")) == "sent":
        told = (f"menejerlar bu suhbatdan xabardor qilingan ({at}), lekin lid hali TO'LIQ EMAS va CRM'ga yozilmagan: "
                "bog'lanish uchun ma'lumot yetishmaydi.")
    elif str(lead.get("told")) == "none":
        told = "menejerga hali xabar yuborilmagan."
    else:
        told = "lid_yuborish XATO qaytardi: menejerga xabar YUBORILMADI."
    out = f"[Tizim: {told}]"
    if str(lead.get("memory") or "").strip():      # the notes kept of the earlier part of this conversation
        out = (f"[Suhbat eslatmasi — shu mijoz bilan oldingi suhbatdan saqlangan tafsilotlar. Bular aytilgan va "
               f"kelishilgan narsalar: qayta so'rama, zid gapirma.]\n{str(lead['memory']).strip()}\n[Eslatma tugadi.]\n" + out)
    # A name and a phone make a lead (the owner, 2026-12-25): both are asked for once the customer has said what they
    # want — a car, a class, a date —, never as the first words and not in every answer.
    want = []
    if lead.get("lead") is not False and lead.get("matter"):
        if not named:
            want.append("ismi (o'zi yozgani; profildagi nom hisobga olinmaydi)")
        if not phone:
            want.append("telefon raqami")
    if want:
        again = max(int(lead.get("asked") or 0), int(lead.get("asked_name") or 0)) >= 2
        short = " va ".join(w.split(" (")[0] for w in want)
        out += (f"\n[Tizim: mijozning {' va '.join(want)} yo'q: ularsiz menejer bog'lana olmaydi va murojaat yozilmaydi. "
                + ("Avval ham so'ralgan: bu javobda so'rama; mijoz sana aytsa, bron qilmoqchi bo'lsa yoki narxga rozi bo'lsa, "
                   "bitta qisqa jumlada qayta so'ra." if again else
                   f"Tartib: avval mashina, keyin mijozning yoshi va haydovchilik staji, u tanlagan mashinaga mos "
                   f"kelishi (yoki haydovchi bilan olishi). Shu aniq bo'lmaguncha {short}ni SO'RAMA. Mos kelgani aniq "
                   f"bo'lgach, bitta qisqa jumlada so'ra: bog'lanish uchun {short}ni yozib qoldirsin.")
                + (f" Olmaguningcha {NO_PROMISE}." if not phone else "") + "]")
    elif not phone and "matter" in lead and lead.get("lead") is not False:
        out += f"\n[Tizim: mijozning telefon raqami hali yo'q: uni olmaguningcha {NO_PROMISE}.]"
    if phone:
        out += "\n[Tizim: mijoz telefon raqamini bergan, qayta so'rama.]"
    elif "matter" not in lead and int(lead.get("asked") or 0) >= 2:
        out += f"\n[Tizim: telefon raqami {lead['asked']} marta so'ralgan, bu javobda so'rama.]"
    if int(lead.get("given") or 0) >= 1:
        out += f"\n[Tizim: firma raqami {lead['given']} marta yozilgan. Mijoz so'ramasa, qayta yozma.]"
    return out


WROTE = {"customer": "Mijoz", "staff": "Firma xodimi", "seller": "Sen (virtual yordamchi)"}
MISSED_HEAD = ("[Tizim: quyida shu suhbatning sen ko'rmagan yoki eslamaydigan oldingi qismi: mijoz bilan firma xodimi "
               "o'zi yozishgan bo'lishi mumkin. Avval shuni o'qib, suhbat nima haqida ketayotganini tushun va uni shu "
               "joyidan davom ettir. Mijoz bilan allaqachon gaplashilgan bo'lsa: qayta salomlashma, o'zingni qayta "
               "tanishtirma, mijoz aytgan yoki xodim so'ragan narsani qayta so'rama, xodim aytganiga zid gapirma, "
               "xodim va'da qilgan ishni bajarilgan dema.]")
MISSED_FOOT = "[Tizim: ko'rmagan qisming tugadi. Quyida mijozning hali javob berilmagan xabarlari: shularga javob yoz.]"
HELD = ("[Tizim: mijoz yozishda davom etgani uchun oldingi javobing YUBORILMADI, mijoz uni ko'rmadi. Quyida uning "
        "keyingi xabarlari. Endi hammasiga BITTA javob yoz: yuborilmagan javobingdagi kerakli gapni (salomlashuv, "
        "savol) shu javobga qo'sh, lekin hech narsani ikki marta yozma.]")


def missed_part(rows) -> dict | None:
    """What was written in the conversation without the AI (the panel's seller.missed), as one text part for the model
    to read before the person's new messages; None when there is nothing."""
    lines = [f"[{r.get('at') or ''}] {WROTE.get(str(r.get('who')), 'Mijoz')}: {str(r.get('text') or '').strip()}"
             for r in rows or [] if isinstance(r, dict) and str(r.get("text") or "").strip()]
    return {"type": "text", "text": "\n".join([MISSED_HEAD, *lines, MISSED_FOOT])} if lines else None


def fresh(channel: str, who: int) -> bool:
    """Whether the conversation's Hermes transcript is new: the AI remembers nothing of this person."""
    return not store.session(f"{KEYS[channel]}-{who}")


def system_message(guide: str, lead: dict | None = None) -> str:
    """The firm's guide word for word, the time now (its working hours need it) and what happened to the lead."""
    now = datetime.now(ZoneInfo("Asia/Tashkent"))
    return f"{guide}\n\n[Tizim: hozir {DAYS[now.weekday()]}, {now:%Y-%m-%d %H:%M}, Toshkent vaqti]\n{lead_line(lead)}".strip()


REMEMBER = ("[Tizim: bu xabar mijozdan emas, javobing mijozga YUBORILMAYDI. Hech qanday funksiya chaqirma. Shu mijoz "
            "bilan suhbatning ESLATMASINI yangilab yoz.{old}\nYuqoridagi suhbatdan faqat keyin kerak bo'ladigan aniq "
            "tafsilotlarni qoldir: ismi va telefoni; qaysi mashinalarni so'ragani va qaysi birini tanlagani; sana va "
            "muddat; byudjet; olish joyi; haydovchi bilanmi yoki o'zi; yoshi, staji, hujjatlari haqida aytgani; unga "
            "aytilgan narxlar va va'dalar; e'tirozlari; nimaga kelishilgani; javobsiz qolgan savoli; qaysi tilda va "
            "qanday ohangda yozishi. Yangi ma'lumot eskisini almashtiradi (mashina yoki sana o'zgargan bo'lsa — faqat "
            "yangisi), eskirmagan eski tafsilot qoladi, hech narsa takrorlanmaydi. Salomlashuv, mayda gap va o'z "
            "mulohazangni yozma. Ko'pi bilan 12 qator, har biri «Mavzu: tafsilot». Faqat eslatmaning o'zini yoz.]")


def remember(channel: str, who: int, guide: str, lead: dict | None, ident: dict) -> bool:
    """The conversation's notes rewritten by the AI from its transcript (every ROUND messages: the panel says when —
    `memory_due`), kept on the panel, and the transcript begun anew: the next answer is written from the notes and the
    last messages, not from a transcript that only grows. True: kept."""
    old = str((lead or {}).get("memory") or "").strip()
    asked = REMEMBER.format(old=f"\nAvvalgi eslatma:\n{old}\n" if old else " Avvalgi eslatma yo'q.")
    notes = ask_hermes(channel, who, [{"type": "text", "text": asked}], guide, {**(lead or {}), "memory": ""})
    notes = "\n".join(line.strip() for line in notes.splitlines() if line.strip())[:3000]
    if len(notes) < 20:
        return False
    if not panel("POST", "memory", {**ident, "text": notes}, None, 30):
        return False
    store.drop_session(f"{KEYS[channel]}-{who}")
    log.info("%s %s: notes rewritten (%d chars), a clean transcript next", channel, who, len(notes))
    return True


def ask_hermes(channel: str, who: int, content, guide: str = "", lead: dict | None = None) -> str:
    """One turn of the person's conversation with the support profile; the answer text ('' when none)."""
    key = env("SUPPORT_API_KEY") or env("API_SERVER_KEY", f"/opt/data/profiles/{PROFILE}/.env")
    conversation = f"{KEYS[channel]}-{who}"
    headers = {"Authorization": f"Bearer {key}", "X-Hermes-Session-Key": conversation}
    # always our own id: without one Hermes makes it from the first words, so two people who open alike share a chat
    session = store.session(conversation) or f"{conversation}-{uuid.uuid4().hex}"
    headers["X-Hermes-Session-Id"] = session
    got, answer_headers = _post_json(f"{API}/p/{PROFILE}/v1/chat/completions",
                                     {"model": "hermes", "messages": [{"role": "system", "content": system_message(guide, lead)},
                                                                      {"role": "user", "content": content}],
                                      "stream": False}, headers, ANSWER_TIMEOUT)
    store.keep_session(conversation, answer_headers.get("X-Hermes-Session-Id") or session)
    try:
        return str(got["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError):
        log.warning("Hermes gave no answer: %s", str(got)[:300])
        return ""


def clean(heard: str) -> str:
    """A transcript without the speech model's sound marks — "[musiqa]", "(kulgi)", "[voz kechish]": they are not the
    customer's words, and the model that answers takes them for words."""
    import re

    text = re.sub(r"\[[^\[\]\n]{1,40}\]|\((?:[^()\n]{1,30})\)", " ", heard)
    return " ".join(text.split())


def transcribe(path: Path) -> str:
    """A voice message as text, through the OpenAI-style STT the team uses ('' when it is not set up or fails)."""
    base, key = env("STT_OPENAI_BASE_URL").rstrip("/"), env("VOICE_TOOLS_OPENAI_KEY")
    if not (base and key):
        return ""
    boundary = "----support" + os.urandom(8).hex()
    model = env("STT_OPENAI_MODEL") or "gpt-4o-transcribe"
    prompt = "O‘zbek tilida, lotin yozuvida yoki rus tilida."
    parts = []
    for name, value in (("model", model), ("prompt", prompt)):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"{base}/audio/transcriptions", data=b"".join(parts), method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:      # noqa: S310
            return clean(str(json.loads(r.read() or b"{}").get("text") or ""))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        log.warning("voice not transcribed: %s", type(exc).__name__)
        return ""


# ------------------------------------------------------------------ a video the customer sent

MAX_VIDEO = 60 * 1024 * 1024
FRAMES = 4                        # pictures taken across the video
SPEECH = 90                       # seconds of its sound turned into text


def _run(args: list, timeout: int = 60) -> bytes:
    """A program's output (ffmpeg, ffprobe); b"" when it is not installed, fails or takes too long."""
    import subprocess

    try:
        done = subprocess.run(args, capture_output=True, timeout=timeout, check=False)      # noqa: S603
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("%s did not run: %s", args[0], type(exc).__name__)
        return b""
    return done.stdout if done.returncode == 0 else b""


def watch(path: Path, what: str = "video") -> list:
    """A video as the model can take it: a line saying what came, FRAMES pictures taken evenly across it, and what is
    said in it as text (when someone speaks). []: it could not be opened — the caller says only that it arrived."""
    import base64

    try:
        length = float(_run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                             str(path)]).decode().strip() or 0)
    except ValueError:
        length = 0.0
    shots = []
    for n in range(FRAMES):
        at = length * (n + 0.5) / FRAMES if length > 0 else 0
        shot = _run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1",
                     "-vf", "scale='min(768,iw)':-2", "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "-"])
        if shot and len(shot) <= MAX_PHOTO:
            shots.append(shot)
        if length <= 0:
            break
    if not shots:
        return []
    sound = path.with_suffix(".speech.m4a")
    heard = ""
    try:
        _run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-t", str(SPEECH),
              str(sound)], timeout=90)
        if sound.exists() and sound.stat().st_size > 2000:
            heard = transcribe(sound)
    finally:
        sound.unlink(missing_ok=True)
    parts = [{"type": "text", "text": f"[Mijoz {what} yubordi ({int(length)} soniya). Undan {len(shots)} ta kadr:]"}]
    parts += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(s).decode()}}
              for s in shots]
    if heard:
        # the speech-to-text also "hears" words in music or noise: the frames are what is sure
        parts.append({"type": "text", "text": f"[Videoda aytilgan gap (musiqa yoki shovqin bo'lsa xato chiqadi)] {heard[:1500]}"})
    return parts
