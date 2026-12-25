"""Finishing the sound of a narration. Every step can be left out and does nothing when the audio does not need it. The joined speech before mastering is kept
beside the result. Mastering changes how speech sounds, never what is said: a wrong word has to be spoken again (server/defects.py)."""
from __future__ import annotations

import numpy as np

from . import loudness, prosody

STEPS = ("dc", "highpass", "denoise", "eq", "deess", "compress", "loudness")
# eq: (Hz, dB, Q); low and high shelves carry "ls"/"hs". comp: (threshold under the target dB, ratio, attack ms, release ms)
PRESETS = {
    "natural": {"name": "Natural", "mn": "Байгалийн", "about": "Чанга сулыг л тэнцүүлнэ", "highpass": 60, "eq": [], "comp": None, "lufs": -16},
    "clean": {"name": "Clean Studio", "mn": "Цэвэр студи", "about": "Бүдгийг арилгаж, тод болгоно", "highpass": 75, "eq": [("ls", 180, -1.5, .7), (320, -1.5, 1.0), (3200, 2.0, .9), ("hs", 7500, 2.0, .7)], "comp": (8, 1.8, 12, 140), "lufs": -16},
    "podcast": {"name": "Podcast", "mn": "Подкаст", "about": "Ойрхон, дулаан, жигд", "highpass": 75, "eq": [(140, 1.5, .9), (350, -1.5, 1.0), (3000, 1.5, .9)], "comp": (10, 2.4, 10, 160), "lufs": -16},
    "audiobook": {"name": "Audiobook", "mn": "Аудио ном", "about": "Удаан сонсоход зөөлөн, чимээ багатай", "highpass": 70, "eq": [(300, -1.0, 1.0), (2800, 1.0, .8)], "comp": (8, 1.6, 20, 220), "lufs": -18},
    "cinematic": {"name": "Cinematic Narration", "mn": "Кино өгүүлэмж", "about": "Гүн, өргөн, тод", "highpass": 55, "eq": [("ls", 130, 2.0, .7), (380, -2.0, 1.0), (2600, 1.2, .8), ("hs", 8000, 1.5, .7)], "comp": (10, 2.2, 18, 200), "lufs": -16},
    "social": {"name": "Social Media", "mn": "Сошиал, Reels", "about": "Чанга, утсан дээр тод", "highpass": 95, "eq": [(250, -1.5, 1.0), (3400, 2.5, .8), ("hs", 7000, 1.5, .7)], "comp": (12, 3.0, 6, 110), "lufs": -14},
    "manhwa": {"name": "Manhwa Narration", "mn": "Манхва өгүүлэмж", "about": "Тод, эрчтэй, хөгжим дээр сонсогдоно", "highpass": 80, "eq": [(150, 1.2, .9), (350, -1.8, 1.0), (3000, 2.2, .8), ("hs", 7500, 1.0, .7)], "comp": (11, 2.6, 8, 130), "lufs": -16},
}
CEILING = -1.0


def biquad(f: float, db: float, q: float, sr: int, shape: str = "peak"):
    """RBJ cookbook filters."""
    a, w = 10 ** (db / 40), 2 * np.pi * f / sr
    c, al = np.cos(w), np.sin(w) / (2 * q)
    if shape == "peak":
        b, d = [1 + al * a, -2 * c, 1 - al * a], [1 + al / a, -2 * c, 1 - al / a]
    elif shape == "hp":
        b, d = [(1 + c) / 2, -(1 + c), (1 + c) / 2], [1 + al, -2 * c, 1 - al]
    else:
        s, r = (1 if shape == "ls" else -1), 2 * np.sqrt(a) * al
        b = [a * ((a + 1) - s * (a - 1) * c + r), s * 2 * a * ((a - 1) - s * (a + 1) * c), a * ((a + 1) - s * (a - 1) * c - r)]
        d = [(a + 1) + s * (a - 1) * c + r, -s * 2 * ((a - 1) + s * (a + 1) * c), (a + 1) + s * (a - 1) * c - r]
    return np.array(b) / d[0], np.array(d) / d[0]


def run(x: np.ndarray, *flt) -> np.ndarray:
    from scipy.signal import lfilter
    return lfilter(*flt, x)


def true_peak(x: np.ndarray) -> float:
    """dBTP by four times oversampling, in pieces so that an hour of audio does not fill the memory."""
    from scipy.signal import resample_poly
    top = 1e-9
    for i in range(0, len(x), 480000):
        top = max(top, float(np.abs(resample_poly(x[max(0, i - 64): i + 480064], 4, 1)).max()))
    return float(20 * np.log10(top))


def noise_db(x: np.ndarray, sr: int) -> tuple[float, float]:
    """(level of the quiet parts, level of loud speech) in dBFS"""
    e, _ = prosody.frames(x, sr, 10)
    if len(e) < 20:
        return -120.0, -120.0
    th = prosody.threshold(e)
    q = e[(e <= th) & (e > 1e-6)]  # inserted digital silence says nothing about the voice's own noise
    return (float(20 * np.log10(np.median(q))) if len(q) > 10 else -120.0), float(20 * np.log10(np.percentile(e, 95)))


def denoise(x: np.ndarray, sr: int, most_db: float = 9.0) -> np.ndarray:
    """Gentle spectral reduction: the noise is learned from the quiet parts, at most `most_db` is taken away, and the gain moves smoothly so no musical tones appear."""
    from scipy.ndimage import uniform_filter
    from scipy.signal import istft, stft
    _, _, Z = stft(x, sr, nperseg=1024, noverlap=768)
    P = np.abs(Z) ** 2
    lv = P.sum(0)
    q = (lv > 1e-12) & (lv <= np.percentile(lv[lv > 1e-12], 12)) if (lv > 1e-12).sum() > 40 else None
    if q is None or q.sum() < 5:
        return x
    N = P[:, q].mean(1, keepdims=True)
    g = np.sqrt(np.clip(1 - 1.5 * N / (P + 1e-14), 10 ** (-most_db / 10), 1))
    _, y = istft(Z * uniform_filter(g, (3, 5)), sr, nperseg=1024, noverlap=768)
    return y[: len(x)].astype(np.float32) if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y))).astype(np.float32)


def envelope(db: np.ndarray, attack: float, release: float) -> np.ndarray:
    """One-pole smoothing with different speeds up and down; db is per millisecond."""
    a, r, y, out = np.exp(-1 / max(attack, .1)), np.exp(-1 / max(release, .1)), 0.0, np.empty(len(db))
    for i, v in enumerate(db.tolist()):
        k = a if v < y else r
        y = v + k * (y - v)
        out[i] = y
    return out


def level_ms(x: np.ndarray, sr: int, win: int = 10) -> np.ndarray:
    n = sr // 1000
    k = -(-len(x) // n)
    p = (np.pad(x, (0, k * n - len(x))).reshape(k, n).astype(np.float64) ** 2).mean(1)
    c = np.concatenate([[0.0], np.cumsum(np.pad(p, (win // 2, win - win // 2)))])
    return 10 * np.log10(np.maximum((c[win:] - c[:-win])[:k] / win, 1e-12))


def spread(gain_db: np.ndarray, n: int, sr: int) -> np.ndarray:
    m = sr // 1000
    return 10 ** (np.interp(np.arange(n), np.arange(len(gain_db)) * m + m / 2, gain_db) / 20)


def compress(x: np.ndarray, sr: int, under: float, ratio: float, attack: float, release: float) -> np.ndarray:
    lv = level_ms(x, sr)
    th = float(np.percentile(lv[lv > lv.max() - 40], 95)) - under
    over, knee = lv - th, 6.0
    cut = np.where(over <= -knee / 2, 0, np.where(over >= knee / 2, over, (over + knee / 2) ** 2 / (2 * knee))) * (1 / ratio - 1)
    return (x * spread(envelope(cut, attack, release), len(x), sr)).astype(np.float32)


def deess(x: np.ndarray, sr: int, limit_db: float = -9.0, most_db: float = 6.0) -> tuple[np.ndarray, bool]:
    """Turns the 5-9 kHz band down only while it stands out against the whole voice. Untouched when nothing does."""
    from scipy.signal import butter, sosfiltfilt
    if sr < 20000:
        return x, False
    band = sosfiltfilt(butter(4, [5000, min(9500, sr / 2 - 500)], "bandpass", fs=sr, output="sos"), x)
    b, a = level_ms(band, sr), level_ms(x, sr)
    over = np.where(a > a.max() - 35, b - a - limit_db, 0)
    if float(np.percentile(over, 99)) <= 0:
        return x, False
    g = envelope(-np.clip(over * 0.7, 0, most_db), 1.5, 40)
    return (x + band * (spread(g, len(x), sr) - 1)).astype(np.float32), True


def to_loudness(x: np.ndarray, sr: int, target: float, ceiling: float = CEILING) -> np.ndarray:
    """Target loudness with the true peak, not only the samples, under the ceiling."""
    top = ceiling - 0.15
    for _ in range(4):
        y = loudness.to_target(x, sr, target, top)
        over = true_peak(y) - ceiling
        if over <= 0:
            return y
        top -= over + 0.05
    return (y * 10 ** (-max(0.0, true_peak(y) - ceiling) / 20)).astype(np.float32)


def master(x: np.ndarray, sr: int, preset: str, off: set[str] | frozenset = frozenset(), target: float | None = None) -> tuple[np.ndarray, dict]:
    """(audio, what was done and measured). `off`: steps the user switched off."""
    p, done = PRESETS[preset], []
    y = x.astype(np.float32)
    if not len(y) or float(np.abs(y).max()) < 1e-4:
        return y, {"preset": preset, "steps": [], "lufs": None, "true_peak": None}
    before = {"lufs": round(loudness.lufs(y, sr), 1), "true_peak": round(true_peak(y), 1)}
    noise, speech = noise_db(y, sr)
    if "dc" not in off and abs(float(y.mean())) > 2e-4:
        y = y - y.mean()
        done.append("dc")
    if "highpass" not in off and p["highpass"]:
        y = run(y, *biquad(p["highpass"], 0, .707, sr, "hp"))
        done.append("highpass")
    if "denoise" not in off and noise > -90 and speech - noise < 48:
        y = denoise(y, sr)
        done.append("denoise")
    if "eq" not in off and p["eq"]:
        for b in p["eq"]:
            shape, (f, g, q) = (b[0], b[1:]) if isinstance(b[0], str) else ("peak", b)
            y = run(y, *biquad(f, g, q, sr, shape))
        done.append("eq")
    if "deess" not in off:
        y, hit = deess(y, sr)
        done += ["deess"] * hit
    if "compress" not in off and p["comp"]:
        y = compress(y, sr, *p["comp"])
        done.append("compress")
    if "loudness" not in off:
        y = to_loudness(y, sr, float(target or p["lufs"]))
        done.append("loudness")
    return y.astype(np.float32), {"preset": preset, "steps": done, "before": before, "noise_db": round(noise, 1), "lufs": round(loudness.lufs(y, sr), 1), "true_peak": round(true_peak(y), 2)}


def match(x: np.ndarray, y: np.ndarray, sr: int) -> np.ndarray:
    """x at the loudness of y, for a fair comparison by ear."""
    g = 10 ** ((loudness.lufs(y, sr) - loudness.lufs(x, sr)) / 20)
    return (x * min(g, 0.98 / max(1e-6, float(np.abs(x).max())))).astype(np.float32)
