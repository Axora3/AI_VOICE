"""Runs scripts/train_lora.py for the recorded voice and turns the result into a library voice. Progress is what the trainer wrote, never an estimate made here."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .db import DB, new_id, now

ROOT = Path(__file__).resolve().parents[1]
MIN_CLIPS = 30
STEPS = int(os.environ.get("MVS_TRAIN_STEPS", 300))


def register(app: FastAPI, db: DB, data: Path, hub, jobs, usable) -> None:
    """usable() -> (consent, [(idx, path, spoken text, split, duration)])"""
    base = data / "training" / "lora"
    proc: dict = {"p": None}
    lock = threading.Lock()

    def newest() -> Path | None:
        runs = sorted((p for p in base.glob("*") if (p / "progress.json").exists()), key=lambda p: p.stat().st_mtime) if base.exists() else []
        return runs[-1] if runs else None

    def alive() -> bool:
        return proc["p"] is not None and proc["p"].poll() is None

    def read(run: Path) -> dict:
        d = json.loads((run / "progress.json").read_text(encoding="utf-8"))
        if d["status"] in ("loading", "training") and not alive():
            d["status"] = "interrupted"
            d.setdefault("error", "Сургалт тасарсан. Үргэлжлүүлж болно." if (run / "state.pt").exists() else "Сургалт эхлэхдээ зогссон.")
        return d | {"run": run.name, "adapter": (run / "adapter.safetensors").exists(), "resumable": (run / "state.pt").exists()}

    def launch(run: Path, resume: bool) -> None:
        jobs.paused = True  # one user of the GPU at a time; queued speech waits
        hub.unload_all()
        cmd = [sys.executable, str(ROOT / "scripts" / "train_lora.py"), "--data", str(run), "--out", str(run), "--steps", str(STEPS)] + (["--resume"] if resume else [])
        proc["p"] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=open(run / "log.txt", "ab"), stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        def wait(p):
            p.wait()
            jobs.paused = False
        threading.Thread(target=wait, args=(proc["p"],), daemon=True).start()

    @app.get("/api/train/run")
    def run_get():
        r = newest()
        return {"min_clips": MIN_CLIPS, "run": read(r) if r else None}

    @app.post("/api/train/run")
    def run_start(resume: bool = False):
        with lock:
            if alive():
                raise HTTPException(409, "Сургалт явагдаж байна")
            if jobs.current:
                raise HTTPException(409, "Яриа үүсгэж байна. Дууссаны дараа эхлүүлнэ үү")
            if resume:
                r = newest()
                if not r or not (r / "state.pt").exists():
                    raise HTTPException(404, "Үргэлжлүүлэх сургалт алга")
                launch(r, True)
                return {"run": r.name}
            consent, clips = usable()
            if not consent:
                raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
            if len(clips) < MIN_CLIPS:
                raise HTTPException(409, f"Дор хаяж {MIN_CLIPS} сайн бичлэг хэрэгтэй. Одоо {len(clips)} байна")
            run = base / time.strftime("%Y%m%d-%H%M%S")
            run.mkdir(parents=True)
            n_val = max(3, len(clips) // 12)
            rows = [{"file": str(p), "text": t, "idx": i, "duration": d, "split": "val" if k % max(2, len(clips) // n_val) == 1 else "train"} for k, (i, p, t, _, d) in enumerate(clips)]
            (run / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            (run / "progress.json").write_text(json.dumps({"status": "loading", "step": 0, "steps": STEPS, "history": []}), encoding="utf-8")
            launch(run, False)
            return {"run": run.name}

    @app.post("/api/train/run/stop")
    def run_stop():
        r = newest()
        if not alive() or not r:
            raise HTTPException(409, "Сургалт явагдаагүй байна")
        (r / "STOP").touch()
        return {"ok": True}

    @app.post("/api/train/run/voice")
    def run_voice(name: str = "Миний сургасан хоолой"):
        r = newest()
        if not r or not (r / "adapter.safetensors").exists():
            raise HTTPException(409, "Дууссан сургалт алга")
        d = read(r)
        if d["status"] in ("loading", "training"):
            raise HTTPException(409, "Сургалт дуусаагүй байна")
        if alive():  # the trainer reports "done" a moment before its process ends
            proc["p"].wait(60)
        if not d.get("best") or d["best"] >= d.get("val_before", 0):
            raise HTTPException(409, "Сургалт хоолойг сайжруулаагүй тул хадгалсангүй. Энгийн «Хоолой хувилах» ашиглана уу")
        rows = [x for x in json.loads((r / "manifest.json").read_text(encoding="utf-8")) if x["split"] == "train"]
        ref = min(rows, key=lambda x: abs(x["duration"] - 7))  # a 5-10 s reference works best
        vid = new_id()
        vdir = data / "voices" / vid
        vdir.mkdir(parents=True)
        shutil.copy(ref["file"], vdir / "reference.wav")
        shutil.copy(r / "adapter.safetensors", vdir / "adapter.safetensors")
        db.insert("voices", {"id": vid, "name_mn": name.strip()[:80] or "Миний сургасан хоолой", "language": "mn", "description": f"Өөрийн {len(rows)} бичлэгээр энэ компьютер дээр сургасан хоолой.",
                             "use_cases": "[]", "categories": "[]", "engine": "omnivoice", "kind": "trained", "engine_voice": f"lora:voices/{vid}/adapter.safetensors",
                             "ref_audio": f"voices/{vid}/reference.wav", "ref_text": ref["text"], "license": "Хоолой: миний өөрийн. Загвар: CC-BY-NC, арилжааны бус", "source": f"LoRA {r.name}",
                             "consent": "own", "commercial_use": 0, "verification": "unverified", "created": now()})
        return {"id": vid}
