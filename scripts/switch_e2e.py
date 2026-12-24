"""GPU memory across ten model switches on an ISOLATED server: speech -> assistant -> speech -> ... and a check that nothing stays behind.
Regression test for three real bugs: a silent CPU fallback, a stale free-memory reading, and an 8 MB cuBLAS block that pinned 766 MB.
Usage: switch_e2e.py <base url>"""
import json
import subprocess
import sys
import time
import urllib.request

B, fails = sys.argv[1].rstrip("/"), []
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=300) as x:
        return json.loads(x.read())


def used():
    return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])


vid = next(v["id"] for v in call("GET", "/api/voices") if v["engine"] == "omnivoice" and v["voice_role"] == "identity" and v["kind"] == "donated")  # a cloned voice: it also uses the voice coder, which once leaked 770 MB per load
call("POST", "/api/engine/unload")
time.sleep(2)
start, t0, trace = used(), time.time(), []
for k in range(5):
    r = call("POST", "/api/generate", {"text": f"Санах ойн {k} дахь шалгалт {int(time.time()) % 1000}.", "voice_id": vid, "num_step": 8})
    while (g := call("GET", f"/api/jobs/{r['ids'][0]}"))["status"] in ("queued", "running"):
        time.sleep(0.3)
    h, a = call("GET", "/api/health"), call("GET", "/api/assist")
    ok = g["status"] == "done" and h["device"] == "cuda" and not a["loaded"]
    trace.append(used())
    s = call("POST", "/api/assist", {"mode": "read", "text": "Тэр явлаа. Бороо орлоо. Хэн нэгэн дуудав."})
    h2, a2 = call("GET", "/api/health"), call("GET", "/api/assist")
    ok2 = bool(s["text"]) and a2["loaded"] and not h2["engine_loaded"]
    trace.append(used())
    print("PASS" if ok and ok2 else "FAIL", f"switches {2 * k + 1} and {2 * k + 2}: speech on {h['device']}, then assistant", trace[-2:], "MB")
    if not (ok and ok2):
        fails.append(k)
call("POST", "/api/engine/unload")
time.sleep(2)
end = used()
ok = end - start < 250  # the CUDA context itself stays with the server process
print("PASS" if ok else "FAIL", f"memory after ten switches and unload: {start} -> {end} MB, {time.time() - t0:.0f} s")
sys.exit(bool(fails) or not ok)
