"""Language guard for answers written in Latin script (Uzbek). gpt-6-luna sometimes slips Cyrillic letters into a
Latin word ("gapирuvchi"), a lone Uzbek-Cyrillic word ("ёки") or a whole Mongolian/Russian phrase into an Uzbek
answer. fix() repairs it before the text reaches the user (transform_llm_output hook) or the database:

1. a word that mixes Latin and Cyrillic letters -> its Cyrillic letters transliterated to Uzbek Latin;
2. sentences still in Cyrillic: Uzbek written in Cyrillic -> transliterated by the official rules (no AI);
   Russian, Mongolian or other words -> rewritten by Gemini Flash-Lite, only those sentences (fallback: transliterated).

A Russian answer (mostly Cyrillic with Russian markers), code blocks, inline code and quoted Cyrillic runs of 3+ words (an original
quote) are left alone. Returns None when nothing changed. Never raises."""

import json
import re

CYR = re.compile(r"[Ѐ-ӿ᠀-᢯]")      # Cyrillic (incl. Uzbek/Kazakh/Mongolian letters), Mongolian script
LAT = re.compile(r"[A-Za-z]")
WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|[‘’ʻʼ'`-](?=[^\W\d_]))*")
CODE = re.compile(r"```[\s\S]*?```|`[^`\n]+`")
QUOTE = re.compile(r"«[^»\n]*»|“[^”\n]*”|\"[^\"\n]*\"")
SENTENCE = re.compile(r"[^\n.!?…]*[.!?…]+|[^\n.!?…]+")
MAX_CYR_SHARE = 0.3          # above this the text is a Cyrillic answer on purpose (Russian) — leave it
MAX_SENTENCES = 40

_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "ʼ", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o‘", "қ": "q", "ғ": "g‘", "ҳ": "h", "ү": "u", "ө": "o", "ә": "a", "ң": "ng", "і": "i", "ї": "i", "є": "e",
}


def _translit(word: str) -> str:
    """Cyrillic letters -> Uzbek Latin (the official Uzbek Cyrillic -> Latin rules; other letters pass through)."""
    out = []
    for i, ch in enumerate(word):
        low = ch.lower()
        if low not in _MAP:
            out.append(ch)
            continue
        prev = word[i - 1].lower() if i else ""
        rep = _MAP[low]
        if low == "е" and (not prev or prev in "аеёиоуўэюяъьaeiou"):
            rep = "ye"
        elif low == "ц" and not prev:
            rep = "s"
        if ch != low and rep:
            nxt = word[i + 1] if i + 1 < len(word) else ""
            rep = rep.upper() if (len(rep) > 1 and nxt.isupper()) else rep[:1].upper() + rep[1:]
        out.append(rep)
    return "".join(out)


UZ_CYR = re.compile(r"[ўқғҳЎҚҒҲ]")
UZ_WORDS = re.compile(r"(?i)(?<![^\W\d_])(ва|учун|билан|эмас|бўлса|ҳам|ёки|бу|шу|бир|кейин|орқали|бўйича|керак|мумкин|сифатида)(?![^\W\d_])")
RU_MARK = re.compile(r"[ыщ]|(?<![^\W\d_])(и|в|на|не|что|это|для|как|по|из|от|с|у|вы|мы|нас|вас)(?![^\W\d_])", re.I)


def _cyr_lang(text: str) -> str:
    """'uz' (Uzbek in Cyrillic), 'ru' (Russian) or 'other' (Mongolian, Kazakh...) for a Cyrillic fragment."""
    uz = 3 * len(UZ_CYR.findall(text)) + len(UZ_WORDS.findall(text))
    ru = len(RU_MARK.findall(text))
    if re.search(r"[үөәңҮӨӘҢ]", text) and not UZ_CYR.search(text):
        return "other"
    if uz > ru:
        return "uz"
    if ru > uz:
        return "ru"
    return "uz" if uz else "other"


def _mixed(word: str) -> bool:
    return bool(CYR.search(word) and LAT.search(word))


def _protected_spans(text: str) -> list:
    """Code and quoted Cyrillic runs of 3+ words — kept exactly as they are."""
    spans = [m.span() for m in CODE.finditer(text)]
    for m in QUOTE.finditer(text):
        if sum(1 for w in WORD.findall(m.group()) if CYR.search(w)) >= 3:
            spans.append(m.span())
    return spans


def _inside(pos: int, spans: list) -> bool:
    return any(a <= pos < b for a, b in spans)


def _gemini_rewrite(sentences: list) -> list:
    from . import gemini
    prompt = (
        "Each item is one sentence or line from a marketing text written in Uzbek, Latin script. Some words "
        "slipped into Cyrillic, Russian or Mongolian. Rewrite each item fully in natural Uzbek, Latin script "
        "(apostrophes o‘ g‘), keeping the meaning, numbers, names, emoji, markdown symbols (* # | - `) and "
        "spacing exactly; change nothing else. Return the items in the same order.\n\n"
        + json.dumps(sentences, ensure_ascii=False))
    text, _ = gemini.generate([{"text": prompt}], resolution=None, kind="text", retries=1, timeout=40,
                              schema={"type": "ARRAY", "items": {"type": "STRING"}})
    fixed = json.loads(text)
    if not isinstance(fixed, list) or len(fixed) != len(sentences):
        raise ValueError("Gemini returned a different number of items")
    return [str(f) for f in fixed]


def fix(text) -> "str | None":
    try:
        return _fix(text)
    except Exception:
        return None


def _fix(text):
    if not isinstance(text, str) or not CYR.search(text):
        return None
    protected = _protected_spans(text)
    free = "".join(ch for i, ch in enumerate(text) if not _inside(i, protected))
    cyr, lat = len(CYR.findall(free)), len(LAT.findall(free))
    if not cyr:
        return None
    if cyr / (cyr + lat) > MAX_CYR_SHARE and _cyr_lang(free) == "ru":
        return None                                   # a Russian answer on purpose

    # 1. words mixing Latin and Cyrillic letters: transliterate the Cyrillic letters
    out, last = [], 0
    for m in WORD.finditer(text):
        if _mixed(m.group()) and not _inside(m.start(), protected):
            out += [text[last:m.start()], _translit(m.group())]
            last = m.end()
    step1 = "".join(out) + text[last:]
    protected = _protected_spans(step1)

    # 2. sentences that still hold Cyrillic: Gemini rewrites them; fallback — transliterate the Cyrillic words.
    #    A sentence that contains a protected quote is never sent to Gemini (it could translate the quote).
    def cyr_outside(a, b):
        return any(CYR.match(step1[k]) and not _inside(k, protected) for k in range(a, b))

    def overlaps(a, b):
        return any(x < b and a < y for x, y in protected)

    targets = [m for m in SENTENCE.finditer(step1) if cyr_outside(*m.span())][:MAX_SENTENCES]
    if not targets:
        return step1 if step1 != text else None
    rewritten = {}
    for m in targets:                                 # Uzbek written in Cyrillic: exact rule, no Gemini
        if not overlaps(*m.span()) and _cyr_lang(m.group()) == "uz":
            base = m.start()
            rewritten[m.start()] = WORD.sub(lambda w: _translit(w.group())
                                            if CYR.search(w.group()) and not _inside(base + w.start(), protected)
                                            else w.group(), m.group().strip())
    to_gemini = [m for m in targets if not overlaps(*m.span()) and m.start() not in rewritten]
    if to_gemini:
        try:
            for m, new in zip(to_gemini, _gemini_rewrite([m.group().strip() for m in to_gemini])):
                if not CYR.search(new):
                    rewritten[m.start()] = new
        except Exception:
            pass
    out, last = [], 0
    for m in targets:
        original = m.group()
        lead = original[:len(original) - len(original.lstrip())]
        trail = original[len(original.rstrip()):]
        if m.start() in rewritten:
            new = lead + rewritten[m.start()] + trail
        else:
            base = m.start()
            new = WORD.sub(lambda w: _translit(w.group())
                           if CYR.search(w.group()) and not _inside(base + w.start(), protected) else w.group(),
                           original)
        out += [step1[last:m.start()], new]
        last = m.end()
    result = "".join(out) + step1[last:]
    return result if result != text else None


def fix_args(value):
    """Recursively fix every string inside tool arguments (dicts / lists) — used before saving to the database."""
    if isinstance(value, str):
        return fix(value) or value
    if isinstance(value, list):
        return [fix_args(v) for v in value]
    if isinstance(value, dict):
        return {k: fix_args(v) for k, v in value.items()}
    return value


def transform_llm_output(response_text: str = "", **kwargs):
    """Hermes hook: return the repaired final answer, or None to leave it unchanged."""
    from . import uz_ui
    uz_ui.expandable_quotes()      # the Telegram adapter may load after register(): patch it before the answer goes out
    return fix(response_text)
