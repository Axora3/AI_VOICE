import shutil
import subprocess

import numpy as np
import pytest

from mn_layer.tags import parse_tagged
from server import describe, sfx
from server.loudness import lufs, to_target
from server.routes_v22 import mixdown

SR = 24000


def speechish(sec=6, amp=0.1):
    t = np.arange(sec * SR) / SR
    r = np.random.default_rng(1)
    return (amp * (np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 900 * t) + 0.2 * r.standard_normal(len(t))) * (0.3 + 0.7 * (np.sin(2 * np.pi * 1.7 * t) > -0.2))).astype(np.float32)


def test_loudness_reaches_the_target_without_clipping():
    for amp in (0.005, 0.1, 0.9):
        for goal in (-14, -16, -23):
            assert abs(lufs(to_target(np.clip(speechish(amp=amp), -1, 1), SR, goal), SR) - goal) < 0.5
        y = to_target(np.r_[speechish(amp=amp), np.ones(240, np.float32) * 0.9, speechish(amp=amp)], SR, -14)  # one loud pop
        assert abs(lufs(y, SR) + 14) < 0.7 and np.abs(y).max() <= 10 ** (-1 / 20) + 1e-4
    assert lufs(np.zeros(SR), SR) == -70


def test_loudness_matches_the_reference_tone():
    t = np.arange(20 * 48000) / 48000  # BS.1770: a 997 Hz mono sine at full scale reads -3.01 LUFS
    assert abs(lufs(np.sin(2 * np.pi * 997 * t), 48000) + 3.01) < 0.05


def test_effects_are_audible_finite_and_unclipped():
    for n in sfx.EFFECTS:
        w = sfx.render(n)
        assert np.isfinite(w).all() and 0.5 * SR < len(w) < 4 * SR and 0.02 < np.sqrt(np.mean(w**2)) and np.abs(w).max() <= 0.86, n
    a, b = sfx.render("бороо"), sfx.render("зүрхний цохилт")
    zc = lambda w: np.mean(np.abs(np.diff(np.sign(w))) > 0)
    assert zc(a) > 5 * zc(b)  # rain hisses, a heartbeat thumps


def test_effect_tags_become_their_own_segment():
    for e in ("omnivoice", "vits_mn"):
        r = parse_tagged("Тэр гарлаа. [аянга] Бороо орлоо.", e)
        assert [s.sfx for s in r.segments] == ["", "аянга", ""] and not r.warnings


def test_emotion_uses_only_references_the_voice_has():
    t = "Сайн уу. [ууртай] Битгий ир! [гунигтай] Уучлаарай. [хэвийн өнгө] За."
    r = parse_tagged(t, "omnivoice", {"ууртай"})
    assert [(s.text, s.emotion) for s in r.segments] == [("Сайн уу.", ""), ("Битгий ир! Уучлаарай.", "ууртай"), ("За.", "")] and len(r.warnings) == 1


def test_description_reports_what_it_ignored():
    d = describe.understand("Гүн, итгэлтэй хөгшин эрэгтэй хоолой, говийн аялгатай")
    assert d["instruct"] == "male, elderly, low pitch" and "итгэлтэй" in d["ignored"] and not d["guessed_gender"]
    assert describe.understand("залуу бүсгүй шивнэж ярина")["instruct"] == "female, young adult, whisper"
    assert describe.understand("өндөр хоолой")["guessed_gender"]
    assert "итгэлтэй" in d["unsupported"] and "итгэлтэй" not in d["unknown"]
    q = describe.understand("блаблаг тайван эмэгтэй")
    assert q["unknown"] == ["блаблаг"] and q["unsupported"] == ["тайван"]


def test_mixdown_places_and_limits_tracks():
    one = np.ones(SR, np.float32) * 0.5
    m = mixdown([(one, dict(start=0, gain_db=0, fade_in=0, fade_out=0)), (one, dict(start=2, gain_db=-6.0206, fade_in=0.5, fade_out=0))])
    assert len(m) == 3 * SR and m[SR + 10] == 0 and abs(m[-1] - 0.25) < 1e-3 and m[2 * SR] == 0
    loud = mixdown([(one * 1.8, dict(start=0, gain_db=0, fade_in=0, fade_out=0))] * 2)
    assert np.abs(loud).max() <= 0.951


def test_same_recording_is_found_but_a_second_reading_is_not():
    from server.audio_check import fingerprint, same_recording
    a = speechish(5)
    r = np.random.default_rng(3)
    b = np.interp(np.arange(len(a)) * 1.04, np.arange(len(a)), a) * (0.6 + 0.4 * np.sin(np.arange(len(a)) / 9000)) + 0.01 * r.standard_normal(len(a))
    fa = fingerprint(a, SR)
    assert same_recording(fa, fingerprint(a * 0.4, SR)) and not same_recording(fa, fingerprint(b.astype(np.float32), SR))


def test_speakers_are_clustered_in_order_of_appearance():
    from server.diarize import cluster
    r = np.random.default_rng(0)
    c = np.linalg.qr(r.standard_normal((64, 3)))[0].T
    who = [0, 1, 0, 2, 1, 1, 0, 2]
    E = np.array([c[w] + 0.05 * r.standard_normal(64) for w in who])
    assert cluster(E / np.linalg.norm(E, axis=1, keepdims=True)) == who


def test_the_clearest_take_is_kept_and_a_clear_one_stops_the_search():
    from server.verify import best_take, distance
    errs = {0: 0.4, 1: 0.2, 2: 0.3, 3: 0.25}
    assert best_take(lambda k: k, errs.get, 4) == (1, 0.2, 4)
    assert best_take(lambda k: k, {0: 0.4, 1: 0.05}.get, 4) == (1, 0.05, 2)
    assert best_take(lambda k: k, lambda w: None, 4) == (0, None, 1) and best_take(lambda k: k, errs.get, 1)[2] == 1
    assert distance("[laughter] Сайн уу!", "сайн уу") == 0 and distance("Сайн уу", "сайн") > 0.3


def test_paragraphs_get_the_paragraph_pause_and_marks_do_not(tmp_path):
    """The tag parser used to join all white space, so an empty line never became a pause."""
    import sys
    import types
    sys.modules.setdefault("soundfile", types.ModuleType("soundfile"))
    from mn_layer.dictionary import PronunciationDictionary
    from server.db import DB
    from server.jobs import JobManager
    hub = types.SimpleNamespace(get=lambda e: None, set_note=lambda f: None)
    j = JobManager(DB(tmp_path / "s.db"), hub, tmp_path, PronunciationDictionary(tmp_path / "d.json"))
    j.paused = True
    pauses = lambda t: [(c["text"], c["pause_after_ms"]) for c in j.db.q("SELECT text, pause_after_ms FROM chunks WHERE generation_id=? ORDER BY idx", (
        j.create(text=t, voice={"id": "v", "engine": "omnivoice"}, settings={"rhythm": "old", "sentence_pause_ms": 250, "paragraph_pause_ms": 700}),))]
    assert pauses("Нэг хоёр.\n\nГурав дөрөв.\nТав зургаа.") == [("Нэг хоёр.", 700), ("Гурав дөрөв. Тав зургаа.", 700)]
    assert pauses("Тэр [шивнэх] хэллээ.") == [("Тэр", 80), ("хэллээ.", 700)]
    assert pauses("Тэр хэллээ. [шивнэх] Чимээгүй.\n\n[хэвийн хурд] Дараа нь.") == [("Тэр хэллээ.", 250), ("Чимээгүй.", 700), ("Дараа нь.", 700)]
    assert pauses("Тэр хэллээ. [завсарлах] Чимээгүй.") == [("Тэр хэллээ.", 850), ("Чимээгүй.", 700)]
