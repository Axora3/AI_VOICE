"""A REAL CUDA out-of-memory, not a simulated one: PyTorch is allowed only part of the card, so the model loads and a long text then runs out.
The studio must finish the job by smaller parts or on the CPU. Also measures the memory-saving profile. Usage (server python): oom_real.py"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import torch  # noqa: E402

from server.config import load_config  # noqa: E402
from server.engine import OmniVoiceEngine  # noqa: E402
from server.recovery import synth_with_recovery  # noqa: E402

bad, notes = 0, []


def check(n, ok, d=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", n, d, flush=True)


e = OmniVoiceEngine(load_config()["omnivoice_model_dir"])
kw = dict(instruct="male, middle-aged", num_step=8, seed=1)
short = "Сайн байна уу. Энэ бол санах ойн шалгалт."
peak = {}
for low in (False, True):
    e.configure("", low)
    torch.cuda.reset_peak_memory_stats()
    t = time.perf_counter()
    w = e.synthesize(short, **kw)
    t = time.perf_counter()
    w = e.synthesize(short, **kw)
    peak[low] = (torch.cuda.max_memory_allocated() / 2**30, (time.perf_counter() - t) / (len(w) / 24000))
print("normal: peak %.2f GB, RTF %.2f | memory saving: peak %.2f GB, RTF %.2f" % (*peak[False], *peak[True]))
check("memory-saving profile uses less GPU memory", peak[True][0] < peak[False][0] - 0.2, f"{peak[False][0] - peak[True][0]:.2f} GB less")
e.configure("", False)
e.synthesize(short, **kw)
total = torch.cuda.get_device_properties(0).total_memory
torch.cuda.empty_cache()
torch.cuda.set_per_process_memory_fraction(min(1.0, (torch.cuda.memory_allocated() + 60 * 2**20) / total))  # 60 MB of head room
text = " ".join(["Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв."] * 6)
try:
    e.synthesize(text, **kw)
    hit = False
except torch.cuda.OutOfMemoryError:
    hit = True
check("the limit really causes torch.cuda.OutOfMemoryError", hit)
t = time.perf_counter()
w = synth_with_recovery(e, text, on_note=notes.append, **kw)
check("the same text is finished anyway", len(w) / 24000 > 8 and np.abs(w).max() > 0.02, f"{len(w) / 24000:.1f} s of speech in {time.perf_counter() - t:.0f} s on {e.status().device}, told the user: {bool(notes)}")
e.unload()
sys.exit(bad)
