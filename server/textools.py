"""Text help that needs no model, and the guard that keeps names, numbers, dates, money, links, tags and speaker names out of a model's hands."""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

UP, LOW = "А-ЯЁӨҮ", "а-яёөү"
SPEECH = rf"(?:хэл|асуу|хариул|шивн|хашхир|үглэ|дуудав|инээ|гэ|бувтна|тайлбарла|нэмж|өгүүл)[{LOW}]*"


def protected(text: str) -> Counter:
    """Everything a rewrite must hand back unchanged."""
    out = re.findall(r"https?://\S+|[\w.+-]+@[\w-]+\.[\w.]+|\[[^\[\]\n]{1,40}\]", text)
    rest = re.sub(r"https?://\S+|[\w.+-]+@[\w-]+\.[\w.]+|\[[^\[\]\n]{1,40}\]", " ", text)
    out += re.findall(r"\d+(?:[.,:/-]\d+)*\s?[₮$€%]?", rest)
    out += re.findall(r"[A-Za-z][A-Za-z0-9.+#-]*", rest)
    out += re.findall(rf"^([{UP}][\w ]{{0,30}}):\s", rest, re.M)  # speaker names
    for s in re.split(r"(?<=[.!?…:»\"])\s+|\n", rest):  # a capital inside a sentence is a name
        out += [w for w in re.findall(rf"(?<=\s)[{UP}][{LOW}{UP}]+", s)]
    out += re.findall(rf"\b[{UP}]{{2,}}\b", rest)
    return Counter(x.strip() for x in out)


def _same_name(a: str, b: str) -> bool:
    """Equal apart from a case ending: Тэмүүлэн / Тэмүүлэнгийн, but not Тэмүүжин."""
    a, b = a.lower(), b.lower()
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return n >= max(3, min(len(a), len(b)) - 1)


def keeps(orig: str, new: str) -> bool:
    """Names may take another case ending; everything else must be identical."""
    a, b = protected(orig), protected(new)
    if any(b[k] < n for k, n in a.items() if not re.fullmatch(rf"[{UP}][{LOW}]+", k)):
        return False
    words = re.findall(rf"[{UP}][{LOW}]+", new)
    return all(any(_same_name(k, w) for w in words) for k in a if re.fullmatch(rf"[{UP}][{LOW}]+", k)) and not (Counter(re.findall(r"\d+", new)) - Counter(re.findall(r"\d+", orig)))


def _dist(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


def undo_misspellings(orig: str, new: str) -> str:
    """A rewrite may choose another word, but a one or two letter change of the same word (зогсов -> зогсоов) is a model's slip: take the original back."""
    A, B = re.findall(r"\s+|[\w-]+|[^\w\s]", orig), re.findall(r"\s+|[\w-]+|[^\w\s]", new)
    out = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "replace" and i2 - i1 == j2 - j1:
            out += [a if len(a) > 3 and a != b and a[0].lower() == b[0].lower() and _dist(a.lower(), b.lower()) <= 2 else b for a, b in zip(A[i1:i2], B[j1:j2])]
        else:
            out += B[j1:j2]
    return "".join(out)


def split_long(text: str, limit: int = 140) -> str:
    """Cut long sentences at a comma before a joining word. Words stay; only a comma becomes a full stop and one letter a capital."""
    joins = r"(харин|гэвч|гэтэл|тэгээд|тиймээс|иймд|учир нь|мөн|бас|гэхдээ|дараа нь|үүний дараа|нөгөө талаар)"

    def one(s: str) -> str:
        if len(s) <= limit:
            return s
        for m in sorted(re.finditer(rf",\s+(?={joins}\b)", s), key=lambda m: abs(m.start() - len(s) / 2)):
            a, b = s[: m.start()], s[m.end():]
            if min(len(a), len(b)) > 25:
                return one(a) + ". " + one(b[0].upper() + b[1:])
        return s
    return "\n".join("".join(one(p) if not p.isspace() else p for p in re.split(r"(?<=[.!?…])(\s+)", line)) for line in text.split("\n"))


def dialogue(text: str, narrator: str = "Өгүүлэгч") -> dict:
    """«Quoted» speech and dash lines -> "Name: text" lines for the multi-speaker page. A speaker the text does not name becomes "Дүр 1", "Дүр 2"."""
    lines, unknown = [], 0
    last = None

    def add(who, t):
        t = t.strip(" ,\t")
        if re.search(r"\w", t):
            if lines and lines[-1][0] == who == narrator:
                lines[-1][1] += " " + t
            else:
                lines.append([who, t])

    def name_in(s):
        m = re.search(rf"\b([{UP}][{LOW}]{{2,}})\s+(?:[{LOW}]+\s+){{0,3}}?{SPEECH}", s) or re.search(rf"{SPEECH}\s+([{UP}][{LOW}]{{2,}})\b", s)
        return m[1] if m else None
    for para in text.split("\n"):
        if m := re.match(r"\s*[—–-]\s*(.+)", para):
            body = m[1]
            tail = re.search(rf"[,.!?…]\s*гэж\s+(.+)$", body)
            who = name_in(tail[0]) if tail else None
            if not who:
                unknown = 2 if unknown == 1 else 1
                who = f"Дүр {unknown}"
            add(who, body[: tail.start() + 1] if tail else body)
            if tail:
                add(narrator, tail[0].lstrip(",.!?… "))
            continue
        pos = 0
        for m in re.finditer(r"[«“\"]([^«»“”\"\n]{2,}?)[»”\"]", para):
            before, after = para[pos:m.start()], re.match(r"[^«“\"]*", para[m.end():])[0]
            spoken = bool(re.match(rf"\s*,?\s*(?:гэж|гэхэд|гээд|хэмээн)", after)) or before.rstrip().endswith(":")
            if not spoken:  # a title or a quoted word stays with the narrator
                continue
            who = name_in(re.split(r"[.!?…]", after)[0]) or name_in(re.split(r"[.!?…]", before)[-1]) or last or "Дүр 1"
            add(narrator, before)
            add(who, m[1])
            last, pos = who, m.end()
        add(narrator, para[pos:])
    names = list(dict.fromkeys(w for w, _ in lines))
    return {"text": "\n".join(f"{w}: {t}" for w, t in lines), "speakers": names, "spoken_lines": sum(w != narrator for w, _ in lines)}
