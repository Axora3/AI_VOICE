"""The sentence bank of the voice recorder: 300 sentences to read, 20 that are never read, a balanced order, and checked import of the user's own lines."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
KINDS = {"daily": "Өдөр тутмын яриа", "question": "Асуулт", "numbers": "Тоо, огноо", "names": "Нэр, гадаад үг", "narration": "Өгүүлэмж", "emotion": "Сэтгэл хөдлөл",
         "dialogue": "Харилцан яриа", "toon": "TOON ARCHIVE өгүүлэгч", "phonetics": "Авиа зүй", "custom": "Миний өгүүлбэр"}
_BANK = {"өдөр тутам": "daily", "анхааруулга ба заавар": "daily", "асуулт": "question", "тоо": "numbers", "огноо ба цаг": "numbers", "мөнгө ба худалдаа": "numbers",
         "технологи": "names", "нэр ба газар": "names", "урт өгүүлбэр": "narration", "мэдээ": "narration", "сэтгэл хөдлөл": "emotion", "яриа ба подкаст": "dialogue",
         "үлгэр": "toon", "авиа зүй": "phonetics"}
MIXES = {"balanced": {}, "narrator": {"narration": 4, "toon": 4}, "custom": None}
MIN_LEN, MAX_LEN = 4, 220
LOOKALIKE = str.maketrans("єїЄЇ", "өүӨҮ")  # old Mongolian keyboards and fonts typed ө and ү with these letters


def bank() -> list[dict]:
    """Position in the file is the lasting id: sentences are never reordered or edited there."""
    return [dict(x) for x in _bank()]


@lru_cache
def _bank() -> tuple:
    out, cat = [], ""
    for line in (HERE / "training_sentences_mn.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("#"):
            cat = line[1:].strip()
        elif line:
            out.append({"idx": len(out), "category": cat, "text": line, "sid": f"b{len(out):04d}", "kind": _BANK.get(cat, "daily")})
    return tuple(out)


@lru_cache
def heldout() -> tuple[str, ...]:
    """Texts for judging a trained voice. They are never offered for recording and cannot be imported."""
    return tuple(x.strip() for x in (HERE / "heldout_sentences_mn.txt").read_text(encoding="utf-8").splitlines() if x.strip())


@lru_cache(maxsize=4096)
def key(text: str) -> str:
    """Two lines with one key are the same sentence: case, punctuation, Unicode form and written numbers do not matter."""
    from mn_layer.normalize import normalize
    t = normalize(clean(text)).text.lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", t)).strip()


def custom_id(text: str) -> str:
    return "u" + hashlib.sha1(clean(text).encode()).hexdigest()[:12]


def clean(text: str) -> str:
    t = unicodedata.normalize("NFC", text).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", t)).strip()


# ---------------------------------------------------------------- order
def _units(text: str) -> set[str]:
    t = re.sub(r"[^а-яёөү ]", "", text.lower())
    return {a + b for a, b in zip(t, t[1:]) if " " not in a + b}


def _bucket(text: str) -> int:
    n = len(text)
    return 0 if n < 32 else 1 if n < 50 else 2


def ordered(items: list[dict], mix: str = "balanced", done: list[dict] = ()) -> list[dict]:
    """Every beginning of the list is as balanced as its length allows: kinds by weight, lengths, and pairs of letters not heard yet. No randomness."""
    w = MIXES.get(mix) or {}
    kinds, units, lens = Counter(x["kind"] for x in done), Counter(), Counter(_bucket(x["text"]) for x in done)
    for x in done:
        units.update(_units(x["text"]))
    pool: dict[str, list[dict]] = {}
    for x in items:
        pool.setdefault(x["kind"], []).append(x)
    memo, out = {x["sid"]: _units(x["text"]) for x in items}, []
    while pool:
        k = min(pool, key=lambda k: ((kinds[k] + 1) / w.get(k, 1), list(KINDS).index(k)))
        best = max(pool[k], key=lambda x: (-lens[_bucket(x["text"])], round(sum(1 / (1 + units[u]) ** 2 for u in memo[x["sid"]]) / (12 + len(x["text"])), 6), x["sid"]))
        pool[k].remove(best)
        if not pool[k]:
            del pool[k]
        kinds[k] += 1
        lens[_bucket(best["text"])] += 1
        units.update(memo[best["sid"]])
        out.append(best)
    return out


# ---------------------------------------------------------------- import
def decode(raw: bytes) -> tuple[str, str]:
    """(text, note). Anything that is not Unicode is read as Windows-1251 and reported, never silently damaged."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "UTF-16 файл"
    try:
        return raw.decode("utf-8-sig"), ""
    except UnicodeDecodeError:
        return raw.decode("cp1251", "replace"), "UTF-8 биш файл. Windows-1251 гэж уншлаа, үсгээ шалгана уу"


def rows_of(text: str, fmt: str) -> list[tuple[int, str]]:
    if fmt != "csv":
        return [(i, x) for i, x in enumerate(re.split(r"\r\n|\r|\n", text), 1)]
    sample = text[:4000]
    delim = max(",;\t", key=lambda d: sample.split("\n")[0].count(d)) if sample else ","
    rows = [(n, r) for n, r in enumerate(csv.reader(io.StringIO(text), delimiter=delim), 1)]
    if not rows:
        return []
    head = [c.strip().lower() for c in rows[0][1]]
    col = next((head.index(n) for n in ("text", "sentence", "өгүүлбэр", "бичвэр", "текст") if n in head), None)
    if col is not None:
        rows = rows[1:]
    else:  # no header: the column with the most Cyrillic
        width = max((len(r) for _, r in rows), default=0)
        col = max(range(width), key=lambda c: sum(len(re.findall("[а-яёөү]", r[c].lower())) for _, r in rows if c < len(r))) if width else 0
    return [(n, r[col] if col < len(r) else "") for n, r in rows]


def check(lines: list[tuple[int, str]], have: dict[str, str]) -> list[dict]:
    """One result per line. `have`: key -> sentence already in this voice's list."""
    held, seen, out = {key(t) for t in heldout()}, {}, []
    for n, raw in lines:
        t = clean(raw)
        r = {"line": n, "text": t, "ok": False, "notes": []}
        out.append(r)
        if not t:
            r["status"] = "empty"
            continue
        if re.search("[єїЄЇ]", t):
            t = r["text"] = t.translate(LOOKALIKE)
            r["notes"].append("є, ї үсгийг ө, ү болгосон")
        if raw != unicodedata.normalize("NFC", raw):
            r["notes"].append("Unicode хэлбэрийг жигдрүүлсэн")
        if re.search(r"(?=\w*[а-яёөү])(?=\w*[a-z])\w+", t.lower()) and re.search(r"[а-яёөү][aeopcxy]|[aeopcxy][а-яёөү]", t.lower()):
            r["notes"].append("Нэг үгэнд латин, кирилл үсэг холилдсон")
        if "\ufffd" in t or re.search(r"[\x00-\x08\x0b-\x1f]", raw):
            r["status"] = "damaged"
            continue
        if len(re.findall(r"[а-яёөү]", t.lower())) < MIN_LEN:
            r["status"] = "not_mongolian"
            continue
        if len(t) > MAX_LEN:
            r["status"] = "too_long"
            continue
        k = key(t)
        if k in held:
            r["status"] = "heldout"
        elif k in have:
            r["status"] = "in_list"
        elif k in seen:
            r["status"], r["same_as"] = "repeated", seen[k]
        else:
            seen[k] = n
            r.update(status="ok", ok=True)
    return out


STATUS_MN = {"ok": "Нэмж болно", "empty": "Хоосон мөр", "damaged": "Эвдэрсэн тэмдэгт", "not_mongolian": "Кирилл бичвэр алга", "too_long": f"{MAX_LEN} тэмдэгтээс урт",
             "heldout": "Шалгалтын сангийн өгүүлбэр", "in_list": "Жагсаалтад байгаа", "repeated": "Файл дотор давхардсан"}
