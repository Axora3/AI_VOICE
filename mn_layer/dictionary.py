"""Pronunciation dictionary: global + per-project entries, JSON/CSV import/export.

Applied to the *synthesis* text only (after normalization); the user's original
text is never modified. Project entries override global ones.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Entry:
    word: str
    say: str
    case_sensitive: bool = False
    whole_word: bool = True
    note: str = ""
    cat: str = ""


CATS = ("", "name", "place", "brand", "tech", "abbr", "term")
KEEP = 50  # steps back


class PronunciationDictionary:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.entries: dict[str, Entry] = {}
        if self.path and self.path.exists():
            self.load_json(self.path.read_text(encoding="utf-8"))

    # -- CRUD
    def set(self, word: str, say: str, **kw) -> Entry:
        word, say = word.strip(), say.strip()
        if not word or not say:
            raise ValueError("Үг болон дуудлага хоосон байж болохгүй")
        if len(word) > 100 or len(say) > 200:
            raise ValueError("Хэт урт утга")
        if kw.get("cat", "") not in CATS:
            kw["cat"] = ""
        e = Entry(word, say, **kw)
        self.entries[word if e.case_sensitive else word.lower()] = e
        return e

    def delete(self, word: str) -> bool:
        return self.entries.pop(word, None) is not None or self.entries.pop(word.lower(), None) is not None

    @property
    def past(self) -> Path:
        return self.path.with_name(self.path.stem + ".history.json")

    def undo(self) -> str:
        """Brings back the dictionary as it was before the last change, whatever it was. Returns what was taken back."""
        h = json.loads(self.past.read_text(encoding="utf-8")) if self.path and self.past.exists() else []
        if not h:
            raise LookupError("Буцаах өөрчлөлт алга")
        last = h.pop()
        self.entries = {}
        self.load_json(json.dumps(last["entries"], ensure_ascii=False))
        self.save(log=None)
        self.past.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
        return last["label"]

    def save(self, log: str | None = "Өөрчлөлт") -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if log is not None:
                h = json.loads(self.past.read_text(encoding="utf-8")) if self.past.exists() else []
                h.append({"label": log, "entries": json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []})
                self.past.write_text(json.dumps(h[-KEEP:], ensure_ascii=False), encoding="utf-8")
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(self.dump_json(), encoding="utf-8")
            tmp.replace(self.path)

    # -- import / export
    def dump_json(self) -> str:
        return json.dumps([asdict(e) for e in self.entries.values()], ensure_ascii=False, indent=2)

    def load_json(self, s: str) -> int:
        n = 0
        for row in json.loads(s):
            self.set(row["word"], row["say"], case_sensitive=bool(row.get("case_sensitive", False)),
                     whole_word=bool(row.get("whole_word", True)), note=str(row.get("note", "")), cat=str(row.get("cat", "")))
            n += 1
        return n

    def dump_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["word", "say", "case_sensitive", "whole_word", "note", "cat"])
        for e in self.entries.values():
            w.writerow([e.word, e.say, int(e.case_sensitive), int(e.whole_word), e.note, e.cat])
        return buf.getvalue()

    def load_csv(self, s: str) -> int:
        n = 0
        for row in csv.DictReader(io.StringIO(s)):
            self.set(row["word"], row["say"], case_sensitive=row.get("case_sensitive") in ("1", "true", "True"),
                     whole_word=row.get("whole_word", "1") in ("1", "true", "True"), note=row.get("note", "") or "", cat=row.get("cat") or "")
            n += 1
        return n

    # -- apply
    def apply(self, text: str, skip: frozenset | set = frozenset()) -> tuple[str, list[tuple[str, str]]]:
        applied: list[tuple[str, str]] = []
        for e in sorted(self.entries.values(), key=lambda e: len(e.word), reverse=True):
            if e.word in skip:
                continue
            pat = re.escape(e.word)
            if e.whole_word:
                pat = rf"(?<![\w]){pat}(?![\w])"
            flags = 0 if e.case_sensitive else re.IGNORECASE
            new, n = re.subn(pat, e.say, text, flags=flags)
            if n:
                applied.append((e.word, e.say))
                text = new
        return text, applied


def merged(global_dict: PronunciationDictionary, project_dict: PronunciationDictionary | None) -> PronunciationDictionary:
    d = PronunciationDictionary()
    d.entries.update(global_dict.entries)
    if project_dict:
        d.entries.update(project_dict.entries)
    return d


def apply_with_normalizer(d: PronunciationDictionary, text: str):
    """The user's words win over the built-in rules, so they are replaced first (otherwise "НҮБ" would already be expanded and never match).
    Entries that only match the normalized reading ("байгууллага") are applied afterwards. Returns (result, spoken text, applied)."""
    from .normalize import CYR, join_suffix, normalize
    text, first = d.apply(text)
    for _, say in first:  # "Sung Jin-Woo-гийн" -> "Сон Жин Үгийн"
        text = re.sub(rf"{re.escape(say)}-([{CYR}]{{1,6}})(?![{CYR}])", lambda m, s=say: join_suffix(s, m.group(1)), text)
    nr = normalize(text)
    out, second = d.apply(nr.text, skip={w for w, _ in first})
    return nr, out, first + second
