"""Semantic chunking for long Mongolian text.

Splits on paragraphs -> sentences -> clause punctuation, never inside a word,
and packs sentences into chunks of at most `max_chars`. Each chunk records its
paragraph index and the pause that should follow it, so long-form jobs can be
resumed / regenerated per chunk without re-rendering the whole narration.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

SENT_END = re.compile(r"(?<=[.!?…])[\"')»]*\s+")
CLAUSE = re.compile(r"(?<=[,;:—–])\s+")
CHAPTER = re.compile(r"^\s*(?:[IVXLC]+|\d+)?\s*(?:бүлэг|БҮЛЭГ|Бүлэг)\b.*$|^\s*#+\s+.+$", re.M)


@dataclass
class Chunk:
    index: int
    paragraph: int
    text: str
    pause_after_ms: int
    chapter: str | None = None

    @property
    def key(self) -> str:
        """Stable content hash, used as audio-cache key."""
        return hashlib.sha1(self.text.encode("utf-8")).hexdigest()[:16]


def split_sentences(paragraph: str) -> list[str]:
    return [s.strip() for s in SENT_END.split(paragraph.strip()) if s.strip()]


def _split_long(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars:
        return [sentence]
    parts, cur = [], ""
    for clause in CLAUSE.split(sentence):
        if len(clause) > max_chars:  # no punctuation: fall back to word boundary
            words, buf = clause.split(), ""
            for w in words:
                if buf and len(buf) + 1 + len(w) > max_chars:
                    parts.append(buf)
                    buf = w
                else:
                    buf = f"{buf} {w}".strip()
            clause = buf
        if cur and len(cur) + 1 + len(clause) > max_chars:
            parts.append(cur)
            cur = clause
        else:
            cur = f"{cur} {clause}".strip()
    if cur:
        parts.append(cur)
    return parts


def chunk_text(text: str, max_chars: int = 300, sentence_pause_ms: int = 250,
               paragraph_pause_ms: int = 700) -> list[Chunk]:
    chunks: list[Chunk] = []
    chapter = None
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    for pi, para in enumerate(paragraphs):
        lines = para.strip().splitlines()
        if lines and CHAPTER.match(lines[0]) and len(lines[0]) < 80:
            chapter = lines[0].strip().lstrip("#").strip()
        sents: list[str] = []
        for s in split_sentences(" ".join(l.strip() for l in lines)):
            sents.extend(_split_long(s, max_chars))
        buf = ""
        for s in sents:
            if buf and len(buf) + 1 + len(s) > max_chars:
                chunks.append(Chunk(len(chunks), pi, buf, sentence_pause_ms, chapter))
                buf = s
            else:
                buf = f"{buf} {s}".strip()
        if buf:
            chunks.append(Chunk(len(chunks), pi, buf, paragraph_pause_ms, chapter))
    return chunks


def estimate_seconds(text: str, chars_per_second: float = 14.0) -> float:
    """Rough reading-time estimate (shown as an estimate in the UI, not a measurement)."""
    return round(len(re.sub(r"\s+", " ", text)) / chars_per_second, 1)


# ---------------------------------------------------------------- V2.4: one sentence, one part
_STOP = re.compile(r"[.!?…]+[\"')»”]*(?=\s)")
_GOES_ON = re.compile(r"\s+[\"'(«“—–-]*\s*[а-яёөү]")   # a small letter follows: `"Хэн бэ?" гэж асуув` is one sentence
_INITIAL = re.compile(r"(?:^|\s)[А-ЯЁӨҮA-Z][а-яёөү]?\.$")


def sentences(paragraph: str) -> list[str]:
    """Like split_sentences, but quotes stay, a quotation is not torn from "гэж асуув", and initials (Д. Бат) do not end a sentence."""
    t, out, at = " ".join(paragraph.split()), [], 0
    for m in _STOP.finditer(t):
        if _GOES_ON.match(t, m.end()) or m.group(0) == "." and _INITIAL.search(t[at:m.end()]):
            continue
        out.append(t[at:m.end()].strip())
        at = m.end()
    return [x for x in [*out, t[at:].strip()] if x]


@dataclass
class Unit:
    text: str
    paragraph_end: bool
    cut: bool = False      # a long sentence was divided here
    chapter: str | None = None


def units(text: str, max_chars: int = 260, least: int = 9, turns: bool = True) -> list[Unit]:
    """Sentences in reading order. One with fewer than `least` letters is spoken together with its neighbour of the same paragraph: alone the engines lose their footing.
    turns: two speakers of a dash dialogue on one line are never one part; False lets them be, for an engine that needs the company (one voice reads both anyway)."""
    out: list[Unit] = []
    for para in (x.strip() for x in re.split(r"\n\s*\n", text)):
        # a line that begins with a dash is somebody else's turn, also without an empty line
        for block in re.split(r"\n(?=\s*[—–-]\s)", para):
            block = re.sub(r"^#+\s*", "", block.strip())
            if not re.search(r"\w", block):
                continue
            row: list[Unit] = []
            for s in sentences(block):
                ps = _split_long(s, max_chars)
                row += [Unit(x, False, i < len(ps) - 1) for i, x in enumerate(ps)]
            i = 0
            while i < len(row) and len(row) > 1:
                if len(re.findall(r"\w", row[i].text)) < least and not row[i].cut:
                    # with the next one, or with the one before when it is the last; never across two speakers of a dash dialogue
                    j = i if i + 1 < len(row) else i - 1
                    if j >= 0 and not (turns and re.match(r"[—–-]\s", row[j + 1].text)) and len(row[j].text) + 1 + len(row[j + 1].text) <= max_chars and not row[j].cut:
                        row[j:j + 2] = [Unit(f"{row[j].text} {row[j + 1].text}", False, row[j + 1].cut)]
                        i = max(0, j)
                        continue
                i += 1
            if row:
                row[-1].paragraph_end = True
                out += row
    return out
