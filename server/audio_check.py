"""Reference-audio inspection (real measurements, no guesses)."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def speech_spans(y: np.ndarray, sr: int, **opt) -> list[dict] | None:
    """Silero VAD (bundled with faster-whisper). None when it is not available, never a guess."""
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr, 16000)
        w = resample_poly(y, 16000 // g, sr // g).astype(np.float32) if sr != 16000 else y.astype(np.float32)
        return [{"start": t["start"] / 16000, "end": t["end"] / 16000} for t in get_speech_timestamps(w, VadOptions(**({"min_silence_duration_ms": 300, "speech_pad_ms": 60} | opt)))]
    except Exception:
        return None


def fingerprint(y: np.ndarray, sr: int, bands: int = 8, frames: int = 48) -> list[int]:
    """Coarse time-frequency picture. The same recording matches even after a change of volume; two readings of one sentence do not."""
    n = max(256, len(y) // (frames * 2))
    k = max(1, len(y) // n)
    S = np.abs(np.fft.rfft(y[: k * n].reshape(k, n) * np.hanning(n), axis=1)) ** 2
    edges = np.geomspace(100, min(7600, sr / 2 - 1), bands + 1) / (sr / 2) * (S.shape[1] - 1)
    B = np.array([[S[int(i * k / frames):max(int(i * k / frames) + 1, int((i + 1) * k / frames)), int(edges[b]):max(int(edges[b]) + 1, int(edges[b + 1]))].mean() for b in range(bands)] for i in range(frames)])
    L = np.log(B + B.max() * 1e-6 + 1e-20)
    L = (L - L.mean()) / (L.std() + 1e-9)
    return np.round(L * 20).astype(int).ravel().tolist()


def same_recording(a: list[int], b: list[int], limit: float = 0.94) -> bool:
    return len(a) == len(b) and float(np.corrcoef(a, b)[0, 1]) > limit


def hum(y: np.ndarray, sr: int) -> float:
    """Share of the energy at the mains frequency (45-65 Hz). A voice has next to nothing there; a badly plugged microphone has most of its sound there."""
    if len(y) < sr // 2:
        return 0.0
    p, f = np.abs(np.fft.rfft(y - y.mean())) ** 2, np.fft.rfftfreq(len(y), 1 / sr)
    return round(float(p[(f > 45) & (f < 65)].sum() / max(p.sum(), 1e-12)), 3)


def inspect(path: Path) -> dict:
    import soundfile as sf
    wav, sr = sf.read(str(path), dtype="float32", always_2d=True)
    y = wav.mean(axis=1)
    dur = len(y) / sr if sr else 0.0
    a = np.abs(y)
    peak = float(a.max()) if a.size else 0.0
    rms = float(np.sqrt(np.mean(y ** 2))) if a.size else 0.0
    # frame energy (25 ms) to estimate noise floor and silence share
    f = max(1, int(sr * 0.025))
    n = len(y) // f
    frames = y[: n * f].reshape(n, f) if n else np.zeros((1, 1))
    e_db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    floor = float(np.percentile(e_db, 10)) if e_db.size else -100.0
    speech = float(np.percentile(e_db, 90)) if e_db.size else -100.0
    clipped = float(np.mean(a >= 0.999)) if a.size else 0.0
    warnings = []
    if dur < 3:
        warnings.append("Хэт богино: 3 секундээс урт бичлэг шаардлагатай")
    if dur > 20:
        warnings.append("20 секундээс урт хэсгийг тайрсан")
    if clipped > 0.001:
        warnings.append("Clipping илэрлээ — микрофоны түвшинг бууруулна уу")
    if speech - floor < 20:
        warnings.append("Дуу чимээ ихтэй (SNR бага) — нам гүм орчинд бичнэ үү")
    if peak < 0.05:
        warnings.append("Дуу хэт сул")
    sp = speech_spans(y, sr) if dur >= 0.3 else None
    speech_s = round(sum(t["end"] - t["start"] for t in sp), 2) if sp is not None else None
    if speech_s is not None and dur >= 1 and speech_s < 0.35 * dur:
        warnings.append("Яриа бага, чимээгүй хэсэг их байна")
    return {"speech_s": speech_s, "hum": hum(y, sr), "fingerprint": fingerprint(y, sr) if dur >= 0.3 else [], "duration_s": round(dur, 2), "sample_rate": sr, "peak": round(peak, 4),
            "rms_dbfs": round(20 * np.log10(rms + 1e-12), 1), "noise_floor_db": round(floor, 1),
            "snr_estimate_db": round(speech - floor, 1), "clipped_ratio": round(clipped, 5),
            "silence_ratio": round(float(np.mean(e_db < floor + 6)), 3), "warnings": warnings}
