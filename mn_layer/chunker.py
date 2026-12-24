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
