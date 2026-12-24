"""Voice training from recording to a usable voice, on its own server and data folder, real GPU.
The "speaker" is a Mongolian VITS voice reading the recorder's own sentences, so no person is imitated.
Usage: train_e2e.py <server python> <empty data dir> [steps]"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY, DATA = sys.argv[1], Path(sys.argv[2]).resolve()
STEPS, PORT = (sys.argv[3:] or ["50"])[0], "3915"
assert not DATA.exists() or not any(DATA.iterdir()), "data dir must be empty"
DATA.mkdir(parents=True, exist_ok=True)
B, fails, N = f"http://127.0.0.1:{PORT}", [], 34


def call(m, p, b=None, raw=None, timeout=300):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "audio/wav" if raw else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:400], flush=True)
    if not ok:
        fails.append(n)


GEN = f"""
import sys, json; sys.path.insert(0, {str(ROOT)!r})
import numpy as np, soundfile as sf
from server.engine_vits import VitsEngine
from server.routes_train import sentences
from mn_layer.normalize import normalize
from pathlib import Path
e = VitsEngine(); d = Path({str(DATA)!r}) / 'src'; d.mkdir()
for s in sentences()[:{N}]:
    sf.write(str(d / f"{{s['idx']}}.wav"), np.r_[np.zeros(4000, 'f'), e.synthesize(normalize(s['text']).text, speaker='base/spk_0137', seed=1), np.zeros(4000, 'f')], 24000, subtype='PCM_16')
"""
env = {**os.environ, "PYTHONUTF8": "1"}
subprocess.run([PY, "-c", GEN], check=True, env=env, stderr=subprocess.DEVNULL)
srv = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**env, "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT, "MVS_TRAIN_STEPS": STEPS}, stdout=subprocess.DEVNULL, stderr=open(DATA / "err.log", "ab"))
try:
    for _ in range(120):
        try:
            call("GET", "/api/health")
            break
        except OSError:
            time.sleep(0.5)
    check("training without consent is refused", call("POST", "/api/train/run")[0] == 403)
    call("POST", "/api/train/consent")
    check("too few recordings are refused", call("POST", "/api/train/run")[0] == 409)
    for i in range(N):
        call("PUT", f"/api/train/clips/{i}", raw=(DATA / "src" / f"{i}.wav").read_bytes())
    # one clip that says something else
    call("PUT", "/api/train/clips/0", raw=(DATA / "src" / "9.wav").read_bytes())
    s, r = call("POST", "/api/train/check")
    st = call("GET", "/api/train/state")[1]["clips"]
    check("recognition finds the clip that does not match its sentence", s == 200 and st["0"]["ok"] is False, (s, r, st["0"]))
    print("   checked", r["checked"], "flagged", r["suspicious"])
    s, r = call("POST", "/api/train/run")
    check("training starts", s == 200, (s, r))
    def until(done, limit=900):
        t = time.time()
        while not done(d := call("GET", "/api/train/run")[1]["run"]) and time.time() - t < limit:
            time.sleep(2)
        return d
    over = lambda d: d["status"] not in ("loading", "training")
    until(lambda d: over(d) or d["step"] >= 25)
    s, r = call("POST", "/api/train/run/stop")
    d = until(over)
    before = d["val_before"]
    check("stop keeps the work done so far", s == 200 and d["status"] == "stopped" and d["resumable"] and d["step"] >= 25, (s, r, d))
    for _ in range(30):  # the process needs a moment to leave the GPU
        s, r = call("POST", "/api/train/run?resume=true")
        if s != 409:
            break
        time.sleep(1)
    d = until(lambda d: over(d) or d["step"] > 25)
    check("resume continues instead of starting again", s == 200 and d["history"][0]["step"] == 25 and d["step"] >= 25 and d["val_before"] == before, (s, r, d))
    d = until(over)
    check("training finishes", d["status"] == "done", d.get("error"))
    print("   ", {k: d.get(k) for k in ("clips", "trainable", "val_before", "best", "sec_per_step", "peak_vram_gb", "history")})
    if d.get("best") and d["best"] < d["val_before"]:
        s, r = call("POST", "/api/train/run/voice")
        check("the result becomes a library voice", s == 200, (s, r))
        if s != 200:
            raise SystemExit(1)
        s, g = call("POST", "/api/generate", {"text": "Шинэ хоолойгоор уншиж байна.", "voice_id": r["id"], "num_step": 16, "seed": 1})
        t = time.time()
        while (j := call("GET", f"/api/jobs/{g['ids'][0]}")[1])["status"] in ("queued", "running") and time.time() - t < 200:
            time.sleep(1)
        check("the trained voice speaks", j["status"] == "done", j["error"])
        # choosing a checkpoint by measurement and by ear
        run = call("GET", "/api/train/runs")[1][0]
        check("checkpoints are kept with their held-out error", len(run["checkpoints"]) >= 2 and all(c["val"] for c in run["checkpoints"]), run)
        s, r2 = call("POST", f"/api/train/runs/{run['run']}/evaluate")
        t = time.time()
        while (e := call("GET", "/api/train/runs")[1][0])["evaluating"] == "running" and time.time() - t < 900:
            time.sleep(2)
        ev = e["eval"]
        check("every checkpoint is compared with plain cloning", s == 200 and ev and len(ev["results"]) == len(run["checkpoints"]) + 1 and all(x["similarity"] is not None for x in ev["results"]), (e["evaluating"], ev))
        print("   ", ev and ev["results"], "recommended", ev and ev["recommended"])
        b = call("GET", f"/api/train/runs/{run['run']}/blind")[1]
        s, v = call("POST", f"/api/train/runs/{run['run']}/vote?i=0&side=a")
        check("blind pairs hide the version until the vote, which is saved", "step" not in json.dumps(b) and len(b["pairs"]) == 3 and s == 200 and v["chosen"] in ("clone", "trained"), (b, v))
        c0 = run["checkpoints"][0]["step"]
        s, _ = call("POST", f"/api/train/voices/{r['id']}/checkpoint?run={run['run']}&step={c0}")
        s2, g = call("POST", "/api/generate", {"text": "Өмнөх хувилбараар уншиж байна.", "voice_id": r["id"], "num_step": 16, "seed": 1})
        t = time.time()
        while (j := call("GET", f"/api/jobs/{g['ids'][0]}")[1])["status"] in ("queued", "running") and time.time() - t < 200:
            time.sleep(1)
        check("an earlier checkpoint can be restored and speaks", s == 200 and j["status"] == "done", (s, j["error"]))
        s, _ = call("DELETE", f"/api/train/runs/{run['run']}")
        s2, g = call("POST", "/api/generate", {"text": "Сургалтыг устгасны дараа ч уншина.", "voice_id": r["id"], "num_step": 16, "seed": 1})
        t = time.time()
        while (j := call("GET", f"/api/jobs/{g['ids'][0]}")[1])["status"] in ("queued", "running") and time.time() - t < 200:
            time.sleep(1)
        check("deleting the training leaves recordings and the saved voice", s == 200 and j["status"] == "done" and call("GET", "/api/train/state")[1]["recorded"] == N, (s, j["error"]))
finally:
    srv.kill()
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
