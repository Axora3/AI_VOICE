"""Project bundle round trip on an ISOLATED server. Usage: projects_e2e.py <base url>"""
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile

B, fails = sys.argv[1].rstrip("/"), []
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None, raw=None):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            t = x.read()
            return x.status, json.loads(t) if "json" in x.headers.get("content-type", "") else t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:300], flush=True)
    if not ok:
        fails.append(n)


known = {v["id"] for v in call("GET", "/api/voices")[1]}
hs = [g for g in call("GET", "/api/history?status=done&limit=50")[1] if g["engine"] == "omnivoice" and g["voice_id"] in known][:2]
assert len(hs) == 2, "needs two finished clips whose voice still exists"
pid = call("POST", "/api/projects", {"name": "Багц тест"})[1]["id"]
for g in hs:
    call("PATCH", f"/api/history/{g['id']}", {"project_id": pid})
call("POST", f"/api/dictionary?project_id={pid}", {"word": "Solo", "say": "Соло"})
s, r = call("PUT", f"/api/projects/{pid}/defaults", {"settings": {"voice_id": hs[0]["voice_id"], "speed": 0.8, "evil": "x"}})
check("project defaults saved, unknown keys dropped", s == 200 and r["settings"] == {"voice_id": hs[0]["voice_id"], "speed": 0.8}, r)
check("unknown voice refused", call("PUT", f"/api/projects/{pid}/defaults", {"settings": {"voice_id": "nope"}})[0] == 400)
before = {p["id"] for p in call("GET", "/api/projects?include_archived=true")[1]}
s, z = call("GET", f"/api/projects/{pid}/bundle")
names = zipfile.ZipFile(io.BytesIO(z)).namelist()
check("bundle holds audio, texts and dictionary", s == 200 and {"project.json", "dictionary.json", "audio/0000.wav", "audio/0001.wav"} <= set(names), names)
s, r = call("POST", "/api/projects/import", raw=z)
new = r["id"] if s == 200 else ""
after = {p["id"]: p for p in call("GET", "/api/projects?include_archived=true")[1]}
check("import adds a new project and overwrites nothing", s == 200 and new not in before and before <= set(after) and r["missing_audio"] == 0, r)
gs = call("GET", f"/api/history?project_id={new}")[1]
check("imported texts and audio are identical", sorted(g["original_text"] for g in gs) == sorted(g["original_text"] for g in hs)
      and sorted(len(call("GET", g["audio_url"])[1]) for g in gs) == sorted(len(call("GET", g["audio_url"])[1]) for g in hs))
check("dictionary and defaults travel along", call("GET", f"/api/dictionary?project_id={new}")[1][0]["say"] == "Соло" and json.loads(after[new]["settings"])["speed"] == 0.8)
s, d = call("POST", f"/api/projects/{pid}/duplicate")
check("duplicate", s == 200 and d["generations"] == 2, d)
check("missing-audio check", call("GET", f"/api/projects/{new}/check")[1] == {"audio": 2, "missing": []})
check("garbage and foreign zips refused", call("POST", "/api/projects/import", raw=b"junk")[0] == 400)
b = io.BytesIO()
with zipfile.ZipFile(io.BytesIO(z)) as a, zipfile.ZipFile(b, "w") as o:
    m = json.loads(a.read("project.json"))
    m["generations"][0]["audio"] = "../../evil.wav"
    o.writestr("project.json", json.dumps(m))
    o.writestr("../../evil.wav", b"RIFFxxxx")
s, r = call("POST", "/api/projects/import", raw=b.getvalue())
check("path traversal in a bundle is ignored", s == 200 and r["missing_audio"] == 2, r)
print("FAILED" if fails else "all passed", fails or "")
sys.exit(bool(fails))