"""End-to-end clone test with a SYNTHETIC reference (generated on this machine, no real person):
upload -> inspection -> ECAPA duplicate detection -> consistency test (3 GPU renders) -> cleanup."""
import json
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).parent))
from api_smoke import req  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ref = ROOT / "samples/voice_pack/design__er_guun__s11.wav"
text = json.loads((ROOT / "samples/voice_pack/voices.json").read_text(encoding="utf-8"))["design"][0]["text"]
bnd = uuid.uuid4().hex
body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"ref.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode() \
    + ref.read_bytes() + f"\r\n--{bnd}--\r\n".encode()
qs = urlencode({"name_mn": "TEST clone (synthetic ref)", "ref_text": text, "consent": "own", "gender": "эрэгтэй"})
s, r = req("POST", "/api/voices/clone?" + qs, raw=body, headers={"Content-Type": f"multipart/form-data; boundary={bnd}"}, timeout=600)
print("clone", s, json.dumps(r.get("inspection") if s == 200 else r, ensure_ascii=False))
if s != 200:
    sys.exit(1)
vid = r["voice"]["id"]
sim = r["inspection"]["similar_voices"]
found_src = any(x["id"] == "d_er_guun__s11" for x in sim)
print("duplicate detection found source voice:", found_src)
s, c = req("POST", f"/api/voices/{vid}/consistency")
print("consistency start", s)
while True:
    s, c = req("GET", f"/api/voices/{vid}/consistency", timeout=300)
    if "consistent" in c or any(i["status"] == "failed" for i in c["items"]):
        break
    time.sleep(4)
print("consistency", json.dumps(c, ensure_ascii=False))
for i in c["items"]:
    if i["status"] == "failed":
        print("job error:", req("GET", f"/api/jobs/{i['id']}")[1].get("error"))
out = {"inspection": r["inspection"], "duplicate_detected": found_src, "consistency": c}
(ROOT / "samples" / "clone_e2e.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
# cleanup: remove test voice + its 3 generations
req("POST", "/api/history/delete", {"ids": [i["id"] for i in c["items"]]})
s, _ = req("DELETE", f"/api/voices/{vid}")
print("cleanup", s)
sys.exit(0 if found_src and c.get("consistent") is not None else 1)
