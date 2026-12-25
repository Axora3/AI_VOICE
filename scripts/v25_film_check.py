"""A real film script through the real studio: import, cast, the first minutes with the real engine, then timeline and export of the whole film, measured from the files that came out.
The script stays where it is; nothing of it is printed except counts, times and line numbers. Usage: v25_film_check.py <url> <script file> <expect.json> <until ms> <report.json> [series] [part]
expect.json: {"characters":..,"lines":..,"songs":..,"monologues":..,"sounds":..,"unknown":..,"speech_ms":..,"end_ms":..,"overlaps":..}"""
import io
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from server.config import load_config  # noqa: E402
from v24_common import user_busy  # noqa: E402

U, SCRIPT, WANT, UNTIL, OUT = sys.argv[1].rstrip("/"), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")), int(sys.argv[4]), Path(sys.argv[5])
SERIES, PART = (sys.argv[6:8] + ["Туршилт", "PART 00"][len(sys.argv[6:8]):])
assert not U.endswith(":3910"), "use the test studio"
bad, R = [], {}


def call(m, p, b=None, raw=False):
    d = b if isinstance(b, bytes) else json.dumps(b).encode() if b is not None else None
    with urllib.request.urlopen(urllib.request.Request(U + p, method=m, data=d, headers={"Content-Type": "application/json"}), timeout=600) as r:
        x = r.read()
        return x if raw else json.loads(x)


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:300], flush=True)
    R.setdefault("checks", []).append({"name": n, "ok": bool(ok), "detail": "" if ok else str(d)[:300]})
    bad.extend([n] * (not ok))


have = [(p["id"], p["name"]) for s in call("GET", "/api/cinema") if s["name"] == SERIES for p in s["parts"] if p["name"] == PART]
r = call("POST", "/api/cinema/read?filename=" + urllib.parse.quote(SCRIPT.name), SCRIPT.read_bytes())
got = {"characters": len(r["characters"]), **{k: r[k] for k in ("lines", "songs", "monologues", "sounds", "unknown", "speech_ms", "end_ms")}}
check("the script holds what the user counted", got == {k: v for k, v in WANT.items() if k != "overlaps"} and not r["left"] and not r["duplicates"], (got, len(r["left"])))
eid = have[0][0] if have else call("POST", "/api/cinema/import", {"text": r["text"], "filename": SCRIPT.name, "series": SERIES, "name": PART})["id"]
cast = call("POST", f"/api/cinema/{eid}/people/cast")
d = call("GET", f"/api/cinema/{eid}")
L, C = d["lines"], {c["id"]: c for c in d["characters"]}
check("every character has a different voice", len({c["identity_id"] for c in C.values()}) == len(C) and all(c["voice_ok"] for c in C.values()), cast["missing"])
check("no line overlaps in the script", d["count"].get("overlap", {"n": 0})["n"] == WANT["overlaps"], d["count"])
flagged = [x for x in L if x["silent"] == "song" or x["uncertain"]]
check("songs and the unknown speaker wait for the user", len(flagged) == WANT["songs"] + WANT["unknown"] and all(x["status"] == "review" for x in flagged) or bool(have), [x["status"] for x in flagged])
R["short_lines"] = [{"line": i + 1, "slot_ms": x["end_ms"] - x["start_ms"]} for i, x in enumerate(L) if x["end_ms"] - x["start_ms"] < 1000]
check("short lines are named", all(any(q["id"] == "short" for q in L[s["line"] - 1]["issues"]) for s in R["short_lines"]))
first = [x["id"] for x in L if x["start_ms"] < UNTIL and not x["silent"]]
if user_busy():
    sys.exit("the user's studio is working")
t = time.time()
r2 = call("POST", f"/api/cinema/{eid}/run/start", {"what": "changed"}) if have else {"lines": 0}   # another voice was chosen since
while r2["lines"] and call("GET", f"/api/cinema/{eid}/progress")["run"]["state"] == "running":
    time.sleep(2)
q = call("POST", f"/api/cinema/{eid}/run/start", {"what": "lines", "ids": [i for i in first if next(x for x in L if x["id"] == i)["cur"] < 0]})
hot = 0
while q["lines"] and (p := call("GET", f"/api/cinema/{eid}/progress"))["run"]["state"] in ("running", "paused"):
    hot = max(hot, (p["gpu"] or {}).get("temp_c") or 0)
    if user_busy() and p["run"]["state"] == "running":
        call("POST", f"/api/cinema/{eid}/pause")
    time.sleep(2)
wall = time.time() - t
d = call("GET", f"/api/cinema/{eid}")
L = d["lines"]
made = [x for x in L if x["id"] in first]
check("all lines of the first minutes are spoken by the real engine", all(x["cur"] >= 0 and x["takes"][x["cur"]]["kind"] == "tts" for x in made), [x["status"] for x in made])
check("no word was changed or cut", all(x["text"].replace("\n", " ") in x["original"].replace("\n", " ") and x["takes"][x["cur"]]["text"] == x["text"] for x in made))
check("nobody was hurried past the limit", all(x["takes"][x["cur"]]["speed"] <= 1.25 and x["fit"]["tempo"] <= d["settings"]["max_tempo"] for x in made))
R["made"] = [{"line": L.index(x) + 1, "slot_ms": x["fit"]["slot_ms"], "natural_ms": x["fit"]["natural_ms"], "ms": x["fit"]["ms"], "speed": x["takes"][x["cur"]]["speed"], "tempo": x["fit"]["tempo"], "over_ms": x["fit"]["over_ms"], "readings": len(x["takes"]), "status": x["status"], "why": x["fit"]["why"], "engine": C[x["char_id"]]["engine"]} for x in made]
call("POST", f"/api/cinema/{eid}/export/start", {})
while (s := call("GET", f"/api/cinema/{eid}/export/state"))["state"] == "running":
    time.sleep(.5)
check("the ZIP is ready and read back", s["state"] == "done", s.get("text"))
raw = call("GET", f"/api/cinema/{eid}/export/file", raw=True)
z = zipfile.ZipFile(io.BytesIO(raw))
n, made_all = z.namelist(), [x for x in L if x["cur"] >= 0]
check("one file for every spoken line, a full track for every character", sum(a.startswith("01_") for a in n) == len(made_all) and sum(a.startswith("02_") for a in n) == len(C))
check("lines without sound are listed, not hidden", len(s["missing"]) == len(L) - len(made_all) and s["complete"] == (not s["missing"]) and ("DUTUU" in s["name"]) == bool(s["missing"]))
ffprobe = Path(load_config()["ffmpeg"]).with_name("ffprobe.exe")
tmp = OUT.parent / "_master.wav"
tmp.write_bytes(z.read("03_MASTER/master_timed.wav"))
pr = json.loads(subprocess.run([str(ffprobe), "-v", "error", "-show_entries", "stream=codec_name,sample_rate,channels,duration", "-of", "json", str(tmp)], capture_output=True).stdout)["streams"][0]
check("FFprobe: the master is as long as the film", pr["sample_rate"] == "48000" and abs(float(pr["duration"]) * 1000 - d["total_ms"]) < 1, pr)
m, sr = sf.read(str(tmp), dtype="float32")
tmp.unlink()
worst, tl = 0, json.loads(z.read("05_PROJECT/timeline.json"))
clips = sorted((c["start_sample"], c["audio"], c["start_ms"]) for t in tl["tracks"] for c in t["clips"])
for a, f, ms in clips:
    w, _ = sf.read(io.BytesIO(z.read(f)), dtype="float32")
    nxt = min([b for b, _, _ in clips if b > a] or [len(m)])
    k = min(len(w), nxt - a, len(m) - a)
    worst = max(worst, float(np.abs(m[a:a + k] - w[:k]).max()))
    if a != ms * 48:
        bad.append("sample position")
check("every clip lies in the master at its own sample", worst < .02 or s["with_audio"] == 0, worst)
quiet = m.copy()
for a, f, _ in clips:
    quiet[a:a + sf.info(io.BytesIO(z.read(f))).frames] = 0
check("between the lines there is silence", float(np.abs(quiet).max()) == 0.0)
sub = z.read("04_SUBTITLES/mongolian.srt").decode()
check("a subtitle for every line of the whole film", sub.count("-->") == sum(bool(x["text"].strip()) for x in L))
check("timeline and project know the whole film", len(json.loads(z.read("05_PROJECT/dialogues.json"))) == len(L) and tl["duration_ms"] == d["total_ms"])
back = call("POST", "/api/cinema/open", raw)["id"]
b = call("GET", f"/api/cinema/{back}")
check("the ZIP opens again with every line in place", [(x["start_ms"], x["end_ms"], x["text"]) for x in b["lines"]] == [(x["start_ms"], x["end_ms"], x["text"]) for x in L])
call("DELETE", f"/api/cinema/{back}")
R |= {"id": eid, "zip": s["path"], "size": s["size"], "wall_s": round(wall, 1), "speech_s": round(sum(x["fit"]["natural_ms"] for x in made) / 1000, 1), "max_temp_c": hot, "with_audio": s["with_audio"], "lines": s["lines"], "counts": d["count"], "failed": bad, "cast": {str(i + 1): c["voice_id"] for i, c in enumerate(C.values())}}
OUT.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(made)} lines, {R['speech_s']} s of speech in {R['wall_s']} s;", "review:", [q["line"] for q in R["made"] if q["status"] == "review"], "hottest", hot)
print("FAILED" if bad else "all passed", bad or "")
sys.exit(bool(bad))
