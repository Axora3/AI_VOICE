"""Does a long narration sound like one person from beginning to end? Level, pace, pitch and timbre of every part against the others of the same voice.
It only marks parts for a person to listen to. Nothing is replaced because of a number."""
from __future__ import annotations

import re

import numpy as np

LIMIT = {"level": 4.0, "pace": 0.35, "pitch": 0.18, "timbre": 0.22}   # dB, share, share, cosine
WHY = {"level": ("сул", "чанга"), "pace": ("удаан", "хурдан"), "pitch": ("нам", "өндөр"), "timbre": ("өөр өнгөтэй", "")}


def pitch(w: np.ndarray, sr: int) -> float | None:
    """Median fundamental frequency of the voiced frames (autocorrelation, 60-400 Hz)."""
    n, hop = int(0.04 * sr), int(0.02 * sr)
    if len(w) < 5 * n:
        return None
    fr = np.lib.stride_tricks.sliding_window_view(w, n)[::hop]
    e = np.sqrt((fr ** 2).mean(1))
    fr = fr[e > 0.25 * np.percentile(e, 95)][:600]
    fr = (fr - fr.mean(1, keepdims=True)) * np.hanning(n)
    ac = np.fft.irfft(np.abs(np.fft.rfft(fr, 2 * n)) ** 2)[:, :n]
    win = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(n), 2 * n)) ** 2)[:n]
    ac = ac / np.maximum(ac[:, :1], 1e-12) / np.maximum(win / win[0], 0.05)
    lo, hi = int(sr / 400), int(sr / 60)
    band = ac[:, lo:hi]
    # every multiple of the period fits as well, so the shortest peak that is nearly as good as the best one is the pitch
    peak = (band >= 0.88 * band.max(1, keepdims=True)) & (band >= ac[:, lo - 1:hi - 1]) & (band >= ac[:, lo + 1:hi + 1])
    k = np.where(peak.any(1), peak.argmax(1), band.argmax(1)) + lo
    good = ac[np.arange(len(k)), k] > 0.5
    return round(float(np.median(sr / k[good])), 1) if good.sum() >= 5 else None


def measure(w: np.ndarray, sr: int, text: str) -> dict:
    from .loudness import lufs
    letters = len(re.sub(r"\[[^\]]*\]|[^\w]", "", text))
    e = np.sqrt((w[: len(w) // 240 * 240].reshape(-1, 240) ** 2).mean(1)) if len(w) >= 240 else np.zeros(1)
    voiced = float((e > 0.05 * max(float(e.max()), 1e-9)).sum() * 240 / sr)
    return {"level": round(lufs(w, sr), 1), "pace": round(letters / voiced, 2) if voiced > 0.4 and letters >= 12 else None, "pitch": pitch(w, sr), "seconds": round(len(w) / sr, 2)}


def compare(parts: list[dict]) -> dict:
    """parts: idx, voice, start, level, pace, pitch, seconds, emb (array or None). Marks outliers per voice and summarises the thirds."""
    marks: dict[int, list[dict]] = {}
    for v in dict.fromkeys(p["voice"] for p in parts):
        mine = [p for p in parts if p["voice"] == v]
        embs = [p["emb"] for p in mine if p.get("emb") is not None]
        if len(embs) >= 3:
            c = np.mean(embs, 0)
            c = c / np.linalg.norm(c)
            for p in mine:
                p["timbre"] = round(float(p["emb"] @ c), 3) if p.get("emb") is not None else None
        for k in ("level", "pace", "pitch", "timbre"):
            x = [p[k] for p in mine if p.get(k) is not None and p["seconds"] >= 1]
            if len(x) < 3:
                continue
            mid = float(np.median(x))
            spread = 1.4826 * float(np.median(np.abs(np.array(x) - mid)))
            for p in mine:
                if p.get(k) is None or p["seconds"] < 1:
                    continue
                d = p[k] - mid
                size = abs(d) if k in ("level", "timbre") else abs(d) / max(mid, 1e-9)
                if size > LIMIT[k] and abs(d) > 3 * spread and not (k == "timbre" and d > 0):
                    marks.setdefault(p["idx"], []).append({"what": k, "text": WHY[k][d > 0], "value": p[k], "usual": round(mid, 2)})
    end = max((p["start"] for p in parts), default=0) + 1e-6
    thirds = []
    for name, a, b in (("Эхлэл", 0, 1 / 3), ("Дунд", 1 / 3, 2 / 3), ("Төгсгөл", 2 / 3, 1.01)):
        q = [p for p in parts if a <= p["start"] / end < b]
        thirds.append({"name": name, "parts": len(q)} | {k: round(float(np.median(x)), 2) if (x := [p[k] for p in q if p.get(k) is not None]) else None for k in ("level", "pace", "pitch", "timbre")})
    return {"marks": marks, "thirds": thirds, "parts": len(parts), "with_timbre": sum(p.get("emb") is not None for p in parts)}
