"""Voice Training: 300-sentence recorder, per-clip quality checks, dataset export, honest LoRA readiness.

Recordings stay in data/training/<session>/wavs (48 kHz mono WAV). Nothing is uploaded anywhere.
"""
from __future__ import annotations

import importlib.util
import io
import json
import random
import re
import time
import wave
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response

SENT_FILE = Path(__file__).with_name("training_sentences_mn.txt")


def sentences() -> list[dict]:
    out, cat = [], ""
    for line in SENT_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("#"):
            cat = line[1:].strip()
        elif line:
            out.append({"idx": len(out), "category": cat, "text": line})
    return out


def split_of(ids: list[int], seed: int = 13) -> dict[int, str]:
    """90/5/5 split, deterministic, no overlap. (The 20 eval sentences are separate and never recorded here.)"""
    ids = sorted(ids)
    random.Random(seed).shuffle(ids)
    n = max(1, round(len(ids) * 0.05)) if len(ids) >= 20 else 0
    return {i: "validation" if k < n else "test" if k < 2 * n else "train" for k, i in enumerate(ids)}


def judge(rep: dict, text: str) -> tuple[bool, list[str]]:
    """Hard rejects only for clips that would damage a dataset; the rest are warnings."""
    bad, warn = [], []
    cps = len(text) / max(rep["duration_s"], 0.01)
    if rep["duration_s"] < 0.7:
        bad.append("Хэт богино")
    if rep["duration_s"] > 25:
        bad.append("Хэт урт (25 секундээс их)")
    if rep["clipped_ratio"] > 0.001:
        bad.append("Дуу хэт чанга, тасарсан (clipping)")
    if rep["peak"] < 0.03:
        bad.append("Дуу бараг сонсогдохгүй")
    if not bad and cps > 28:
        bad.append("Өгүүлбэр дутуу бичигдсэн бололтой")
    if rep["snr_estimate_db"] < 20:
        warn.append("Орчны чимээ ихтэй")
    if cps < 5:
        warn.append("Чимээгүй хэсэг их эсвэл хэт удаан")
    return not bad, bad + warn


def register(app: FastAPI, data: Path) -> None:
    from .audio_check import inspect
    sents = sentences()
    base = data / "training" / "default"
    (base / "wavs").mkdir(parents=True, exist_ok=True)
    state_p = base / "state.json"

    def state() -> dict:
        return json.loads(state_p.read_text(encoding="utf-8")) if state_p.exists() else {"clips": {}, "skipped": [], "consent": False}

    def save(s: dict) -> None:
        tmp = state_p.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(state_p)

    def one(idx: int) -> dict:
        if not 0 <= idx < len(sents):
            raise HTTPException(404)
        return sents[idx]

    @app.get("/api/train/state")
    def train_state():
        s = state()
        good = [c for c in s["clips"].values() if c["ok"]]
        return {"sentences": sents, **s, "recorded": len(s["clips"]), "usable": len(good),
                "usable_minutes": round(sum(c["duration_s"] for c in good) / 60, 1)}

    @app.post("/api/train/consent")
    def train_consent():
        s = state()
        s.update(consent=True, consent_at=time.time())
        save(s)
        return {"ok": True}

    @app.put("/api/train/clips/{idx}")
    async def clip_put(idx: int, request: Request):
        it, s = one(idx), state()
        if not s["consent"]:
            raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
        raw = await request.body()
        try:
            with wave.open(io.BytesIO(raw)) as w:
                if w.getnchannels() != 1 or w.getsampwidth() != 2 or not 16000 <= w.getframerate() <= 96000 or w.getnframes() < 1:
                    raise ValueError
        except Exception:
            raise HTTPException(400, "16-bit mono WAV бичлэг хэрэгтэй")
        p = base / "wavs" / f"{idx:04d}.wav"
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(p)
        rep = inspect(p)
        ok, notes = judge(rep, it["text"])
        s["clips"][str(idx)] = {"ok": ok, "notes": notes, "duration_s": rep["duration_s"], "snr_db": rep["snr_estimate_db"],
                                "peak": rep["peak"], "sample_rate": rep["sample_rate"], "at": time.time()}
        s["skipped"] = [i for i in s["skipped"] if i != idx]
        save(s)
        return s["clips"][str(idx)]

    @app.get("/api/train/clips/{idx}")
    def clip_get(idx: int):
        one(idx)
        p = base / "wavs" / f"{idx:04d}.wav"
        if not p.exists():
            raise HTTPException(404)
        return FileResponse(p, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/api/train/skip/{idx}")
    def clip_skip(idx: int):
        one(idx)
        s = state()
        s["skipped"] = sorted({*s["skipped"], idx})
        save(s)
        return {"ok": True}

    @app.get("/api/train/export")
    def train_export():
        s = state()
        use = {int(k): c for k, c in s["clips"].items() if c["ok"]}
        if not use:
            raise HTTPException(409, "Ашиглах боломжтой бичлэг алга")
        split = split_of(list(use))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            rows: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
            for i, c in sorted(use.items()):
                z.write(base / "wavs" / f"{i:04d}.wav", f"wavs/{i:04d}.wav")
                rows[split[i]].append(json.dumps({"id": f"{i:04d}", "audio_path": f"wavs/{i:04d}.wav", "text": sents[i]["text"],
                                                  "language_id": "mn", "duration": c["duration_s"]}, ensure_ascii=False))
            for k, r in rows.items():
                z.writestr(f"{k}.jsonl", "\n".join(r) + ("\n" if r else ""))
            z.writestr("README.txt", f"{len(use)} clips, 48 kHz master WAV. Rejected clips are not included.\n"
                                     "Speaker consent: confirmed in the app by the recording user.\n")
        return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": "attachment; filename=voice_dataset.zip"})

    @app.get("/api/train/readiness")
    def readiness():
        try:
            spec = importlib.util.find_spec("omnivoice.training")
            src = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in Path(next(iter(spec.submodule_search_locations))).glob("*.py")) if spec else ""
        except Exception:
            src = ""
        lora, peft = bool(re.search(r"\blora\b", src, re.I)), importlib.util.find_spec("peft") is not None
        vram = None
        try:
            import torch
            vram = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1) if torch.cuda.is_available() else 0
        except Exception:
            pass
        checks = [{"name": "OmniVoice-ийн LoRA сургалтын код", "ok": lora, "note": "" if lora else "Суусан 0.5.7 хувилбарт байхгүй"},
                  {"name": "peft package", "ok": peft, "note": "" if peft else "Суугаагүй"},
                  {"name": "GPU санах ой ≥ 8 GB", "ok": bool(vram and vram >= 7.5), "note": f"{vram} GB. Нийтлэгдсэн цорын ганц туршилт 8 GB дээр хийгдсэн"}]
        return {"can_train": all(c["ok"] for c in checks), "checks": checks,
                "alternative": "Сургалтгүйгээр: 10 орчим секундийн бичлэгээр «Хоолой хувилах» ашиглана."}
