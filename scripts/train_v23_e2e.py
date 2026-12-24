"""V2.3 training on the real GPU, own server and data: frozen list, heat pause (SIMULATED sensor), stop, resume, changed data, second larger training, comparison on unseen text.
The "speaker" is a Mongolian VITS voice reading the recorder's sentences, so no person is imitated. About 15 minutes.
Usage: train_v23_e2e.py <server python> <empty data dir> [steps]"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY, DATA, STEPS, PORT = sys.argv[1], Path(sys.argv[2]).resolve(), (sys.argv[3:] or ["50"])[0], "3918"
assert not DATA.exists() or not any(DATA.iterdir()), "data dir must be empty"
DATA.mkdir(parents=True, exist_ok=True)
B, FAKE, fails = f"http://127.0.0.1:{PORT}", DATA / "sensor.json", []


def call(m, p, b=None, raw=None):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "audio/wav" if raw else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except ConnectionResetError:
        if m != "GET":
            raise
        print("NOTE  connection reset, asked again:", p, flush=True)
        return call(m, p)


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:500], flush=True)
    if not ok:
        fails.append(n)


def heat(t):
    tmp = FAKE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"line": f"SIM, 6144, 3000, 90, {t}, 110, 120, 40"}), encoding="utf-8")
    tmp.replace(FAKE)


def until(f, s=600):
    t = time.time()
    while not (r := f()) and time.time() - t < s:
        time.sleep(0.5)
    return r


GEN = f"""
import sys, json; sys.path.insert(0, {str(ROOT)!r})
import numpy as np, soundfile as sf
from server.engine_vits import VitsEngine
from server.sentences import bank, ordered
from mn_layer.normalize import normalize
from pathlib import Path
e = VitsEngine(); d = Path({str(DATA)!r}) / 'src'; d.mkdir()
for s in ordered(bank())[:46]:
    sf.write(str(d / f"{{s['sid']}}.wav"), np.r_[np.zeros(4000, 'f'), e.synthesize(normalize(s['text']).text, speaker='base/spk_0137', seed=1), np.zeros(4000, 'f')], 24000, subtype='PCM_16')
"""
env = {**os.environ, "PYTHONUTF8": "1"}
subprocess.run([PY, "-c", GEN], check=True, env=env, stderr=subprocess.DEVNULL)
heat(55)
srv = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**env, "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT, "MVS_TRAIN_STEPS": STEPS, "MVS_FAKE_GPU": str(FAKE), "MVS_GPU_EVERY": "0.5"}, stdout=open(DATA / "out.log", "wb"), stderr=subprocess.STDOUT)
run = lambda: call("GET", "/api/train/run")[1]["run"]
over = lambda: (d := run()) and d["status"] not in ("loading", "training", "paused") and d
try:
    def up():
        try:
            return call("GET", "/api/health")[0] == 200
        except OSError:
            return False
    until(up, 60)
    call("PUT", "/api/gpu/guard", {"enabled": True, "warn": 78, "pause": 84, "resume": 70, "cool_s": 1, "auto_resume": True})
    call("POST", "/api/train/consent")
    call("PUT", "/api/train/plan", {"total": 100})

    def record(n):
        k = 0
        for x in call("GET", "/api/train/items")[1]:
            f = DATA / "src" / f"{x['sid']}.wav"
            if k >= n or x["approved"] or not f.exists():
                continue
            s, r = call("PUT", f"/api/train/takes/{uuid.uuid4().hex}?sid={x['sid']}", raw=f.read_bytes())
            if s == 200 and r["ok"] and not r["approved_at"]:
                call("POST", f"/api/train/takes/{r['id']}/decide?good=true")
            k += s == 200 and r["ok"]
        return call("GET", "/api/train/plan")[1]["status"]["approved"]
    n = record(36)
    print("    approved", n)
    s, r = call("POST", "/api/train/run", {"count": 30})
    check("a training starts with 30 of them", s == 200, r)
    R1 = DATA / "training" / "lora" / r["run"]
    m0 = (R1 / "manifest.json").read_bytes()
    rows = json.loads(m0)
    check("30 clips are frozen with their checksums, at least 3 held out", len(rows) == 30 and sum(x["split"] == "val" for x in rows) >= 3 and all(hashlib.sha256((R1 / x["file"]).read_bytes()).hexdigest() == x["sha256"] for x in rows))
    check("nobody else gets the GPU meanwhile", call("POST", "/api/models/selftest?num_step=8")[0] == 409)
    until(lambda: (run() or {}).get("step", 0) >= 10)
    heat(90)
    p = until(lambda: (d := run())["status"] == "paused" and d, 60)
    st = p and p["step"]
    time.sleep(3)
    check(f"heat (simulated) pauses the training at step {st} with its state on the disk", p and run()["step"] == st and (R1 / "state.pt").exists(), p)
    heat(60)
    check("and it goes on by itself", bool(until(lambda: run()["status"] == "training" and run()["step"] > st, 60)))
    n2 = record(4)
    check("new recordings during the training do not change its list", n2 > n and (R1 / "manifest.json").read_bytes() == m0, (n, n2))
    until(lambda: run()["step"] >= 25)
    call("POST", "/api/train/run/stop")
    d = until(over)
    check(f"stopped at step {d['step']}, not thrown back to 25", d["status"] == "stopped" and d["step"] >= 25 and d["resumable"], d)
    f = R1 / rows[0]["file"]
    keep = f.read_bytes()
    f.unlink()  # it is a hard link: replace, do not write through it
    f.write_bytes(keep[:-2] + b"\1\1")
    s, e = until(lambda: (z := call("POST", "/api/train/run?resume=true"))[0] == 409 and "GPU" not in z[1] and "явагдаж" not in z[1] and z, 30) or (0, "")
    check("changed data is noticed and not continued", s == 409 and "өөрчлөгдсөн" in e, (s, e))
    f.write_bytes(keep)
    s, e = call("POST", "/api/train/run?resume=true")
    at = d["step"]
    d = until(over)
    check("the same data continues and finishes", s == 200 and d["status"] == "done" and [h["step"] for h in d["history"]][:1] == [25] and d["step"] == int(STEPS), (s, e, d.get("error")))
    print("    ", {k: d.get(k) for k in ("clips", "val_before", "best", "sec_per_step", "peak_vram_gb", "rested_s", "history")}, "continued from", at)
    s, r2 = until(lambda: (z := call("POST", "/api/train/run", {}))[0] == 200 and z, 30) or (0, {})
    d2 = until(over)
    sel = d2["clips_used"]
    check(f"a second training with all {sel} clips; the first one is untouched", s == 200 and d2["status"] == "done" and sel > 30 and (R1 / "adapter.safetensors").exists(), d2)
    v1 = {x["idx"]: x["split"] for x in rows}
    v2 = {x["idx"]: x["split"] for x in json.loads((DATA / "training" / "lora" / r2["run"] / "manifest.json").read_text(encoding="utf-8"))}
    check("what the first held out is not trained on by the second", all(v2.get(k) == "val" for k, v in v1.items() if v == "val" and k in v2), [(k, v2.get(k)) for k, v in v1.items() if v == "val"])
    for name in (R1.name, r2["run"]):
        s, e = until(lambda: (z := call("POST", f"/api/train/runs/{name}/evaluate"))[0] == 200 and z, 60) or (0, "")
        until(lambda: not next(x for x in call("GET", "/api/train/runs")[1] if x["run"] == name)["evaluating"], 900)
    ev = {x["run"]: x["eval"] for x in call("GET", "/api/train/runs")[1]}
    check("every checkpoint is measured on unseen sentences", all(e and len(e["texts"]) == 5 and all(z["similarity"] is not None for z in e["results"]) for e in ev.values()), ev)
    s, e = until(lambda: (z := call("POST", "/api/train/compare", {"runs": list(ev)}))[0] == 200 and z, 60) or (0, "")
    c = until(lambda: (z := call("GET", "/api/train/compare")[1])["status"] != "running" and z, 1500)
    check("30 clips, all clips and no training are compared on the same 20 unseen sentences", c["result"] and len(c["result"]["rows"]) == 3 and c["result"]["texts"] == 20, c)
    for x in (c["result"] or {}).get("rows", []):
        print("    ", x)
finally:
    srv.kill()
    if (p := DATA / "training" / "lora").exists():
        for f in p.glob("*/pid"):  # only a trainer this test started
            subprocess.run(["taskkill", "/F", "/PID", f.read_text()], capture_output=True)
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
