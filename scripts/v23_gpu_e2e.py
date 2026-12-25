"""V2.3 on the real GPU with OmniVoice, own server and data folder. Heat is SIMULATED through a fake sensor file; nothing is heated on purpose.
Before loading anything the real temperature is read, and the test does not start above 75 °C.
Usage: v23_gpu_e2e.py <server python> <empty data dir>"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.thermal import read_sensor  # noqa: E402

PY, DATA, PORT, fails = sys.argv[1], Path(sys.argv[2]).resolve(), "3917", []
assert not DATA.exists() or not any(DATA.iterdir()) or (DATA / "studio.db").exists() and "OneDrive" not in str(DATA), "an empty folder, or a throwaway copy of a library outside the project"
DATA.mkdir(parents=True, exist_ok=True)
real = read_sensor()
assert real and real["temp_c"] and real["temp_c"] < 75, f"GPU not ready: {real}"
FAKE, B = DATA / "sensor.json", f"http://127.0.0.1:{PORT}"


def heat(t, fan="40"):
    tmp = FAKE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"line": f"SIM, 6144, 3000, 90, {t}, 110, 120, {fan}"}), encoding="utf-8")
    tmp.replace(FAKE)


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x:
            d = x.read()
            return x.status, json.loads(d) if "json" in x.headers.get("content-type", "") else d
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:500], flush=True)
    if not ok:
        fails.append(n)


def until(f, s=90):
    t = time.time()
    while not (r := f()) and time.time() - t < s:
        time.sleep(0.2)
    return r


heat(60, "254")
srv = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1", "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT, "MVS_FAKE_GPU": str(FAKE), "MVS_GPU_EVERY": "0.4"}, stdout=open(DATA / "out.log", "wb"), stderr=subprocess.STDOUT)
try:
    def up():
        try:
            return call("GET", "/api/health")[0] == 200
        except OSError:
            return False
    assert until(up, 60), "server did not start"
    s, g = call("GET", "/api/gpu")
    check("a fan at 254 % is shown as no information", g["now"]["fan_pct"] is None and g["now"]["simulated"], g["now"])
    call("PUT", "/api/gpu/guard", {"enabled": True, "warn": 78, "pause": 84, "resume": 70, "cool_s": 2, "auto_resume": True})
    v = next(x for x in call("GET", "/api/voices")[1] if x["engine"] == "omnivoice" and x["kind"] == "donated")
    job = lambda i: call("GET", f"/api/jobs/{i}")[1]
    text = "\n\n".join(f"{w} хэсэг. Тэр орой хотын гудамжаар бороо асгарч байлаа." for w in ("Нэгдүгээр", "Хоёрдугаар", "Гуравдугаар", "Дөрөвдүгээр"))
    gid = call("POST", "/api/generate", {"text": text, "voice_id": v["id"], "num_step": 16, "seed": 3})[1]["ids"][0]
    dn = lambda j: [c for c in j["chunks"] if c["status"] == "done"]
    until(lambda: len(dn(job(gid))) >= 1, 120)
    heat(88)
    j = until(lambda: (x := job(gid))["status"] == "paused" and x)
    n = len(dn(job(gid)))
    check(f"88 °C (simulated) stops the job after a finished part ({n} of 4 kept)", j and 1 <= n < 4 and "84" in (j["error"] or ""), j and j["error"])
    lane = call("GET", "/api/health")[1]["gpu_line"]
    check("the GPU is free while it rests, and nobody else may start", lane["owner"] is None and "thermal" in lane["holds"] and call("POST", "/api/models/selftest?num_step=8")[0] == 409, lane)
    check("the button refuses while it is still hot", call("POST", "/api/gpu/resume")[0] == 409)
    time.sleep(1.5)
    check("nothing more was rendered meanwhile", len(dn(job(gid))) == n)
    heat(65)
    j = until(lambda: (x := job(gid))["status"] == "done" and x, 120)
    check("after steady cooling it goes on by itself and finishes", j and j["stats"]["hold_s"] > 2 and j["stats"]["takes"] == 4, j and j["stats"])
    print("    ", {k: j["stats"][k] for k in ("load_s", "render_s", "hold_s", "wall_s", "first_low", "first_high", "max_temp_c")}, "audio", j["duration_s"])
    # sensor goes silent in the middle of a job
    gid = call("POST", "/api/generate", {"text": text, "voice_id": v["id"], "num_step": 16, "seed": 4})[1]["ids"][0]
    until(lambda: len(dn(job(gid))) >= 1)
    FAKE.unlink()
    j = until(lambda: (x := job(gid))["status"] == "paused" and x, 30)
    check("a silent sensor stops the work too", j and "уншигдахгүй" in (j["error"] or "") and call("GET", "/api/gpu")[1]["now"] is None and call("GET", "/api/hardware")[1]["gpu"] is None, j and j["error"])
    # the server dies while the job is held
    srv.kill()
    srv.wait()
    heat(60)
    srv = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1", "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT, "MVS_FAKE_GPU": str(FAKE), "MVS_GPU_EVERY": "0.4"}, stdout=open(DATA / "out2.log", "wb"), stderr=subprocess.STDOUT)
    until(up, 60)
    j = job(gid)
    n = len(dn(j))
    call("POST", f"/api/jobs/{gid}/retry", {})
    j2 = until(lambda: (x := job(gid))["status"] == "done" and x, 150)
    check(f"a restart keeps the {n} finished parts and the job can go on", j["status"] == "paused" and n >= 1 and j2 and j2["stats"]["takes"] == 4, (j["status"], j2 and j2["stats"]))
    e = call("POST", "/api/estimate", {"text": text, "voice_id": v["id"], "settings": {"num_step": 16}})[1]
    real_s = j2["stats"]["render_s"]
    check(f"the estimate now rests on this computer's numbers: {e['low_s']}–{e['high_s']} s, really {real_s:.1f} s", e["basis"] == "measured" and e["low_s"] * 0.7 <= real_s <= e["high_s"] * 1.3, e)
    print("     real GPU:", read_sensor())
finally:
    srv.kill()
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
