"""Another program fills the GPU for a moment: the studio must wait, and must not stay on the CPU.
A helper process holds about 3.5 GB for a few seconds (plain allocation, no compute load).
Usage: gpu_busy_e2e.py <isolated server url> <server python>"""
import json
import subprocess
import sys
import time
import urllib.request

B, PY = sys.argv[1].rstrip("/"), sys.argv[2]
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as x:
        return json.loads(x.read())


call("POST", "/api/engine/unload")
hold = subprocess.Popen([PY, "-c", "import torch,time; f=torch.cuda.mem_get_info()[0]; x=torch.empty(int(f-1.5*2**30),dtype=torch.uint8,device='cuda'); print('held',flush=True); time.sleep(8)"], stdout=subprocess.PIPE, text=True)
try:
    assert "held" in hold.stdout.readline(), "helper could not reserve memory"
    voice = next(v["id"] for v in call("GET", "/api/voices") if v["voice_role"] == "identity")
    r = call("POST", "/api/generate", {"text": f"Санах ойн туршилт {int(time.time()) % 1000}.", "voice_id": voice, "num_step": 8})
    gid, t = r["ids"][0] if "ids" in r else r["id"], time.time()
    while (g := call("GET", f"/api/jobs/{gid}"))["status"] in ("queued", "running") and time.time() - t < 90:
        time.sleep(0.5)
    dev = call("GET", "/api/health")["device"]
    ok = g["status"] == "done" and dev == "cuda"
    print("PASS" if ok else "FAIL", f"waited for the GPU instead of falling back: {g['status']} on {dev} in {time.time() - t:.0f} s", g.get("error") or "")
finally:
    hold.kill()
if ok:
    print("all passed")
sys.exit(0 if ok else 1)
