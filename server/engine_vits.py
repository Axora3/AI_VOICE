"""Mongolian VITS: 78 native speakers, Apache-2.0 weights trained on CC0 Common Voice. Runs on the CPU, so it never competes for the GPU.

Weights come from scripts/fetch_vits.py (outside the project folder). Uses transformers.VitsModel from the existing environment.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

import numpy as np

from server.engine_base import IMPORTS, EngineStatus, TTSEngine

log = logging.getLogger("mvs.vits")
HOME = Path.home() / ".cache" / "mongol-voice-studio" / "vits"
SR_OUT = 24000
VARIANTS = ("base", "round2")
# Lower sampling noise reads more clearly than the training defaults (0.667 / 1.0); see docs/VITS_BENCHMARK.md
NOISE, NOISE_DUR = 0.1, 0.1


class VitsEngine(TTSEngine):
    id = "vits_mn"
    name = "Монгол VITS"
    heavy = False  # small enough to stay loaded next to a large GPU model
    info = {
        "id": "vits_mn", "name": "Монгол VITS (78 яригч)", "languages": ["mn"], "commercial_use": True,
        "license": "Apache-2.0, сургалтын өгөгдөл CC0 Common Voice",
        "capabilities": {"voice_design": False, "zero_shot_clone": False, "speed": True, "seed": True, "num_step": False, "guidance_scale": False,
                         "pace_cps": False, "nonverbal_tokens": [], "emotion_control": False},
        "parameters": {"speed": {"min": 0.6, "max": 1.5, "default": 1.0}, "seed": {"min": 0, "max": 2**31 - 1, "default": None}},
    }
    evidence = {
        "model": {"id": "Bokhbat/mongolian-vits-tts", "revision": "61ec0fb022be472719954a2ee29949da33c32cfd", "license": "Apache-2.0"},
        "fine_tune": {"id": "almas/mn-tts tts-vits-round2", "license": "Apache-2.0"},
        "dataset": {"id": "Mozilla Common Voice, Монгол", "license": "CC0-1.0",
                    "source": "Суурь: сургалтын скриптийн тайлбар (загварын TensorBoard бүртгэлд хадгалагдсан). Нэмэлт сургалт: зохиогчийн README."},
        "speakers": "Common Voice-д хоолойгоо CC0 нөхцөлөөр хандивласан хүмүүс. Хэн болохыг нь тогтоохыг хориглоно.",
        "open_points": "Зохиогч өгөгдлийн жагсаалтыг албан ёсоор нийтлээгүй. Хуульчийн дүгнэлт биш.",
    }

    def __init__(self, home: Path = HOME, variant: str = "round2", device: str = "cpu"):
        self.home, self.variant, self.device = home, variant, device
        self._models: dict[str, object] = {}
        self._lock, self._load_s, self._used = threading.Lock(), None, None
        self._meta: dict | None = None

    # ------------------------------------------------------------- state
    @property
    def installed(self) -> bool:
        return any((self.home / v / "model.safetensors").exists() for v in VARIANTS) and (self.home / "tokens.json").exists()

    @property
    def revision(self) -> str:
        sizes = [(self.home / v / "model.safetensors").stat().st_size for v in VARIANTS if (self.home / v / "model.safetensors").exists()]
        return f"{self.evidence['model']['revision'][:12]}-{'-'.join(map(str, sizes))}-{NOISE}-edge16"

    @property
    def meta(self) -> dict:
        if self._meta is None:
            self._meta = json.loads((self.home / "tokens.json").read_text(encoding="utf-8"))
            self._ids = {c: i for i, c in enumerate(self._meta["vocab"])}
        return self._meta

    def load(self) -> None:
        with self._lock:
            self._load_locked(self.variant)

    def _load_locked(self, variant: str):
        if variant in self._models:
            return self._models[variant]
        if m := re.fullmatch(r"mix(\d\d)", variant):  # a point between the base weights and their fine-tune; docs/V22_AUDIO_QUALITY.md
            return self._mix(variant, int(m[1]) / 100)
        if not (self.home / variant / "model.safetensors").exists():
            raise RuntimeError("Монгол VITS загвар суугаагүй байна. scripts/fetch_vits.py ажиллуулна уу.")
        with IMPORTS:
            import torch
            from transformers import VitsModel
        t = time.perf_counter()
        m = VitsModel.from_pretrained(str(self.home / variant), dtype=torch.float32, local_files_only=True).to(self.device).eval()
        m.noise_scale, m.noise_scale_duration = NOISE, NOISE_DUR
        self._models[variant], self._load_s = m, round(time.perf_counter() - t, 1)
        log.info("VITS %s loaded on %s in %ss", variant, self.device, self._load_s)
        return m

    def _mix(self, name: str, a: float):
        import copy

        import torch
        b, r = self._load_locked("base"), self._load_locked("round2")
        m, rs = copy.deepcopy(b), r.state_dict()
        with torch.no_grad():
            for k, v in m.state_dict().items():
                if v.is_floating_point():
                    v.mul_(1 - a).add_(rs[k], alpha=a)
        self._models[name] = m
        return m

    def unload(self) -> None:
        with self._lock:
            self._models.clear()

    def status(self) -> EngineStatus:
        return EngineStatus(bool(self._models), self.device, "float32", self._load_s, self._used)

    def list_voices(self) -> list[str]:
        return sorted(self.meta["speakers"]) if self.installed else []

    # ------------------------------------------------------------- speech
    def encode(self, text: str) -> list[int]:
        """Lower case Cyrillic with a blank between characters, exactly as in training. Unknown characters are dropped."""
        vocab, ids = self.meta["vocab"], self._ids
        text = re.sub(r"\s+", " ", text.lower().replace("“", "«").replace("”", "»").replace("„", "«")).strip()
        blank, out = len(vocab) - 1, [len(vocab) - 1]
        for ch in text:
            if ch in ids:
                out += [ids[ch], blank]
        return out

    def synthesize(self, text: str, *, speaker: str, speed: float = 1.0, seed: int | None = None, **_ignored) -> np.ndarray:
        """speaker: "spk_0115" or, with explicit weights, "base/spk_0115"."""
        import torch
        import torchaudio
        ids = self.encode(text)
        variant, name = speaker.split("/") if "/" in speaker else (self.variant, speaker)
        if not (variant in VARIANTS or re.fullmatch(r"mix\d\d", variant)) or name not in self.meta["speakers"]:
            raise RuntimeError(f"Яригч олдсонгүй: {speaker}")
        if len(ids) < 4:
            raise RuntimeError("Энэ хоолой зөвхөн кирилл бичвэр уншина.")
        with self._lock, torch.inference_mode():
            m = self._load_locked(variant)
            torch.manual_seed(int(seed) if seed is not None else int(time.time() * 1000) % 2**31)
            m.speaking_rate = float(speed)
            x = torch.tensor([ids], device=self.device)
            w = m(input_ids=x, attention_mask=torch.ones_like(x), speaker_id=int(self.meta["speakers"][name])).waveform[0].cpu()
            self._used = time.time()
        return level(trim(torchaudio.functional.resample(w, 22050, SR_OUT).numpy().astype(np.float32)))


def trim(w: np.ndarray, sr: int = SR_OUT, keep: float = 0.16) -> np.ndarray:
    """The model adds up to 0.7 s of silence at both ends. 0.16 s is kept beyond -34 dB, because quiet endings (-ж, -х, -с) go on there: with 0.05 s, as until V2.4,
    9 of 24 clips lost more than 0.1 s of sound. The exact edge is found later by prosody.tidy."""
    n = sr // 100
    if len(w) < 4 * n:
        return w
    e = np.sqrt((w[: len(w) // n * n].reshape(-1, n) ** 2).mean(1))
    on = np.flatnonzero(e > 0.02 * e.max())
    k = int(keep * 100)
    return w[max(0, on[0] - k) * n:(on[-1] + 1 + k) * n] if len(on) else w


def level(w: np.ndarray, target_db: float = -20.0) -> np.ndarray:
    """Speech loudness close to the other engine, so mixed dialogues do not jump. Never clips."""
    x = np.abs(w)
    voiced = w[x > 0.05 * x.max()] if x.max() > 0 else w
    if not len(voiced):
        return w
    g = 10 ** (target_db / 20) / max(float(np.sqrt(np.mean(voiced ** 2))), 1e-6)
    return w * min(g, 0.9 / float(x.max()))
