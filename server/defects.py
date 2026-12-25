"""What can be heard to be wrong with a piece of generated speech, measured from the sound itself and from recognition. Serious: worth another reading without asking.
Doubt: a person should listen. What cannot be measured reliably here (a robotic or metallic sound, wrong stress) is only ever called a suspicion."""
from __future__ import annotations

import re

import numpy as np

from . import prosody

SERIOUS = ("silent", "missing", "repeated", "invented", "cut_end", "clipping", "length")
FLAGS = {"silent": "Яриа сонсогдсонгүй", "missing": "Үг дутуу", "repeated": "Давтсан", "invented": "Бичвэрт байхгүй үг", "doubt": "Дуудлага сэжигтэй", "cut_end": "Төгсгөл нь тасарсан байж магадгүй", "clipping": "Дуу тасарсан (clipping)",
         "length": "Урт нь хэвийн бус", "noise": "Шуугиантай", "level": "Түвшин бусдаас зөрүүтэй", "flat": "Нэг хэвийн, робот мэт байж магадгүй", "harsh": "Металл, хурц чимээтэй байж магадгүй", "tone": "Хоолойн өнгө өөрчлөгдсөн байж магадгүй", "not_heard": "Танигч ажиллаагүй, өөрөө сонсоно уу"}
SYLLABLE = re.compile(r"(?:[аоуэөүиыеёюя]|ай|ой|уй|эй|үй)+")


def syllables(text: str) -> int:
    return len(SYLLABLE.findall(re.sub(r"[^а-яёөү ]", " ", text.lower())))


def sound(w: np.ndarray, sr: int, text: str) -> dict:
    """{"flags": [...], "numbers": {...}}. Limits were set on the development text and the voice previews, never on the held-out sentences."""
    out, m = [], {}
    if not len(w) or float(np.abs(w).max()) < 0.01:
        return {"flags": ["silent"], "numbers": {}}
    e, n = prosody.frames(w, sr)
    db = 20 * np.log10(e + 1e-9)
    top = float(np.percentile(db, 95))
    a, b = prosody.speech_bounds(w, sr)
    m["clipped"] = round(float(np.mean(np.abs(w) >= 0.998)), 5)
    if m["clipped"] > 0.0005:
        out.append("clipping")
    # a finished word fades; a word that was cut is still loud where the file ends
    last = db[-6:] if len(db) >= 6 else db
    m["end_drop_db"] = round(top - float(last.mean()), 1)
    if m["end_drop_db"] < 24:
        out.append("cut_end")
    spoken = max(0.05, (b - a) / sr)
    k = syllables(text)
    if k >= 4:
        m["syllables_per_s"] = round(k / spoken, 2)
        if not 1.6 <= m["syllables_per_s"] <= 9.5:
            out.append("length")
    quiet = db[db < 20 * np.log10(prosody.threshold(e) + 1e-9)]
    if len(quiet) >= 10:
        m["noise_below_speech_db"] = round(top - float(np.median(quiet)), 1)
        noisy = m["noise_below_speech_db"] < 32
    else:  # never quiet: noise when the weakest frames have no tone in them, otherwise simply speech without a pause
        k = max(8, len(db) // 10)
        weak = np.stack([w[i * n: i * n + n] for i in np.argsort(db)[:k]])
        P = np.abs(np.fft.rfft(weak * np.hanning(n), axis=1)).mean(0)[1:] ** 2 + 1e-14
        m["flatness"] = round(float(np.exp(np.log(P).mean()) / P.mean()), 3)
        noisy = m["flatness"] > 0.4
    if noisy:
        out = [x for x in out if x != "cut_end"] + ["noise"]  # over a noise that never stops the end cannot be judged
    if spoken > 1.2:
        S = np.abs(np.fft.rfft(w[a:b] * np.hanning(b - a))) ** 2
        f = np.fft.rfftfreq(b - a, 1 / sr)
        m["hiss_db"] = round(float(10 * np.log10(S[(f > 5000) & (f < 10000)].sum() / (S[(f > 300) & (f < 3000)].sum() + 1e-20) + 1e-12)), 1)
        if m["hiss_db"] > 3:
            out.append("harsh")
    return {"flags": out, "numbers": m}


def words(text: str, heard: str) -> list[str]:
    """Missing, repeated and invented words from recognition. Letters are aligned, not words: recognition joins and splits words freely."""
    from .verify import judge
    flags = [x for x in judge(text, heard)["flags"]]
    a = re.sub(r"[^а-яёөү ]", "", text.lower().replace("-", " ")).split()
    s, t = "".join(a), re.sub(r"[^а-яёөү]", "", heard.lower())
    if t and "silent" not in flags:
        gone, extra = align(a, s, t)
        # a word counts as lost when nothing of it was heard and its neighbours were
        if any(len(x) > 2 and g >= 0.75 * len(x) for x, g in zip(a, gone)) and "missing" not in flags:
            flags.append("missing")
        if extra >= 6 and extra > 0.18 * len(s) and "repeated" not in flags:
            flags.append("invented")
    if len(flags) > 1 and "doubt" in flags:
        flags.remove("doubt")
    return flags


def align(ws: list[str], a: str, b: str) -> tuple[list[int], int]:
    """(letters of each word that were not heard, longest run of letters heard that nobody wrote)"""
    own = [i for i, w in enumerate(ws) for _ in w]
    d = [list(range(len(b) + 1))]
    for i, x in enumerate(a, 1):
        p = d[-1]
        r = [i]
        for j, y in enumerate(b, 1):
            r.append(min(p[j] + 1, r[j - 1] + 1, p[j - 1] + (x != y)))
        d.append(r)
    gone, run, longest, i, j = [0] * len(ws), 0, 0, len(a), len(b)
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            i, j, run = i - 1, j - 1, 0
        elif i and d[i][j] == d[i - 1][j] + 1:
            gone[own[i - 1]] += 1
            i -= 1
        else:
            j, run = j - 1, run + 1
            longest = max(longest, run)
    return gone, longest


def serious(flags) -> bool:
    return any(f in SERIOUS for f in flags)
