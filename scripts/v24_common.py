"""Shared by the V2.4 measurements. The user's studio on 3910 always comes first: `wait_gpu` waits while it speaks or trains, and while the GPU is hot."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
WORK = Path.home() / ".cache" / "mvs-v24"  # audio and results of the measurements; outside Git and outside the user's data
ACCEPT = {  # readings that are also right, decided by grammar and not by results
    "ютүб": ["юутүүб"], "зургаа аравны": ["зургаан бүхэл аравны"], "гуравдугаар сарын": ["гурван сарын"]}


def wait_gpu(limit: float = 82, cool: float = 70) -> float:
    """Seconds waited. Above `limit` °C it rests until `cool` °C; the studio itself pauses at 86."""
    t, hot = time.time(), False
    while True:
        why = ""
        try:
            for p in ("queue", "train/run"):
                j = json.loads(urllib.request.urlopen(f"http://127.0.0.1:3910/api/{p}", timeout=5).read())
                if p == "queue" and (j["current"] or j["jobs"] or j["line"]["owner"]) or p != "queue" and j["run"] and j["run"]["status"] in ("loading", "training", "paused"):
                    why = "the user's studio is working"
        except OSError:
            pass  # not running
        c = int(subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"], capture_output=True, text=True).stdout.split()[0])
        hot = c > (cool if hot else limit)
        if not why and not hot:
            return time.time() - t
        time.sleep(3)


def letters(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^а-яёөү ]", " ", t.lower().replace("ъ", "ь"))).strip()


def lev(a, b) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


def score(want: str, heard: str) -> dict:
    """Edits, letters, word edits, words against the nearest right reading; `raw` keeps case, punctuation and digits."""
    refs = [letters(want)]
    for k, alts in ACCEPT.items():
        refs += [r.replace(k, a) for r in list(refs) if k in r for a in alts]
    h = letters(heard)
    best = min(refs, key=lambda r: lev(r, h) / max(1, len(r)))
    # spaces are left out for the letter count: recognition joins and splits words freely
    x, y = best.replace(" ", ""), h.replace(" ", "")
    return {"edits": lev(x, y), "letters": len(x), "word_edits": lev(best.split(), h.split()), "words": len(best.split()), "raw": round(lev(want, heard) / max(1, len(want)), 4)}


def sentences(name: str) -> list[dict]:
    from mn_layer.normalize import normalize
    out = []
    for i, l in enumerate((ROOT / "eval" / name).read_text(encoding="utf-8").splitlines()):
        c = l.replace("¶", "\n\n").split("\t")
        out.append({"id": i, "kind": c[0], "text": c[1], "want": c[2] if len(c) > 2 else normalize(c[1]).text})
    return out


def save(p: Path, x) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")
    t.replace(p)
