"""V2.4: pauses as heard, defects, mastering. Signals are made here, no model needed."""
import numpy as np
import pytest

pytest.importorskip("scipy")
from server import defects, loudness, master, prosody  # noqa: E402

SR = 24000


def voice(sec=1.0, f=140, fade=0.12, lead=0.0, tail=0.0, noise=0.0, amp=0.3):
    t = np.arange(int(sec * SR)) / SR
    y = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 12)) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t) ** 2) * amp / 2
    n = int(fade * SR)
    if n:
        y[-n:] *= np.linspace(1, 0, n) ** 2
        y[: n // 4] *= np.linspace(0, 1, n // 4)
    y = np.concatenate([np.zeros(int(lead * SR)), y, np.zeros(int(tail * SR))])
    return (y + noise * np.random.default_rng(1).standard_normal(len(y))).astype(np.float32)


def heard(y):
    """longest quiet stretch in ms"""
    e, n = prosody.frames(y, SR)
    q = np.r_[0, (e <= prosody.threshold(e)).astype(int), 0]
    d = np.flatnonzero(np.diff(q))
    r = [(a, b) for a, b in zip(d[::2], d[1::2]) if a > 0 and b < len(e)]
    return max(((b - a) * 5 for a, b in r), default=0)


@pytest.mark.parametrize("tail,lead", [(0.0, 0.0), (0.2, 0.2), (0.05, 0.3), (0.5, 0.01)])
@pytest.mark.parametrize("want", [160, 430, 850])
def test_the_pause_that_is_heard_is_the_one_that_was_asked_for(tail, lead, want):
    a, b = prosody.tidy(voice(tail=tail), SR), prosody.tidy(voice(lead=lead), SR)
    y = prosody.join([(a, prosody.missing_gap(a, b, SR, want)), (b, 0)], SR)
    assert abs(heard(y) - want) <= 25


@pytest.mark.parametrize("noise", [0, 0.0004])
def test_speech_is_never_cut(noise):
    w = voice(1.0, tail=0.4, lead=0.3, noise=noise)
    a, b = prosody.speech_bounds(w, SR)
    y = prosody.tidy(w, SR)
    s = a - int(prosody.HEAD * SR)
    assert np.allclose(y[a - s: b - s], w[a:b]) and len(y) < len(w) - 0.4 * SR
    loud = voice(1.0, fade=0)  # speech right up to both edges stays complete
    assert len(prosody.tidy(loud, SR)) >= len(loud) - SR * 0.01


def test_joint_has_no_click():
    a, b = prosody.tidy(voice(tail=0.2, noise=0.001), SR), prosody.tidy(voice(lead=0.2, noise=0.001), SR)
    y = prosody.join([(a, 200), (b, 0)], SR)
    j = len(a)
    assert np.abs(np.diff(y[j - 200: j + int(.2 * SR) + 200])).max() < 0.01


def test_kinds_and_ranges():
    k = prosody.kind
    assert [k("Тэр ирэв."), k("Хэн бэ?"), k("Би мэдэхгүй…"), k("Тийм,"), k("Нэг зүйл:"), k('"Хэн бэ?"'), k("Яв!"), k("Тэгээд...")] == ["sentence", "question", "drama", "comma", "phrase", "question", "sentence", "drama"]
    assert k("Тэр ирэв.", True) == "paragraph" and k("а", True, True) == "scene"
    for name, (lo, _, hi) in prosody.RANGE.items():
        ps = [prosody.pause(name, str(i)) for i in range(200)]
        assert lo <= min(ps) and max(ps) <= hi and len(set(ps)) > 3 and prosody.pause(name, "7") == ps[7]
    assert prosody.pause("sentence", "а", sentence_ms=860) > 700 and prosody.pause("sentence", "а", sentence_ms=0) == 0 and prosody.pause("paragraph", "а", paragraph_ms=0) == 0


def test_defects():
    text = "Энэ бол туршилтын богино өгүүлбэр"
    f = lambda w, t=text: defects.sound(w, SR, t)["flags"]
    good = voice(2.2, tail=0.06)
    assert f(good) == []
    assert "cut_end" in f(voice(2.2, fade=0)) and "silent" in f(np.zeros(SR, np.float32)) and "clipping" in f(np.clip(good * 9, -1, 1))
    assert "length" in f(voice(9.5, tail=.06)) and "length" in f(voice(0.9, tail=.06)) and "noise" in f(voice(2.2, tail=.3, noise=0.02))


def test_words():
    w = defects.words
    t = "Тэр өглөө эрт босоод голын эрэг дээр ганцаараа алхав"
    assert w(t, t.lower()) == [] and "missing" in w(t, "тэр өглөө эрт босоод дээр ганцаараа алхав") and "repeated" in w(t, t + " голын эрэг дээр ганцаараа алхав")
    assert "invented" in w(t, t + " сайхан цэцэг") and w(t, "") == ["silent"]
    assert defects.serious(["missing"]) and not defects.serious(["doubt", "flat"])


@pytest.mark.parametrize("p", list(master.PRESETS))
def test_presets_reach_their_loudness_and_true_peak(p):
    x = np.concatenate([voice(1.5, f, tail=.4, amp=a, noise=.0003) for f, a in ((120, .2), (180, .5), (150, .08), (140, .3))])
    y, r = master.master(x, SR, p)
    assert abs(loudness.lufs(y, SR) - master.PRESETS[p]["lufs"]) < 0.6 and master.true_peak(y) <= -0.95 and len(y) == len(x) and np.isfinite(y).all()
    assert r["true_peak"] <= -0.95 and "loudness" in r["steps"]


def test_mastering_leaves_out_what_is_not_needed():
    clean = np.concatenate([voice(1.5, tail=.4), voice(1.5, 170, tail=.3)])
    _, r = master.master(clean, SR, "natural")
    assert not {"dc", "denoise", "eq", "deess", "compress"} & set(r["steps"])
    _, r = master.master(clean + 0.02, SR, "natural")
    assert "dc" in r["steps"]
    noisy = np.concatenate([voice(1.5, tail=.4, noise=.004), voice(1.5, 170, tail=.5, noise=.004)])
    y, r = master.master(noisy, SR, "natural")
    n0, s0 = master.noise_db(noisy, SR)
    n1, s1 = master.noise_db(y, SR)
    assert "denoise" in r["steps"] and (s1 - n1) - (s0 - n0) > 4
    _, r = master.master(noisy, SR, "clean", {"denoise", "eq", "compress"})
    assert not {"denoise", "eq", "compress"} & set(r["steps"])
    assert master.master(np.zeros(SR, np.float32), SR, "podcast")[1]["steps"] == []


def test_deesser_only_touches_hissing():
    x = voice(2.0)
    y, hit = master.deess(x, SR)
    assert not hit and y is x
    s = x.copy()
    s[SR: SR + 2400] += 0.25 * np.sin(2 * np.pi * 7000 * np.arange(2400) / SR).astype(np.float32)
    y, hit = master.deess(s, SR)
    f = lambda v: np.sqrt((v[SR + 600: SR + 2000] ** 2).mean())
    assert hit and f(y) < f(s) and np.allclose(y[: SR // 2], s[: SR // 2], atol=0.01)


def test_equal_loudness_for_comparison():
    x, y = voice(2, amp=.05), voice(2, amp=.4)
    assert abs(loudness.lufs(master.match(x, y, SR), SR) - loudness.lufs(y, SR)) < 0.3
