"""Speaker embeddings (SpeechBrain ECAPA-VoxCeleb), computed in an ISOLATED CPU subprocess.

Why a subprocess: importing speechbrain installs lazy modules that later break the OmniVoice /
transformers import path inside the same process ("Lazy import of ...k2_fsa failed"). Keeping it
out of the server process also guarantees it never touches the GPU.
ECAPA chosen over WavLM-sv by calibration (docs/VOICE_IDENTITY_REPORT.md).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger("mvs.speaker")
_lock = threading.Lock()
_last_error: str | None = None
MODEL_ID = "speechbrain/spkrec-ecapa-voxceleb"
REVISION = "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286"
ROOT = Path(__file__).resolve().parents[1]


def embed_many(paths: list[Path]) -> list[np.ndarray | None]:
    global _last_error
    if not paths:
        return []
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
    with _lock:
        try:
            r = subprocess.run([sys.executable, "-m", "server.speaker_worker", *map(str, paths)], cwd=str(ROOT), env=env,
                               capture_output=True, timeout=900)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode("utf-8", "replace")[-400:])
            data = json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
            _last_error = None
            return [np.asarray(e, dtype=np.float32) if e is not None else None for e in data]
        except Exception as e:
            _last_error = str(e)[:400]
            log.warning("speaker embedding failed: %s", _last_error)
            return [None] * len(paths)


def embed(path: Path) -> np.ndarray | None:
    return embed_many([path])[0]


def status() -> dict:
    return {"model": MODEL_ID, "revision": REVISION, "isolated_subprocess": True, "error": _last_error}
