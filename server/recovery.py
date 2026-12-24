"""GPU out-of-memory recovery (no heavy imports, so it is testable without the model)."""
from __future__ import annotations

import logging
import re
import time

import numpy as np

log = logging.getLogger("mvs.recovery")
SR = 24000


def is_oom(e: Exception) -> bool:
    return "out of memory" in str(e).lower() or type(e).__name__ == "OutOfMemoryError"


def split_half(text: str) -> tuple[str, str] | None:
    """Cut near the middle: at punctuation if there is any, else at a space."""
    mid = len(text) / 2
    cuts = [m.end() for m in re.finditer(r"[.!?,;:…]\s+", text)] or [m.end() for m in re.finditer(r"\s+", text)]
    cuts = [c for c in cuts if 8 <= c <= len(text) - 8]
    if not cuts:
        return None
    c = min(cuts, key=lambda k: abs(k - mid))
    return text[:c].strip(), text[c:].strip()


NEED_VRAM_GB, NEED_RAM_GB = 3.0, 4.0
LOW_VRAM_GB = 2.75  # with the voice coder on the CPU


def choose_device(free_vram, free_ram, wait_s: float = 20, sleep=time.sleep, clock=time.monotonic) -> str:
    """GPU when it has room, also when another program frees it within wait_s. CPU only if main memory can hold the model."""
    end = clock() + wait_s
    while (free := free_vram()) < NEED_VRAM_GB:
        if clock() >= end:
            if free_ram() < NEED_RAM_GB:
                raise RuntimeError("GPU болон үндсэн санах ой хоёул дүүрсэн байна. Өөр програмаа хаагаад дахин оролдоно уу.")
            return "cpu"
        sleep(0.5)
    return "cuda"


def synth_with_recovery(engine, text: str, duration: float | None = None, on_note=lambda m: None, **kw) -> np.ndarray:
    """OOM recovery: 1) the engine freed its memory, so try the text in two smaller parts on the GPU; 2) if that fails too, use the CPU."""
    try:
        return engine.synthesize(text, duration=duration, **kw)
    except Exception as e:
        if not is_oom(e):
            raise
    log.warning("GPU out of memory, retrying in smaller parts")
    on_note("GPU-ийн санах ой дүүрсэн тул хэсгийг хувааж дахин оролдлоо.")
    parts = split_half(text) or (text,)
    try:
        wavs = [engine.synthesize(p, duration=duration * len(p) / len(text) if duration else None, **kw) for p in parts]
    except Exception as e:
        if not is_oom(e) or getattr(engine, "device_pref", None) == "cpu":
            raise
        log.warning("GPU out of memory again, falling back to CPU")
        on_note("GPU-ийн санах ой хүрэлцээгүй тул CPU дээр үргэлжлүүллээ. Удаан боловч ажил алдагдахгүй.")
        engine.configure("cpu")
        return engine.synthesize(text, duration=duration, **kw)
    gap = np.zeros(int(SR * 0.08), np.float32)
    return wavs[0] if len(wavs) == 1 else np.concatenate([wavs[0], gap, wavs[1]])
