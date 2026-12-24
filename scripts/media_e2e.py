"""Real recognisers on an ISOLATED server (CPU): Mongolian video -> timed text -> speakers, English lines -> draft translation, own video -> training clips.
Speech comes from two different consented voices of the bank, so the right answer is known. Usage: media_e2e.py <base url>"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from server.config import load_config  # noqa: E402
from server.routes_train import read_error  # noqa: E402

B, fails, FF = sys.argv[1].rstrip("/"), [], load_config()["ffmpeg"]
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None, raw=None):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/octet-stream" if raw is not None else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:400], flush=True)
    if not ok:
        fails.append(n)


def idle(pid, s=900):
    t = time.time()
    while (p := call("GET", f"/api/dub/{pid}")[1]).get("busy") and time.time() - t < s:
        time.sleep(1.5)
    return p


REF = "Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой."
SEC = "Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв."
bank = [b for b in json.loads((ROOT / "samples/voice_bank/bank.json").read_text(encoding="utf-8")) if b.get("role") == "identity" and b.get("mn2_file")]
lo, hi = min(bank, key=lambda b: abs(b["f0"] - 100)), max(bank, key=lambda b: b["f0"])
seq = [(lo["mn_file"], REF, 0), (hi["mn2_file"], SEC, 1), (lo["mn2_file"], SEC, 0), (hi["mn_file"], REF, 1)]
with tempfile.TemporaryDirectory() as d:
    v = Path(d) / "v.mp4"
    ins, f = [], ""
    for i, (w, _, _) in enumerate(seq):
        ins += ["-i", str(ROOT / "samples/voice_bank" / w)]
        f += f"[{i}:a]aresample=48000,apad=pad_dur=1.2[a{i}];"
    f += "".join(f"[a{i}]" for i in range(4)) + "concat=n=4:v=0:a=1[a]"
    subprocess.run([FF, "-y", "-loglevel", "error", *ins, "-f", "lavfi", "-i", "color=c=navy:s=320x180:r=10", "-filter_complex", f, "-map", "4:v", "-map", "[a]", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(v)], check=True)
    raw = v.read_bytes()
s, p = call("POST", "/api/dub/upload?filename=test.mp4", raw=raw)
pid = p["id"]
t = time.time()
call("POST", f"/api/dub/{pid}/transcribe?language=mn")
p = idle(pid)
said, heard = " ".join(x for _, x, _ in seq), " ".join(x["source"] for x in p["segments"])
err = read_error(said, heard)
check(f"Mongolian speech in a video becomes timed text: {err:.1%} letter errors, {time.time() - t:.0f} s for {p['duration']:.0f} s", not p.get("error") and err < 0.15 and all(a["end"] <= b["start"] + 0.01 for a, b in zip(p["segments"], p["segments"][1:])), (p.get("error"), heard))
call("POST", f"/api/dub/{pid}/speakers")
p = idle(pid)
lab = [x["speaker"] for x in p["segments"]]
check(f"two speakers are separated: {lab}", len(set(lab)) == 2 and lab[0] != lab[-1], p.get("error"))
srt = "1\n00:00:00,000 --> 00:00:03,000\nThe old man closed the door.\n\n2\n00:00:03,500 --> 00:00:06,000\nNobody answered.\n\n3\n00:00:07,000 --> 00:00:09,000\nWhere are you going?\n"
s, q = call("POST", f"/api/dub/{pid}/srt", {"srt": srt})
q["segments"][1]["text"] = "Миний өөрийн орчуулга."
call("PUT", f"/api/dub/{pid}", {"name": "t", "segments": q["segments"], "voices": {}, "background": 0.1})
s, r = call("POST", f"/api/dub/{pid}/translate?language=en")
p = idle(pid)
x = p["segments"]
check("draft translation fills only the empty lines and is marked as a draft", s == 200 and x[1]["text"] == "Миний өөрийн орчуулга." and not x[1].get("draft") and all(y["draft"] and sum("а" <= c.lower() <= "я" or c in "өүӨҮ" for c in y["text"]) > 5 for y in (x[0], x[2])), (r, p.get("error"), x))
print("   ", [y["text"] for y in x])
s, m = call("GET", f"/api/dub/{pid}/meaning")
check("the meaning check runs on the real draft and counts drafts apart", s == 200 and m["lines"] == 3 and m["drafts"] == 2 and m["approved"] == 0, m)
raw_srt = lambda k: urllib.request.urlopen(f"{B}/api/dub/{pid}/srt/{k}", timeout=30).read().decode()
s, r = call("GET", f"/api/dub/{pid}/srt/approved")
check("an approved subtitle file is refused while lines are open", s == 409, (s, r))
check("the draft file marks every open line", raw_srt("draft").count("[НООРОГ]") == 3)
segs = p["segments"]
segs[0].update(source="He lived there for thirty years.", text="Тэр тэнд гурван зуун жил амьдарсан.")
call("PUT", f"/api/dub/{pid}", {"name": "t", "segments": [y | {"approved": True} for y in segs], "voices": {}, "background": 0.1})
w = call("GET", f"/api/dub/{pid}/meaning")[1]["warnings"]
check("30 years that became 300 is still pointed out after approval", any(z["segment"] == 0 and z["problems"][0]["kind"] == "number" for z in w), w)
check("the approved file has no draft mark", "[НООРОГ]" not in raw_srt("approved"))
call("DELETE", f"/api/dub/{pid}")
call("POST", "/api/train/consent")
s, r = call("POST", "/api/train/import?filename=my.mp4", raw=raw)
t = time.time()
while (i := call("GET", "/api/train/import")[1]).get("status") == "running" and time.time() - t < 900:
    time.sleep(2)
items = i.get("items", [])
check(f"own video becomes {len(items)} training clips with draft text, none used without the user", i.get("status") == "done" and len(items) >= 3 and all(y["text"] and not y["use"] for y in items), i)
if items:
    n0 = [c for c in call("GET", "/api/train/readiness")[1]["checks"]]
    s1 = call("PUT", f"/api/train/import/{items[0]['id']}", {"text": "", "use": True})[0]
    s2 = call("PUT", f"/api/train/import/{items[0]['id']}", {"text": "Шалгасан бичвэр.", "use": True})[0]
    check("a clip without text cannot be used, a corrected one can", s1 == 400 and s2 == 200, (s1, s2))
    for y in items:
        call("DELETE", f"/api/train/import/{y['id']}")
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
