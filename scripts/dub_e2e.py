"""Dubbing end to end with the real model on an ISOLATED server (temp data, port 3913).
Video = ffmpeg test pattern + a LibriSpeech clip that ships in the VoiceStudio cache.
Usage: dub_e2e.py <server python> <empty data dir>"""
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.config import load_config  # noqa: E402

PY, DATA = sys.argv[1], Path(sys.argv[2])
CFG, B, fails = load_config(), "http://127.0.0.1:3913", []


def call(m, p, b=None, raw=None):
    d = raw if raw is not None else json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(B + p, method=m, data=d, headers={"Content-Type": "application/octet-stream" if raw else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:300], flush=True)
    if not ok:
        fails.append(n)


def probe(f):
    e = subprocess.run([CFG["ffmpeg"], "-hide_banner", "-i", str(f)], capture_output=True).stderr.decode("utf-8", "replace")
    m = re.search(r"Duration: (\d+):(\d\d):(\d\d\.\d+)", e)
    return int(m[2]) * 60 + float(m[3]), "Video:" in e, "Audio:" in e


def wait_free(pid, t=240):
    end = time.time() + t
    while time.time() < end:
        p = call("GET", f"/api/dub/{pid}")[1]
        if not p["busy"] and (p.get("job_state") or {}).get("status") not in ("queued", "running"):
            return p
        time.sleep(0.7)
    return p


DATA.mkdir(parents=True, exist_ok=True)
clip = glob.glob(CFG["voicestudio_root"] + r"\models\models--csukuangfj--sherpa-onnx-whisper-tiny\snapshots\*\test_wavs\0.wav")[0]
vid = DATA / "test.mp4"
subprocess.run([CFG["ffmpeg"], "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=12", "-i", clip,
                "-af", "apad", "-t", "12", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(vid)], check=True)
p = subprocess.Popen([PY, "-m", "server.app"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=open(DATA / "err.log", "wb"),
                     env={**os.environ, "MVS_DATA_DIR": str(DATA), "MVS_PORT": "3913", "PYTHONUTF8": "1"})
try:
    for _ in range(80):
        try:
            if call("GET", "/api/health")[0] == 200:
                break
        except Exception:
            time.sleep(0.5)
    check("non-video rejected", call("POST", "/api/dub/upload?filename=a.exe", raw=b"MZ")[0] == 400)
    check("broken video rejected", call("POST", "/api/dub/upload?filename=a.mp4", raw=b"not a video")[0] == 400)
    s, d = call("POST", "/api/dub/upload?filename=" + urllib.request.quote("Туршилт.mp4"), raw=vid.read_bytes())
    check("video import + audio extraction", s == 200 and abs(d["duration"] - 12) < 0.2 and d["has_audio"], d)
    pid = d["id"]
    call("POST", f"/api/dub/{pid}/transcribe")
    d = wait_free(pid)
    check("whisper transcription with times", d["segments"] and not d["error"] and "lamps" in " ".join(x["source"] for x in d["segments"]).lower(), d)
    print("   heard:", d.get("language"), [(x["start"], x["end"], x["source"]) for x in d["segments"]])
    check("generate without a translation is refused", call("POST", f"/api/dub/{pid}/generate")[0] == 400)
    srt = ("1\n00:00:00,300 --> 00:00:03,000\nБүрэнхий болмогц шар дэнлүүнүүд энд тэнд асав.\n\n"
           "2\n00:00:03,500 --> 00:00:04,500\nЭнэ өгүүлбэр өөрт нь өгсөн ганцхан секундэд хэзээ ч багтахгүй тийм урт.\n\n"
           "3\n00:00:07,000 --> 00:00:10,000\nТийм үү?\n")
    check("mismatched translation SRT is refused" if len(d["segments"]) != 3 else "translation SRT applied",
          (call("POST", f"/api/dub/{pid}/srt", {"srt": srt, "as_translation": True})[0] == 400) == (len(d["segments"]) != 3))
    d = call("POST", f"/api/dub/{pid}/srt", {"srt": srt})[1]
    for k, x in enumerate(d["segments"]):
        x["text"], x["speaker"] = x["source"], ["Өгүүлэгч", "Өгүүлэгч", "Сараа"][k]
    d["segments"][2]["start"] = 5.0  # make the second slot 1.5 s: must be sped up and still reported
    d["segments"][2]["end"] = 8.0
    s, d = call("PUT", f"/api/dub/{pid}", {"name": "Туршилт", "segments": d["segments"], "background": 0.1,
                                          "voices": {"Өгүүлэгч": "d_er_guun__s11", "Сараа": "d_em_zaluu__s11"}})
    check("segments, speakers, timeline saved", s == 200 and [x["speaker"] for x in d["segments"]] == ["Өгүүлэгч", "Өгүүлэгч", "Сараа"], d)
    s, r = call("POST", f"/api/dub/{pid}/generate?num_step=16")
    check("dub speech queued", s == 200, r)
    d = wait_free(pid)
    check("dub speech rendered", d["job_state"]["status"] == "done", d["job_state"])
    s, r = call("POST", f"/api/dub/{pid}/mix")
    d = wait_free(pid)
    check("mixed", s == 200 and not d["error"] and d["ready"], d.get("error"))
    fit = {f["segment"]: f for f in d.get("fit", [])}
    check("too long line is sped up to the cap and reported, not cut silently", fit[1]["tempo"] == 1.35 and fit[1]["overflow_s"] > 0 and fit[2]["overflow_s"] == 0, fit)
    out = DATA / "out.mp4"
    out.write_bytes(call("GET", f"/api/dub/{pid}/file/video")[1])
    dur, v, a = probe(out)
    check("exported video has picture, sound and the original length", v and a and abs(dur - 12) < 0.2, (dur, v, a))
    import numpy as np
    raw = subprocess.run([CFG["ffmpeg"], "-loglevel", "error", "-i", str(out), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.int16) / 32768
    rms = lambda t0, t1: float(np.sqrt((x[int(t0 * 8000): int(t1 * 8000)] ** 2).mean()))  # noqa: E731
    check("dub is audible at its time and silent after the end", rms(0.5, 2) > 0.02 and rms(10, 11.5) < 0.005, (rms(0.5, 2), rms(10, 11.5)))
    check("source video untouched", (DATA / "dubbing" / pid / "source.mp4").read_bytes() == vid.read_bytes())
finally:
    p.kill()
print("FAILED" if fails else "all passed", fails or "")
sys.exit(bool(fails))
