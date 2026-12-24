"""Simulated GPU out-of-memory (fake engine, no GPU touched) and model file integrity."""
import hashlib

import numpy as np
import pytest

from server.recovery import split_half, synth_with_recovery
from server.routes_system import verify_files


class Fake:
    """Fails with OOM for the first `fails` GPU calls."""
    def __init__(self, fails, err="CUDA out of memory. Tried to allocate"):
        self.fails, self.err, self.device_pref, self.calls = fails, err, None, []

    def synthesize(self, text, duration=None, **kw):
        self.calls.append((self.device_pref, text, duration))
        if self.fails > 0 and self.device_pref != "cpu":
            self.fails -= 1
            raise RuntimeError(self.err)
        return np.ones(24000, np.float32)

    def configure(self, d):
        self.device_pref = d


T = "Эхний өгүүлбэр энд байна. Хоёр дахь өгүүлбэр энд байна."


def test_no_oom_is_untouched():
    e = Fake(0)
    assert len(synth_with_recovery(e, T)) == 24000 and len(e.calls) == 1


def test_first_oom_splits_the_text_and_loses_nothing():
    e, notes = Fake(1), []
    y = synth_with_recovery(e, T, duration=10.0, on_note=notes.append, seed=1)
    assert " ".join(c[1] for c in e.calls[1:]) == T and e.device_pref is None
    assert abs(sum(c[2] for c in e.calls[1:]) - 10) < 0.3 and len(y) > 48000 and len(notes) == 1


def test_second_oom_falls_back_to_cpu_with_full_text():
    e, notes = Fake(2), []
    synth_with_recovery(e, T, on_note=notes.append)
    assert e.calls[-1][:2] == ("cpu", T) and len(notes) == 2


def test_other_errors_are_not_hidden():
    e = Fake(1, "shape mismatch")
    with pytest.raises(RuntimeError, match="shape"):
        synth_with_recovery(e, T)
    assert len(e.calls) == 1


def test_split_half():
    assert split_half(T) == ("Эхний өгүүлбэр энд байна.", "Хоёр дахь өгүүлбэр энд байна.")
    assert split_half("Сайн") is None


def test_corrupted_model_file_is_found(tmp_path):
    snap = tmp_path / "snapshots" / "rev"
    snap.mkdir(parents=True)
    (tmp_path / "blobs").mkdir()
    good = b"a" * 1_500_000
    (tmp_path / "blobs" / hashlib.sha256(good).hexdigest()).write_bytes(good)
    (snap / "model.safetensors").write_bytes(good)
    assert verify_files(snap)["ok"] is True
    (snap / "model.safetensors").write_bytes(b"b" + good[1:])
    assert verify_files(snap)["ok"] is False


def _clock():
    t = [0.0]
    return (lambda: t[0]), (lambda s: t.__setitem__(0, t[0] + s))


def test_short_gpu_occupation_does_not_push_the_model_to_cpu():
    from server.recovery import choose_device
    clock, sleep = _clock()
    assert choose_device(lambda: 1.9 if clock() < 6 else 5.0, lambda: 8.0, sleep=sleep, clock=clock) == "cuda"


def test_gpu_full_for_good_uses_cpu_only_when_memory_allows():
    import pytest
    from server.recovery import choose_device
    clock, sleep = _clock()
    assert choose_device(lambda: 1.0, lambda: 8.0, sleep=sleep, clock=clock) == "cpu"
    with pytest.raises(RuntimeError):
        choose_device(lambda: 1.0, lambda: 1.0, sleep=sleep, clock=clock)
