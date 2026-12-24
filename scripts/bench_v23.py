"""Speed of the whole studio, measured through its own API with the real thermal guard on: 1, 5 and 10 minutes at 16 and 32 steps, the same job again from
the cache, then one long narration. RTF = wall seconds from start to finished file / seconds of audio. Nothing is hidden: load, pauses and cache are listed.
Results are written after every job, and finished jobs are not repeated. Usage: bench_v23.py <server python> <data dir (kept)> <result.json> [long minutes, 0 = none] [quick]"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.sentences import bank, ordered  # noqa: E402

PY, DATA, RES, LONG, PORT = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), float((sys.argv[4:] or ["42"])[0]), "3919"
DATA.mkdir(parents=True, exist_ok=True)
B = f"http://127.0.0.1:{PORT}"


def call(m, p, b=None):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"}), timeout=300) as x:
                return json.loads(x.read())
        except ConnectionResetError:
            if m != "GET" or k == 2:
                raise


def text(minutes, offset):
    """Every paragraph is different, so nothing inside one job can come from the cache."""
    s, out, k = [x["text"] for x in ordered(bank())], [], 0
    while sum(map(len, out)) < minutes * 60 * 13.5:
        out.append(f"{offset + k + 1} дэх хэсэг. " + " ".join(s[(offset + k * 4 + j * (1 + k // 75)) % 300] for j in range(4)))
        k += 1
    return "\n\n".join(out)


R = json.loads(RES.read_text(encoding="utf-8")) if RES.exists() else {}
srv = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1", "MVS_DATA_DIR": str(DATA), "MVS_PORT": PORT}, stdout=open(DATA / "server.log", "ab"), stderr=subprocess.STDOUT)
try:
    for _ in range(150):
        try:
            call("GET", "/api/health")
            break
        except OSError:
            time.sleep(0.4)
    vs = call("GET", "/api/voices")
    v = next((x for x in vs if x["name_mn"].startswith("Эрэгтэй 084")), None) or next(x for x in vs if x["engine"] == "omnivoice" and x["kind"] == "donated")
    guard = call("GET", "/api/gpu")
    R["setup"] = {"voice": v["name_mn"], "engine": "omnivoice", "speed": 0.9, "variants": 1, "guard": guard["guard"], "limits": guard["limits"], "gpu": guard["now"] and guard["now"]["name"]}

    def job(key, minutes, steps, offset, seed=5):
        if key in R:
            return
        body = {"text": text(minutes, offset), "voice_id": v["id"], "num_step": steps, "speed": 0.9, "seed": seed, "name": key}
        t0, c0 = time.time(), sum(os.times()[:2])
        g = call("POST", "/api/generate", body)["ids"][0]
        (RES.with_suffix(".state")).write_text(json.dumps({"job": key, "gen": g, "pid": srv.pid, "started": t0}), encoding="utf-8")
        while (j := call("GET", f"/api/jobs/{g}"))["status"] in ("queued", "running", "paused"):
            time.sleep(1)
        wall, s = time.time() - t0, j["stats"]
        R[key] = {"status": j["status"], "error": j["error"], "steps": steps, "audio_s": j["duration_s"], "wall_s": round(wall, 1), "rtf": round(wall / j["duration_s"], 3) if j["duration_s"] else None, "minutes_per_hour": round(60 * wall / j["duration_s"], 1) if j["duration_s"] else None,
                  "parts": len(j["chunks"]), "chars": len(body["text"])} | {k: s.get(k) and round(s[k], 1) for k in ("load_s", "render_s", "finish_s", "hold_s", "wait_s", "cache_hits", "cache_saved_s", "takes", "max_temp_c", "peak_vram_mb", "first_low", "first_high", "first_audio")} | {"gen": g}
        RES.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
        print(key, R[key], flush=True)
    for m, off in ((1, 0), (5, 20), (10, 60)):
        for st in (16, 32):
            job(f"{m} min, {st} steps", m, st, off)
    job("5 min, 16 steps, again from cache", 5, 16, 20)
    R.pop("cache check", None)
    if LONG:
        job(f"{LONG:g} min, 16 steps", LONG, 16, 120)
finally:
    srv.kill()
print("done")
