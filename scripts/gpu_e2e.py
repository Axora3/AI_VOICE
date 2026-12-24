"""Real-model e2e (about a minute once the engine is loaded): voice design -> save to library -> use it,
and batch queue pause/resume in the middle of a job. Removes only the items it created."""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 and sys.argv[1].startswith("http") else "http://127.0.0.1:3914"  # an isolated server, never the user's 3910
fails = []


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail if not ok else "", flush=True)
    if not ok:
        fails.append(name)


def wait(gid, states=("done", "failed", "cancelled"), timeout=150):
    end = time.time() + timeout
    while time.time() < end:
        j = call("GET", f"/api/jobs/{gid}")[1]
        if j["status"] in states:
            return j
        time.sleep(0.5)
    return j


gens, voices = [], []
try:
    s, r = call("POST", "/api/voices/design", {"instruct": "deep mysterious wizard", "text": "Сайн уу."})
    check("design rejects unsupported description", s == 400, (s, r))
    s, r = call("POST", "/api/voices/design", {"instruct": "female, elderly, low pitch", "text": "Сайн байна уу. Би танд үлгэр ярьж өгье.", "variants": 2})
    gens += r["ids"]
    js = [wait(g) for g in r["ids"]]
    check("design renders 2 variants", all(j["status"] == "done" for j in js), [(j["status"], j["error"]) for j in js])
    s, v = call("POST", "/api/voices/from-generation", {"generation_id": r["ids"][0], "name_mn": "E2E design тест"})
    voices.append(v["id"])
    check("design saved to library", s == 200 and v["kind"] == "designed", v)
    s, g = call("POST", "/api/generate", {"text": "Энэ бол шинэ хоолойн туршилт.", "voice_id": v["id"], "num_step": 16})
    gens += g["ids"]
    j = wait(g["ids"][0])
    check("saved design voice speaks new text", j["status"] == "done", j["error"])

    text = " ".join(f"Энэ бол дарааллын {n} дэх өгүүлбэр бөгөөд түр зогсоох туршилт юм." for n in range(1, 9))
    s, b = call("POST", "/api/batch", {"items": [{"name": "E2E batch", "text": text}, {"name": "E2E batch", "text": text}],
                                       "voice_id": v["id"], "num_step": 8})
    gens += b["ids"]
    print("batch ids", len(b["ids"]), "skipped", b["skipped_duplicates"])
    check("duplicate inside one batch is skipped", len(b["ids"]) == 1 and b["skipped_duplicates"] == 1)
    gid = b["ids"][0]
    while sum(c["status"] == "done" for c in call("GET", f"/api/jobs/{gid}")[1]["chunks"]) < 1:
        time.sleep(0.2)
    call("POST", "/api/queue", {"paused": True})
    j = wait(gid, ("paused", "done", "failed"), 60)
    n1 = sum(c["status"] == "done" for c in j["chunks"])
    time.sleep(4)
    n2 = sum(c["status"] == "done" for c in call("GET", f"/api/jobs/{gid}")[1]["chunks"])
    check("pause stops mid-job and holds", j["status"] == "paused" and n1 == n2 < len(j["chunks"]), (j["status"], n1, n2, len(j["chunks"])))
    call("POST", "/api/queue", {"paused": False})
    j = wait(gid)
    check("resume finishes the same job", j["status"] == "done" and all(c["status"] == "done" for c in j["chunks"]), (j["status"], j["error"]))
finally:
    call("POST", "/api/queue", {"paused": False})
    for g in gens:
        call("POST", f"/api/jobs/{g}/cancel")
    call("POST", "/api/history/delete", {"ids": gens})
    for v in voices:
        call("DELETE", f"/api/voices/{v}")
print("FAILED:" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
