"""Are sentences cut apart in the right place? On the passages of v24_context.py, spoken in one breath: each half is given to the small recogniser and compared with its own sentence.
A wrong cut moves words from one half to the other and shows as many more wrong letters than the whole passage has."""
import json
from types import SimpleNamespace

import soundfile as sf

from v24_context import OUT, P
from v24_bench import ctc_gpu
from v24_common import score
from server import prosody

it = json.loads((OUT / "items.json").read_text(encoding="utf-8"))
ck, n, whole, halves, bad = SimpleNamespace(_m=None, _p=None), 0, 0, 0, []
import numpy as np
import torch
import torchaudio
for k, x in it.items():
    w, sr = sf.read(str(OUT / f"together_{k}.wav"), dtype="float32")
    t = P[int(k.split("_")[0])]
    y = prosody.split(w, sr, list(t))
    if not y:
        print("not certain, read alone:", k)
        continue
    r = [score(s, ctc_gpu(ck, np.pad(torchaudio.functional.resample(torch.from_numpy(prosody.tidy(p, sr).copy()), sr, 16000).numpy(), 4800), s)["heard"])["edits"] for s, p in zip(t, y)]
    n, whole, halves = n + 1, whole + x["together"]["ctc"]["edits"], halves + sum(r)
    if sum(r) > x["together"]["ctc"]["edits"] + 5:
        bad.append((k, r, x["together"]["ctc"]["edits"]))
print(f"cut {n} of {len(it)}; letters wrong as a whole {whole}, after the cut {halves}; suspicious cuts {bad}")
