"""Crash recovery + listening-lab persistence on an ISOLATED server (temp data dir, port 3911).
Kills the server process mid-job, restarts it, resumes. Usage: python scripts/crash_e2e.py <server python> <empty data dir>"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY, DATA = sys.argv[1], Path(sys.argv[2])
BASE = "http://127.0.0.1:3911"
ok = True


def call(m, p, b=None):
    r = urllib.request.Request(BASE + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as x:
        return json.loads(x.read())


def start():
    env = {**os.environ, "MVS_DATA_DIR": str(DATA), "MVS_PORT": "3911", "PYTHONUTF8": "1"}
    p = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=open(DATA / "err.log", "ab"))
    for _ in range(60):
        try:
            call("GET", "/api/health")
            return p
        except Exception:
            time.sleep(0.5)
    raise SystemExit("server did not start")


def check(n, c, d=""):
    global ok
    ok &= bool(c)
    print("PASS" if c else "FAIL", n, "" if c else d, flush=True)


def ndone(g):
    return sum(c["status"] == "done" for c in call("GET", f"/api/jobs/{g}")["chunks"])


DATA.mkdir(parents=True, exist_ok=True)
p = start()
try:
    it = call("GET", "/api/lab/items?set=eval20")[0]
    call("POST", "/api/lab/rate", {"set": "eval20", "file": it["file"], "voice": it["voice"], "naturalness": 4, "pronunciation": 3})
    call("POST", "/api/lab/ab", {"set": "eval20", "idx": 0, "a_voice": "d_er_guun__s11", "b_voice": "d_er_ahmad__s11", "winner": "a"})
    text = " ".join(f"Энэ бол сэргээх туршилтын {n} дэх өгүүлбэр бөгөөд үргэлжлэх ёстой." for n in range(1, 11))
    gid = call("POST", "/api/generate", {"text": text, "voice_id": "d_er_guun__s11", "num_step": 16, "max_chars": 80, "seed": 1})["ids"][0]
    while ndone(gid) < 2:
        time.sleep(0.3)
    p.kill()
    p.wait()
    before = len(list((DATA / "cache/chunks").glob("*.wav")))
    p = start()
    j = call("GET", f"/api/jobs/{gid}")
    n = ndone(gid)
    check("job is resumable after a hard kill", j["status"] == "paused" and 2 <= n < len(j["chunks"]), (j["status"], n, len(j["chunks"])))
    mt = {f.name: f.stat().st_mtime for f in (DATA / "cache/chunks").glob("*.wav")}
    call("POST", f"/api/jobs/{gid}/retry", {})
    end = time.time() + 300  # loading the model from a busy disk alone can take 100 s
    while call("GET", f"/api/jobs/{gid}")["status"] not in ("done", "failed") and time.time() < end:
        time.sleep(0.5)
    j = call("GET", f"/api/jobs/{gid}")
    check("resume completes", j["status"] == "done", (j["status"], j["error"]))
    check("finished chunks were not re-rendered", all((DATA / "cache/chunks" / f).stat().st_mtime == t for f, t in mt.items()), before)
    r = next(i for i in call("GET", "/api/lab/items?set=eval20") if i["file"] == it["file"])["rating"]
    check("lab rating survives restart", r and r["naturalness"] == 4 and r["pronunciation"] == 3, r)
    s = {x["voice"]: x for x in call("GET", "/api/lab/summary?set=eval20")}
    check("A/B vote survives restart and is scored", s["d_er_guun__s11"]["ab_winrate"] == 1.0 and s["d_er_ahmad__s11"]["ab_winrate"] == 0.0)
finally:
    p.kill()
sys.exit(0 if ok else 1)
