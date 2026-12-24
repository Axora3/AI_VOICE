"""Model manager and compute settings: device choice, file integrity (sha256), self-test and measured benchmark.

Nothing here downloads anything.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

SELF_TEST = "Сайн байна уу. Би таны бичвэрийг уншиж байна."


def expected_hashes(model_dir: Path) -> dict[int, list[str]]:
    """Hugging Face names each large blob after its own sha256, so the cache carries the expected value. size -> hashes"""
    out: dict[int, list[str]] = {}
    blobs = model_dir.parents[1] / "blobs"
    for b in blobs.glob("*") if blobs.is_dir() else []:
        if re.fullmatch(r"[0-9a-f]{64}", b.name):
            out.setdefault(b.stat().st_size, []).append(b.name)
    return out


def verify_files(model_dir: Path, progress=lambda f: None) -> dict:
    exp = expected_hashes(model_dir)
    files = [p for p in model_dir.rglob("*") if p.is_file() and p.stat().st_size > 1_000_000]
    total, done, res = sum(p.stat().st_size for p in files) or 1, 0, []
    for p in files:
        h = hashlib.sha256()
        with p.open("rb") as f:
            while part := f.read(8 << 20):
                h.update(part)
                done += len(part)
                progress(done / total)
        known = [x for v in exp.values() for x in v]
        res.append({"file": p.relative_to(model_dir).as_posix(), "size_mb": round(p.stat().st_size / 1e6, 1), "sha256": h.hexdigest(),
                    "ok": h.hexdigest() in known if known else None})
    bad = [r for r in res if r["ok"] is False]
    return {"files": res, "ok": None if not res or any(r["ok"] is None for r in res) else not bad}


class Compute(BaseModel):
    device: str = Field("", pattern="^(|cuda|cpu)$")
    idle_unload_min: int = Field(15, ge=1, le=240)
    low_memory: bool = False


def register(app: FastAPI, cfg: dict, data: Path, engine, jobs) -> None:
    path = data / "compute.json"
    tasks: dict[str, dict] = {}

    def load() -> Compute:
        try:
            return Compute(**json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return Compute(device=cfg.get("device") or "", idle_unload_min=max(1, int(cfg.get("idle_unload_s", 900)) // 60))

    def apply(c: Compute) -> None:
        engine.configure(c.device or None, c.low_memory)
        engine.idle_unload_s = c.idle_unload_min * 60

    apply(load())

    @app.get("/api/compute")
    def compute_get():
        return load().model_dump() | {"active": engine.device_pref or "", "notice": jobs.notice}

    @app.put("/api/compute")
    def compute_put(body: Compute):
        if jobs.busy() or jobs.lane.owner:
            raise HTTPException(409, "GPU ажиллаж байна. Дууссаны дараа солино уу")
        path.write_text(body.model_dump_json(), encoding="utf-8")
        apply(body)
        jobs.notice = None
        return compute_get()

    def start(key: str, fn) -> dict:
        t = tasks.get(key)
        if t and t["status"] == "running":
            return t
        t = tasks[key] = {"status": "running", "progress": 0.0}

        def run():
            try:
                t["result"] = fn(t)
                t["status"] = "done"
            except Exception as e:
                t.update(status="failed", error=str(e)[:300])
        threading.Thread(target=run, daemon=True).start()
        return t

    @app.post("/api/models/verify")
    def verify(key: str):
        if key not in ("omnivoice_model_dir", "whisper_model_dir") or not cfg.get(key) or not Path(cfg[key]).exists():
            raise HTTPException(404, "Загвар олдсонгүй")
        return start("verify:" + key, lambda t: verify_files(Path(cfg[key]), lambda f: t.update(progress=round(f, 3))))

    @app.post("/api/models/selftest")
    def selftest(num_step: int = 32):
        if jobs.busy() or jobs.lane.owner:
            raise HTTPException(409, "Яриа үүсгэж байна. Дууссаны дараа туршина уу")
        if num_step not in (8, 16, 32):
            raise HTTPException(400)

        def run(t):
            with jobs.lane.use("test", 5):
                return measure(t)

        def measure(t):
            from .jobs import SR, looks_like_speech
            cold = not engine.status().loaded
            engine.load()
            t["progress"] = 0.4
            t0 = time.perf_counter()
            wav = engine.synthesize(SELF_TEST, instruct="male, middle-aged, moderate pitch", num_step=num_step, seed=11, speed=0.9)
            sec = time.perf_counter() - t0
            ok, why = looks_like_speech(wav)
            st = engine.status()
            peak = None
            try:
                import torch
                if st.device == "cuda":
                    peak = round(torch.cuda.max_memory_allocated() / 1024**3, 2)
            except Exception:
                pass
            return {"ok": ok, "reason": why, "device": st.device, "dtype": st.dtype, "num_step": num_step, "audio_s": round(len(wav) / SR, 2),
                    "render_s": round(sec, 2), "rtf": round(sec / (len(wav) / SR), 2), "load_s": st.load_seconds if cold else None, "peak_vram_gb": peak}
        return start("selftest", run)

    @app.get("/api/models/task")
    def task(name: str):
        if name not in tasks:
            raise HTTPException(404)
        return tasks[name]
