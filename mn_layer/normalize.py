"""Mongolian TTS text normalization.

`normalize(text)` returns a `NormalizationResult` with the synthesis text and a
list of `Change` records (original span -> replacement, rule id) so the UI can
show original vs normalized side by side. The original text is never mutated.

Rules are conservative: anything we cannot read with confidence (unknown Latin
words, odd number formats) is left unchanged and reported in `warnings`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .numbers import decimal_to_words, digits_to_words, number_to_words, ordinal

CYR = "А-Яа-яЁёӨөҮү"


@dataclass
class Change:
    rule: str
    original: str
    replacement: str


@dataclass
class NormalizationResult:
    original: str
    text: str
    changes: list[Change] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- dictionaries
# Spoken forms for foreign brand names. Users override/extend these via the
# pronunciation dictionary (mn_layer.dictionary).
FOREIGN_WORDS = {
    "facebook": "Фэйсбүүк",
    "youtube": "Ютүүб",
    "google": "Гүүгл",
    "instagram": "Инстаграм",
    "tiktok": "Тикток",
    "iphone": "Айфон",
    "android": "Андройд",
    "microsoft": "Майкрософт",
    "apple": "Эппл",
    "samsung": "Самсунг",
    "netflix": "Нетфликс",
    "chatgpt": "Чат жи пи ти",
    "openai": "Опен эй ай",
    "wifi": "вайфай",
    "wi-fi": "вайфай",
    "email": "имэйл",
    "e-mail": "имэйл",
    "online": "онлайн",
    "ok": "окей",
    # tech terms frequent in Mongolian media / manhwa recap / podcasts
    "app": "апп", "website": "вэбсайт", "web": "вэб", "internet": "интернэт", "computer": "компьютер",
    "laptop": "лаптоп", "smartphone": "смартфон", "bluetooth": "блютүүз", "telegram": "Телеграм",
    "whatsapp": "Ватсапп", "messenger": "Мессенжер", "twitter": "Твиттер", "zoom": "Зүүм", "windows": "Виндоус",
    "linux": "Линукс", "python": "Пайтон", "javascript": "Жаваскрипт", "github": "Гитхаб", "openai": "Опен эй ай",
    "nvidia": "Энвидиа", "intel": "Интел", "amazon": "Амазон", "tesla": "Тесла", "spotify": "Спотифай",
    "podcast": "подкаст", "video": "видео", "blog": "блог", "vlog": "влог", "stream": "стрим", "live": "лайв",
    "like": "лайк", "share": "шэйр", "comment": "коммент", "subscribe": "сабскрайб", "channel": "суваг",
    "manhwa": "манхва", "manga": "манга", "anime": "аниме", "webtoon": "вэбтүүн", "recap": "рикап",
    "startup": "стартап", "marketing": "маркетинг", "data": "дата", "cloud": "клауд", "server": "сервер",
    "password": "нууц үг", "login": "логин", "download": "даунлоуд", "upload": "аплоуд", "gaming": "гейминг",
}

# Default reading for acronyms written in Latin; user may override (e.g. AI).
LATIN_ACRONYMS = {
    "AI": "эй ай",
    "USB": "ю эс би",
    "GPS": "жи пи эс",
    "PDF": "пи ди эф",
    "TV": "ти ви",
    "IT": "ай ти",
    "CEO": "си и оу",
    "SMS": "эс эм эс",
    "GPU": "жи пи ю", "CPU": "си пи ю", "RAM": "рам", "WiFi": "вайфай", "QR": "кью ар", "HD": "эйч ди",
    "4K": "фор кэй", "VR": "ви ар", "API": "эй пи ай", "URL": "ю ар эл", "NFT": "эн эф ти", "NBA": "эн би эй",
    "FIFA": "ФИФА", "UNESCO": "ЮНЕСКО", "BBC": "би би си", "CNN": "си эн эн", "DJ": "ди жэй", "MC": "эм си",
    "PC": "пи си", "OK": "окей", "YouTube": "Ютүүб", "TikTok": "Тикток", "iPhone": "Айфон",
}

ABBREVIATIONS = {
    "АНУ": "Америкийн Нэгдсэн Улс",
    "НҮБ": "Нэгдсэн Үндэстний Байгууллага",
    "УИХ": "Улсын Их Хурал",
    "ЗГ": "Засгийн газар",
    "МУ": "Монгол Улс",
    "ЕБС": "ерөнхий боловсролын сургууль",
    "МУИС": "Монгол Улсын Их Сургууль",
    "ШУТИС": "Шинжлэх Ухаан Технологийн Их Сургууль",
    "ХХК": "хязгаарлагдмал хариуцлагатай компани",
    "ТББ": "төрийн бус байгууллага",
    "ОХУ": "Оросын Холбооны Улс",
    "БНХАУ": "Бүгд Найрамдах Хятад Ард Улс",
    "БНСУ": "Бүгд Найрамдах Солонгос Улс",
}
DOTTED_ABBR = {
    "г.м": "гэх мэт",
    "ж.нь": "жишээ нь",
    "т.у": "тус тус",
    "д.х": "дээд хэмжээ",
}

UNITS = {
    "км/ц": ("километр цагт", True),
    "км": ("километр", True),
    "см": ("сантиметр", True),
    "мм": ("миллиметр", True),
    "кг": ("килограмм", True),
    "мг": ("миллиграмм", True),
    "мл": ("миллилитр", True),
    "м²": ("метр квадрат", True),
    "м2": ("метр квадрат", True),
    "м": ("метр", True),
    "г": ("грамм", True),
    "л": ("литр", True),
    "°C": ("градус", True),
    "°": ("градус", True),
    "GB": ("гигабайт", True),
    "MB": ("мегабайт", True),
    "kg": ("килограмм", True),
    "km": ("километр", True),
}

CURRENCY_SUFFIX = {"₮": "төгрөг", "$": "доллар", "€": "евро", "₽": "рубль", "¥": "юань", "₩": "вон"}

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

# Latin look-alikes that sneak into Cyrillic words (copy-paste, OCR).
LOOKALIKE = str.maketrans({
    "Ɵ": "Ө", "ɵ": "ө",  # Ɵ ɵ (Latin barred o) -> Cyrillic Ө ө
    "Ұ": "Ү", "ұ": "ү",  # Ұ ұ (Kazakh) -> Ү ү
})
LATIN_TO_CYR_IN_WORD = str.maketrans({"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
                                      "A": "А", "E": "Е", "O": "О", "P": "Р", "C": "С", "X": "Х", "H": "Н",
                                      "K": "К", "M": "М", "T": "Т", "B": "В"})


PARTICLES = {"нь", "л", "ч", "бол", "ба", "болон", "эсвэл", "буюу", "юм", "гэж", "гэсэн", "байна", "байсан", "байв", "шүү", "дээ", "уу", "үү", "вэ", "бэ"}


# ---------------------------------------------------------------- helpers
def _roman_to_int(s: str) -> int | None:
    if not s or not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", s):
        return None
    total, prev = 0, 0
    for ch in reversed(s):
        v = ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total or None


def _followed_by_word(text: str, end: int) -> bool:
    """True if the next token after `end` is a Cyrillic word -> number is attributive."""
    m = re.match(rf"\s*([{CYR}]+)", text[end:])
    # particles/conjunctions do not take the attributive form: "37 нь" -> "гучин долоо нь"
    return bool(m) and m.group(1).lower() not in PARTICLES


def _parse_number(raw: str) -> tuple[str, str | None] | None:
    """Return (int_part, frac_part) or None if ambiguous.
    `15,000` / `15 000` -> thousands; `3.5` / `3,5` -> decimal."""
    s = raw.replace(" ", " ")
    if re.fullmatch(r"\d{1,3}([, ]\d{3})+", s):
        return re.sub(r"[, ]", "", s), None
    m = re.fullmatch(r"(\d+)[.,](\d+)", s)
    if m:
        return m.group(1), m.group(2)
    if re.fullmatch(r"\d+", s):
        return s, None
    return None


def _say_number(raw: str, attributive: bool) -> str | None:
    p = _parse_number(raw)
    if p is None:
        return None
    ip, fp = p
    if fp is not None:
        return decimal_to_words(ip, fp, attributive)
    if len(ip) > 1 and ip.startswith("0"):
        return digits_to_words(ip)
    return number_to_words(int(ip), attributive)


NUM = r"\d{1,3}(?:[,  ]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?"


class _Rewriter:
    def __init__(self, text: str):
        self.text = text
        self.changes: list[Change] = []
        self.warnings: list[str] = []

    def sub(self, rule: str, pattern: str, fn, flags=0):
        def repl(m: re.Match) -> str:
            out = fn(m)
            if out is None or out == m.group(0):
                return m.group(0)
            self.changes.append(Change(rule, m.group(0), out))
            return out
        # fn receives the match; it can inspect self.text via closure on m.string
        self.text = re.sub(pattern, repl, self.text, flags=flags)


def normalize(text: str, extra_words: dict[str, str] | None = None,
              acronyms: dict[str, str] | None = None) -> NormalizationResult:
    original = text
    rw = _Rewriter(unicodedata.normalize("NFC", text))

    # 1. Unicode / look-alikes / quotes / whitespace
    fixed = rw.text.translate(LOOKALIKE)
    if fixed != rw.text:
        rw.changes.append(Change("unicode_lookalike", "Ɵ/Ұ", "Ө/Ү"))
        rw.text = fixed

    def fix_mixed(m):
        w = m.group(0)
        if re.search(f"[{CYR}]", w) and re.search(r"[A-Za-z]", w):
            return w.translate(LATIN_TO_CYR_IN_WORD)
        return None
    rw.sub("mixed_script_word", rf"[{CYR}A-Za-z]+", fix_mixed)
    rw.sub("quotes", r"[«»„“”]", lambda m: '"')
    rw.sub("ellipsis", r"\.{3,}|…", lambda m: "…" if m.group(0) != "…" else None)
    rw.text = re.sub(r"[ \t ]+", " ", rw.text)
    rw.text = re.sub(r"\n{3,}", "\n\n", rw.text)

    # 2. URL / email (read Latin parts as-is, spell separators)
    def say_url(m):
        u = re.sub(r"^https?://", "", m.group(0)).rstrip("/")
        u = re.sub(r"^www\.", "", u)
        return u.replace(".", " цэг ").replace("/", " налуу зураас ").replace("-", " зураас ")
    rw.sub("url", r"https?://[^\s]+|www\.[^\s]+|\b[a-z0-9-]+\.(?:mn|com|org|net|io)\b(?:/[^\s]*)?", say_url)
    rw.sub("email", r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b",
           lambda m: m.group(0).replace("@", " эт ").replace(".", " цэг "))

    # 3. Abbreviations (dotted first)
    for k, v in DOTTED_ABBR.items():
        rw.sub("abbreviation", re.escape(k) + r"\.?(?=\s|$|[,;])", lambda m, v=v: v)
    rw.sub("abbreviation", r"(?<![\w])(" + "|".join(sorted(ABBREVIATIONS, key=len, reverse=True)) + r")(?![\w])",
           lambda m: ABBREVIATIONS[m.group(1)])

    # 4. Dates & times (before generic numbers)
    rw.sub("date", rf"\b(\d{{4}})[.\-/](\d{{1,2}})[.\-/](\d{{1,2}})\b(?:-([{CYR}]{{1,5}})(?![{CYR}]))?",
           lambda m: f"{number_to_words(int(m.group(1)), True)} оны {number_to_words(int(m.group(2)), True)} "
                     f"сарын {number_to_words(int(m.group(3)))}{m.group(4) or ''}"
           if 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31 else None)

    def say_time(m):
        h, mi = int(m.group(1)), int(m.group(2))
        if h > 24 or mi > 59:
            return None
        at = "т" if m.group(3) else ""  # "10:30 цагт" -> "... гучин минутад", "09:00 цагт" -> "есөн цагт"
        s = f"{number_to_words(h, True)} цаг"
        if mi:
            return f"{s} {number_to_words(mi, True)} минут" + ("ад" if at else "")
        return s + at
    rw.sub("time", rf"\b([01]?\d|2[0-4]):([0-5]\d)\b(\s+цагт(?![{CYR}]))?", say_time)

    # 5. Phone numbers: 8 digits (Mongolian mobile/landline), read in pairs
    def say_phone(m):
        digits = re.sub(r"\D", "", m.group(0))
        pairs = [digits[i:i + 2] for i in range(0, len(digits), 2)]
        return ", ".join(digits_to_words(p) if p.startswith("0") else number_to_words(int(p)) for p in pairs)
    rw.sub("phone", r"(?<![\d.,])(?:\+976[\s-]?)?[5-9]\d{3}[\s-]?\d{4}(?![\d.,])", say_phone)

    # 5b. Negative numbers / temperatures: "-18°C" -> "хасах ..."
    rw.sub("negative", r"(?:(?<=\s)|^)[-−–](?=\d)", lambda m: "хасах ")

    # 6. Currency: 15,000₮ / ₮15000 / $100
    sym = "".join(re.escape(s) for s in CURRENCY_SUFFIX)

    def say_money_after(m):
        w = _say_number(m.group(1), attributive=True)
        return f"{w} {CURRENCY_SUFFIX[m.group(2)]}" if w else None
    rw.sub("currency", rf"({NUM})\s?([{sym}])", say_money_after)

    def say_money_before(m):
        w = _say_number(m.group(2), attributive=True)
        return f"{w} {CURRENCY_SUFFIX[m.group(1)]}" if w else None
    rw.sub("currency", rf"([{sym}])\s?({NUM})", say_money_before)

    # 7. Percent
    rw.sub("percent", rf"({NUM})\s?%", lambda m: (lambda w: f"{w} хувь" if w else None)(_say_number(m.group(1), True)))

    # 8. Units (number + unit)
    unit_alt = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))

    def say_unit(m):
        w = _say_number(m.group(1), attributive=True)
        return f"{w} {UNITS[m.group(2)][0]}" if w else None
    rw.sub("unit", rf"({NUM})\s?({unit_alt})(?![{CYR}A-Za-z])", say_unit)

    # 9. Ordinals: 1-р, 2-р, 21-р, 3-дугаар
    rw.sub("ordinal", rf"\b(\d+)\s?-\s?(?:р|р|дугаар|дүгээр|дахь|дэх)(?![{CYR}])",
           lambda m: ordinal(int(m.group(1))))

    # 9b. Case suffix glued with a hyphen: 15-нд -> арван тавнд, 2026-д -> хоёр мянга хорин зургаад
    rw.sub("number_suffix", rf"\b(\d+)-([{CYR}]{{1,5}})(?![{CYR}])",
           lambda m: number_to_words(int(m.group(1))) + m.group(2))
    # Numeric range: 10-15 -> "арваас арван тав" is hard to inflect reliably; read as "арав, арван тав"
    rw.sub("range", r"\b(\d+)-(\d+)\b", lambda m: f"{number_to_words(int(m.group(1)))}, {m.group(2)}")

    # 10. Roman numerals before зуун / бүлэг / зуунд (ordinal reading)
    def say_roman(m):
        n = _roman_to_int(m.group(1))
        return f"{ordinal(n)} {m.group(2)}" if n else None
    rw.sub("roman", rf"\b([IVXLCDM]+)\s+(зуун\w*|бүлэг\w*|хэсэг\w*|анги\w*)", say_roman)

    # 11. Generic numbers (attributive if a word follows)
    def say_num(m):
        attr = _followed_by_word(m.string, m.end())
        w = _say_number(m.group(0), attr)
        if w is None:
            rw.warnings.append(f"Тоог уншиж чадсангүй: {m.group(0)}")
        return w
    rw.sub("number", rf"(?<![\w]){NUM}(?![\w])", say_num)

    # 12. Foreign words & Latin acronyms
    words = {**FOREIGN_WORDS, **{k.lower(): v for k, v in (extra_words or {}).items()}}
    acr = {**LATIN_ACRONYMS, **(acronyms or {})}

    def say_latin(m):
        w = m.group(0)
        if w in acr:
            return acr[w]
        if w.lower() in words:
            return words[w.lower()]
        rw.warnings.append(f"Танигдаагүй латин үг (өөрчлөөгүй): {w}")
        return None
    rw.sub("foreign_word", r"(?<![\w@])[A-Za-z][A-Za-z\-]*(?![\w@])", say_latin)

    # 13. Case suffix after a replaced acronym/foreign word: "Фэйсбүүк-ээр" -> "Фэйсбүүкээр"
    said = {c.replacement for c in rw.changes if c.rule in ("abbreviation", "foreign_word")}
    if said:
        alt = "|".join(re.escape(s) for s in sorted(said, key=len, reverse=True))
        rw.sub("case_suffix", rf"({alt})-([{CYR}]{{1,6}})(?![{CYR}])", lambda m: m.group(1) + m.group(2))

    rw.text = re.sub(r" {2,}", " ", rw.text).strip()
    return NormalizationResult(original=original, text=rw.text, changes=rw.changes, warnings=rw.warnings)
