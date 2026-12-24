"""Sound effects computed here from noise and sine waves. No recording is used, so there is no licence to keep. 24 kHz mono, about -23 dBFS RMS.

Only effects that can honestly be synthesised are offered; the other effect tags stay unsupported.
"""
from __future__ import annotations

import numpy as np

SR = 24000


def _t(s: float) -> np.ndarray:
    return np.arange(int(s * SR)) / SR


def _band(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(2, [lo, min(hi, SR / 2 - 200)], "band", fs=SR, output="sos"), x)


def _hit(r, at: float, total: float, f: float, decay: float, noise: float, lo=60, hi=900) -> np.ndarray:
    t = _t(total) - at
    e = np.where(t >= 0, np.exp(-np.clip(t, 0, None) / decay), 0)
    return e * (np.sin(2 * np.pi * f * np.clip(t, 0, None) * (1 + 0.6 * np.exp(-np.clip(t, 0, None) * 30))) + noise * _band(r.standard_normal(len(t)), lo, hi) * 3)


def rain(r):
    t = _t(3.0)
    base = _band(r.standard_normal(len(t)), 700, 9000) * 0.5
    for at in r.uniform(0, 2.9, 240):  # single drops over the hiss
        i, n = int(at * SR), int(0.012 * SR)
        f = r.uniform(1500, 6000)
        base[i:i + n] += (np.sin(2 * np.pi * f * np.arange(n) / SR) * np.exp(-np.arange(n) / (0.0025 * SR)) * r.uniform(0.3, 1.2))[: len(base) - i]
    return base


def wind(r):
    t = _t(3.0)
    x = r.standard_normal(len(t))
    m = 0.5 + 0.5 * np.sin(2 * np.pi * 0.35 * t + 1) * np.sin(2 * np.pi * 0.9 * t)
    return _band(x, 120, 500) * (0.4 + m) + _band(x, 500, 1100) * m ** 2


def thunder(r):
    t = _t(3.5)
    e = np.exp(-t / 0.9) * (1 + 0.7 * np.abs(_band(r.standard_normal(len(t)), 1, 6)) / 0.02 * 0.05)
    crack = np.exp(-t / 0.05) * _band(r.standard_normal(len(t)), 400, 5000)
    return _band(r.standard_normal(len(t)), 25, 180) * e * 5 + crack


def heartbeat(r):
    return sum(_hit(r, 0.1 + k * 0.85, 2.7, 52, 0.09, 0.15) + 0.7 * _hit(r, 0.1 + k * 0.85 + 0.28, 2.7, 64, 0.07, 0.15) for k in range(3))


def clock(r):
    return sum(_hit(r, 0.1 + k * 0.5, 2.6, 2400 if k % 2 else 3100, 0.006, 0.5, 1500, 8000) for k in range(5))


def phone(r):
    t = _t(2.6)
    on = ((t % 1.3) < 0.8).astype(float)
    trill = np.where(np.sin(2 * np.pi * 20 * t) > 0, np.sin(2 * np.pi * 1320 * t), np.sin(2 * np.pi * 1050 * t))
    return on * trill


def steps(r):
    return sum(_hit(r, 0.1 + k * 0.55, 2.4, 85 + 12 * (k % 2), 0.035, 0.9, 150, 1800) for k in range(4))


def door(r):
    return _hit(r, 0.05, 1.0, 70, 0.10, 0.9, 80, 1500) * 1.3 + 0.35 * _hit(r, 0.13, 1.0, 900, 0.012, 1.0, 800, 5000)


def explosion(r):
    t = _t(2.8)
    x = r.standard_normal(len(t))
    return np.exp(-t / 0.55) * (_band(x, 25, 250) * 5 + _band(x, 250, 3000) * np.exp(-t / 0.15) * 2)


def hooves(r):
    return sum(_hit(r, 0.1 + k * 0.62 + d, 2.8, 420 - 60 * i, 0.018, 0.8, 300, 2500) * (1 - 0.15 * i) for k in range(4) for i, d in enumerate((0, 0.13, 0.29)))


def fire(r):
    t = _t(3.0)
    x = _band(r.standard_normal(len(t)), 80, 700) * 0.35
    for at in r.uniform(0, 2.95, 70):
        i, n = int(at * SR), int(r.uniform(0.002, 0.012) * SR)
        x[i:i + n] += (r.standard_normal(n) * np.exp(-np.arange(n) / (n / 4)) * r.uniform(0.6, 2.5))[: len(x) - i]
    return x


EFFECTS = {"бороо": rain, "салхи": wind, "аянга": thunder, "зүрхний цохилт": heartbeat, "цаг": clock, "утасны дуу": phone, "алхаа": steps, "хаалга хаагдах": door,
           "дэлбэрэлт": explosion, "морины төвөргөөн": hooves, "гал шатах": fire}


def render(name: str) -> np.ndarray:
    x = np.asarray(EFFECTS[name](np.random.default_rng(7)), np.float64)
    n = int(0.03 * SR)
    x[:n] *= np.linspace(0, 1, n)
    x[-4 * n:] *= np.linspace(1, 0, 4 * n)
    x *= 10 ** (-23 / 20) / max(float(np.sqrt(np.mean(x ** 2))), 1e-9)
    return (x * min(1.0, 0.85 / float(np.abs(x).max()))).astype(np.float32)
