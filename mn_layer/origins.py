"""What the user wrote for every word that is spoken. Subtitles, the timeline and exports show the writing ("2026 онд", "Sung Jin-Woo"); only the voice gets the reading."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

WORD = re.compile(r"\S+")
NONVERBAL = re.compile(r"\[[a-z]+(?:-[a-z]+)?\]")


def _k(w: str) -> str:
    return re.sub(r"\W", "", w.lower())


def origins(written: str, spoken: str) -> list[str]:
    """One entry per spoken word: the written text shown at it. A reading of several words shows its whole source at the first of them and "" at the rest."""
    a, b = WORD.findall(written), WORD.findall(spoken)
    out = [""] * len(b)
    for op, i1, i2, j1, j2 in SequenceMatcher(None, [_k(x) for x in a], [_k(x) for x in b], autojunk=False).get_opcodes():
        if op == "equal" or op == "replace" and i2 - i1 == j2 - j1:
            out[j1:j2] = a[i1:i2]
        elif op == "replace":
            out[j1] = " ".join(a[i1:i2])
        elif op == "delete" and b:  # written but not spoken: keep it with its neighbour, nothing the user wrote disappears
            k = max(0, j1 - 1)
            out[k] = " ".join(filter(None, [out[k], *a[i1:i2]])) if j1 else " ".join(filter(None, [*a[i1:i2], out[k]]))
        else:
            out[j1:j2] = [x if NONVERBAL.fullmatch(x) else "" for x in b[j1:j2]]
    return out


def displayed(written: str, spoken_parts: list[str]) -> list[str]:
    """The written text of each part, in order. A number read as a phrase stays whole in the part where the phrase begins."""
    o, out, k = origins(written, " ".join(spoken_parts)), [], 0
    for p in spoken_parts:
        n = len(WORD.findall(p))
        out.append(" ".join(x for x in o[k:k + n] if x) or p)
        k += n
    return out
