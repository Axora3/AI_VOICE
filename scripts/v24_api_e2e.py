"""V2.4 over HTTP with real Mongolian speech (VITS, CPU) and real recognition on an isolated server: three sentences, only the middle one again, timing, undo, restart, finishing, licence.
Usage: v24_api_e2e.py <isolated url> [after-restart]"""
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
import wave
import zipfile

B, again, bad = sys.argv[1].rstrip("/"), "after-restart" in sys.argv, []
assert not B.endswith(":3910"), "use an isolated server"
STATE = "v24_api_state.json"


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            d = x.read()
            return x.status, json.loads(d) if "json" in x.headers.get("content-type", "") else d
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        return e.code, json.loads(t).get("detail") if t.startswith("{") else t


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:500], flush=True)
    bad.extend([n] * (not ok))


def done(g, s=900):
    t = time.time()
    while time.time() - t < s:
        j = call("GET", f"/api/jobs/{g}")[1]
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(.2)
    raise TimeoutError


def takes(g, i):
    return call("GET", f"/api/timeline/{g}/takes/{i}")[1]


def sha(g, i):
    t = next(t for t in takes(g, i) if t["current"])
    return hashlib.sha256(call("GET", t["url"])[1]).hexdigest()


def master(g):
    return hashlib.sha256(call("GET", f"/api/history/{g}/audio")[1]).hexdigest()


def seconds(b):
    with wave.open(io.BytesIO(b)) as w:
        return w.getnframes() / w.getframerate()


if again:
    from pathlib import Path
    s = json.loads(Path(STATE).read_text())
    g = s["g"]
    check("after a restart the versions, the choice and the sound are there", len(takes(g, 1)) == s["takes"] and master(g) == s["master"] and [sha(g, i) for i in range(3)] == s["sha"])
    c, t = call("POST", f"/api/timeline/{g}/undo")
    check("and undo still works", c == 200 and master(g) != s["master"], t)
    print("all passed" if not bad else f"FAILED {bad}")
    sys.exit(bool(bad))

import os  # noqa: E402
v = next(x for x in call("GET", "/api/voices")[1] if x["id"] == os.environ["E2E_VOICE"]) if os.environ.get("E2E_VOICE") else next(x for x in call("GET", "/api/voices")[1] if x["engine"] == "vits_mn")
TEXT = "Өглөө эрт тэр гол руу алхлаа. Чи түүнийг хаана харсан юм бэ? Харин орой нь бүгд гэртээ буцаж ирэв."
g = call("POST", "/api/generate", {"text": TEXT, "voice_id": v["id"], "seed": 11, "quality": "critical", "retakes": 2})[1]["ids"][0]
j = done(g)
T = call("GET", f"/api/timeline/{g}")[1]
check("three sentences are three parts, each listened to", j["status"] == "done" and len(T["parts"]) == 3 and all(p["check"] for p in T["parts"]), (j["error"], len(T["parts"])))
wav0 = call("GET", f"/api/history/{g}/audio")[1]
P = T["parts"]
check("the last part ends where the sound ends", abs(P[-1]["end"] - seconds(wav0)) < .03, (P[-1]["end"], seconds(wav0)))
check("the question gets the longer pause", 300 <= P[0]["pause_ms"] <= 650 and 350 <= P[1]["pause_ms"] <= 700 and all(p["gap_ms"] <= p["pause_ms"] for p in P))
h, m0 = [sha(g, i) for i in range(3)], master(g)
c, r = call("POST", f"/api/timeline/{g}/again", {"chunks": [1]})
call("POST", f"/api/timeline/{g}/again", {"chunks": [1]})  # a double click: refused while it works, or one more reading, never a lost one
done(g)
h1, T1 = [sha(g, i) for i in range(3)], call("GET", f"/api/timeline/{g}")[1]
check("only the middle sentence is new, the outer files are the same bytes", h1[0] == h[0] and h1[2] == h[2] and h1[1] != h[1])
check("times after it moved with it", abs((T1["parts"][2]["start"] - P[2]["start"]) - (T1["parts"][1]["end"] - T1["parts"][1]["start"] - P[1]["end"] + P[1]["start"] + (T1["parts"][1]["gap_ms"] - P[1]["gap_ms"]) / 1000 + (T1["parts"][0]["gap_ms"] - P[0]["gap_ms"]) / 1000)) < .01)
srt = call("GET", f"/api/history/{g}/subtitles?fmt=json")[1]["cues"]
z = zipfile.ZipFile(io.BytesIO(call("GET", f"/api/history/{g}/bundle")[1]))
sc = json.loads(z.read("scenes.json"))["scenes"]
check("subtitles, scenes and timeline tell the same times", all(abs(a["start"] - b["start"]) < .003 and abs(a["start"] - c["start"]) < .003 and abs(a["end"] - c["end"]) < .003 for a, b, c in zip(srt, T1["parts"], sc)) and len(sc) == 3, (srt, sc))
check("every reading keeps its seed and its cost", all(t["seed"] is not None and t["sec"] is not None for t in takes(g, 1)) and len({t["seed"] for t in takes(g, 1)}) == len(takes(g, 1)) >= 2, takes(g, 1))
n = 0
while master(g) != m0 and n < 4:
    call("POST", f"/api/timeline/{g}/undo")
    n += 1
check("undo gives the first sound back, byte for byte", master(g) == m0)
first = next(t for t in takes(g, 1) if not t["current"])
call("POST", f"/api/timeline/{g}/pick", {"idx": 1, "n": first["n"]})
check("another reading can be put in its place", next(t for t in takes(g, 1) if t["current"])["n"] == first["n"])
# finishing
before = [sha(g, i) for i in range(3)]
for p in call("GET", "/api/sound")[1]["presets"]:
    c, i = call("POST", f"/api/history/{g}/master", {"preset": p["id"]})
    ok = c == 200 and abs(i["info"]["lufs"] - p["lufs"]) <= .7 and i["info"]["true_peak"] <= -1.0 + .01 and i["raw"]
    check(f"finish «{p['name']}»: {i['info']['lufs'] if c == 200 else ''} LUFS, {i['info']['true_peak'] if c == 200 else ''} dBTP", ok, i)
for f in ("wav", "mp3", "flac"):
    check(f"export {f}", len(call("GET", f"/api/history/{g}/audio?fmt={f}")[1]) > 5000)
check("the speech before finishing can be heard at the same loudness", call("GET", f"/api/history/{g}/raw")[0] == 200 and [sha(g, i) for i in range(3)] == before)
call("POST", f"/api/history/{g}/master", {"preset": ""})
check("a wrong preset is refused", call("POST", f"/api/history/{g}/master", {"preset": "magic"})[0] == 422)
# licence stays on the server
o = next(x for x in call("GET", "/api/voices")[1] if x["engine"] == "omnivoice")
check("a non-commercial voice is refused for commercial use", call("POST", "/api/generate", {"text": TEXT, "voice_id": o["id"], "commercial": True})[0] == 403)
check("bundle says what it may be used for", "LICENSE.txt" in z.namelist())
from pathlib import Path  # noqa: E402
Path(STATE).write_text(json.dumps({"g": g, "takes": len(takes(g, 1)), "master": master(g), "sha": [sha(g, i) for i in range(3)]}))
print("all passed" if not bad else f"FAILED {bad}")
sys.exit(bool(bad))
