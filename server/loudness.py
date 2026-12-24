"""Integrated loudness (ITU-R BS.1770-4, mono) and gain to a target, with a true limit on peaks. Checked against FFmpeg ebur128 in tests."""
from __future__ import annotations

import numpy as np


def _biquad(x: np.ndarray, b, a) -> np.ndarray:
    from scipy.signal import lfilter
    return lfilter(b, a, x)


def _k_weight(x: np.ndarray, sr: int) -> np.ndarray:
    """High shelf and high pass of BS.1770, recomputed for this sample rate."""
    for kind, f0, g, q in (("shelf", 1681.974450955533, 3.999843853973347, 0.7071752369554196), ("hp", 38.13547087602444, 0.0, 0.5003270373238773)):
        k = np.tan(np.pi * f0 / sr)
        if kind == "shelf":
            vh = 10 ** (g / 20)
            vb = vh ** 0.4996667741545416
            a0 = 1 + k / q + k * k
            b = np.array([vh + vb * k / q + k * k, 2 * (k * k - vh), vh - vb * k / q + k * k]) / a0
        else:
            a0 = 1 + k / q + k * k
            b = np.array([1.0, -2.0, 1.0])
        x = _biquad(x, b, np.array([1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]))
    return x


def lufs(w: np.ndarray, sr: int) -> float:
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(w) < n:
        w = np.pad(w, (0, n - len(w)))
    e = np.concatenate([[0.0], np.cumsum(_k_weight(w.astype(np.float64), sr) ** 2)])
    s = np.arange(0, len(w) - n + 1, hop)
    z = (e[s + n] - e[s]) / n
    loud = -0.691 + 10 * np.log10(z + 1e-12)
    keep = z[loud > -70]
    if not len(keep):
        return -70.0
    keep = z[(loud > -70) & (loud > -0.691 + 10 * np.log10(keep.mean()) - 10)]
    return float(-0.691 + 10 * np.log10(keep.mean()))


def _limit(y: np.ndarray, sr: int, top: float) -> np.ndarray:
    f = max(1, sr // 1000)  # gain is decided per millisecond, then interpolated
    n = -(-len(y) // f)
    top_in = np.abs(np.pad(y, (0, n * f - len(y)))).reshape(n, f).max(1)
    need = np.minimum(1.0, top / np.maximum(top_in, 1e-9))
    need = np.lib.stride_tricks.sliding_window_view(np.pad(need, 5, constant_values=1.0), 11).min(1)  # 5 ms ahead and behind
    rel, g, out = float(np.exp(-1 / 80)), 1.0, np.empty(n)
    for i, v in enumerate(need.tolist()):  # instant down, slow up
        g = min(v, 1 - (1 - g) * rel)
        out[i] = g
    gain = np.interp(np.arange(len(y)), np.arange(n) * f + f / 2, out)
    return np.clip(y * gain, -top, top).astype(np.float32)


def to_target(w: np.ndarray, sr: int, target: float, ceiling_db: float = -1.0) -> np.ndarray:
    """Gain to the target loudness. Peaks above the ceiling are turned down smoothly (5 ms look-ahead, 80 ms release), never clipped.
    Limiting takes some loudness away, so the gain is corrected until the result itself measures right."""
    gain, top = target - lufs(w, sr), 10 ** (ceiling_db / 20)
    for _ in range(12):
        y = w * 10 ** (gain / 20)
        if np.abs(y).max() <= top:
            return y.astype(np.float32)
        y = _limit(y, sr, top)
        miss = target - lufs(y, sr)
        if abs(miss) < 0.2:
            break
        gain += max(-6, min(12, miss * (1.3 if miss > 0 else 1)))
    return y
