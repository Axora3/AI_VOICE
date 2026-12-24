"""Subtitle alignment, recorder and quick-evaluation checks on an ISOLATED server (temp data dir, port 3912, no GPU).
The aligned clip is copied from the real history. Usage: modules_e2e.py <server python> <empty data dir>"""
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PY, DATA = sys.argv[1], Path(sys.argv[2])
B = "http://127.0.0.1:3912"
fails = []


def call(m, p, b=None, raw=None):
    d = raw if raw is not None else json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(B + p, method=m, data=d, headers={"Content-Type": "audio/wav" if raw else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else d, flush=True)
    if not ok:
        fails.append(n)


def wav(sec, amp=0.3, sr=48000, noise=0.0005):
    t = np.arange(int(sec * sr)) / sr
    env = (np.sin(2 * np.pi * 2 * t) > -0.3).astype(float)
    x = amp * env * np.sin(2 * np.pi * 220 * t) + noise * np.random.default_rng(0).standard_normal(len(t))
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return f.getvalue()


DATA.mkdir(parents=True, exist_ok=True)
real = Path(os.environ.get("MVS_REAL_DATA", ROOT / "data"))  # a copy may be named: the worktree has no data of its own
src = sqlite3.connect(real / "studio.db")
dst = sqlite3.connect(DATA / "studio.db")
src.backup(dst)
if dst.execute("SELECT 1 FROM sqlite_master WHERE name='rec_profiles'").fetchone():  # the test speaks for a new person, not for the one whose history was copied
    dst.execute("DELETE FROM rec_takes")
    dst.execute("UPDATE rec_profiles SET consent_at=NULL")
    dst.commit()
gid, = dst.execute("SELECT id FROM generations WHERE name LIKE 'eval20%' AND status='done' ORDER BY duration_s DESC").fetchone()
dst.close()
rows = src.execute("SELECT audio_path FROM chunks WHERE generation_id=?", (gid,)).fetchall()
for (a,) in rows + src.execute("SELECT output_path FROM generations WHERE id=?", (gid,)).fetchall():
    (DATA / a).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(real / a, DATA / a)
env = {**os.environ, "MVS_DATA_DIR": str(DATA), "MVS_PORT": "3912", "PYTHONUTF8": "1"}
p = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=open(DATA / "err.log", "wb"))
try:
    for _ in range(80):
        try:
            if call("GET", "/api/health")[0] == 200:
                break
        except Exception:
            time.sleep(0.5)
    # ---- subtitles
    check("align starts", call("POST", f"/api/history/{gid}/align")[0] == 200)
    t0 = time.time()
    while (d := call("GET", f"/api/history/{gid}/align")[1])["status"] == "running" and time.time() - t0 < 150:
        time.sleep(1)
    g = call("GET", f"/api/jobs/{gid}")[1]
    ok = d["status"] == "done"
    check("align finishes", ok, d)
    if ok:
        w = [x for x in d["words"] if x["s"] is not None]
        text = " ".join(c["text"] for c in g["chunks"]).split()
        check("every spoken word is present once", [x["w"] for x in d["words"]] == text)
        check("word times are ordered and inside the audio", all(x["s"] < x["e"] for x in w) and all(a["s"] <= b["s"] for a, b in zip(w, w[1:]))
              and w[-1]["e"] <= g["duration_s"] + 0.1, (w[-1], g["duration_s"]))
        print("   median confidence", round(float(np.median([x["p"] for x in w])), 2), "| audio", g["duration_s"], "s, last word ends", w[-1]["e"], f"| took {time.time() - t0:.0f}s")
        cues = d["cues"]
        cues[0]["text"] = "Гараар зассан мөр"
        check("manual correction saved and exported", call("PUT", f"/api/history/{gid}/cues", {"cues": cues})[0] == 200
              and "Гараар зассан мөр" in call("GET", f"/api/history/{gid}/cues.srt")[1].decode())
        bad = [{**cues[0], "start": 5, "end": 4}]
        check("invalid timing rejected", call("PUT", f"/api/history/{gid}/cues", {"cues": bad})[0] == 400)
        check("vtt/json export", call("GET", f"/api/history/{gid}/cues.vtt")[1].startswith(b"WEBVTT") and call("GET", f"/api/history/{gid}/cues.json")[1]["level"] == "word")
    # ---- recorder: speech made above, as a 48 kHz clip; a tone must not pass as speech
    check("recording needs consent", call("PUT", "/api/train/clips/0", raw=wav(3))[0] == 403)
    call("POST", "/api/train/consent")
    with wave.open(io.BytesIO(call("GET", f"/api/history/{gid}/audio")[1])) as w:
        sr, x = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
    x = np.interp(np.arange(0, min(len(x), 6 * sr), sr / 48000), np.arange(len(x)), x)
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes((np.r_[np.zeros(12000), x, np.zeros(12000)] * 32767 + np.random.default_rng(0).normal(0, 12, len(x) + 24000)).clip(-32767, 32767).astype("<i2").tobytes())
    check("a tone is not accepted as speech", not call("PUT", "/api/train/clips/0", raw=wav(3))[1]["ok"])
    s, r = call("PUT", "/api/train/clips/0", raw=f.getvalue())
    check("clean clip accepted at 48 kHz", s == 200 and r["ok"] and r["sample_rate"] == 48000, r)
    check("clipped clip flagged", not call("PUT", "/api/train/clips/1", raw=wav(3, amp=3))[1]["ok"])
    check("too short clip flagged", not call("PUT", "/api/train/clips/2", raw=wav(0.3))[1]["ok"])
    check("non-wav rejected", call("PUT", "/api/train/clips/3", raw=b"nope")[0] == 400)
    call("POST", "/api/train/skip/4")
    st = call("GET", "/api/train/state")[1]
    check("progress state", (st["recorded"], st["usable"], st["skipped"], len(st["sentences"])) == (3, 1, [4], 300))
    z = zipfile.ZipFile(io.BytesIO(call("GET", "/api/train/export")[1]))
    check("dataset holds only usable clips", [n for n in z.namelist() if n.endswith(".wav")] == ["wavs/0000.wav"] and "мн" not in z.namelist())
    rd = call("GET", "/api/train/readiness")[1]
    print("   LoRA:", rd["can_train"], [(c["name"], c["ok"]) for c in rd["checks"]])
    # ---- quick evaluation
    q = call("GET", "/api/lab/quick")[1]
    check("quick set is 12-20 unique clips from 5 voices", 12 <= len(q) <= 20 and len({(i["set"], i["file"]) for i in q}) == len(q) and len({i["voice"] for i in q if i["set"] == "eval20"}) == 5, len(q))
    check("quick rating persists", call("POST", "/api/lab/rate", {"set": q[0]["set"], "file": q[0]["file"], "voice": q[0]["voice"], "naturalness": 4, "human": 2, "reuse": 5})[0] == 200
          and call("GET", "/api/lab/quick")[1][0]["rating"]["human"] == 2)
finally:
    p.kill()
print("FAILED" if fails else "all passed", fails or "")
sys.exit(bool(fails))