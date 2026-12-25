"""Dubbing Studio (local): video -> segments (Whisper or SRT) -> user translation -> voices -> TTS -> timed mix -> video.

Translation is supplied/edited by the user; no unverified machine translation is presented as finished.
The uploaded video is never modified. Speech that does not fit its slot is sped up to at most 1.35x (pitch kept)
and anything still too long is reported instead of silently cut.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import quote

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import revisions

from .config import load_config
from .db import new_id, now

SR = 24000
MAX_VIDEO = 4 * 1024**3
MAX_TEMPO = 1.35
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


def parse_srt(text: str) -> list[dict]:
    out = []
    t = r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})"
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").lstrip("\ufeff")):
        m = re.search(t + r"\s*-->\s*" + t, block)
        if m:
            g = [int(x) for x in m.groups()]
            body = " ".join(x.strip() for x in block[m.end():].splitlines() if x.strip())
            out.append({"start": g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, "end": g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                        "text": re.sub(r"<[^>]+>", "", body)})
    return out


def fit(dur: float, slot: float) -> tuple[float, float]:
    """(tempo, overflow seconds) needed to place `dur` seconds of speech into `slot` seconds."""
    if slot <= 0 or dur <= slot:
        return 1.0, 0.0
    tempo = min(MAX_TEMPO, dur / slot)
    return round(tempo, 4), round(max(0.0, dur / tempo - slot), 2)


class Segment(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    source: str = Field("", max_length=2000)
    text: str = Field("", max_length=2000)
    speaker: str = Field("Яригч 1", min_length=1, max_length=60)
    draft: bool = False  # machine translation nobody has checked yet
    approved: bool = False  # the user has read this line and agrees


def nllb_dir() -> str:
    root = load_config().get("voicestudio_root") or ""
    hits = sorted((Path(root) / "models" / "models--facebook--nllb-200-distilled-600M" / "snapshots").glob("*")) if root else []
    return str(hits[0]) if hits and (hits[0] / "pytorch_model.bin").exists() else ""


class DubPut(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    segments: list[Segment] = Field(max_length=5000)
    voices: dict[str, str]
    background: float = Field(0.15, ge=0, le=1)


class SrtIn(BaseModel):
    srt: str = Field(max_length=2_000_000)
    as_translation: bool = False


def register(app: FastAPI, db, jobs, data: Path, ffmpeg, safe_filename) -> None:
    base = data / "dubbing"
    base.mkdir(parents=True, exist_ok=True)

    def pdir(pid: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{12}", pid) or not (base / pid / "project.json").exists():
            raise HTTPException(404, "Төсөл олдсонгүй")
        return base / pid

    def load(pid: str) -> dict:
        return json.loads((pdir(pid) / "project.json").read_text(encoding="utf-8"))

    def save(p: dict) -> dict:
        f = base / p["id"] / "project.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)
        return p

    def ff(args: list[str], timeout: int = 3600) -> str:
        exe = ffmpeg()
        if not exe:
            raise RuntimeError("FFmpeg олдсонгүй")
        r = subprocess.run([exe, "-nostdin", "-y", "-hide_banner", *args], capture_output=True, timeout=timeout)
        err = r.stderr.decode("utf-8", "replace")
        if r.returncode:
            raise RuntimeError("FFmpeg: " + err[-300:])
        return err

    def bg(pid: str, stage: str, fn) -> None:
        def run():
            try:
                fn()
                p = load(pid)
                p.update(busy=None, error=None)
            except Exception as e:
                p = load(pid)
                p.update(busy=None, error=str(e)[:400])
            save(p)
        p = load(pid)
        if p.get("busy"):
            raise HTTPException(409, "Өөр ажил явагдаж байна")
        p.update(busy=stage, error=None)
        save(p)
        threading.Thread(target=run, daemon=True).start()

    # a server restart leaves no worker behind: clear stale flags
    for f in base.glob("*/project.json"):
        p = json.loads(f.read_text(encoding="utf-8"))
        if p.get("busy"):
            p.update(busy=None, error="Сервер дахин ассан тул ажил тасарсан. Дахин эхлүүлнэ үү.")
            save(p)

    @app.get("/api/dub")
    def dub_list():
        ps = [json.loads(f.read_text(encoding="utf-8")) for f in base.glob("*/project.json")]
        return [{k: p.get(k) for k in ("id", "name", "duration", "created", "busy")} | {"segments": len(p["segments"])}
                for p in sorted(ps, key=lambda p: -p["created"])]

    @app.post("/api/dub/upload")
    async def dub_upload(request: Request, filename: str):
        ext = Path(filename).suffix.lower()
        if ext not in VIDEO_EXT:
            raise HTTPException(400, "MP4, MKV, MOV, WEBM, AVI видео оруулна уу")
        pid = new_id()
        d = base / pid
        d.mkdir()
        size = 0
        try:
            with open(d / f"source{ext}", "wb") as f:
                async for part in request.stream():
                    size += len(part)
                    if size > MAX_VIDEO:
                        raise HTTPException(413, "Видео хэт том (4 GB-аас их)")
                    f.write(part)
            info = subprocess.run([ffmpeg() or "ffmpeg", "-hide_banner", "-i", str(d / f"source{ext}")], capture_output=True, timeout=60).stderr.decode("utf-8", "replace")
            m = re.search(r"Duration: (\d+):(\d\d):(\d\d\.\d+)", info)
            if not m or "Video:" not in info:
                raise HTTPException(400, "Видео файлыг уншиж чадсангүй")
            has_audio = "Audio:" in info
            if has_audio:
                ff(["-i", str(d / f"source{ext}"), "-vn", "-ac", "1", "-ar", "16000", str(d / "source_16k.wav")])
        except Exception as e:
            shutil.rmtree(d, ignore_errors=True)  # only this just-created folder
            raise e if isinstance(e, HTTPException) else HTTPException(400, str(e)[:300])
        return save({"id": pid, "name": Path(filename).stem[:120], "video": f"source{ext}", "has_audio": has_audio,
                     "duration": int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]), "segments": [], "voices": {}, "background": 0.15,
                     "created": now(), "busy": None, "error": None})

    @app.get("/api/dub/{pid}")
    def dub_get(pid: str):
        p = load(pid)
        if p.get("job"):
            g = db.q("SELECT status, progress, error FROM generations WHERE id=?", (p["job"],))
            p["job_state"] = g[0] if g else None
        p["ready"] = (base / pid / "dubbed.mp4").exists() and not p.get("stale", True)
        return p

    @app.put("/api/dub/{pid}")
    def dub_put(pid: str, body: DubPut):
        p = load(pid)
        for i, s in enumerate(body.segments, 1):
            if s.end <= s.start:
                raise HTTPException(400, f"{i}-р хэсэг: төгсгөл нь эхлэлээс хойш байх ёстой")
        p.update(name=body.name, segments=sorted((s.model_dump() for s in body.segments), key=lambda s: s["start"]),
                 voices=body.voices, background=body.background, stale=True)
        return save(p)

    @app.post("/api/dub/{pid}/srt")
    def dub_srt(pid: str, body: SrtIn):
        p, segs = load(pid), parse_srt(body.srt)
        if not segs:
            raise HTTPException(400, "SRT файлаас мөр олдсонгүй")
        if body.as_translation and p["segments"]:
            if len(segs) != len(p["segments"]):
                raise HTTPException(400, f"Мөрийн тоо таарахгүй байна: орчуулга {len(segs)}, эх {len(p['segments'])}")
            for a, b in zip(p["segments"], segs):
                a["text"] = b["text"]
        else:
            p["segments"] = [{"start": s["start"], "end": s["end"], "source": "" if body.as_translation else s["text"],
                              "text": s["text"] if body.as_translation else "", "speaker": "Яригч 1"} for s in segs]
        p["stale"] = True
        return save(p)

    @app.post("/api/dub/{pid}/transcribe")
    def dub_transcribe(pid: str, language: str = ""):
        p, d = load(pid), pdir(pid)
        if not p["has_audio"]:
            raise HTTPException(409, "Видео дуугүй байна. SRT оруулна уу")
        if language and not re.fullmatch(r"[a-z]{2,3}", language):
            raise HTTPException(400, "Буруу хэлний код")

        def run():
            from . import asr_mn_worker
            if language == "mn" and asr_mn_worker.installed():  # the general model makes about four times more mistakes in Mongolian
                with jobs.lane.use("asr"):
                    jobs.hub.unload_all()  # recognition is ten times faster on the GPU; speech loads again when it is needed
                    r = worker("server.asr_mn_worker", {"files": [str(d / "source_16k.wav")], "segments": True})[0]
                q = load(pid)
                q.update(language="mn", stale=True, segments=[{"start": s["start"], "end": s["end"], "source": s["text"], "text": s["text"], "speaker": "Яригч 1"} for s in r])
                return save(q)
            model = load_config()["whisper_model_dir"]
            if not model:
                raise RuntimeError("Whisper model олдсонгүй")
            r = subprocess.run([sys.executable, "-m", "server.transcribe_worker", model, str(d / "source_16k.wav"), language],
                               cwd=str(Path(__file__).resolve().parents[1]), capture_output=True, timeout=6 * 3600)
            if r.returncode:
                raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
            res = json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
            q = load(pid)
            q.update(language=res["language"], stale=True, segments=[
                {"start": s["start"], "end": s["end"], "source": s["text"], "text": s["text"] if res["language"] == "mn" else "", "speaker": "Яригч 1"}
                for s in res["segments"]])
            save(q)
        bg(pid, "transcribe", run)
        return {"ok": True}

    def worker(module: str, job: dict) -> list:
        r = subprocess.run([sys.executable, "-m", module], cwd=str(Path(__file__).resolve().parents[1]), input=json.dumps(job, ensure_ascii=False).encode("utf-8"),
                           capture_output=True, timeout=6 * 3600, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if r.returncode:
            raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
        return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])

    @app.post("/api/dub/{pid}/translate")
    def dub_translate(pid: str, language: str = ""):
        """Draft translation on this computer. Fills only empty lines, so work done by hand is never replaced."""
        p = load(pid)
        src = language or p.get("language") or ""
        model = nllb_dir()
        if not model:
            raise HTTPException(409, "Орчуулгын загвар олдсонгүй")
        if src not in ("en", "ru", "ko", "ja", "zh", "de", "fr", "es", "kk", "tr"):
            raise HTTPException(400, "Эх хэлээ сонгоно уу")
        todo = [i for i, s in enumerate(p["segments"]) if s["source"].strip() and not s["text"].strip()]
        if not todo:
            raise HTTPException(409, "Орчуулах хоосон мөр алга")

        def run():
            out = worker("server.translate_worker", {"model": model, "source": src, "texts": [p["segments"][i]["source"] for i in todo]})
            q = load(pid)
            for i, t in zip(todo, out):
                if i < len(q["segments"]) and not q["segments"][i]["text"].strip():
                    q["segments"][i].update(text=t, draft=True, approved=False)
            q["stale"] = True
            save(q)
        bg(pid, "translate", run)
        return {"ok": True, "lines": len(todo)}

    @app.post("/api/dub/{pid}/speakers")
    def dub_speakers(pid: str):
        p, d = load(pid), pdir(pid)
        if not p["has_audio"] or not p["segments"]:
            raise HTTPException(409, "Эхлээд яриаг бичвэр болгоно уу")

        def run():
            from . import diarize, speaker
            names = diarize.label(d / "source_16k.wav", p["segments"], speaker.embed_many)
            q = load(pid)
            for s, n in zip(q["segments"], names):
                s["speaker"] = n
            q["stale"] = True
            save(q)
        bg(pid, "speakers", run)
        return {"ok": True}

    def warnings(p: dict) -> list[dict]:
        from .translation_check import check
        return [{"segment": i, "problems": w} for i, s in enumerate(p["segments"]) if s["source"].strip() != s["text"].strip() and (w := check(s["source"], s["text"], p.get("language") or "en"))]

    @app.get("/api/dub/{pid}/meaning")
    def dub_meaning(pid: str):
        """Lost numbers, negations, units and names. A help for the reader, not a quality score."""
        p = load(pid)
        rows = [s for s in p["segments"] if s["text"].strip()]
        return {"warnings": warnings(p), "lines": len(rows), "approved": sum(bool(s.get("approved")) for s in rows), "drafts": sum(bool(s.get("draft")) and not s.get("approved") for s in rows)}

    @app.get("/api/dub/{pid}/srt/{kind}")
    def dub_srt(pid: str, kind: str):
        """approved: only when every line was approved. draft: every unapproved line says so."""
        from fastapi.responses import Response

        from .routes_subs import to_srt
        p = load(pid)
        rows = [s for s in p["segments"] if s["text"].strip()]
        if kind not in ("draft", "approved") or not rows:
            raise HTTPException(404, "Орчуулсан мөр алга")
        left = [i + 1 for i, s in enumerate(p["segments"]) if s["text"].strip() and not s.get("approved") or s["source"].strip() and not s["text"].strip()]
        if kind == "approved" and left:
            raise HTTPException(409, f"{len(left)} мөр баталгаажаагүй байна: {', '.join(map(str, left[:12]))}")
        body = to_srt([{"start": s["start"], "end": s["end"], "text": s["text"] if s.get("approved") else "[НООРОГ] " + s["text"]} for s in rows])
        fn = quote(f"{safe_filename(p['name'])}{'' if kind == 'approved' else '_НООРОГ'}.srt")
        return Response(body, media_type="application/x-subrip; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=\"{kind}.srt\"; filename*=UTF-8''{fn}"})

    @app.post("/api/dub/{pid}/generate")
    def dub_generate(pid: str, num_step: int = 32):
        p = load(pid)
        lines = [(i, s) for i, s in enumerate(p["segments"]) if s["text"].strip()]
        if not lines:
            raise HTTPException(400, "Монгол бичвэртэй хэсэг алга")
        try:
            gid = jobs.create_dialogue(lines=[{"speaker": s["speaker"], "text": s["text"], "line": i} for i, s in lines],
                                       speakers={k: {"voice_id": v, "speed": 1.0, "pause_ms": 0} for k, v in p["voices"].items() if v},
                                       settings={"num_step": max(8, min(48, num_step)), "sentence_pause_ms": 120}, name=f"Dub: {p['name']}"[:120], seed=77)
        except ValueError as e:
            raise HTTPException(400, str(e))
        p.update(job=gid, stale=True)
        save(p)
        return {"job": gid}

    @app.post("/api/dub/{pid}/mix")
    def dub_mix(pid: str):
        p, d = load(pid), pdir(pid)
        g = db.q("SELECT status FROM generations WHERE id=?", (p.get("job") or "",))
        if not g or g[0]["status"] != "done":
            raise HTTPException(409, "Эхлээд дуу оруулалтыг дуусгана уу")

        def run():
            import soundfile as sf
            q = load(pid)
            rows = db.q("SELECT line, audio_path, pause_after_ms, gap_ms FROM chunks WHERE generation_id=? ORDER BY idx", (q["job"],))
            by: dict[int, list] = {}
            for r in rows:
                w, _ = sf.read(str(data / r["audio_path"]), dtype="float32")
                by.setdefault(r["line"], []).append((w, revisions.gap(r)))
            track = np.zeros(int((q["duration"] + 0.5) * SR), dtype=np.float32)
            report = []
            segs = q["segments"]
            for i, parts in sorted(by.items()):
                if i >= len(segs):
                    continue
                w = np.concatenate([np.concatenate([x, np.zeros(int(SR * pz / 1000) if k < len(parts) - 1 else 0, np.float32)]) for k, (x, pz) in enumerate(parts)])
                nxt = segs[i + 1]["start"] if i + 1 < len(segs) else q["duration"]
                tempo, over = fit(len(w) / SR, max(nxt, segs[i]["end"]) - segs[i]["start"])
                if tempo > 1:
                    sf.write(str(d / "_seg.wav"), w, SR, subtype="PCM_16")
                    ff(["-i", str(d / "_seg.wav"), "-af", f"atempo={tempo}", "-ar", str(SR), str(d / "_seg2.wav")])
                    w, _ = sf.read(str(d / "_seg2.wav"), dtype="float32")
                a = int(segs[i]["start"] * SR)
                b = min(len(track), a + len(w))
                if b > a:
                    track[a:b] += w[: b - a]
                report.append({"segment": i, "tempo": tempo, "overflow_s": over})
            track /= max(1.0, float(np.abs(track).max()) / 0.95)
            sf.write(str(d / "dub_track.wav"), track, SR, subtype="PCM_16")
            src = str(d / q["video"])
            if q["has_audio"] and q["background"] > 0:
                fc = f"[0:a]volume={q['background']}[bg];[bg][1:a]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
                amap = ["-filter_complex", fc, "-map", "0:v:0", "-map", "[a]"]
            else:
                amap = ["-map", "0:v:0", "-map", "1:a:0"]
            common = ["-i", src, "-i", str(d / "dub_track.wav"), *amap, "-c:a", "aac", "-b:a", "192k", "-t", f"{q['duration']:.3f}"]
            try:
                ff([*common, "-c:v", "copy", str(d / "dubbed.tmp.mp4")])
            except RuntimeError:  # codec that mp4 cannot hold (e.g. VP9 profile / AVI): re-encode
                ff([*common, "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", str(d / "dubbed.tmp.mp4")])
            (d / "dubbed.tmp.mp4").replace(d / "dubbed.mp4")
            for t in ("_seg.wav", "_seg2.wav"):
                (d / t).unlink(missing_ok=True)
            q = load(pid)
            q.update(fit=report, stale=False)
            save(q)
        bg(pid, "mix", run)
        return {"ok": True}

    @app.get("/api/dub/{pid}/file/{which}")
    def dub_file(pid: str, which: str):
        p, d = load(pid), pdir(pid)
        f = {"source": d / p["video"], "video": d / "dubbed.mp4", "track": d / "dub_track.wav"}.get(which)
        if not f or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, headers=None if which == "source" else
                            {"Content-Disposition": f"inline; filename*=UTF-8''{quote(safe_filename(p['name']) + '_mn' + f.suffix)}"})

    @app.delete("/api/dub/{pid}")
    def dub_delete(pid: str):
        d = pdir(pid)
        if load(pid).get("busy"):
            raise HTTPException(409, "Ажил явагдаж байна")
        shutil.rmtree(d)
        return {"ok": True}
