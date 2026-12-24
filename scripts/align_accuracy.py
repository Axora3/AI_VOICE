"""How exact are the word times of Subtitle Studio? Words are spoken one by one (Mongolian VITS), trimmed to their audible part and joined with known
silences, so the true start and end of every word is known. Usage (server python): align_accuracy.py"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from server.engine_vits import VitsEngine  # noqa: E402
from server.routes_subs import run_align  # noqa: E402

LINES = ["өглөө эрт босоод цонхоо нээгээд гадагшаа харлаа", "хөгшин эр удаан бодлогоширсны эцэст толгой дохив", "маргааш бид бүгдээрээ хөдөө явахаар шийдсэн", "ширээн дээр хуучин ном нээлттэй хэвтэж байлаа"]
SR, GAPS = 24000, (0.06, 0.12, 0.25)


def trim(w):
    e = np.convolve(np.abs(w), np.ones(240) / 240, "same")
    ix = np.flatnonzero(e > 0.04 * e.max())
    return w[ix[0]:ix[-1] + 1]


e, items, truth = VitsEngine(), [], []
spk = json.loads((ROOT / "samples/vits/deep.json").read_text(encoding="utf-8"))["ranking"]
with tempfile.TemporaryDirectory() as d:
    for k, line in enumerate(LINES):
        words = {}
        for w in line.split():
            words[w] = trim(e.synthesize(w + ".", speaker=list(spk)[k], seed=3))
        for g in GAPS:
            parts, t, tr = [np.zeros(int(0.2 * SR), np.float32)], 0.2, []
            for w in line.split():
                tr.append((t, t + len(words[w]) / SR))
                parts += [words[w], np.zeros(int(g * SR), np.float32)]
                t += len(words[w]) / SR + g
            p = Path(d) / f"{k}_{g}.wav"
            sf.write(str(p), np.concatenate(parts), SR, subtype="PCM_16")
            items.append({"audio": str(p), "text": line})
            truth.append(tr)
    res = run_align(items)
s, n, miss = [], [], 0
for r, tr in zip(res, truth):
    for w, (a, b) in zip(r, tr):
        if w["s"] is None:
            miss += 1
            continue
        s.append(abs(w["s"] - a))
        n.append(abs(w["e"] - b))
out = {"words": len(s), "missed": miss, "start_ms": {"median": round(1000 * float(np.median(s))), "p90": round(1000 * float(np.percentile(s, 90)))},
       "end_ms": {"median": round(1000 * float(np.median(n))), "p90": round(1000 * float(np.percentile(n, 90)))}, "start_within_100ms": round(float(np.mean(np.array(s) <= 0.1)), 3), "start_within_200ms": round(float(np.mean(np.array(s) <= 0.2)), 3)}
(ROOT / "samples/vits/align_accuracy.json").write_text(json.dumps(out), encoding="utf-8")
print(json.dumps(out))
