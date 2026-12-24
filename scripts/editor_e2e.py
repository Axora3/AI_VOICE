"""Audio editor V2: every effect is measured on the real output audio. Usage: editor_e2e.py <base url of an ISOLATED server> <its data dir>
(creates items there; run it against a copy of the data, never the user's server)."""
import io
import json
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

B, fails = sys.argv[1].rstrip("/"), []
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:200], flush=True)
    if not ok:
        fails.append(n)


def audio(gid):
    with wave.open(io.BytesIO(call("GET", f"/api/history/{gid}/audio")[1])) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768, w.getframerate()


def band(x, sr, lo, hi):
    f = np.abs(np.fft.rfft(x)) ** 2
    k = np.fft.rfftfreq(len(x), 1 / sr)
    return 10 * np.log10(f[(k >= lo) & (k < hi)].sum() + 1e-12)


def floor_db(x, sr):
    n = int(sr * 0.03)
    e = np.sqrt((x[: len(x) // n * n].reshape(-1, n) ** 2).mean(1))
    return 20 * np.log10(np.percentile(e[e > 1e-6], 5) + 1e-9)


src = max((g for g in call("GET", "/api/history?status=done&limit=300")[1] if g["engine"] == "omnivoice" and g["duration_s"] < 30), key=lambda g: g["duration_s"])
sid, D = src["id"], src["duration_s"]
x0, sr = audio(sid)
ed = lambda **k: call("POST", "/api/edit", {"source_id": sid, "limiter": False, "draft": True, **k})  # noqa: E731
s, g = ed(op="cut", trim_start=1.0, trim_end=2.5)
check("cut removes exactly the region", s == 200 and abs(g["duration_s"] - (D - 1.5)) < 0.05, g)
y, _ = audio(g["id"])
check("cut adds no click at the joint", np.abs(np.diff(y))[int(.99 * sr): int(1.01 * sr)].max() <= np.abs(np.diff(x0)).max() * 1.05)
s, g = ed(op="duplicate", trim_start=1.0, trim_end=2.0)
check("duplicate repeats the region", s == 200 and abs(g["duration_s"] - (D + 1)) < 0.05, g)
s, g = ed(op="split", trim_start=2.0)
check("split gives two parts that add up", s == 200 and len(g["parts"]) == 2 and abs(sum(p["duration_s"] for p in g["parts"]) - D) < 0.05, g)
s, g = ed(eq_high=12)
y, _ = audio(g["id"])
check("treble EQ raises highs, not lows", band(y, sr, 4000, 9000) - band(x0, sr, 4000, 9000) > 5 and abs(band(y, sr, 100, 400) - band(x0, sr, 100, 400)) < 1.5)
s, g = ed(eq_low=-12)
y, _ = audio(g["id"])
check("bass EQ lowers lows", band(y, sr, 80, 180) - band(x0, sr, 80, 180) < -5)
s, g = ed(gain_db=-6)
y, _ = audio(g["id"])
check("gain is -6 dB", abs(20 * np.log10(np.abs(y).max() / np.abs(x0).max()) + 6) < 0.2)
# TTS output has a digital-silence floor, so noise reduction is tested on a copy with real broadband noise added
part = ed(op="split", trim_start=D / 2)[1]["parts"][0]
clean, _ = audio(part["id"])
clean = np.r_[np.zeros(int(2 * sr)), clean[int(2 * sr):]]  # a real pause: without one the "floor" would be quiet speech, which denoising must not remove
noisy = clean + 10 ** (-42 / 20) * np.random.default_rng(1).standard_normal(len(clean))
with wave.open(str(Path(sys.argv[2]) / part["output_path"]), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(noisy, -1, 1) * 32767).astype("<i2").tobytes())
s, g = call("POST", "/api/edit", {"source_id": part["id"], "limiter": False, "draft": True, "denoise": 20})
y, _ = audio(g["id"])
check("denoise lowers a real noise floor and keeps the speech", floor_db(y, sr) < floor_db(noisy, sr) - 6 and abs(band(y, sr, 200, 3000) - band(clean, sr, 200, 3000)) < 1.5, (floor_db(noisy, sr), floor_db(y, sr)))
s, g = ed(tempo=1.5)
check("tempo shortens by 1.5", abs(g["duration_s"] - D / 1.5) < 0.1)
s, g = ed(remove_silence=True)
check("silence removal never lengthens", s == 200 and g["duration_s"] <= D + 0.01, g)
last = g["id"]
hist = lambda: {h["id"] for h in call("GET", "/api/history?limit=1000")[1]}  # noqa: E731
check("working steps stay out of history until kept", last not in hist())
call("POST", f"/api/edit/{last}/keep")
check("kept step appears in history", last in hist())
check("source audio untouched", np.array_equal(audio(sid)[0], x0))
check("invalid region refused", ed(op="cut", trim_start=2, trim_end=2.02)[0] == 400 and ed(op="nope")[0] == 422)
print("FAILED" if fails else "all passed", fails or "")
sys.exit(bool(fails))
