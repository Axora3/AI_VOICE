"""Renders the narration bundle with HyperFrames for real and measures the MP4: frames, sound, scene times, full decode. (N22-15.2)
Uses the copy already in the npm cache and the installed Edge. Downloads nothing; Remotion is only reported when it is not on the computer.
Usage: video_render_e2e.py <isolated server url> <work folder>"""
import glob
import io
import json
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.config import load_config  # noqa: E402

B, W, fails = sys.argv[1].rstrip("/"), Path(sys.argv[2]).resolve(), []
assert not B.endswith(":3910"), "use an isolated server"
FF = Path(load_config()["ffmpeg"])
PROBE = FF.with_name("ffprobe.exe")


def call(m, p, b=None):
    r = urllib.request.Request(B + p, method=m, data=json.dumps(b).encode() if b else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as x:
        d = x.read()
        return json.loads(d) if "json" in x.headers["content-type"] else d


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[-600:], flush=True)
    if not ok:
        fails.append(n)


v = next(x for x in call("GET", "/api/voices") if x["engine"] == "vits_mn")
g = call("POST", "/api/generate", {"text": "Нэгдүгээр үзэгдэл энд байна.\n\nТэр 2026 онд ирсэн.\n\nСүүлийн үзэгдэл дууслаа.", "voice_id": v["id"], "seed": 4})["ids"][0]
while (j := call("GET", f"/api/jobs/{g}"))["status"] in ("queued", "running"):
    time.sleep(0.3)
P = W / time.strftime("render-%H%M%S")
P.mkdir(parents=True)
zipfile.ZipFile(io.BytesIO(call("GET", f"/api/history/{g}/bundle"))).extractall(P)
meta = json.loads((P / "scenes.json").read_text(encoding="utf-8"))
cli = sorted(glob.glob(str(Path(os.environ["LOCALAPPDATA"]) / "npm-cache/_npx/*/node_modules/hyperframes/bin/hyperframes.mjs")))
if not cli:
    print("BLOCKED_DEPENDENCY hyperframes is not on this computer")
    sys.exit(2)
edge = next(p for p in ("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe") if Path(p).exists())
env = {**os.environ, "PATH": f"{FF.parent};{os.environ['PATH']}", "HYPERFRAMES_BROWSER_PATH": edge, "PRODUCER_HEADLESS_SHELL_PATH": edge, "PUPPETEER_EXECUTABLE_PATH": edge,
       "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1", "HYPERFRAMES_NO_AUTO_INSTALL": "1", "CI": "1"}
out, t = P / "out.mp4", time.time()
r = subprocess.run(["node", cli[-1], "render", str(P), "-o", str(out), "-f", "30", "-q", "draft", "-w", "1", "--sdr"], capture_output=True, env=env, timeout=400, cwd=P)
log = (r.stdout + r.stderr).decode("utf-8", "replace")
check(f"HyperFrames renders the bundle as it is ({time.time() - t:.0f} s)", r.returncode == 0 and out.exists(), log)
if out.exists():
    q = json.loads(subprocess.run([str(PROBE), "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(out)], capture_output=True).stdout)["streams"]
    vs, au = next(s for s in q if s["codec_type"] == "video"), next((s for s in q if s["codec_type"] == "audio"), None)
    want = round(meta["duration"] * 30)
    check(f"frames: {vs['nb_read_frames']}, expected {want}", abs(int(vs["nb_read_frames"]) - want) <= 1 and (vs["width"], vs["height"]) == (1920, 1080))
    d = subprocess.run([str(FF), "-v", "error", "-i", str(out), "-f", "null", "-"], capture_output=True)
    check("the whole MP4 decodes without an error", d.returncode == 0 and not d.stderr, d.stderr)
    a = np.frombuffer(subprocess.run([str(FF), "-v", "error", "-i", str(out), "-ar", "24000", "-ac", "1", "-f", "f32le", "-"], capture_output=True).stdout, "<f4")
    m, _ = sf.read(str(P / "master.wav"), dtype="float32")
    n = min(len(a), len(m))
    X = np.fft.irfft(np.fft.rfft(a[:n], 2 * n) * np.conj(np.fft.rfft(m[:n], 2 * n)))
    lag = int(X.argmax())
    lag = lag - 2 * n if lag > n else lag
    corr = float(X.max() / (np.linalg.norm(a[:n]) * np.linalg.norm(m[:n]) + 1e-9))
    check(f"its sound is the narration: correlation {corr:.3f}, shifted {lag / 24:.1f} ms", au and corr > 0.95 and abs(lag) < 24000 / 30, (corr, lag))
    fr = np.frombuffer(subprocess.run([str(FF), "-v", "error", "-i", str(out), "-vf", "scale=192:108,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout, np.uint8).reshape(-1, 108, 192).astype(float)
    text = (fr > 90).sum((1, 2)) > 5
    edges = [i + 1 for i in range(len(text) - 1) if text[i + 1] != text[i]]
    seen = [any(abs(e - s["startFrame30"]) <= 1 for e in edges) or s["startFrame30"] == 0 and text[1] for s in meta["scenes"]]
    ends = [any(abs(e - (s["startFrame30"] + s["durationInFrames30"])) <= 1 for e in edges + [len(text)]) for s in meta["scenes"]]
    check("every caption appears and disappears within one frame of its spoken part", all(seen) and all(ends), (edges, [(s["startFrame30"], s["durationInFrames30"]) for s in meta["scenes"]]))
rem = glob.glob(str(Path(os.environ["LOCALAPPDATA"]) / "npm-cache/_npx/*/node_modules/remotion")) + glob.glob(str(Path(os.environ["APPDATA"]) / "npm/node_modules/remotion"))
print("Remotion:", rem or "BLOCKED_DEPENDENCY, not on this computer; it was not downloaded without permission")
print("all passed" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
