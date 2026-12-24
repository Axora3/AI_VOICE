"""Real long-form integration test through the running Studio server:
>=10,000 chars, chunking, cancel mid-way, resume, finish, verify audio + SRT.
Usage: python scripts/longform_test.py [--steps 16]"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:3910"
ROOT = Path(__file__).resolve().parents[1]


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if r.headers.get("content-type", "").startswith("application/json") else raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=16)
    ap.add_argument("--voice", default="")
    a = ap.parse_args()
    chapter = (ROOT / "tests" / "fixtures" / "longform_chapter.txt").read_text(encoding="utf-8")
    text = "\n\n".join(f"{i} бүлэг\n\n{chapter}" for i in range(1, 9))
    assert len(text) >= 10_000, len(text)
    voices = call("GET", "/api/voices")
    voice = a.voice or voices[0]["id"]
    rep = {"chars": len(text), "voice": voice, "num_step": a.steps}
    gid = call("POST", "/api/generate", {"text": text, "voice_id": voice, "num_step": a.steps, "seed": 4242,
                                         "name": "Longform 10k тест"})["ids"][0]
    rep["id"] = gid
    t0 = time.time()
    # wait until 3 chunks are done, then cancel
    while True:
        j = call("GET", f"/api/jobs/{gid}")
        done = sum(c["status"] == "done" for c in j["chunks"])
        if done >= 3:
            call("POST", f"/api/jobs/{gid}/cancel")
            break
        if j["status"] == "failed":
            print(json.dumps(j, ensure_ascii=False)[:2000]); return 1
        time.sleep(2)
    while call("GET", f"/api/jobs/{gid}")["status"] not in ("cancelled", "failed"):
        time.sleep(1)
    j = call("GET", f"/api/jobs/{gid}")
    rep["chunks_total"] = len(j["chunks"])
    rep["done_at_cancel"] = sum(c["status"] == "done" for c in j["chunks"])
    rep["status_after_cancel"] = j["status"]
    # resume (only non-done chunks re-render)
    call("POST", f"/api/jobs/{gid}/retry", {})
    while True:
        j = call("GET", f"/api/jobs/{gid}")
        if j["status"] in ("done", "failed"):
            break
        time.sleep(3)
    rep.update(status=j["status"], error=j["error"], duration_s=j["duration_s"], wall_s=round(time.time() - t0, 1),
               gen_seconds=j["gen_seconds"], max_chunk_chars=max(len(c["text"]) for c in j["chunks"]))
    if j["status"] == "done":
        rep["rtf_wall"] = round(rep["wall_s"] / j["duration_s"], 3)
        srt = call("GET", f"/api/history/{gid}/subtitles?fmt=srt").decode("utf-8")
        rep["srt_cues"] = srt.count(" --> ")
        rep["tags_in_subtitles"] = "[" in srt
        # Mongolian tag names must never reach the engine text
        j2 = call("GET", f"/api/jobs/{gid}")
        rep["mongolian_tag_leaked_to_engine"] = any(re.search(r"\[[А-Яа-яӨөҮүЁё ]+\]", c["text"]) for c in j2["chunks"])
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    (ROOT / "samples" / "longform_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if j["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
