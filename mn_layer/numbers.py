"""Mongolian (Khalkha, Cyrillic) number words.

Two forms matter for TTS:
- cardinal (standalone):   15 -> "арван тав"
- attributive (before a noun): 15 -> "арван таван" ("арван таван мянган төгрөг")
Inside a compound every non-final element is attributive: 115 -> "зуун арван тав".
"""
from __future__ import annotations

ONES = ["", "нэг", "хоёр", "гурав", "дөрөв", "тав", "зургаа", "долоо", "найм", "ес"]
ONES_ATTR = ["", "нэг", "хоёр", "гурван", "дөрвөн", "таван", "зургаан", "долоон", "найман", "есөн"]
TENS = ["", "арав", "хорь", "гуч", "дөч", "тавь", "жар", "дал", "ная", "ер"]
TENS_ATTR = ["", "арван", "хорин", "гучин", "дөчин", "тавин", "жаран", "далан", "наян", "ерэн"]

# (value, cardinal, attributive) — attributive used when followed by more words.
SCALES = [
    (10 ** 12, "их наяд", "их наяд"),
    (10 ** 9, "тэрбум", "тэрбум"),
    (10 ** 6, "сая", "сая"),
    (10 ** 3, "мянга", "мянган"),
]

BACK_VOWELS = set("аоуяёю")
FRONT_VOWELS = set("эөүеи")


def _below_1000(n: int, attributive: bool) -> list[str]:
    """Words for 1..999. `attributive` applies to the LAST word only."""
    words: list[str] = []
    h, rest = divmod(n, 100)
    t, o = divmod(rest, 10)
    if h:
        if h > 1:
            words.append(ONES_ATTR[h])
        last = rest == 0
        words.append("зуун" if (not last or attributive) else "зуу")
    if t:
        last = o == 0
        words.append(TENS_ATTR[t] if (not last or attributive) else TENS[t])
    if o:
        words.append(ONES_ATTR[o] if attributive else ONES[o])
    return words


def number_to_words(n: int, attributive: bool = False) -> str:
    """Integer -> Mongolian words. Negative numbers get 'хасах'."""
    if n == 0:
        return "тэг"
    if n < 0:
        return "хасах " + number_to_words(-n, attributive)
    words: list[str] = []
    rest = n
    for value, card, attr in SCALES:
        q, rest = divmod(rest, value)
        if q:
            # multiplier before a scale word is always attributive
            if q > 1 or value >= 10 ** 6:
                words.extend(_below_1000(q, attributive=True) if q < 1000 else number_to_words(q, True).split())
            is_last = rest == 0
            # "мянга" stays cardinal when more digits follow (2026 -> хоёр мянга хорин зургаа)
            words.append(attr if (is_last and attributive) else card)
    if rest:
        words.extend(_below_1000(rest, attributive))
    return " ".join(words)


def _last_vowel(word: str) -> str:
    for ch in reversed(word):
        if ch in BACK_VOWELS or ch in FRONT_VOWELS:
            return ch
    return "а"


def ordinal(n: int) -> str:
    """1 -> нэгдүгээр, 2 -> хоёрдугаар (vowel harmony on the last word)."""
    base = number_to_words(n, attributive=False)
    last = base.split()[-1]
    suffix = "дугаар" if _last_vowel(last) in BACK_VOWELS else "дүгээр"
    return base + suffix


def digits_to_words(s: str) -> str:
    return " ".join(ONES[int(d)] if d != "0" else "тэг" for d in s)


DECIMAL_PLACES = {1: "аравны", 2: "зууны", 3: "мянганы"}


def decimal_to_words(int_part: str, frac_part: str, attributive: bool = False) -> str:
    """3.5 -> 'гурван бүхэл аравны тав'. Fractions longer than 3 digits are read digit by digit."""
    whole = number_to_words(int(int_part), attributive=True)
    frac_part = frac_part.rstrip("0") or "0"
    if len(frac_part) in DECIMAL_PLACES:
        return f"{whole} бүхэл {DECIMAL_PLACES[len(frac_part)]} {number_to_words(int(frac_part), attributive)}"
    return f"{whole} бүхэл {digits_to_words(frac_part)}"
