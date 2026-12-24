"""What every speech engine must offer, and the hub that picks the engine of a voice and keeps one large GPU model at a time."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import numpy as np

IMPORTS = threading.RLock()  # transformers loads its parts on first use and is not safe when two threads do that at once
TEST_SENTENCE = "Сайн байна уу. Энэ бол дуу хоолойн шалгалт."


@dataclass
class EngineStatus:
    loaded: bool
    device: str
    dtype: str
    load_seconds: float | None
    last_used: float | None


class TTSEngine:
    """load, unload, status, list_voices and synthesize are engine specific; the rest follows from `info`."""
    id: str
    info: dict
    evidence: dict = {}
    heavy = True          # needs most of the GPU: the hub unloads other heavy engines first
    installed = True
    revision = ""         # of the weights: part of the cache key
    on_note = staticmethod(lambda msg: None)

    def load(self) -> None: raise NotImplementedError
    def unload(self) -> None: raise NotImplementedError
    def status(self) -> EngineStatus: raise NotImplementedError
    def list_voices(self) -> list[str]: raise NotImplementedError
    def synthesize(self, text: str, **kw) -> np.ndarray: raise NotImplementedError

    def capabilities(self) -> dict:
        return self.info["capabilities"]

    def license_info(self) -> dict:
        return {"license": self.info["license"], "commercial_use": self.info["commercial_use"], "evidence": self.evidence}

    def validate_settings(self, s: dict) -> dict:
        """Only the settings this engine really has, clamped to its range."""
        out = {}
        for k, p in self.info["parameters"].items():
            if s.get(k) not in (None, ""):
                out[k] = min(max(float(s[k]), p["min"]), p["max"])
        return out

    def preview(self, **voice) -> np.ndarray:
        return self.synthesize(TEST_SENTENCE, seed=7, **voice)

    def benchmark(self, **voice) -> dict:
        cold = not self.status().loaded
        self.load()
        t = time.perf_counter()
        wav = self.preview(**voice)
        dt, dur = time.perf_counter() - t, len(wav) / 24000
        st = self.status()
        return {"audio_s": round(dur, 2), "render_s": round(dt, 2), "rtf": round(dt / dur, 2), "load_s": st.load_seconds if cold else None, "device": st.device, "dtype": st.dtype}

    def health_check(self) -> dict:
        st = self.status()
        return {"id": self.id, "installed": bool(self.installed), "loaded": st.loaded, "device": st.device}


class EngineHub:
    def __init__(self, *engines: TTSEngine):
        self.engines = {e.id: e for e in engines}
        self.guests: list = []  # other GPU users (the offline assistant)

    def get(self, engine_id: str | None) -> TTSEngine:
        e = self.engines.get(engine_id or "omnivoice")
        if e is None:
            raise RuntimeError(f"Энэ хоолойн загвар ({engine_id}) энэ хувилбарт алга.")
        return e

    def use(self, engine_id: str | None) -> TTSEngine:
        """The engine for a job. A heavy engine first pushes other heavy ones out of the GPU."""
        e = self.get(engine_id)
        if e.heavy:
            for o in [*self.engines.values(), *self.guests]:
                if o is not e and o.heavy and o.status().loaded:
                    o.unload()
        return e

    def unload_all(self) -> None:
        for e in [*self.engines.values(), *self.guests]:
            e.unload()

    def set_note(self, fn) -> None:
        for e in self.engines.values():
            e.on_note = fn
