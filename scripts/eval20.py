"""Render the 20 unseen evaluation sentences with N voices through the running
server (production path: normalize -> dictionary -> chunk -> FP32 engine -> speech check),
copy WAVs to samples/eval20/ and write results.json for asr_check.py / fair_cer.py."""
import argparse
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:3910"
ROOT = Path(__file__).resolve().parents[1]


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", required=True, help="comma list of voice ids")
    ap.add_argument("--steps", type=int, default=32)
    a = ap.parse_args()
    sents = [l.split("\t", 1) for l in (ROOT / "tests/fixtures/eval_sentences_mn.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    out = ROOT / "samples" / "eval20"
    out.mkdir(parents=True, exist_ok=True)
    rpath = out / "results.json"
    data = json.loads(rpath.read_text(encoding="utf-8")) if rpath.exists() else {"items": []}
    have = {(i["voice"], i["idx"]) for i in data["items"]}
    for vid in a.voices.split(","):
        for idx, (cat, text) in enumerate(sents):
            if (vid, idx) in have:
                continue
            gid = call("POST", "/api/generate", {"text": text, "voice_id": vid, "num_step": a.steps, "seed": 1000 + idx,
                                                 "name": f"eval20 {vid} {idx:02d}"})["ids"][0]
            while True:
                j = call("GET", f"/api/jobs/{gid}")
                if j["status"] in ("done", "failed"):
                    break
                time.sleep(1)
            item = {"voice": vid, "idx": idx, "category": cat, "text": text, "normalized": j["normalized_text"],
                    "status": j["status"], "error": j["error"], "duration_s": j["duration_s"], "gen_s": j["gen_seconds"]}
            if j["status"] == "done":
                fname = f"{vid}__{idx:02d}.wav"
                shutil.copy(ROOT / "data" / j["output_path"], out / fname)
                item["file"] = fname
                item["rtf"] = round(j["gen_seconds"] / max(j["duration_s"], 1e-6), 3)
            data["items"].append(item)
            rpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({k: item.get(k) for k in ("voice", "idx", "status", "duration_s", "rtf")}), flush=True)
    data["items"] = [i for i in data["items"] if i.get("file")] + [i for i in data["items"] if not i.get("file")]
    rpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
