"""Measures how a recording of speech sounds: tempo, pauses, pitch, level, noise, tone. Used for the reference and for our own audio alike, so numbers can be compared.
Everything is measured from the file. Words and syllables come from Mongolian recognition, which errs, so words/s and syllables/s are approximate.
A pause is a stretch of at least 120 ms at least 30 dB below the loud speech of that stretch (or below the noise floor + 6 dB).
Breath and silence cannot be told apart reliably by these means: pauses with audible noise in them are only counted as "breath-like".
Usage: audio_metrics.py <wav> [start end] ... prints JSON"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import loudness  # noqa: E402

HOP = 0.010


def frames_db(x: np.ndarray, sr: int, win: float = 0.025) -> np.ndarray:
    n, h = int(sr * win), int(sr * HOP)
    if len(x) < n:
        return np.array([-120.0])
    e = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    s = np.arange(0, len(x) - n + 1, h)
    return 10 * np.log10((e[s + n] - e[s]) / n + 1e-12)


def true_peak_db(x: np.ndarray) -> float:
    from scipy.signal import resample_poly
    return float(20 * np.log10(np.abs(resample_poly(x, 4, 1)).max() + 1e-12)) if len(x) else -120.0


def quiet(x: np.ndarray, sr: int) -> tuple[np.ndarray, float, float]:
    """frame is quiet?, threshold dB, loud-speech dB"""
    d = frames_db(x, sr)
    top, floor = float(np.percentile(d, 95)), float(np.percentile(d, 3))
    th = max(top - 30, min(floor + 6, top - 15))
    return d < th, th, top


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2].tolist(), e[1::2].tolist()))


def f0(x: np.ndarray, sr: int) -> np.ndarray:
    """Pitch of voiced frames by normalised autocorrelation (65-420 Hz, 40 ms frames, clarity over 0.6). Octave slips over 8 semitones from the median are dropped."""
    from scipy.signal import resample_poly
    y = resample_poly(x, 8000, sr) if sr != 8000 else x
    n, h, lo, hi = 512, 80, 8000 // 420, 8000 // 65
    if len(y) < n:
        return np.array([])
    fr = np.lib.stride_tricks.sliding_window_view(y, n)[::h] * np.hanning(n)
    e = (fr ** 2).sum(1)
    fr = fr[e > np.percentile(e, 95) * 10 ** -2.5]
    F = np.abs(np.fft.rfft(fr, 2 * n, axis=1)) ** 2
    ac = np.fft.irfft(F, axis=1)[:, :hi + 2]
    w = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(n), 2 * n)) ** 2)[:hi + 2]
    ac = ac / (ac[:, :1] + 1e-12) / (w / w[0])
    z = ac[:, lo:hi]
    peak = np.pad((z[:, 1:-1] > z[:, :-2]) & (z[:, 1:-1] >= z[:, 2:]), ((0, 0), (1, 1)))  # the first peak nearly as high as the highest: otherwise a period of two or three cycles wins
    good = peak & (z >= 0.88 * z.max(1, keepdims=True))
    k = np.where(good.any(1), good.argmax(1), z.argmax(1)) + lo
    i = np.arange(len(k))
    l, c, r = ac[i, k - 1], ac[i, k], ac[i, k + 1]
    f = 8000 / (k + np.clip(0.5 * (l - r) / (l - 2 * c + r - 1e-12), -0.5, 0.5))
    f = f[c > 0.6]
    return f[np.abs(12 * np.log2(f / np.median(f))) < 8] if len(f) else f


def measure(x: np.ndarray, sr: int, text: str | None = None, pitch: bool = True) -> dict:
    """text: what is said (known or recognised), for the tempo."""
    q, th, top = quiet(x, sr)
    d = frames_db(x, sr)
    r = runs(q)
    inner = [(a, b) for a, b in r if a > 0 and b < len(q) and (b - a) * HOP >= 0.12]
    lead = next((b for a, b in r if a == 0), 0) * HOP
    tail = next((b - a for a, b in r if b == len(q)), 0) * HOP
    dur = len(x) / sr
    talk = max(0.01, dur - lead - tail)
    spoken = max(0.01, talk - sum(b - a for a, b in inner) * HOP)
    ps = [round((b - a) * HOP, 2) for a, b in inner]
    sp, qu = d[~q], d[q]
    floor = float(np.median(qu)) if len(qu) else None
    breath = sum(float(np.percentile(d[a:b], 80)) > (floor or -120) + 8 and float(d[a:b].max()) < th for a, b in inner) if floor is not None else None
    S = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    tot = S[(f > 60) & (f < 11500)].sum() + 1e-20
    band = {n: round(100 * float(S[(f >= a) & (f < b)].sum() / tot), 2) for n, a, b in (("60-250", 60, 250), ("250-2k", 250, 2000), ("2k-5k", 2000, 5000), ("5k-11k", 5000, 11500))}
    sib = 10 * np.log10(S[(f >= 5000) & (f < 9000)].sum() / (S[(f >= 1000) & (f < 4000)].sum() + 1e-20) + 1e-12)
    out = {"seconds": round(dur, 2), "speech_s": round(spoken, 2), "lufs": round(loudness.lufs(x, sr), 1), "true_peak_db": round(true_peak_db(x), 2), "clipped_pct": round(100 * float(np.mean(np.abs(x) >= 0.999)), 4), "dc": round(float(x.mean()), 5),
           "noise_floor_db": floor and round(floor, 1), "speech_minus_floor_db": floor and round(top - floor, 1), "level_range_db": round(float(np.percentile(sp, 95) - np.percentile(sp, 10)), 1) if len(sp) else None,
           "bands_pct": band, "sibilance_db": round(float(sib), 1), "lead_s": round(lead, 2), "tail_s": round(tail, 2), "pauses": {"n": len(ps), "median_s": round(float(np.median(ps)), 2) if ps else None, "min_s": min(ps, default=None), "max_s": max(ps, default=None), "all_s": ps, "breath_like": breath},
           "pause_share_pct": round(100 * (talk - spoken) / talk, 1),
           "end_drop_db": round(top - float(d[-3:].mean()), 1)}  # how far the level has fallen at the very end; a word cut off ends loud
    if pitch:
        p = f0(x, sr)
        if len(p) > 20:
            st = 12 * np.log2(p / np.median(p))
            out["f0"] = {"median_hz": round(float(np.median(p)), 1), "sd_semitones": round(float(st.std()), 2), "p5_p95_semitones": [round(float(v), 1) for v in np.percentile(st, [5, 95])], "voiced_s": round(len(p) * 0.01, 2)}
    if text:
        w = re.findall(r"[а-яёөү]+", text.lower())
        syl = len(re.findall(r"(?:[аоуэөүиыеёюя]|ай|ой|уй|эй|үй)+", " ".join(w)))
        out |= {"words": len(w), "words_per_s": round(len(w) / talk, 2), "syllables_per_s": round(syl / talk, 2), "syllables_per_s_without_pauses": round(syl / spoken, 2)}
    return out


def load(path, a: float = 0, b: float | None = None) -> tuple[np.ndarray, int]:
    import soundfile as sf
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(1)
    return x[int(a * sr): int(b * sr) if b else None], sr


if __name__ == "__main__":
    a = [float(v) for v in sys.argv[2:]]
    for s, e in (zip(a[::2], a[1::2]) if a else [(0, None)]):
        print(json.dumps({"from": s, "to": e} | measure(*load(sys.argv[1], s, e)), ensure_ascii=False))
