"""Listen to what was just spoken and read it again when words are lost. Mongolian CTC recogniser on the CPU, so the GPU stays free for speech.
The recogniser makes mistakes itself: it only chooses between takes, its number is never shown as the quality of the voice."""
from __future__ import annotations

import logging
import re
import threading
import time

import numpy as np

log = logging.getLogger("mvs.verify")
MODEL, REV = "bayartsogt/wav2vec2-large-xlsr-mongolian", "b615fb8829bce4a3921bc2f2b9984e894f192951"
GOOD = 0.08   # clear enough: no further take
IDLE_S = 300


def letters(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^а-яёөү ]", " ", re.sub(r"\[[^\]]*\]", " ", t.lower()))).strip()


def distance(a: str, b: str) -> float:
    a, b = letters(a), letters(b)
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1] / max(1, len(a))


FLAGS = {"silent": "Яриа сонсогдсонгүй", "missing": "Үг дутуу", "repeated": "Давтсан", "doubt": "Дуудлага сэжигтэй"}


def edits(a: list, b: list) -> tuple[int, int, int]:
    """Smallest number of (missing, extra, changed) that turns a into b."""
    prev = [(j, 0, j, 0) for j in range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        cur = [(i, i, 0, 0)]
        for j, y in enumerate(b, 1):
            d, u, l = prev[j - 1], prev[j], cur[j - 1]
            best = d if x == y else min((d[0] + 1, d[1], d[2], d[3] + 1), (u[0] + 1, u[1] + 1, u[2], u[3]), (l[0] + 1, l[1], l[2] + 1, l[3]))
            cur.append(best)
        prev = cur
    return prev[-1][1:]


def judge(text: str, heard: str) -> dict:
    """What the recogniser noticed. `score` chooses between takes; the flags ask a person to listen, they are not a verdict."""
    a, b = letters(text), letters(heard)
    wa, wb = a.split(), b.split()
    cer = distance(text, heard)
    miss, extra, sub = edits(wa, wb)
    flags = []
    if not b or len(b) < 0.15 * len(a):
        flags.append("silent")
    else:
        near = lambda x, y: x == y or distance(x, y) <= 0.34
        if len(a) >= 12 and len(b) < 0.8 * len(a) and miss:
            flags.append("missing")
        twice = any(len("".join(wb[i:i + n])) > 2 and all(near(p, q) for p, q in zip(wb[i:i + n], wb[i + n:i + 2 * n])) and not any(all(near(p, q) for p, q in zip(wa[k:k + 2 * n], wb[i:i + 2 * n])) for k in range(len(wa) - 2 * n + 1))
                    for n in (1, 2, 3, 4) for i in range(len(wb) - 2 * n + 1))
        if twice and len(b) > 1.08 * len(a) or len(b) > 1.4 * len(a) + 4:
            flags.append("repeated")
        if not flags and cer > 0.2:
            flags.append("doubt")
    return {"score": round(cer, 4), "wer": round((miss + extra + sub) / max(1, len(wa)), 4), "heard": heard, "flags": flags}


class Checker:
    def __init__(self):
        self._m = self._p = None
        self._lock, self._used = threading.Lock(), 0.0

    def available(self) -> bool:
        try:
            from huggingface_hub import try_to_load_from_cache
            return isinstance(try_to_load_from_cache(MODEL, "config.json", revision=REV), str)
        except Exception:
            return False

    def error(self, wav: np.ndarray, text: str, sr: int = 24000) -> float | None:
        """Share of letters heard differently; None when there is nothing to compare."""
        r = self.report(wav, text, sr)
        return r and r["score"]

    def report(self, wav: np.ndarray, text: str, sr: int = 24000) -> dict | None:
        if len(letters(text)) < 4 or not self.available():
            return None
        import torch
        import torchaudio
        with self._lock:
            if self._m is None:
                from .engine_base import IMPORTS
                with IMPORTS:
                    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
                self._p = Wav2Vec2Processor.from_pretrained(MODEL, revision=REV, local_files_only=True)
                self._m = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REV, local_files_only=True).eval()
                threading.Thread(target=self._watch, daemon=True).start()
            w = torchaudio.functional.resample(torch.from_numpy(np.ascontiguousarray(wav, dtype=np.float32)), sr, 16000).numpy()
            with torch.inference_mode():
                heard = self._p.batch_decode(self._m(self._p(w, sampling_rate=16000, return_tensors="pt").input_values).logits.argmax(-1))[0]
            self._used = time.time()
        return judge(text, heard) | {"asr": MODEL.split("/")[1]}

    def _watch(self) -> None:
        while True:
            time.sleep(20)
            with self._lock:
                if time.time() - self._used > IDLE_S:
                    self._m = self._p = None
                    return


def best_take(render, check, takes: int):
    """render(k) -> wave, check(wave) -> error or None. Stops at the first clear take; returns (wave, error, takes used)."""
    best = None
    for k in range(max(1, takes)):
        w = render(k)
        e = check(w) if takes > 1 else None
        if best is None or (e is not None and best[1] is not None and e < best[1]):
            best = (w, e)
        if e is None or e <= GOOD:
            return *best, k + 1
    return *best, takes
