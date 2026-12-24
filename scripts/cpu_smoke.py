"""CPU mode with the real model: one short sentence, few steps. Run with the server python while no studio engine is loaded."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.config import load_config  # noqa: E402

cfg = load_config()
sys.path.append(str(Path(cfg["voicestudio_root"]) / "project"))
import psutil  # noqa: E402
import soundfile as sf  # noqa: E402

from server.engine import OmniVoiceEngine  # noqa: E402
from server.jobs import looks_like_speech  # noqa: E402

free = psutil.virtual_memory().available / 1024**3
if free < 4.5:
    sys.exit(f"SKIPPED: only {free:.1f} GB RAM free, 4.5 GB needed")
e = OmniVoiceEngine(cfg["omnivoice_model_dir"], device="cpu")
e.load()
t = time.time()
w = e.synthesize("Сайн байна уу. Би таны бичвэрийг уншиж байна.", instruct="male, middle-aged, moderate pitch", num_step=8, seed=11, speed=0.9)
s, dur, ok = time.time() - t, len(w) / 24000, looks_like_speech(w)
out = ROOT / "samples" / "bench"
out.mkdir(parents=True, exist_ok=True)
sf.write(str(out / "cpu_smoke.wav"), w, 24000)
r = {"ok": ok[0], "device": e.status().device, "dtype": e.status().dtype, "steps": 8, "load_s": e.status().load_seconds, "audio_s": round(dur, 2),
     "render_s": round(s, 1), "rtf": round(s / dur, 1), "ram_gb": round(psutil.Process().memory_info().rss / 1024**3, 1)}
(out / "cpu_smoke.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
print(json.dumps(r))
sys.exit(not ok[0])
