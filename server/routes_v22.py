"""V2.2 endpoints: preferences, emotional references of a voice, free-text voice design, multitrack mixdown, commercial rights."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from . import describe
from .db import now

SR = 24000
AUDIO_EXT = (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".webm")


class Prefs(BaseModel):
    export_dir: str = Field("", max_length=400)       # finished audio is also copied here
    rights_ack: float | None = None                   # the user confirmed the open licence question of review_required voices


class PrefsIn(BaseModel):
    export_dir: str | None = Field(None, max_length=400)
    acknowledge_rights: bool | None = None


class Track(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{12}$")
    start: float = Field(0, ge=0, le=36000)
    gain_db: float = Field(0, ge=-40, le=12)
    fade_in: float = Field(0, ge=0, le=20)
    fade_out: float = Field(0, ge=0, le=20)
    lane: int = Field(0, ge=0, le=20)


class Mix(BaseModel):
    tracks: list[Track] = Field(min_length=1, max_length=200)
    name: str = Field("Олон замын холимог", max_length=120)


def mixdown(clips: list[tuple[np.ndarray, dict]], sr: int = SR) -> np.ndarray:
    n = max(int(t["start"] * sr) + len(w) for w, t in clips)
    out = np.zeros(n, np.float32)
    for w, t in clips:
        w = w.astype(np.float32) * 10 ** (t["gain_db"] / 20)
        a, b = min(int(t["fade_in"] * sr), len(w)), min(int(t["fade_out"] * sr), len(w))
        if a:
            w[:a] *= np.linspace(0, 1, a, dtype=np.float32)
        if b:
            w[-b:] *= np.linspace(1, 0, b, dtype=np.float32)
        s = int(t["start"] * sr)
        out[s:s + len(w)] += w
    peak = float(np.abs(out).max())
    return out * (0.95 / peak) if peak > 0.95 else out


def register(app: FastAPI, db, data: Path, hub, jobs, inside, ffmpeg, safe_filename, new_generation, new_id, root: Path):
    path = data / "prefs.json"

    def load() -> Prefs:
        try:
            return Prefs(**json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return Prefs()

    # ---------------------------------------------------------------- preferences
    @app.get("/api/prefs")
    def prefs_get():
        return load().model_dump()

    @app.put("/api/prefs")
    def prefs_put(b: PrefsIn):
        p = load()
        if b.export_dir is not None:
            d = b.export_dir.strip().strip('"')
            if d:
                q = Path(d)
                if not q.is_absolute():
                    raise HTTPException(400, "Фолдерын бүтэн замыг бичнэ үү, жишээ нь D:\\Audio")
                if q.resolve().is_relative_to(root.resolve()):
                    raise HTTPException(400, "Программын фолдер дотор биш өөр газар сонгоно уу")
                try:
                    q.mkdir(exist_ok=True)  # one new level only: a typo must not create a tree
                    with tempfile.TemporaryFile(dir=q):
                        pass
                except OSError:
                    raise HTTPException(400, "Энэ фолдерт бичих боломжгүй байна")
                d = str(q)
            p.export_dir = d
        if b.acknowledge_rights is not None:
            p.rights_ack = time.time() if b.acknowledge_rights else None
        path.write_text(p.model_dump_json(), encoding="utf-8")
        return p.model_dump()

    def on_done(gid: str, wav: Path) -> None:
        d = load().export_dir
        if not d:
            return
        g = db.q("SELECT name FROM generations WHERE id=?", (gid,))
        base = safe_filename((g[0]["name"] if g else "") or gid)
        dest, k = Path(d) / f"{base}.wav", 2
        while dest.exists():  # never overwrite
            dest, k = Path(d) / f"{base} ({k}).wav", k + 1
        try:
            shutil.copy(wav, dest)
        except OSError as e:
            jobs._note(f"Нэмэлт фолдерт хуулж чадсангүй: {e.strerror}. Аудио студид хадгалагдсан.")
    jobs.on_done = on_done

    def pitch(y: np.ndarray, semitones: float) -> np.ndarray:
        exe = ffmpeg()
        if not exe or not semitones:
            return y
        r = subprocess.run([exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-af",
                            f"rubberband=pitch={2 ** (semitones / 12):.6f}:formant=preserved", "-f", "f32le", "-ar", str(SR), "-ac", "1", "pipe:1"], input=y.astype("<f4").tobytes(), capture_output=True, timeout=1800)
        if r.returncode or not r.stdout:
            raise RuntimeError("Дууны өндөр өөрчлөхөд алдаа гарлаа")
        out = np.frombuffer(r.stdout, "<f4").copy()
        return out[: len(y)] if len(out) >= len(y) else np.pad(out, (0, len(y) - len(out)))  # keeps subtitle times valid
    jobs.pitch = pitch

    # ---------------------------------------------------------------- commercial rights
    def may_sell(v: dict) -> bool:
        """cleared: licence of voice, data and weights is documented. review_required: allowed only after the user confirmed the open point."""
        r = v.get("rights") or "non_commercial"
        return r == "cleared" or (r == "review_required" and load().rights_ack is not None)

    @app.get("/api/rights")
    def rights():
        n = {r["rights"] or "non_commercial": r["n"] for r in db.q("SELECT rights, COUNT(*) n FROM voices WHERE verification!='quarantined' AND kind!='design_preset' GROUP BY rights")}
        return {"counts": {k: n.get(k, 0) for k in ("cleared", "review_required", "non_commercial")}, "acknowledged_at": load().rights_ack,
                "open_point": "Монгол VITS-ийн зохиогч ямар бичлэгээр сургаснаа албан ёсоор зарлаагүй. Загварын бүртгэл дэх скриптэд Common Voice (CC0) гэж бичсэн ч энэ нь дангаараа бүрэн нотолгоо биш."}

    @app.get("/api/tags/{tag}/sample")
    def tag_sample(tag: str):
        """A sound effect exactly as it will be mixed in. Other tags depend on the voice, so the interface renders them with the chosen one."""
        import io

        import soundfile as sf
        from fastapi.responses import Response

        from . import sfx
        if tag not in sfx.EFFECTS:
            raise HTTPException(404)
        b = io.BytesIO()
        sf.write(b, sfx.render(tag), SR, format="WAV", subtype="PCM_16")
        return Response(b.getvalue(), media_type="audio/wav")

    # ---------------------------------------------------------------- emotional references
    def owned(vid: str) -> dict:
        v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
        if not v:
            raise HTTPException(404)
        if v[0]["kind"] not in ("cloned", "trained"):
            raise HTTPException(400, "Зөвхөн өөрийн нэмсэн хоолойд өнгө аясын жишээ нэмнэ")
        return v[0]

    @app.post("/api/voices/{vid}/emotions")
    async def emotion_add(vid: str, tag: str, ref_text: str, file: UploadFile = File(...)):
        from mn_layer.tags import CATALOG
        owned(vid)
        tag = tag.strip().lower()
        if tag not in CATALOG or CATALOG[tag]["omnivoice"] != "reference":
            raise HTTPException(400, "Жагсаалтаас өнгө аясаа сонгоно уу")
        if not ref_text.strip():
            raise HTTPException(400, "Бичлэгт хэлсэн үгээ бичнэ үү")
        ext = Path(file.filename or "").suffix.lower()
        raw = await file.read(25 * 2**20 + 1)
        if ext not in AUDIO_EXT or len(raw) > 25 * 2**20:
            raise HTTPException(400, "25 MB хүртэл WAV, MP3, FLAC, M4A файл оруулна уу")
        vdir = data / "voices" / vid
        name = re.sub(r"\W+", "_", tag)
        src, dst = vdir / f"emo_{name}_src{ext}", vdir / f"emo_{name}.wav"
        src.write_bytes(raw)
        r = subprocess.run([ffmpeg(), "-nostdin", "-y", "-i", str(src), "-ac", "1", "-ar", str(SR), "-t", "15", str(dst)], capture_output=True, timeout=120)
        src.unlink(missing_ok=True)
        if r.returncode:
            raise HTTPException(400, "Аудиог уншиж чадсангүй")
        from .audio_check import inspect
        rep = inspect(dst)
        if rep["duration_s"] < 2:
            dst.unlink()
            raise HTTPException(400, "2 секундээс урт бичлэг хэрэгтэй")
        db.x("INSERT OR REPLACE INTO voice_refs VALUES (?,?,?,?,?)", (vid, tag, f"voices/{vid}/{dst.name}", ref_text.strip(), now()))
        return {"tag": tag, "inspection": rep}

    @app.delete("/api/voices/{vid}/emotions/{tag}")
    def emotion_delete(vid: str, tag: str):
        owned(vid)
        r = db.q("SELECT ref_audio FROM voice_refs WHERE voice_id=? AND tag=?", (vid, tag))
        if not r:
            raise HTTPException(404)
        inside(data, r[0]["ref_audio"]).unlink(missing_ok=True)
        db.x("DELETE FROM voice_refs WHERE voice_id=? AND tag=?", (vid, tag))
        return {"ok": True}

    # ---------------------------------------------------------------- free-text design, multitrack
    class Description(BaseModel):
        text: str = Field(min_length=2, max_length=500)

    @app.post("/api/voices/describe")
    def voice_describe(b: Description):
        return describe.understand(b.text)

    @app.post("/api/mixdown")
    def mix(b: Mix):
        import soundfile as sf
        rows, clips = [], []
        for t in b.tracks:
            g = db.q("SELECT * FROM generations WHERE id=?", (t.id,))
            if not g or not g[0]["output_path"]:
                raise HTTPException(404, "Аудио олдсонгүй")
            w, sr = sf.read(str(inside(data, g[0]["output_path"])), dtype="float32")
            clips.append((w if w.ndim == 1 else w.mean(1), t.model_dump()))
            rows.append(g[0])
        rel = f"outputs/{new_id()}.wav"
        sf.write(str(data / rel), mixdown(clips), SR, subtype="PCM_16")
        return new_generation(rows, rel, b.name, {"mix": b.model_dump()})
    return may_sell
