"""Optional models: download, pause, resume, verify, delete. Nothing starts by itself; the interface shows the size and asks first.

Every file has a fixed revision, size and SHA-256. A paused or broken download continues from its .part file. A file with a wrong checksum is
never used. Models live in the user's cache folder, outside the project and OneDrive.
Command line (server python): python -m server.downloads <id>
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HOME = Path.home() / ".cache" / "mongol-voice-studio"
ROOT = Path(__file__).resolve().parents[1]
HF = "https://huggingface.co/{}/resolve/{}/{}"
_Q, _QR = "unsloth/Qwen3.5-4B-GGUF", "e87f176479"
_B, _BR = "BuzzASR/mongolian", "185f1bf1f562ad4b1bdbfc71811fb165a9235416"

# files: (url, size, sha256 or None for small text files, destination inside HOME)
CATALOG: dict[str, dict] = {
    "asr_mn": {"name": "Монгол яриа таних (BuzzASR)", "use": "Видеог бичвэр болгох, бичлэг ба дуудлага шалгах", "license": "MIT", "repo": _B, "revision": _BR, "dir": "asr/buzzasr-mongolian",
               "names": ["config.json", "generation_config.json", "preprocessor_config.json", "processor_config.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json",
                         "vocab.json", "merges.txt", "normalizer.json", "tokenizer.json", "model.safetensors"], "need": "vocab.json", "gb": 3.1, "post": ["server.asr_mn_worker", "convert"], "dirs": ["asr"], "ready": "asr/buzzasr-mongolian-int8/model.bin"},
    "assistant": {"name": "Интернэтгүй туслах (Qwen3.5-4B)", "use": "Өнгө аяс, уншлага, найруулга", "license": "Apache-2.0", "script": "fetch_llm.py", "dirs": ["llm", "llama.cpp"], "need": "llm/Qwen3.5-4B-Q4_K_M.gguf", "gb": 2.8},
    "vits": {"name": "Монгол VITS (78 яригч)", "use": "Төрөлх аялгатай хоолой, CPU дээр", "license": "Apache-2.0", "script": "fetch_vits.py", "dirs": ["vits"], "need": "vits/base/model.safetensors", "gb": 0.25},
    "demucs": {"name": "Яриаг хөгжмөөс салгах (Demucs)", "use": "Хөгжимтэй видеоноос сургалтын яриа гаргах", "license": "MIT", "script": "fetch_demucs.py", "dirs": ["demucs"], "need": "demucs/955717e8-8726e21a.th", "gb": 0.084},
}


class Paused(Exception):
    pass


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()


def fetch(url: str, dest: Path, size: int, sha: str | None, on=lambda n: None, stop=lambda: False, tries: int = 6) -> None:
    """Download with resume. on(bytes so far); stop() pauses and keeps the .part file."""
    if dest.exists() and dest.stat().st_size == size:
        return on(size)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for k in range(tries):
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        if have == size:
            break
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "python", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=30) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                n = f.tell()
                while b := r.read(1 << 20):
                    f.write(b)
                    n += len(b)
                    on(n)
                    if stop():
                        raise Paused
        except (OSError, urllib.error.URLError):  # connection lost: try again from where it stopped
            if k == tries - 1:
                raise
            time.sleep(min(2 ** k, 15))
    if part.stat().st_size != size or (sha and sha256(part) != sha):
        part.unlink()
        raise RuntimeError(f"{dest.name}: файл гэмтсэн байсан тул устгалаа. Дахин татна уу.")
    part.replace(dest)


class Downloads:
    def __init__(self, home: Path = HOME, catalog: dict | None = None):
        self.home, self.catalog = home, catalog or CATALOG
        self.tasks: dict[str, dict] = {}

    def installed(self, k: str) -> bool:
        c = self.catalog[k]
        return (self.home / c.get("dir", "") / c["need"]).exists() and (not c.get("ready") or (self.home / c["ready"]).exists())

    def list(self) -> list[dict]:
        out = []
        for k, c in self.catalog.items():
            t = self.tasks.get(k, {})
            dirs = [self.home / d for d in c.get("dirs", [c.get("dir")])]
            size = sum(f.stat().st_size for d in dirs if d.exists() for f in d.rglob("*") if f.is_file())
            out.append({"id": k, **{x: c[x] for x in ("name", "use", "license", "gb")}, "installed": self.installed(k), "on_disk_mb": round(size / 1e6),
                        "partial": not self.installed(k) and size > 0, "state": t.get("state"), "progress": t.get("progress"), "error": t.get("error"), "mb_per_s": t.get("mb_per_s")})
        return out

    def _files(self, c: dict) -> list[tuple]:
        import json
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{c['repo']}/revision/{c['revision']}?blobs=true", timeout=30) as r:
            m = json.loads(r.read())
        have = {s["rfilename"]: s for s in m["siblings"]}
        return [(HF.format(c["repo"], c["revision"], n), have[n]["size"], (have[n].get("lfs") or {}).get("sha256"), self.home / c["dir"] / n) for n in c["names"] if n in have]

    def run(self, k: str) -> None:
        """Blocking. Used by the background thread and the command line."""
        c, t = self.catalog[k], self.tasks[k]
        try:
            need = c["gb"] * 1.1e9
            free = shutil.disk_usage(self.home.anchor).free
            if free < need:
                raise RuntimeError(f"Дискэнд зай хүрэхгүй байна: {need / 1e9:.1f} GB хэрэгтэй, {free / 1e9:.1f} GB сул.")
            if "script" in c:
                p = t["proc"] = subprocess.Popen([sys.executable, str(ROOT / "scripts" / c["script"])], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                out = p.communicate()[0]
                if t.get("stop"):
                    raise Paused
                if p.returncode:
                    raise RuntimeError(out.strip().splitlines()[-1][:200] if out.strip() else "Татаж чадсангүй")
            else:
                fs = c.get("files") or self._files(c)
                total, base, t0, n0 = sum(f[1] for f in fs), 0, time.time(), None
                for url, size, sha, dest in fs:
                    def on(n, base=base):
                        nonlocal n0
                        n0 = base + n if n0 is None else n0
                        t.update(progress=round((base + n) / total, 4), mb_per_s=round((base + n - n0) / 1e6 / max(time.time() - t0, 0.1), 1))
                    fetch(url, dest, size, sha, on, lambda: t.get("stop"))
                    base += size
            if c.get("post"):
                t["state"] = "running"
                r = subprocess.run([sys.executable, "-m", *c["post"]], cwd=str(ROOT), capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if r.returncode:
                    raise RuntimeError("Загварыг бэлтгэж чадсангүй: " + r.stderr.decode("utf-8", "replace").strip().splitlines()[-1][:200])
            t.update(state="done", progress=1.0)
        except Paused:
            t.update(state="paused")
        except Exception as e:
            t.update(state="failed", error="Интернэт холболт алга. Холбогдсоны дараа үргэлжлүүлнэ." if isinstance(e, urllib.error.URLError) else str(e)[:300])
        finally:
            t.pop("proc", None)

    def start(self, k: str) -> None:
        if self.tasks.get(k, {}).get("state") == "running":
            return
        self.tasks[k] = {"state": "running", "progress": 0.0}
        threading.Thread(target=self.run, args=(k,), daemon=True).start()

    def pause(self, k: str) -> None:
        t = self.tasks.get(k)
        if t and t["state"] == "running":
            t["stop"] = True
            if t.get("proc"):
                t["proc"].terminate()

    def delete(self, k: str) -> None:
        if self.tasks.get(k, {}).get("state") == "running":
            raise RuntimeError("Татаж байна. Эхлээд зогсооно уу.")
        for d in self.catalog[k].get("dirs", [self.catalog[k].get("dir")]):
            p = (self.home / d).resolve()
            if p.is_relative_to(self.home.resolve()) and p != self.home.resolve():
                shutil.rmtree(p, ignore_errors=True)
        self.tasks.pop(k, None)


def register(app, hub, jobs) -> Downloads:
    from fastapi import HTTPException
    d = Downloads()

    def known(k):
        if k not in d.catalog:
            raise HTTPException(404)
        return k

    @app.get("/api/downloads")
    def dl_list():
        return d.list()

    @app.post("/api/downloads/{k}/start")
    def dl_start(k: str):
        d.start(known(k))
        return {"ok": True}

    @app.post("/api/downloads/{k}/pause")
    def dl_pause(k: str):
        d.pause(known(k))
        return {"ok": True}

    @app.delete("/api/downloads/{k}")
    def dl_delete(k: str):
        known(k)
        if jobs.busy() or jobs.lane.owner:
            raise HTTPException(409, "Яриа үүсгэж байна. Дууссаны дараа устгана уу")
        hub.unload_all()
        try:
            d.delete(k)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"ok": True}
    return d


if __name__ == "__main__":
    x = Downloads()
    x.tasks[sys.argv[1]] = {"state": "running"}
    th = threading.Thread(target=x.run, args=(sys.argv[1],))
    th.start()
    while th.is_alive():
        th.join(20)
        print(x.tasks[sys.argv[1]], flush=True)
    sys.exit(x.tasks[sys.argv[1]]["state"] != "done")
