"""Reference-audio inspection (real measurements, no guesses)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf


def inspect(path: Path) -> dict:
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
    return {"duration_s": round(dur, 2), "sample_rate": sr, "peak": round(peak, 4),
            "rms_dbfs": round(20 * np.log10(rms + 1e-12), 1), "noise_floor_db": round(floor, 1),
            "snr_estimate_db": round(speech - floor, 1), "clipped_ratio": round(clipped, 5),
            "silence_ratio": round(float(np.mean(e_db < floor + 6)), 3), "warnings": warnings}
