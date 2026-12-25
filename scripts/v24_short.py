"""How short may a sentence be before OmniVoice loses its footing? Development pairs of v24_dash.py only; the held-out sentence that showed the fault is not used.
Every short sentence alone, and the pair in one breath. Same seeds. -> ~/.cache/mvs-v24/short/"""
import json
import re
import sqlite3
import sys
import time

import numpy as np

from v24_common import WORK, save, score, wait_gpu
from v24_dash import PAIRS

OUT, VOICES, SEEDS = WORK / "short", ("vd_6c3a2264", "vd_8ab2dcfd"), (0, 1)


def main():
    import soundfile as sf
    import torch
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    OUT.mkdir(exist_ok=True)
    f = OUT / "items.json"
    it = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    db = sqlite3.connect(f"file:{(WORK / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    T = {f"{i}{h}": t for i, (a, b) in enumerate(PAIRS) for h, t in (("a", a), ("b", b), ("ab", f"{a} {b}"))}
    e = None
    for n, (k, t) in enumerate(T.items()):
        for v in VOICES:
            for s in SEEDS:
                key = f"{k}_{v}_{s}"
                if key in it:
                    continue
                if e is None:
                    wait_gpu()
                    e = OmniVoiceEngine(load_config()["omnivoice_model_dir"])
                    e.load()
                if v not in e._prompt_cache:
                    r = db.execute("SELECT ref_audio, ref_text FROM voices WHERE id=?", (v,)).fetchone()
                    e._prompt_cache[v] = e._model.create_voice_clone_prompt(ref_audio=str(WORK / "data" / r[0]), ref_text=r[1])
                wait_gpu()
                e._last_used = time.time()
                torch.manual_seed(7000 + 97 * s + n)
                w = e._model.generate(text=t, language="mn", num_step=32, guidance_scale=2.0, speed=0.9, voice_clone_prompt=e._prompt_cache[v])[0].detach().float().cpu().numpy().squeeze()
                sf.write(str(OUT / f"{key}.wav"), w, 24000, subtype="PCM_16")
                it[key] = {"text": t, "sec": len(w) / 24000, "rms_db": round(20 * float(np.log10(np.sqrt((w ** 2).mean()) + 1e-9)), 1)}
        save(f, it)
    if e:
        e.unload()


def judge():
    from types import SimpleNamespace

    from server.asr_mn_worker import load16, open_asr
    from v24_bench import ctc_gpu
    f = OUT / "items.json"
    it = json.loads(f.read_text(encoding="utf-8"))
    ck, asr = SimpleNamespace(_m=None, _p=None), None
    for k, x in it.items():
        if "ctc" not in x:
            x["ctc"] = score(x["text"], ctc_gpu(ck, load16(OUT / f"{k}.wav"), x["text"])["heard"])
    ck._m = None
    wait_gpu()
    for k, x in it.items():
        if "buzz" not in x:
            asr = asr or open_asr()
            x["buzz"] = score(x["text"], asr(load16(OUT / f"{k}.wav")))
    save(f, it)
    n = lambda t: len(re.findall(r"\w", t))
    rows = sorted((n(x["text"]), k, x) for k, x in it.items())
    for a, b in ((0, 9), (9, 12), (12, 16), (16, 20), (20, 26), (26, 60)):
        r = [x for c, k, x in rows if a <= c < b]
        if r:
            print(f"{a:2}-{b - 1:2} letters  n {len(r):3}  " + "  ".join(f"{j} {100 * sum(x[j]['edits'] for x in r) / sum(x[j]['letters'] for x in r):5.1f}%" for j in ("ctc", "buzz")) + f"  more than half wrong for both: {sum(min(x[j]['edits'] / max(1, x[j]['letters']) for j in ('ctc', 'buzz')) > .5 for x in r)}  quiet: {sum(x['rms_db'] < -40 for x in r)}")
    for j in ("ctc", "buzz"):
        A = sum(it[f"{i}{h}_{v}_{s}"][j]["edits"] for i in range(len(PAIRS)) for h in "ab" for v in VOICES for s in SEEDS)
        B = sum(it[f"{i}ab_{v}_{s}"][j]["edits"] for i in range(len(PAIRS)) for v in VOICES for s in SEEDS)
        L = sum(it[f"{i}ab_{v}_{s}"][j]["letters"] for i in range(len(PAIRS)) for v in VOICES for s in SEEDS)
        print(j, f"apart {100 * A / L:.1f}%  together {100 * B / L:.1f}%")


if __name__ == "__main__":
    judge() if sys.argv[1:] == ["judge"] else main()
