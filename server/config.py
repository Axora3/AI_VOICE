"""Config: config/studio.json (user editable) merged over discovered defaults."""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

VS_ROOT_CANDIDATES = [
    os.environ.get("MVS_VOICESTUDIO_ROOT", ""),
]


def _voicestudio_root() -> Path | None:
    loc = Path(os.environ.get("APPDATA", "")) / "VoiceStudio" / "runtime-location.json"
    cands = [c for c in VS_ROOT_CANDIDATES if c]
    if loc.exists():
        try:
            cands.append(json.loads(loc.read_text(encoding="utf-8"))["root"])
        except Exception:
            pass
    for c in cands:
        p = Path(c)
        if (p / "project" / "omnivoice").exists():
            return p
    return None


def _first(pattern: str) -> str:
    hits = sorted(glob.glob(pattern))
    return hits[0] if hits else ""


def defaults() -> dict:
    vs = _voicestudio_root()
    d = {
        "app_name": "MONGOL VOICE STUDIO",
        "port": 3910,
        "data_dir": str(ROOT / "data"),
        "device": "",
        "idle_unload_s": 900,
        "voicestudio_root": str(vs) if vs else "",
        "omnivoice_model_dir": "",
        "whisper_model_dir": "",
        "ffmpeg": "",
    }
    if vs:
        d["omnivoice_model_dir"] = _first(str(vs / "models" / "models--k2-fsa--OmniVoice" / "snapshots" / "*"))
        d["whisper_model_dir"] = _first(str(vs / "models" / "models--Systran--faster-whisper-large-v3" / "snapshots" / "*"))
        d["ffmpeg"] = _first(str(vs / "data" / "media_tools" / "ffbin-*" / "win32" / "ffmpeg.exe"))
    return d


def load_config() -> dict:
    cfg = defaults()
    p = ROOT / "config" / "studio.json"
    if p.exists():
        cfg.update({k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if v not in ("", None)})
    if os.environ.get("MVS_DATA_DIR"):
        cfg["data_dir"] = os.environ["MVS_DATA_DIR"]
    if os.environ.get("MVS_PORT"):
        cfg["port"] = int(os.environ["MVS_PORT"])
    return cfg
