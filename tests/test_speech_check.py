import sys
import types

import numpy as np

# server.jobs imports soundfile at module level; provide a stub if not installed in the test venv
sys.modules.setdefault("soundfile", types.ModuleType("soundfile"))
from server.jobs import concat, looks_like_speech, peak_normalize  # noqa: E402

SR = 24000


def test_hum_is_rejected():
    t = np.arange(SR * 3) / SR
    hum = 0.3 * np.sin(2 * np.pi * 8 * t).astype(np.float32) + 0.05  # low hum + DC, ~0 zero crossings
    ok, why = looks_like_speech(hum)
    assert not ok and "zcr" in why


def test_noisy_signal_passes():
    rng = np.random.default_rng(0)
    speechlike = (0.2 * rng.standard_normal(SR * 2)).astype(np.float32)
    assert looks_like_speech(speechlike)[0]


def test_nan_and_silence_rejected():
    assert not looks_like_speech(np.full(SR, np.nan, dtype=np.float32))[0]
    assert not looks_like_speech(np.zeros(SR, dtype=np.float32))[0]


def test_concat_inserts_pause_and_normalizes():
    a = np.ones(SR, dtype=np.float32) * 0.1
    y = concat([(a, 500), (a, 0)])
    assert abs(len(y) - (2 * SR + SR // 2)) < 10
    z = peak_normalize(y)
    assert abs(np.max(np.abs(z)) - 10 ** (-1 / 20)) < 1e-3
