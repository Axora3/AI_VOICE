"""Speaker separation on conversations whose speakers are known: donated voices (their own recordings) cut into turns.
The threshold is chosen on conversations of 120 people and tested on other people. Usage (server python): diarize_eval.py"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402

from server import diarize  # noqa: E402
from server.speaker import embed_many  # noqa: E402

bank = [b for b in json.loads((ROOT / "samples/voice_bank/bank.json").read_text(encoding="utf-8")) if b.get("role") == "identity"]
r = np.random.default_rng(4)
r.shuffle(bank)
from itertools import permutations  # noqa: E402


def talk(people, n_spk, d, name):
    who = [people[i] for i in r.choice(len(people), n_spk, replace=False)]
    src, order, parts, segs, t = {}, [], [], [], 0.0
    for b in who:
        w, sr = sf.read(str(ROOT / "samples/voice_bank/src" / b["source_file"]), dtype="float32", always_2d=True)
        src[b["id"]] = torchaudio.functional.resample(torch.from_numpy(w.mean(1)), sr, 16000).numpy()
    for k in range(12):
        j = int(r.integers(n_spk)) if k >= n_spk else k
        w, dur = src[who[j]["id"]], float(r.uniform(1.0, 3.5))
        a = int(r.uniform(0.3, max(0.31, len(w) / 16000 - dur - 0.1)) * 16000)
        x = w[a:a + int(dur * 16000)]
        order.append(j)
        segs.append({"start": t, "end": t + len(x) / 16000})
        parts += [x, np.zeros(4800, np.float32)]
        t += len(x) / 16000 + 0.3
    p = Path(d) / f"{name}.wav"
    sf.write(str(p), np.concatenate(parts), 16000, subtype="PCM_16")
    return {"n": n_spk, "order": order, "segs": segs, "audio": p}


def right(lab, order, n):
    L = sorted(set(lab))
    m = max(n, len(L))
    return max(sum(pm[L.index(a)] == b for a, b in zip(lab, order)) for pm in permutations(range(m), len(L))) if m < 8 else 0


def run(T, join):
    seg = cnt = tot = 0
    for c in T:
        dur = [c["segs"][i]["end"] - c["segs"][i]["start"] for i in c["use"]]
        long = [k for k, d in enumerate(dur) if d >= 1.8] or list(range(len(dur)))
        lab = diarize.assign(c["E"], long, join)
        seg += right(lab, [c["order"][i] for i in c["use"]], c["n"])
        tot += len(lab)
        cnt += len(set(lab)) == c["n"]
    return seg / tot, cnt / len(T)


with tempfile.TemporaryDirectory() as d:
    mix = (1, 2, 2, 2, 3, 3, 4)
    dev, test = [talk(bank[:120], n, d, f"d{i}") for i, n in enumerate(mix * 2)], [talk(bank[120:], n, d, f"t{i}") for i, n in enumerate(mix * 2)]
    allE = {}
    from server.speaker import embed_many as em
    for c in dev + test:
        c["use"], c["E"] = diarize.embed_segments(c["audio"], c["segs"], em)
grid = {round(j, 2): run(dev, j) for j in np.arange(0.12, 0.5, 0.04)}
print({k: (round(a, 3), round(b, 2)) for k, (a, b) in grid.items()})
best = max(grid, key=lambda k: sum(grid[k]))
s, n = run(test, best)
print("chosen", best, "| on new people: segments right", round(s, 3), "speaker count right", round(n, 2), "| shipped value", diarize.JOIN, [round(x, 3) for x in run(test, diarize.JOIN)])
(ROOT / "samples" / "diarize_eval.json").write_text(json.dumps({"dev": {str(k): v for k, v in grid.items()}, "chosen": float(best), "test_segments": s, "test_count": n, "conversations": len(test)}), encoding="utf-8")
