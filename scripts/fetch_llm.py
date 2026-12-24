"""Optional offline assistant: Qwen3.5-4B (Apache-2.0) and the llama.cpp Vulkan build (MIT). About 2.8 GB, run only after the user agreed.
Resumes a broken download, checks SHA-256, unpacks into the user's cache folder (outside OneDrive). Nothing is installed.
Usage: fetch_llm.py"""
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

HOME = Path.home() / ".cache" / "mongol-voice-studio"
REPO, REV_PREFIX, FILE = "unsloth/Qwen3.5-4B-GGUF", "e87f176479", "Qwen3.5-4B-Q4_K_M.gguf"
LLAMA = "b13688"


def get_json(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "python"}), timeout=30) as r:
        return json.loads(r.read())


def fetch(url, dest: Path, size: int, sha: str | None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    if not dest.exists():
        have = part.stat().st_size if part.exists() else 0
        if have < size:
            req = urllib.request.Request(url, headers={"User-Agent": "python", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                while b := r.read(1 << 20):
                    f.write(b)
        h = hashlib.sha256()
        with open(part, "rb") as f:
            while b := f.read(1 << 22):
                h.update(b)
        if part.stat().st_size != size or (sha and h.hexdigest() != sha):
            sys.exit(f"{dest.name}: size or checksum mismatch, not used")
        part.replace(dest)
    print("ok", dest.name, round(size / 1e6), "MB", flush=True)


def main():
    m = get_json(f"https://huggingface.co/api/models/{REPO}?blobs=true")
    assert m["sha"].startswith(REV_PREFIX), "the model repository changed, review it first"
    s = next(x for x in m["siblings"] if x["rfilename"] == FILE)
    rel = get_json(f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{LLAMA}")
    a = next(x for x in rel["assets"] if x["name"] == f"llama-{LLAMA}-bin-win-vulkan-x64.zip")
    z = HOME / "llama.cpp" / a["name"]
    fetch(a["browser_download_url"], z, a["size"], (a.get("digest") or "").removeprefix("sha256:") or None)
    out = HOME / "llama.cpp" / LLAMA
    if not out.exists():
        with zipfile.ZipFile(z) as zf:
            assert all((out / n).resolve().is_relative_to(out.resolve()) for n in zf.namelist())
            zf.extractall(out)
    fetch(f"https://huggingface.co/{REPO}/resolve/{m['sha']}/{FILE}", HOME / "llm" / FILE, s["size"], s["lfs"]["sha256"])


main()
