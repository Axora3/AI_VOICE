import numpy as np
import pytest

from mn_layer.normalize import spell_latin
from mn_layer.tags import parse_tagged
from server.engine_base import EngineHub, EngineStatus, TTSEngine
from server.engine_vits import VitsEngine, level, trim


class Fake(TTSEngine):
    def __init__(self, id, heavy):
        self.id, self.heavy, self.on = id, heavy, False
        self.info = {"parameters": {"speed": {"min": 0.6, "max": 1.5}}, "capabilities": {}, "license": "x", "commercial_use": False}

    def load(self): self.on = True
    def unload(self): self.on = False
    def status(self): return EngineStatus(self.on, "cpu", "", None, None)
    def synthesize(self, text, **kw): return np.zeros(24000, np.float32)


def test_only_one_heavy_engine_stays_loaded():
    a, b, c = Fake("omnivoice", True), Fake("b", True), Fake("small", False)
    hub = EngineHub(a, b, c)
    a.load(); c.load()
    hub.use("small")
    assert a.on and c.on
    hub.use("b")
    assert not a.on and c.on


def test_guest_on_the_gpu_leaves_when_speech_starts():
    a, g = Fake("omnivoice", True), Fake("assistant", True)
    hub = EngineHub(a)
    hub.guests.append(g)
    g.load()
    hub.use("omnivoice")
    assert not g.on


def test_unknown_engine_is_an_error_not_another_voice():
    with pytest.raises(RuntimeError):
        EngineHub(Fake("omnivoice", True)).get("gone")


def test_settings_an_engine_does_not_have_are_dropped():
    assert VitsEngine().validate_settings({"speed": 9, "num_step": 32, "guidance_scale": 2}) == {"speed": 1.5}


def test_vits_tags_and_latin():
    r = parse_tagged("[инээх] Сайн уу. [завсарлах] Би [шивнэх] ирлээ.", "vits_mn")
    assert "[" not in " ".join(s.text for s in r.segments) and len(r.warnings) == 2 and r.used == ["завсарлах"]
    assert spell_latin("Goku ирлээ [laughter]") == "гоку ирлээ [laughter]"


def test_level_raises_quiet_speech_without_clipping():
    w = level(np.sin(np.arange(24000) / 20).astype(np.float32) * 0.01)
    assert 0.1 < np.abs(w).max() <= 0.9
    assert np.abs(level(np.r_[np.ones(3), np.full(9999, 0.06)].astype(np.float32))).max() <= 0.901


def test_silence_added_by_the_model_is_trimmed_but_speech_is_not():
    sp = (0.3 * np.sin(np.arange(24000) / 15)).astype(np.float32)
    z = lambda s: 0.0005 * np.random.default_rng(1).standard_normal(int(24000 * s)).astype(np.float32)
    w = trim(np.r_[z(0.6), sp, z(0.3), sp, z(0.7)])
    assert abs(len(w) / 24000 - 2.62) < 0.03  # 0.16 s stays at both ends for quiet endings
    assert len(trim(np.zeros(2400, np.float32))) == 2400
