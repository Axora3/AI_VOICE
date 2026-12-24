"""Did the translation keep the numbers, negations, units and names? Machine drafts lose exactly these ("30 years" became "300 years").
This finds what is worth a second look. It cannot say that a translation is good, and character error of speech recognition says nothing about translation."""
from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, InvalidOperation

from mn_layer.numbers import ONES, ONES_ATTR, TENS, TENS_ATTR

_MN = {w: i for t in (ONES, ONES_ATTR) for i, w in enumerate(t) if w} | {w: 10 * i for t in (TENS, TENS_ATTR) for i, w in enumerate(t) if w} | {"тэг": 0}
_MN_SCALE = {"зуу": 100, "зуун": 100, "мянга": 1000, "мянган": 1000, "сая": 10**6, "тэрбум": 10**9}
_EN = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())} | \
      {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_EN_SCALE = {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9}
_MN_END = r"(?:д|т|аас|ээс|оос|өөс|ын|ийн|ны|ний|дугаар|дүгээр|дахь|дэх|ыг|ийг|тай|тэй|той|аар|ээр|оор|өөр)?"
UNITS = {"жил": (r"\byears?\b", r"\bжил|\bнас|\bоны?\b"), "сар": (r"\bmonths?\b", r"\bсар"), "долоо хоног": (r"\bweeks?\b", r"долоо\s*хоног"), "өдөр": (r"\bdays?\b", r"\bөд[өр]|\bхоног"), "цаг": (r"\bhours?\b|\bo'clock\b", r"\bцаг"),
         "минут": (r"\bminutes?\b", r"минут"), "секунд": (r"\bseconds?\b", r"секунд"), "хувь": (r"%|\bper ?cent\b", r"%|хув[ьи]"), "доллар": (r"\$|\bdollars?\b", r"\$|доллар"), "километр": (r"\bkm\b|\bkilomet(?:er|re)s?\b", r"\bкм\b|километр"),
         "миль": (r"\bmiles?\b", r"мил[ьи]"), "метр": (r"\bmet(?:er|re)s?\b", r"(?<!кило)метр"), "килограмм": (r"\bkg\b|\bkilograms?\b|\bkilos?\b", r"\bкг\b|кило")}
NO_EN = r"\b(?:not|no|never|none|nobody|nothing|nowhere|neither|nor|without|cannot)\b|n['’]t\b"
NO_MN = r"гүй|\bбиш|\bбүү\b|\bбитгий\b|\bүгүй|\bалга\b"


def _digits(t: str) -> tuple[list[Decimal], str]:
    out = []

    def take(m):
        s = m[0]
        s = re.sub(r"[ ,](?=\d{3}(?:\D|$))", "", s).replace(",", ".")
        try:
            out.append(Decimal(s).normalize())
        except InvalidOperation:
            return m[0]
        return " § "
    return out, re.sub(r"\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?", take, t)


def _words(t: str, small: dict, scale: dict, strip) -> list[Decimal]:
    """Number words, also written with a case ending. A lone "one" is not counted: it is usually an article."""
    out, total, cur, on, n = [], 0, 0, False, 0

    def flush():
        nonlocal total, cur, on, n
        if on and not (n == 1 and total + cur == 1):
            out.append(Decimal(total + cur).normalize())
        total = cur = n = 0
        on = False
    for w in re.findall(r"[\w'’]+|[^\w\s]", t.lower()):
        w0, end = strip(w)
        if w0 in small:
            v = small[w0]
            if on and cur % 100 and not (cur % 10 == 0 and v < 10):  # "three four" are two numbers
                flush()
            cur += v
            on, n = True, n + 1
        elif w0 in scale:
            s = scale[w0]
            if s == 100:
                cur = (cur or 1) * 100
            else:
                total, cur = total + (cur or 1) * s, 0
            on, n = True, n + 1
        elif w in ("and", "-") and on:
            continue
        else:
            flush()
            continue
        if end:
            flush()
    flush()
    return out


def _strip_mn(w: str) -> tuple[str, bool]:
    if w in _MN or w in _MN_SCALE:
        return w, False
    m = re.fullmatch(r"(.+?)" + _MN_END, w)
    base = m[1] if m else w
    for b in (base, base + "а", base + "ь", base + "в"):
        if b != w and (b in _MN or b in _MN_SCALE) and len(w) > len(b) - 1:
            return b, True
    return w, False


def numbers(text: str, lang: str) -> Counter:
    d, rest = _digits(text)
    if lang == "mn":
        rest = re.sub(r"\bсая\b(?!\s*\w*(?:төг|дол|хүн))", lambda m: m[0] if re.search(r"(?:§|" + "|".join(_MN) + r")\s*$", rest[: m.start()].lower()) else " ", rest)  # also means "just now"
        w = _words(rest, _MN, _MN_SCALE, _strip_mn)
    else:
        w = _words(rest.replace("-", " "), _EN, _EN_SCALE, lambda x: (x, False)) if lang == "en" else []
    return Counter(d + w)


def _show(c: Counter) -> str:
    return ", ".join(format(x, "f") for x in sorted(c.elements()))


def check(source: str, text: str, lang: str = "en") -> list[dict]:
    if not source.strip() or not text.strip():
        return []
    out = []
    a, b = numbers(source, lang), numbers(text, "mn")
    if lang not in ("en", "mn") and not a:  # number words of this language are not known here
        b = Counter()
    if a != b:
        gone, new = a - b, b - a
        out.append({"kind": "number", "text": "Тоо зөрж байна. " + (f"Эхэд: {_show(gone)}. " if gone else "") + (f"Орчуулгад: {_show(new)}" if new else "Орчуулгад алга")})
    if lang == "en":
        if bool(re.search(NO_EN, source, re.I)) != bool(re.search(NO_MN, text, re.I)):
            out.append({"kind": "negation", "text": "Үгүйсгэл алдагдсан байж магадгүй" if re.search(NO_EN, source, re.I) else "Эхэд байхгүй үгүйсгэл нэмэгдсэн байж магадгүй"})
        for name, (en, mn) in UNITS.items():
            if re.search(en, source, re.I) and not re.search(mn, text, re.I):
                out.append({"kind": "unit", "text": f"Нэгж алга: {name}"})
    names = [m[0] for m in re.finditer(r"(?<![.!?…]\s)(?<!^)\b[A-Z][a-z]+(?:\s[A-Z][a-z]+)*", source)] if lang in ("en", "de", "fr", "es", "tr") else []
    names = [n for n in dict.fromkeys(names) if lang != "de" and n not in ("I",) and n.lower() not in text.lower()]
    if len(names) > len(re.findall(r"(?<![.!?…]\s)(?<!^)\b[А-ЯЁӨҮ][а-яёөү]+", text)):
        out.append({"kind": "name", "text": "Нэрийг шалгана уу: " + ", ".join(names[:5])})
    if len(source) > 30 and not 0.35 < len(text) / len(source) < 2.8:
        out.append({"kind": "length", "text": "Урт нь эхээсээ хэт зөрж байна. Дутуу эсвэл илүү орчуулсан байж магадгүй"})
    return out
