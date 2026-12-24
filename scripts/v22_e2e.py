"""V2.2 features on an ISOLATED server with real models. Usage: v22_e2e.py <base url> <its data dir>"""
import io
import json
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.loudness import lufs  # noqa: E402

B, DATA, fails = sys.argv[1].rstrip("/"), Path(sys.argv[2]), []
assert not B.endswith(":3910"), "use an isolated server"
q = urllib.parse.quote


def call(m, p, b=None, raw=None, ct="application/json", timeout=300):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": ct})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def form(p, data: bytes, name="a.wav"):
    b = uuid.uuid4().hex
    return call("POST", p, raw=f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: audio/wav\r\n\r\n".encode() + data + f"\r\n--{b}--\r\n".encode(), ct=f"multipart/form-data; boundary={b}")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:400], flush=True)
    if not ok:
        fails.append(n)


def wait(gid, s=200):
    t = time.time()
    while (g := call("GET", f"/api/jobs/{gid}")[1])["status"] in ("queued", "running") and time.time() - t < s:
        time.sleep(0.4)
    return g


def pcm(b):
    with wave.open(io.BytesIO(b)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768


def gen(**k):
    s, r = call("POST", "/api/generate", {"num_step": 8, "seed": 3} | k)
    if s != 200:
        return {"status": s, "error": r}
    g = wait(r["ids"][0])
    g["wav"] = pcm(call("GET", f"/api/history/{g['id']}/audio")[1]) if g["status"] == "done" else None
    return g


def f0(w):
    out = []
    for i in range(0, len(w) - 1200, 600):
        x = w[i:i + 1200] - w[i:i + 1200].mean()
        if np.sqrt((x**2).mean()) > 0.03:
            c = np.correlate(x, x, "full")[1199:]
            k = 60 + int(np.argmax(c[60:340]))
            if c[k] > 0.4 * c[0]:
                out.append(24000 / k)
    return float(np.median(out))


n = int(time.time()) % 900 + 100
vs = call("GET", "/api/voices")[1]
om, mn = next(v for v in vs if v["engine"] == "omnivoice" and v["voice_role"] == "identity" and v["kind"] == "donated"), next(v for v in vs if v["engine"] == "vits_mn")
T = f"Өнөөдөр {n} хүн хуралд оролцож, шинэ төлөвлөгөөгөө хэлэлцлээ."

# rights are decided on the server
call("PUT", "/api/prefs", {"acknowledge_rights": False})
check("a voice with an open licence question is refused commercially", call("POST", "/api/generate", {"text": T, "voice_id": mn["id"], "commercial": True})[0] == 403 and not mn["sellable"] and mn["rights"] == "review_required")
call("PUT", "/api/prefs", {"acknowledge_rights": True})
s, r = call("POST", "/api/generate", {"text": T, "voice_id": mn["id"], "commercial": True, "seed": 3})
g = wait(r["ids"][0]) if s == 200 else {"status": s, "id": ""}
s, z = call("GET", f"/api/history/{g['id']}/bundle?commercial=true")
check("after the user accepts it, the file says review is required", g["status"] == "done" and s == 200 and b"COMMERCIAL REVIEW REQUIRED" in zipfile.ZipFile(io.BytesIO(z)).read("LICENSE.txt"), (s, z[:200]))
check("accepting does not open the CC-BY-NC engine", call("POST", "/api/generate", {"text": T, "voice_id": om["id"], "commercial": True})[0] == 403)
call("PUT", "/api/prefs", {"acknowledge_rights": False})

# audio settings do what they say
a = gen(text=T, voice_id=mn["id"])
up, down = gen(text=T, voice_id=mn["id"], pitch=4), gen(text=T, voice_id=mn["id"], pitch=-4)
fa, fu, fd = f0(a["wav"]), f0(up["wav"]), f0(down["wav"])
check(f"pitch +4 / -4 semitones: {fa:.0f} -> {fu:.0f} / {fd:.0f} Hz, same length", 1.12 < fu / fa < 1.42 and 0.7 < fd / fa < 0.9 and len(up["wav"]) == len(a["wav"]))
L = {t: lufs(gen(text=T, voice_id=mn["id"], lufs=t)["wav"], 24000) for t in (-14, -23)}
check(f"loudness targets are met: {L}", all(abs(v - k) < 0.8 for k, v in L.items()))
g = gen(text=f"Гадаа {n} мод ганхана. [аянга] Гэнэт бороо асгарав. [бороо]", voice_id=mn["id"])
fx = [c for c in g["chunks"] if (c["instruct"] or "").startswith("sfx:")]
s, sr_ = call("GET", f"/api/history/{g['id']}/subtitles?fmt=json") if g["status"] == "done" else (0, "")
srt = json.dumps(sr_, ensure_ascii=False)
check("sound effects are rendered between the sentences and are not subtitles", g["status"] == "done" and len(fx) == 2 and all(c["duration_s"] > 1 for c in fx) and "аянга" not in str(srt), (g["status"], g.get("error"), len(fx)))
x, y = gen(text="[шивнэх] Туршилт.", voice_id=om["id"]), None
lo, hi = gen(text=T, voice_id=om["id"], temperature=0), gen(text=T, voice_id=om["id"], temperature=10)
check("variation changes the reading", lo["status"] == hi["status"] == "done" and (len(lo["wav"]) != len(hi["wav"]) or np.abs(lo["wav"] - hi["wav"]).max() > 0.05))
g = gen(text="The old library was silent, except for the rain.", voice_id=om["id"], language="en")
check("another language is spoken without the Mongolian rules", g["status"] == "done" and "library" in g["normalized_text"] and g["duration_s"] > 1.5, (g["status"], g.get("error")))

# emotional reference: only for the user's own voice, and it really is another recording
clip = (DATA / next(v for v in vs if v["id"] == om["id"])["ref_audio"]).read_bytes()
other = next(v for v in vs if v["kind"] == "donated" and v["voice_role"] == "identity" and v["id"] != om["id"] and abs((v["f0"] or 0) - (om["f0"] or 0)) > 40)
REF = "Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой."
s, r = form(f"/api/voices/clone?name_mn={q('Тест өнгө аяс')}&consent=own&ref_text={q(REF)}", clip)
vid = r["voice"]["id"]
check("emotion recording is refused for a voice that is not the user's", form(f"/api/voices/{om['id']}/emotions?tag={q('ууртай')}&ref_text={q(REF)}", clip)[0] == 400)
s, r = form(f"/api/voices/{vid}/emotions?tag={q('ууртай')}&ref_text={q(REF)}", (DATA / other["ref_audio"]).read_bytes())
g = gen(text="Би чамд хэлсэн. [ууртай] Битгий ир гэж хэлсэн шүү дээ! [гунигтай] За яах вэ.", voice_id=vid, num_step=16)
em = [c["emotion"] for c in g["chunks"]] if g["status"] == "done" else []
check("the tag switches to that recording, a tag without a recording warns", s == 200 and "ууртай" in em and None in em and any("гунигтай" in w for w in g["settings"]["warnings"]), (s, r, em, g.get("error")))
call("DELETE", f"/api/voices/{vid}")

# every import format of the clone page
import subprocess  # noqa: E402

from server.config import load_config  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    (Path(d) / "in.wav").write_bytes(clip)
    got = {}
    for ext in ("mp3", "flac", "m4a", "ogg", "webm"):
        f = Path(d) / f"x.{ext}"
        subprocess.run([load_config()["ffmpeg"], "-y", "-loglevel", "error", "-i", str(Path(d) / "in.wav"), str(f)], check=True)
        s, r = form(f"/api/voices/clone?name_mn=TEST_{ext}&consent=own&ref_text={q(REF)}", f.read_bytes(), f"x.{ext}")
        got[ext] = round(r["inspection"]["duration_s"], 1) if s == 200 else r
        if s == 200:
            call("DELETE", f"/api/voices/{r['voice']['id']}")
check(f"clone accepts MP3, FLAC, M4A, OGG, WEBM: {got}", all(isinstance(v, float) and v > 4 for v in got.values()), got)

# free text, multitrack, scenes, folder
s, r = call("POST", "/api/voices/describe", {"text": "намуухан гүн хоолойтой, итгэлтэй хөгшин эрэгтэй"})
check("voice description reports what is not supported", s == 200 and "elderly" in r["instruct"] and "итгэлтэй" in r["ignored"], r)
s, m = call("POST", "/api/mixdown", {"tracks": [{"id": a["id"], "start": 0}, {"id": up["id"], "start": 2.5, "gain_db": -6, "lane": 1, "fade_out": 0.5}]})
check("multitrack mix has the right length", s == 200 and abs(m["duration_s"] - max(a["duration_s"], 2.5 + up["duration_s"])) < 0.05, m)
lines = [{"speaker": "Ө", "text": f"Бүлэг нэг. Тэр шөнө {n} дахь өдөр байлаа.", "line": 0, "pause_ms": 900}, {"speaker": "Б", "text": "Хэн бэ? [аянга]", "line": 1, "pause_ms": 300}, {"speaker": "Ө", "text": "Хариу байсангүй.", "line": 1, "pause_ms": 700}]
s, r = call("POST", "/api/dialogue", {"lines": lines, "speakers": {"Ө": {"voice_id": mn["id"]}, "Б": {"voice_id": next(v for v in vs if v["engine"] == "vits_mn" and v["id"] != mn["id"])["id"]}}, "scenes": True, "lufs": -16, "name": "Үзэгдэл"})
g = wait(r["id"])
s, z = call("GET", f"/api/history/{g['id']}/bundle")
zf = zipfile.ZipFile(io.BytesIO(z))
J = json.loads(zf.read("scenes.json"))
master, parts = pcm(zf.read("master.wav")), [pcm(zf.read(x["audio"])) for x in J["scenes"]]
ok = len(J["scenes"]) == 2 and all(np.array_equal(p, master[int(x["start"] * 24000):int(x["end"] * 24000)][: len(p)]) for p, x in zip(parts, J["scenes"]))
check("bundle: one WAV per scene cut exactly from the master, video projects included", ok and {"index.html", "Narration.tsx", "subtitles.srt", "subtitles.vtt", "master.mp3"} <= set(zf.namelist()), [x["start"] for x in J["scenes"]])
check("scene loudness target", abs(lufs(master, 24000) + 16) < 0.8, lufs(master, 24000))
before = [c["take"] for c in g["chunks"]]
call("POST", f"/api/jobs/{g['id']}/retry", {"chunks": [c["idx"] for c in g["chunks"] if c["line"] == 0]})
g2 = wait(g["id"])
check("regenerating one scene leaves the others alone", g2["status"] == "done" and [c["take"] or 0 for c in g2["chunks"]] == [(b or 0) + (c["line"] == 0) for b, c in zip(before, g2["chunks"])], g2.get("error"))
check("a relative or in-app export folder is refused", call("PUT", "/api/prefs", {"export_dir": "x"})[0] == 400 and call("PUT", "/api/prefs", {"export_dir": str(ROOT / "data")})[0] == 400)
with tempfile.TemporaryDirectory() as d:
    s, _ = call("PUT", "/api/prefs", {"export_dir": d})
    for _ in range(2):
        gen(text=f"Хуулбар {n}.", voice_id=mn["id"], name="Хуулбар/тест")
    call("PUT", "/api/prefs", {"export_dir": ""})
    fs = sorted(x.name for x in Path(d).glob("*.wav"))
    check("finished audio is also copied, never overwriting", s == 200 and len(fs) == 2, fs)

# assistant without a model, and the guard with one
s, r = call("POST", "/api/assist", {"mode": "dialog", "text": "Өвгөн эргэж харав. «Чи хэн бэ?» гэж Бат асуулаа."})
check("dialogue detection", s == 200 and r["speakers"] == ["Өгүүлэгч", "Бат"], r)
s, r = call("POST", "/api/pronunciation", {"mode": "read", "text": "Goku бол YouTube дээр алдартай. НҮБ мэдэгдэв."})
check("pronunciation advice separates known words from guesses", s == 200 and {w["word"]: w["sure"] for w in r["words"]}.get("Goku") in (False, True) and len(r["words"]) >= 2, r)
if call("GET", "/api/assist")[1]["installed"]:
    from server.textools import protected
    t = f"Бат {n} хүнтэй хамт 2026-12-25-нд YouTube дээр ярьсан. Тэр маш их баярлаж байсан юм. [завсарлах] Дараа нь тэд 15,000₮-өөр ном авсан."
    for mode in ("story", "spell"):
        s, r = call("POST", "/api/assist", {"mode": mode, "text": t})
        check(f"assistant {mode}: names, numbers, dates, money, tags survive", s == 200 and not (protected(t) - protected(r["text"])), (s, r))
        if s == 200:
            print("    kept as it was:", r["kept"], "|", r["text"])
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
