"""Two speech engines and the offline assistant on an ISOLATED server, real models.
Usage: engines_e2e.py <base url>"""
import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile

B, fails = sys.argv[1].rstrip("/"), []
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None, timeout=300):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:400], flush=True)
    if not ok:
        fails.append(n)


def wait(gid, s=150):
    t = time.time()
    while (g := call("GET", f"/api/jobs/{gid}")[1])["status"] in ("queued", "running") and time.time() - t < s:
        time.sleep(0.4)
    return g


vs = call("GET", "/api/voices")[1]
mn, om = [v for v in vs if v["engine"] == "vits_mn"], [v for v in vs if v["engine"] == "omnivoice" and v["voice_role"] == "identity"]
check("both engines have voices", mn and om, (len(mn), len(om)))
es = {e["id"]: e for e in call("GET", "/api/engines")[1]}
check("engines report capabilities, license and health", es["vits_mn"]["capabilities"]["num_step"] is False and es["vits_mn"]["license_info"]["commercial_use"] and not es["omnivoice"]["license_info"]["commercial_use"] and es["vits_mn"]["health"]["installed"])
check("only voices whose engine allows it are commercial", {v["engine"] for v in vs if v["commercial_use"]} == {"vits_mn"})
s, r = call("POST", "/api/generate", {"text": "Энэ бол арилжааны туршилт.", "voice_id": om[0]["id"], "commercial": True})
check("commercial mode refuses a CC-BY-NC voice", s == 403, (s, r))
s, r = call("POST", "/api/dialogue", {"lines": [{"speaker": "А", "text": "Сайн уу."}], "speakers": {"А": {"voice_id": om[0]["id"]}}, "commercial": True})
check("commercial mode refuses it in a dialogue too", s == 403, (s, r))
n = int(time.time()) % 900 + 100
call("PUT", "/api/prefs", {"acknowledge_rights": True})  # test server only
s, r = call("POST", "/api/generate", {"text": f"[инээх] Би {n} хуудас уншлаа. [завсарлах] Goku маш хүчтэй.", "voice_id": mn[0]["id"], "commercial": True, "seed": 5})
g = wait(r["ids"][0])
check("Mongolian VITS speaks, no GPU model loaded for it", g["status"] == "done" and g["engine"] == "vits_mn" and g["duration_s"] > 2, (g["status"], g["error"]))
said = " ".join(c["text"] for c in g["chunks"])
check("numbers and Latin names are written out, unsupported tag removed with a warning", "гоку" in said.lower() and str(n) not in said and "[" not in said and any("инээх" in w for w in g["settings"]["warnings"]), said)
s, z = call("GET", f"/api/history/{g['id']}/bundle?commercial=true")
zf = zipfile.ZipFile(io.BytesIO(z)) if s == 200 else None
check("commercial bundle carries the right license", zf and json.loads(zf.read("scenes.json"))["license"]["commercial_use"] is True and b"Apache-2.0" in zf.read("LICENSE.txt"), (s, z[:200]))
s, r = call("POST", "/api/dialogue", {"lines": [{"speaker": "А", "text": f"Чи хэзээ ирэх вэ, {n}?"}, {"speaker": "Б", "text": "Би маргааш ирнэ."}], "speakers": {"А": {"voice_id": mn[0]["id"]}, "Б": {"voice_id": om[0]["id"]}}, "num_step": 8})
g = wait(r["id"])
check("one dialogue mixes both engines", g["status"] == "done" and g["engine"] == "mixed" and len(g["tracks"]) == 2, (g["status"], g["error"]))
check("a mixed file is not commercial", call("GET", f"/api/history/{g['id']}/bundle?commercial=true")[0] == 403)
s, w = call("GET", f"/api/history/{g['id']}/audio?fmt=wav&rate=48000")
check("48 kHz export", s == 200 and int.from_bytes(w[24:28], "little") == 48000 and call("GET", f"/api/history/{g['id']}/audio?rate=12345")[0] == 400, s)
a = call("GET", "/api/assist")[1]
if a["installed"]:
    text = "Тэр орой хотын гудамжаар бороо асгарч байлаа. Залуу эр хуучин номын дэлгүүрийн өмнө зогсов. «Нууцаар ор, хэнд ч бүү хэл» гэж өвгөн шивнэв. Тэгээд гэнэт хаалга түгжигдлээ!"
    words = lambda t: [x for x in __import__("re").sub(r"\[[^\]]+\]", " ", t).split()]
    for mode in ("emo", "read"):
        s, r = call("POST", "/api/assist", {"mode": mode, "text": text, "tags": ["шивнэх", "санаа алдах", "завсарлах", "урт завсарлага"], "level": "Илэрхий"})
        check(f"assistant {mode}: answers and every word is unchanged", s == 200 and words(r["text"]) == words(text), (s, r))
        if s == 200:
            print("   ", r["seconds"], "s:", r["text"])
    s, r = call("POST", "/api/assist", {"mode": "story", "text": text})
    check("assistant story: returns Mongolian text", s == 200 and len(r["text"]) > 60 and sum("а" <= c.lower() <= "я" or c in "өүӨҮ" for c in r["text"]) > 0.6 * len(r["text"]), (s, r))
    if s == 200:
        print("   ", r["seconds"], "s:", r["text"])
    s, r = call("POST", "/api/generate", {"text": f"Туслахын дараах {n} дахь туршилт.", "voice_id": om[0]["id"], "num_step": 8})
    g = wait(r["ids"][0])
    check("speech takes the GPU back from the assistant", g["status"] == "done" and not call("GET", "/api/assist")[1]["loaded"] and call("GET", "/api/health")[1]["device"] == "cuda", (g["status"], g["error"]))
else:
    print("SKIP assistant: not installed")
call("PUT", "/api/prefs", {"acknowledge_rights": False})
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
