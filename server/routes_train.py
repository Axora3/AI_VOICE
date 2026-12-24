"""Voice Training: 300-sentence recorder, per-clip quality checks, dataset export, honest LoRA readiness.

Recordings stay in data/training/<session>/wavs (48 kHz mono WAV). Nothing is uploaded anywhere.
"""
from __future__ import annotations

import importlib.util
import io
import json
import threading
import random
import re
import time
import wave
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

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
    if rep.get("speech_s") is not None and rep["speech_s"] < 0.3:
        bad.append("Яриа сонсогдсонгүй")
    if not bad and cps > 28:
        bad.append("Өгүүлбэр дутуу бичигдсэн бололтой")
    if rep["snr_estimate_db"] < 20:
        warn.append("Орчны чимээ ихтэй")
    if cps < 5:
        warn.append("Чимээгүй хэсэг их эсвэл хэт удаан")
    return not bad, bad + warn


READ_ERROR_MAX = 0.45  # recognition itself errs, so only a clear mismatch is flagged


def read_error(said: str, heard: str) -> float:
    a, b = (re.sub(r"[^а-яёөү]", "", t.lower()) for t in (said, heard))
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1] / max(1, len(a))


def register(app: FastAPI, data: Path, ffmpeg=lambda: "ffmpeg"):
    from .audio_check import inspect, same_recording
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
        s["clips"] = {k: {a: b for a, b in v.items() if a != "fp"} for k, v in s["clips"].items()}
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
        twin = next((int(k) + 1 for k, v in s["clips"].items() if int(k) != idx and v.get("fp") and same_recording(v["fp"], rep["fingerprint"])), None)
        if twin:
            ok, notes = False, [f"{twin}-р өгүүлбэрийн бичлэгтэй яг ижил байна", *notes]
        s["clips"][str(idx)] = {"ok": ok, "notes": notes, "duration_s": rep["duration_s"], "snr_db": rep["snr_estimate_db"],
                                "peak": rep["peak"], "sample_rate": rep["sample_rate"], "speech_s": rep["speech_s"], "fp": rep["fingerprint"], "at": time.time()}
        s["skipped"] = [i for i in s["skipped"] if i != idx]
        save(s)
        return {k: v for k, v in s["clips"][str(idx)].items() if k != "fp"}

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

    checking = threading.Lock()

    @app.post("/api/train/check")
    def train_check():
        """Compare new clips with their sentence by Mongolian speech recognition (CPU, one pass at a time)."""
        s = state()
        todo = [int(k) for k, v in s["clips"].items() if v["ok"] and v.get("read_error") is None][:40]
        if not todo:
            return {"checked": 0, "suspicious": 0, "left": 0}
        if not checking.acquire(blocking=False):
            raise HTTPException(409, "Шалгалт явагдаж байна")
        try:
            from mn_layer.normalize import normalize
            from server.routes_subs import run_align
            res = run_align([{"audio": str(base / "wavs" / f"{i:04d}.wav"), "text": "", "transcribe": True} for i in todo])
            s, bad = state(), 0
            for i, r in zip(todo, res):
                c = s["clips"].get(str(i))
                if not c or "heard" not in r:
                    continue
                e = read_error(normalize(sents[i]["text"]).text, r["heard"])
                c.update(read_error=round(e, 3), heard=r["heard"])
                if e > READ_ERROR_MAX:
                    bad += 1
                    c["ok"] = False
                    c["notes"] = [*c["notes"], "Бичвэрээс өөр сонсогдож байна. Дахин уншина уу"]
            save(s)
        finally:
            checking.release()
        left = sum(v["ok"] and v.get("read_error") is None for v in s["clips"].values())
        return {"checked": len(todo), "suspicious": bad, "left": left}

    importing: dict = {}

    @app.post("/api/train/import")
    async def train_import(request: Request, filename: str):
        """The user's own audio or video: cut at pauses into 3-12 s clips with a draft text. Nothing is used until the user has checked the text."""
        s = state()
        if not s["consent"]:
            raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
        ext = Path(filename).suffix.lower()
        if ext not in (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".webm", ".mp4", ".mkv", ".mov"):
            raise HTTPException(400, "Аудио эсвэл видео файл сонгоно уу")
        if importing.get("status") == "running":
            raise HTTPException(409, "Өөр файл боловсруулж байна")
        d = base / "imports"
        d.mkdir(exist_ok=True)
        src, size = d / f"_source{ext}", 0
        with open(src, "wb") as f:
            async for part in request.stream():
                size += len(part)
                if size > 4 * 1024**3:
                    raise HTTPException(413, "Файл хэт том (4 GB-аас их)")
                f.write(part)
        importing.clear()
        importing.update(status="running", clips=0)

        def work():
            try:
                import subprocess
                import sys

                import soundfile as sf

                from . import asr_mn_worker
                from .audio_check import speech_spans
                wav = d / "_source.wav"
                r = subprocess.run([ffmpeg(), "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "48000", str(wav)], capture_output=True, timeout=3600)
                if r.returncode:
                    raise RuntimeError("Файлыг уншиж чадсангүй")
                y, sr = sf.read(str(wav), dtype="float32")
                sp = speech_spans(y, sr, min_silence_duration_ms=350, speech_pad_ms=120)
                if sp is None:
                    raise RuntimeError("Яриа ялгагч ажиллахгүй байна")
                groups = []
                for t in sp:  # join neighbours up to 12 s, a long run is cut
                    if groups and t["end"] - groups[-1][0] <= 12 and t["start"] - groups[-1][1] < 0.7:
                        groups[-1][1] = t["end"]
                    else:
                        groups.append([t["start"], t["end"]])
                groups = [(a, b) for a, b in groups if 2 <= b - a <= 14][:400]
                ids = []
                for a, b in groups:
                    i = f"{time.time_ns() // 1000:x}"[-12:] + f"{len(ids):03d}"
                    sf.write(str(d / f"{i}.wav"), y[int(a * sr):int(b * sr)], sr, subtype="PCM_16")
                    ids.append(i)
                texts = [""] * len(ids)
                if asr_mn_worker.installed() and ids:
                    q = subprocess.run([sys.executable, "-m", "server.asr_mn_worker"], cwd=str(Path(__file__).resolve().parents[1]), input=json.dumps({"files": [str(d / f"{i}.wav") for i in ids]}).encode(), capture_output=True, timeout=6 * 3600)
                    if q.returncode == 0:
                        texts = [" ".join(p["text"] for p in x) for x in json.loads(q.stdout.decode("utf-8").strip().splitlines()[-1])]
                st = state()
                for i, t in zip(ids, texts):
                    rep = inspect(d / f"{i}.wav")
                    ok, notes = judge(rep, t or "x" * int(rep["duration_s"] * 12))
                    st.setdefault("imports", {})[i] = {"text": t, "use": False, "ok": ok, "notes": notes, "duration_s": rep["duration_s"], "source": Path(filename).name[:80]}
                save(st)
                importing.update(status="done", clips=len(ids))
            except Exception as e:
                importing.update(status="failed", error=str(e)[:300])
            finally:
                for f in d.glob("_source*"):
                    f.unlink(missing_ok=True)
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    @app.get("/api/train/import")
    def import_state():
        return {**importing, "items": [{"id": k, **v} for k, v in sorted(state().get("imports", {}).items())]}

    class ImportEdit(BaseModel):
        text: str = Field("", max_length=600)
        use: bool = False

    @app.put("/api/train/import/{iid}")
    def import_put(iid: str, b: ImportEdit):
        s = state()
        if iid not in s.get("imports", {}):
            raise HTTPException(404)
        if b.use and not b.text.strip():
            raise HTTPException(400, "Бичвэргүй бичлэгийг ашиглах боломжгүй")
        s["imports"][iid].update(text=b.text.strip(), use=b.use)
        save(s)
        return {"ok": True}

    @app.delete("/api/train/import/{iid}")
    def import_delete(iid: str):
        s = state()
        if not s.get("imports", {}).pop(iid, None):
            raise HTTPException(404)
        (base / "imports" / f"{iid}.wav").unlink(missing_ok=True)
        save(s)
        return {"ok": True}

    @app.get("/api/train/import/{iid}/audio")
    def import_audio(iid: str):
        if iid not in state().get("imports", {}):
            raise HTTPException(404)
        return FileResponse(base / "imports" / f"{iid}.wav", media_type="audio/wav")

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
        vram = None
        try:
            import torch
            vram = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1) if torch.cuda.is_available() else 0
        except Exception:
            pass
        try:
            code = importlib.util.find_spec("omnivoice.data.processor") is not None
        except Exception:
            code = False
        s = state()
        good = sum(v["ok"] for v in s["clips"].values()) + sum(v["use"] for v in s.get("imports", {}).values())
        checks = [{"name": "Сургалтын код", "ok": code, "note": "" if code else "OmniVoice-ийн суулгалт дутуу"},
                  {"name": "GPU санах ой", "ok": bool(vram and vram >= 5.5), "note": f"{vram} GB байна. Сургалтад 3.3 GB орчим хэрэглэнэ"},
                  {"name": "Сайн бичлэг", "ok": good >= 30, "note": f"{good} байна, дор хаяж 30, 100 ба түүнээс олон бол илүү"}]
        return {"can_train": all(c["ok"] for c in checks), "checks": checks,
                "alternative": "Сургалтгүйгээр: 10 орчим секундийн бичлэгээр «Хоолой хувилах» ашиглана."}

    def usable():
        """For the trainer: consent and the good clips with their spoken text."""
        from mn_layer.normalize import normalize
        s = state()
        ids = [int(k) for k, v in s["clips"].items() if v["ok"]]
        sp = split_of(ids)
        extra = [(1000 + k, base / "imports" / f"{i}.wav", normalize(v["text"]).text, "train", v["duration_s"]) for k, (i, v) in enumerate(sorted(s.get("imports", {}).items())) if v["use"] and v["text"].strip()]
        return s["consent"], extra + [(i, base / "wavs" / f"{i:04d}.wav", normalize(sents[i]["text"]).text, sp[i], s["clips"][str(i)]["duration_s"]) for i in sorted(ids)]
    return usable
