"""Pauses as they are heard. Both engines leave silence at the ends of what they speak (OmniVoice about 0.2 s on each side); until V2.4 the pause that was set
came on top of it. Now the silence that is really there is measured, only what is missing is added, and only silence is ever cut away.

Jobs made before V2.4 have no `rhythm` in their settings and are joined exactly as before, so undo still gives the same bytes."""
from __future__ import annotations

import hashlib
import re

import numpy as np

# What each boundary gets in ms: (shortest, usual, longest). Ranges from the V2.4 brief; `usual` fits the reference analysis (docs/REFERENCE_AUDIO_ANALYSIS.md).
RANGE = {"comma": (100, 160, 250), "phrase": (150, 230, 350), "sentence": (300, 430, 650), "question": (350, 520, 700), "drama": (700, 850, 1500), "paragraph": (600, 780, 1000), "scene": (900, 1200, 1500)}
BASE_SENTENCE, BASE_PARAGRAPH = RANGE["sentence"][1], RANGE["paragraph"][1]
CLOSE = r"[\"')»”]*\s*$"
HEAD, TAIL = 0.040, 0.070   # of quiet kept around speech: soft beginnings, breath and the last sound live there


def kind(text: str, paragraph_end: bool = False, scene_end: bool = False) -> str:
    """The boundary after this text."""
    if scene_end:
        return "scene"
    if paragraph_end:
        return "paragraph"
    if re.search(r"(…|\.{3})" + CLOSE, text):
        return "drama"
    if re.search(r"\?[!?]*" + CLOSE, text):
        return "question"
    if re.search(r"[.!]" + CLOSE, text):
        return "sentence"
    if re.search(r"[;:—–]" + CLOSE, text):
        return "phrase"
    return "comma"


def pause(k: str, text: str, sentence_ms: float = BASE_SENTENCE, paragraph_ms: float = BASE_PARAGRAPH, vary: float = 0.12) -> int:
    """The user's two sliders scale the whole family. A small change that depends only on the words keeps a long narration from ticking like a clock,
    and gives the same pause every time the same text is read. A slider away from its usual place wins over the range."""
    low, mid, high = RANGE[k]
    f = paragraph_ms / BASE_PARAGRAPH if k in ("paragraph", "scene") else sentence_ms / BASE_SENTENCE
    r = int(hashlib.sha1(f"{k}|{text}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * 2 - 1
    v = mid * f * (1 + vary * r)
    return int(round(min(max(v, low * min(1, f)), high * max(1, f)) / 10) * 10) if f else 0


def frames(w: np.ndarray, sr: int, ms: int = 5) -> tuple[np.ndarray, int]:
    n = sr * ms // 1000
    k = len(w) // n
    return (np.sqrt((w[: k * n].reshape(k, n).astype(np.float64) ** 2).mean(1) + 1e-14) if k else np.zeros(0)), n


def threshold(e: np.ndarray) -> float:
    """Quiet: 42 dB under the loud speech, or just above this clip's own noise when it is noisier. Never less than 26 dB under speech, so a fading vowel is still speech."""
    top = float(np.percentile(e, 95))
    return min(max(top * 10 ** (-42 / 20), float(np.percentile(e, 4)) * 2.0), top * 10 ** (-26 / 20))


def speech_bounds(w: np.ndarray, sr: int) -> tuple[int, int]:
    """First and last sample that is not quiet. (0, len) when everything is alike."""
    e, n = frames(w, sr)
    if len(e) < 8:
        return 0, len(w)
    on = np.flatnonzero(e > threshold(e))
    return (int(on[0]) * n, min(len(w), (int(on[-1]) + 1) * n)) if len(on) else (0, len(w))


def tidy(w: np.ndarray, sr: int) -> np.ndarray:
    """Cuts surplus silence from both ends, never speech, and lets the kept edge fade to nothing inside the quiet part, so a joint cannot click."""
    a, b = speech_bounds(w, sr)
    s, e = max(0, a - int(HEAD * sr)), min(len(w), b + int(TAIL * sr))
    y = w[s:e].astype(np.float32).copy()
    f, g = min(a - s, int(0.02 * sr)), min(e - b, int(0.03 * sr))
    if f > 1:
        y[:f] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f, dtype=np.float32))
    if g > 1:
        y[-g:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, g, dtype=np.float32))
    return y


def missing_gap(left: np.ndarray, right: np.ndarray, sr: int, want_ms: int) -> int:
    """Milliseconds of silence to put between two pieces so that the pause that is heard is `want_ms`."""
    tail, head = len(left) - speech_bounds(left, sr)[1], speech_bounds(right, sr)[0]
    return max(0, int(round(want_ms - 1000 * (tail + head) / sr)))


def join(parts: list[tuple[np.ndarray, int]], sr: int, micro_ms: int = 3) -> np.ndarray:
    """Pieces with the given silence after each. The ends are already quiet; 3 ms at each edge guard against a click where they are not."""
    out, f = [], sr * micro_ms // 1000
    r = np.linspace(0, 1, f, dtype=np.float32)
    for i, (w, ms) in enumerate(parts):
        y = w.astype(np.float32).copy()
        if len(y) > 2 * f:
            y[:f] *= r
            y[-f:] *= r[::-1]
        out.append(y)
        if ms and i < len(parts) - 1:
            out.append(np.zeros(sr * int(ms) // 1000, dtype=np.float32))
    return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


def split(w: np.ndarray, sr: int, texts: list[str]) -> list[np.ndarray] | None:
    """Sentences spoken in one breath, cut apart in the silence between them. None when a place is not certain: then nothing is guessed and each sentence is read alone.
    A place is certain when a silence of 0.15 s or more lies near where the letters say the sentence ends, and no other silence there comes close to its length, or it is by far the nearest of those that do."""
    if len(texts) < 2:
        return [w]
    e, n = frames(w, sr)
    if len(e) < 40:
        return None
    a, b = speech_bounds(w, sr)
    a, b, quiet = a // n, b // n, e <= threshold(e)
    runs, i = [], a
    while i < b:
        if quiet[i]:
            j = i
            while j < b and quiet[j]:
                j += 1
            if (j - i) * n / sr >= 0.08:
                runs.append((i, j))
            i = j
        else:
            i += 1
    size = [max(1, sum(ch.isalpha() for ch in t)) for t in texts]
    cuts, spoken = [], 0
    for t in range(len(texts) - 1):
        spoken += size[t]
        want, room = a + (b - a) * spoken / sum(size), max(0.15 * (b - a), 0.45 * sr / n)
        near = sorted((r for r in runs if abs((r[0] + r[1]) / 2 - want) <= room), key=lambda r: r[0] - r[1])
        if not near or (near[0][1] - near[0][0]) * n / sr < 0.15:
            return None
        rivals = [r for r in near if r[1] - r[0] > 0.75 * (near[0][1] - near[0][0])]
        if len(rivals) > 1:  # a comma can be as long as a full stop: then only the one that is clearly nearest to the expected place
            far = sorted((abs((r[0] + r[1]) / 2 - want), r) for r in rivals)
            if far[0][0] > 0.06 * (b - a) or far[1][0] < 2.5 * far[0][0]:
                return None
            near = [far[0][1]]
        cuts.append((near[0][0] + near[0][1]) // 2 * n)
    if any(y - x < 0.35 * sr for x, y in zip([a * n, *cuts], [*cuts, b * n])):
        return None
    return [w[x:y] for x, y in zip([0, *cuts], [*cuts, len(w)])]
