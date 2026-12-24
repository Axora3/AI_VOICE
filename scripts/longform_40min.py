"""One uninterrupted narration of 40-60 minutes on its own server, real speech (Mongolian VITS on the CPU). Half way the server is killed without warning,
started again and the job resumed. Checks length, joints, silence, subtitles and that finished parts were not rendered twice.
Usage: longform_40min.py <server python> <empty data dir> [minutes]"""
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PY, DATA, MIN = sys.argv[1], Path(sys.argv[2]).resolve(), float((sys.argv[3:] or ["42"])[0])
assert not DATA.exists() or not any(DATA.iterdir()), "data dir must be empty"
DATA.mkdir(parents=True, exist_ok=True)
PORT, bad = "3917", 0
B = f"http://127.0.0.1:{PORT}"


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=300) as x:
        t = x.read()
        return json.loads(t) if "json" in x.headers.get("content-type", "") else t


def start():
    p = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1", "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT}, stdout=subprocess.DEVNULL, stderr=open(DATA / "err.log", "ab"))
    for _ in range(240):
        try:
            call("GET", "/api/health")
            return p
        except OSError:
            time.sleep(0.5)
    raise SystemExit("server did not start")


def stop(p):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


def check(n, ok, d=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", n, d, flush=True)


base = [x.strip() for x in (ROOT / "server" / "training_sentences_mn.txt").read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
text, k = [], 0
while sum(map(len, text)) < MIN * 60 * 14.0:  # every paragraph is different: a repeated one would come from the cache
    text.append(f"{k + 1} дэх хэсэг. " + " ".join(base[(k * 6 + j * (1 + k // 50)) % len(base)] for j in range(6)))
    k += 1
p = start()
try:
    v = next(x for x in call("GET", "/api/voices") if x["engine"] == "vits_mn")
    t0 = time.time()
    gid = call("POST", "/api/generate", {"text": "\n\n".join(text), "voice_id": v["id"], "seed": 9, "lufs": -16, "name": "Урт өгүүлэмж", "sentence_pause_ms": 250, "paragraph_pause_ms": 700})["ids"][0]
    done = lambda: sum(c["status"] == "done" for c in call("GET", f"/api/jobs/{gid}")["chunks"])
    n = len(call("GET", f"/api/jobs/{gid}")["chunks"])
    print("characters", sum(map(len, text)), "parts", n, flush=True)
    while done() < n // 2:
        time.sleep(3)
    had = done()
    stop(p)
    time.sleep(2)
    p = start()
    g = call("GET", f"/api/jobs/{gid}")
    check("after a kill the job is kept, paused, with its finished parts", g["status"] == "paused" and sum(c["status"] == "done" for c in g["chunks"]) >= had, f"{had} / {n}")
    t1 = time.time()
    call("POST", f"/api/jobs/{gid}/retry", {})
    while (g := call("GET", f"/api/jobs/{gid}"))["status"] in ("queued", "running", "paused"):
        time.sleep(4)
    check("resumed and finished", g["status"] == "done", g.get("error") or f"{(time.time() - t0) / 60:.1f} min in all")
    with wave.open(io.BytesIO(call("GET", f"/api/history/{gid}/audio"))) as w:
        sr, a = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    want = sum(c["duration_s"] + (c["pause_after_ms"] or 0) / 1000 for c in g["chunks"])
    check("40 minutes or more of audio, exactly the sum of its parts", len(a) / sr >= 2400 and abs(len(a) / sr - want) < 1.0, f"{len(a) / sr / 60:.1f} min")
    f = sr // 10
    e = np.sqrt((a[: len(a) // f * f].reshape(-1, f) ** 2).mean(1))
    run = best = 0
    for x in e < 0.003:
        run = run + 1 if x else 0
        best = max(best, run)
    sys.path.insert(0, str(ROOT))
    from server.loudness import lufs
    L = [lufs(a[int(i):int(i + 60 * sr)], sr) for i in np.linspace(0, len(a) - 60 * sr, 8)]
    check("an empty line in the text is heard as a pause, no hole longer than 2 s, no clipping", 6 <= best < 20 and sum(c["pause_after_ms"] == 700 for c in g["chunks"]) == len(text) and np.abs(a).max() < 0.9, f"longest silence {best / 10} s, peak {np.abs(a).max():.2f}")
    check("the level stays even from start to end", max(L) - min(L) < 3, f"{min(L):.1f} to {max(L):.1f} LUFS")
    s = call("GET", f"/api/history/{gid}/subtitles?fmt=json")["cues"]
    check("subtitles run to the end in order", abs(s[-1]["end"] - want) < 2 and all(x["end"] <= y["start"] + 1e-3 for x, y in zip(s, s[1:])), f"{len(s)} cues")
finally:
    stop(p)
sys.exit(bad)
