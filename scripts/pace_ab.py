"""A/B: engine's own duration estimate vs explicit pace (chars/sec) — same voice, seed, text.
Writes samples/pace_ab/results.json (items with voice=<pace label>) for asr_check / fair_cer."""
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:3910"
ROOT = Path(__file__).resolve().parents[1]
VOICE = sys.argv[1] if len(sys.argv) > 1 else "d_em_zaluu__s11"
PACES = [0, 14.0, 12.5]


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read())


sents = [l.split("\t", 1)[1] for l in (ROOT / "tests/fixtures/eval_sentences_mn.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
pick = [0, 2, 4, 6, 12, 15, 17, 18]
out = ROOT / "samples" / "pace_ab"
out.mkdir(parents=True, exist_ok=True)
items = []
for pace in PACES:
    for i in pick:
        gid = call("POST", "/api/generate", {"text": sents[i], "voice_id": VOICE, "seed": 500 + i, "pace_cps": pace, "speed": 1.0,
                                             "name": f"pace_ab {pace} {i}"})["ids"][0]
        while (j := call("GET", f"/api/jobs/{gid}"))["status"] not in ("done", "failed"):
            time.sleep(1)
        label = "auto" if pace == 0 else f"pace{pace}"
        it = {"voice": label, "idx": i, "text": sents[i], "status": j["status"], "duration_s": j["duration_s"]}
        if j["status"] == "done":
            fn = f"{label}__{i:02d}.wav"
            shutil.copy(ROOT / "data" / j["output_path"], out / fn)
            it["file"] = fn
            it["cps"] = round(len(j["normalized_text"]) / j["duration_s"], 2)
        items.append(it)
        print(json.dumps(it, ensure_ascii=False), flush=True)
(out / "results.json").write_text(json.dumps({"voice": VOICE, "items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
