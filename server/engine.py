"""OmniVoice engine adapter (in-process, reuses the installed `omnivoice` package).

One model instance, one GPU worker: jobs are serialized so the 6 GB GTX 1660
never holds two models. The model is unloaded after an idle timeout.
"""
from __future__ import annotations

import gc
import logging
import os
import threading
import time

import numpy as np

from server.engine_base import IMPORTS, EngineStatus, TTSEngine
from server.recovery import LOW_VRAM_GB, NEED_VRAM_GB

log = logging.getLogger("mvs.engine")

ENGINE_ID = "omnivoice"
ENGINE_INFO = {
    "id": ENGINE_ID,
    "name": "OmniVoice (k2-fsa, 0.6B)",
    "license": "CC-BY-NC (weights) — арилжааны бус",
    "commercial_use": False,
    "languages": ["mn"],
    "capabilities": {
        "voice_design": True, "zero_shot_clone": True, "speed": True, "seed": True,
        "num_step": True, "guidance_scale": True, "nonverbal_tokens": ["laughter", "sigh"],
        "emotion_control": False, "pitch_control": "voice design only (instruct)",
    },
    # Real engine parameters and their meaning (no fake 'stability %' mapping)
    "parameters": {
        "temperature": {"min": 0, "max": 10, "default": 5, "label": "Хувиралт", "help": "Загварын position_temperature. Бага бол тогтвортой, их бол олон янз"},
        "speed": {"min": 0.6, "max": 1.5, "default": 0.9, "label": "Хурд", "help": "Ярианы хурд (engine-ийн бодит speed параметр)"},
        "num_step": {"min": 8, "max": 48, "default": 32, "label": "Inference алхам", "help": "Их = чанар сайн, удаан"},
        "guidance_scale": {"min": 1.0, "max": 4.0, "default": 2.0, "label": "Guidance", "help": "Бичвэрт хэр нягт баригдах"},
        "seed": {"min": 0, "max": 2**31 - 1, "default": None, "label": "Seed", "help": "Ижил seed = давтагдах үр дүн"},
        "pace_cps": {"min": 0, "max": 20, "default": 0, "label": "Хэмнэл (тэмдэгт/сек)", "help": "0 = engine өөрөө тооцно; >0 бол duration = тэмдэгт / утга"},
    },
}


class OmniVoiceEngine(TTSEngine):
    id = ENGINE_ID
    info = ENGINE_INFO
    evidence = {"model": {"id": "k2-fsa/OmniVoice", "license": "CC-BY-NC"}, "open_points": "Донорын хоолой CC0 байсан ч загварын жин арилжааг хориглодог."}

    def __init__(self, model_dir: str, device: str | None = None, idle_unload_s: int = 900, dtype: str | None = None):
        self.model_dir = model_dir
        self.device_pref = device
        self.dtype_pref = dtype if dtype in ("float32", "float16") else None
        self.idle_unload_s = idle_unload_s
        self._model = None
        self._lock = threading.Lock()
        self._load_seconds: float | None = None
        self._last_used: float | None = None
        self._device = "cpu"
        self._dtype = "float32"
        self._prompt_cache: dict[str, object] = {}
        self._adapter: str | None = None  # trained voice merged into the weights right now
        self.low_memory = False
        self._fell_back = False  # on CPU only because the GPU was full
        self.on_note = lambda msg: None
        threading.Thread(target=self._idle_watch, daemon=True).start()

    # ------------------------------------------------------------- lifecycle
    def _pick_device(self) -> str:
        import torch
        if self.device_pref:
            return self.device_pref
        if not torch.cuda.is_available():
            return "cpu"
        import psutil
        from server.recovery import choose_device
        d = choose_device(lambda: self._free_vram() + (NEED_VRAM_GB - LOW_VRAM_GB if self.low_memory else 0), lambda: psutil.virtual_memory().available / 1024**3)
        self._fell_back = d == "cpu"
        if self._fell_back:
            log.warning("CUDA has no room for the model (%.1f GB usable), using CPU", self._free_vram())
            self.on_note("Өөр програм GPU-ийн санах ойг эзэлсэн тул CPU дээр үүсгэж байна, удаан. GPU суларвал дараагийн хэсгээс буцаж шилжинэ.")
        return d

    @staticmethod
    def _free_vram() -> float:
        """GB the next model can use. Asked from the driver: on Windows torch.cuda.mem_get_info stays at an old value in a long-running process
        (it said 2.7 GB while 4.0 GB were free)."""
        import subprocess
        import torch
        own = torch.cuda.memory_reserved() - torch.cuda.memory_allocated()  # kept by this process, reusable
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits", "-i", str(torch.cuda.current_device())],
                               capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return int(r.stdout.strip().splitlines()[0]) / 1024 + own / 1024**3
        except Exception:
            return (torch.cuda.mem_get_info()[0] + own) / 1024**3

    def load(self) -> None:
        with self._lock:
            self._load_locked()

    def _load_locked(self) -> None:
        if self._model is not None:
            if not (self._fell_back and self._free_vram() >= NEED_VRAM_GB):
                return
            self._unload_locked()  # the GPU is free again
        self._fell_back = False
        with IMPORTS:
            import torch
            from omnivoice.models.omnivoice import OmniVoice
            from omnivoice.utils.dtype import tts_dtype_name

        self._device = self._pick_device()
        # Measured on GTX 1660 (samples/bench): float32 RTF 1.48 vs float16 RTF 5.60 at 32 steps.
        # Turing GTX 16xx has no tensor cores, so FP16 is slower here. Configurable via config dtype.
        self._dtype = self.dtype_pref or ("float32" if self._device == "cuda" else tts_dtype_name(self._device))
        t = time.perf_counter()
        self._model = OmniVoice.from_pretrained(self.model_dir, device_map=self._device,
                                                dtype=getattr(torch, self._dtype))
        if self.low_memory and self._device == "cuda":  # voice coder on the CPU: less GPU memory, a little slower
            self._model.audio_tokenizer.to("cpu")
            torch.cuda.empty_cache()
        self._load_seconds = round(time.perf_counter() - t, 1)
        self._last_used = time.time()
        log.info("OmniVoice loaded on %s/%s in %ss", self._device, self._dtype, self._load_seconds)

    def configure(self, device: str | None, low_memory: bool | None = None) -> None:
        """Switch device or memory profile; takes effect at the next load."""
        with self._lock:
            low = self.low_memory if low_memory is None else low_memory
            if (device or None) != self.device_pref or low != self.low_memory:
                self._unload_locked()
                self.device_pref, self.low_memory = device or None, low

    def unload(self) -> None:
        with self._lock:
            self._unload_locked()

    def _unload_locked(self) -> None:
        if self._model is None:
            return
        coder = type(self._model.audio_tokenizer)  # transformers caches one of its methods with lru_cache, which keeps every old coder (770 MB) alive
        for n in dir(coder):
            getattr(getattr(coder, n, None), "cache_clear", lambda: None)()
        self._model = None
        self._adapter = None
        self._prompt_cache.clear()
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                getattr(torch._C, "_cuda_clearCublasWorkspaces", lambda: None)()  # 8 MB that would pin a 766 MB block
                torch.cuda.empty_cache()
        except Exception:  # pragma: no cover
            pass
        log.info("OmniVoice unloaded")

    def _idle_watch(self) -> None:
        while True:
            time.sleep(30)
            if self._model is not None and self._last_used and time.time() - self._last_used > self.idle_unload_s:
                if self._lock.acquire(blocking=False):
                    try:
                        self._unload_locked()
                    finally:
                        self._lock.release()

    def status(self) -> EngineStatus:
        return EngineStatus(self._model is not None, self._device, self._dtype, self._load_seconds, self._last_used)

    @property
    def sampling_rate(self) -> int:
        return 24000

    @property
    def installed(self) -> bool:
        return bool(self.model_dir) and os.path.isdir(self.model_dir)

    @property
    def revision(self) -> str:
        return os.path.basename(os.path.normpath(self.model_dir or ""))[:12]  # the snapshot folder is named after its commit

    def list_voices(self) -> list[str]:
        return []  # any reference recording or design instruction; the library keeps the voices

    def preview(self, **voice) -> np.ndarray:
        return super().preview(**(voice or {"instruct": "male, middle-aged, moderate pitch"}))

    def _set_adapter(self, path: str | None) -> None:
        """Merge a trained voice (scripts/train_lora.py) into the weights, after taking the previous one out."""
        if path == self._adapter:
            return
        for p, sign in ((self._adapter, -1), (path, 1)):
            if p:
                self._merge(p, sign)
        self._adapter = path

    def _merge(self, path: str, sign: int) -> None:
        import torch
        from safetensors import safe_open
        with safe_open(path, "pt") as f, torch.no_grad():
            meta = f.metadata()
            scale = sign * float(meta["alpha"]) / float(meta["rank"])
            mods = dict(self._model.named_modules())
            for k in f.keys():
                if k.endswith(".A"):
                    w = mods[k[:-2]].weight
                    w += (f.get_tensor(k[:-1] + "B").to(w) @ f.get_tensor(k).to(w)) * scale

    # ------------------------------------------------------------- inference
    def synthesize(self, text: str, *, ref_audio: str | None = None, ref_text: str | None = None,
                   instruct: str | None = None, speed: float = 1.0, num_step: int = 32,
                   guidance_scale: float = 2.0, seed: int | None = None, duration: float | None = None, adapter: str | None = None,
                   language: str = "mn", temperature: float | None = None) -> np.ndarray:
        """Returns float32 mono waveform at 24 kHz. Raises on OOM (caller handles retry/fallback)."""
        import torch
        with self._lock:
            self._load_locked()
            self._set_adapter(adapter)
            if seed is not None:
                torch.manual_seed(int(seed))
            kw = dict(text=text, language=language, num_step=int(num_step), guidance_scale=float(guidance_scale),
                      speed=float(speed))
            if temperature is not None:
                kw["position_temperature"] = float(temperature)
            if duration:
                kw["duration"] = float(duration)  # overrides the model's own duration estimate (speed is then ignored)
            if ref_audio:
                key = f"{ref_audio}|{os.path.getmtime(ref_audio)}"
                prompt = self._prompt_cache.get(key)
                if prompt is None:
                    prompt = self._model.create_voice_clone_prompt(ref_audio=ref_audio, ref_text=ref_text)
                    self._prompt_cache[key] = prompt
                kw["voice_clone_prompt"] = prompt
            elif instruct:  # with a recording the model ignores it: 24 clips asked to whisper were as voiced as without (0.62 and 0.64); docs/V24_AUDIO_QUALITY.md
                kw["instruct"] = instruct
            try:
                audios = self._model.generate(**kw)
            except torch.cuda.OutOfMemoryError:
                self._unload_locked()  # give the memory back; jobs.synth_with_recovery decides how to continue
                raise
            self._last_used = time.time()
            return audios[0].detach().float().cpu().numpy().squeeze().astype(np.float32)
