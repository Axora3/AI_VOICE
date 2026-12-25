"""Project bundles: export / import / duplicate, per-project defaults, missing-audio report, open folder.

Import always creates a NEW project with new ids; it can never overwrite existing data.
"""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from .db import dumps, new_id, now

GEN = ("name", "voice_id", "engine", "original_text", "normalized_text", "settings", "status", "progress", "duration_s",
       "file_size", "gen_seconds", "license", "seed", "favorite", "created")
CH = ("idx", "text", "synth_text", "pause_after_ms", "gap_ms", "speed", "instruct", "status", "duration_s", "voice_id", "speaker", "gain_db", "take", "line", "emotion", "shown", "locked")
MAX_IMPORT = 4 * 1024**3
SET_KEYS = {"voice_id", "speed", "num_step", "guidance_scale", "pace_cps", "sentence_pause_ms", "paragraph_pause_ms", "volume_db", "format", "preset", "language", "temperature", "pitch", "lufs", "verify", "retakes", "quality", "master"}


class Defaults(BaseModel):
    settings: dict = Field(default_factory=dict)


def register(app: FastAPI, db, data: Path, inside, safe_filename) -> None:
    def project(pid: str) -> dict:
        p = db.q("SELECT * FROM projects WHERE id=?", (pid,)) if re.fullmatch(r"[a-f0-9]{12}", pid) else None
        if not p:
            raise HTTPException(404, "Төсөл олдсонгүй")
        return p[0]

    def write_bundle(pid: str, out) -> int:
        p = project(pid)
        gens = db.q("SELECT * FROM generations WHERE project_id=? AND status IN ('done','failed','cancelled','paused') ORDER BY created", (pid,))
        meta = {"format": "mvs-project", "version": 1, "project": {k: p[k] for k in ("name", "description", "settings", "created")}, "generations": []}
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for i, g in enumerate(gens):
                e = {k: g[k] for k in GEN} | {"chunks": [{k: c[k] for k in CH} for c in db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (g["id"],))]}
                src = inside(data, g["output_path"]) if g["output_path"] else None
                if src and src.exists():
                    e["audio"] = f"audio/{i:04d}.wav"
                    z.write(src, e["audio"])
                meta["generations"].append(e)
            d = data / "projects" / pid / "dictionary.json"
            if d.exists():
                z.write(d, "dictionary.json")
            z.writestr("project.json", json.dumps(meta, ensure_ascii=False, indent=1))
        return len(gens)

    def read_bundle(f, suffix: str = "") -> dict:
        try:
            z = zipfile.ZipFile(f)
            meta = json.loads(z.read("project.json"))
            assert meta["format"] == "mvs-project" and meta["version"] == 1
            names = set(z.namelist())
        except Exception:
            raise HTTPException(400, "Энэ нь Mongol Voice Studio-ийн төслийн багц биш байна")
        if sum(i.file_size for i in z.infolist()) > MAX_IMPORT:
            raise HTTPException(413, "Багц хэт том байна")
        pid = new_id()
        (data / "projects" / pid).mkdir(parents=True)
        if "dictionary.json" in names:
            from mn_layer.dictionary import PronunciationDictionary
            pd = PronunciationDictionary(data / "projects" / pid / "dictionary.json")
            pd.load_json(z.read("dictionary.json").decode("utf-8"))
            pd.save()
        missing = 0
        for g in meta["generations"]:
            gid, rel = new_id(), None
            if g.get("audio") in names and re.fullmatch(r"audio/\d{4}\.wav", g["audio"]):
                rel = f"outputs/{gid}.wav"
                raw = z.read(g["audio"])
                if raw[:4] != b"RIFF":
                    raise HTTPException(400, "Багц доторх аудио гэмтсэн байна")
                (data / rel).write_bytes(raw)
            elif g.get("status") == "done":
                missing += 1
            row = {k: g.get(k) for k in GEN} | {"id": gid, "project_id": pid, "output_path": rel, "updated": now()}
            row["status"] = "done" if rel else "paused"  # without audio it stays re-renderable from its text
            db.insert("generations", row)
            for c in g.get("chunks", []):
                db.insert("chunks", {k: c.get(k) for k in CH} | {"generation_id": gid, "status": "pending", "audio_path": None})
        p = meta["project"]
        db.insert("projects", {"id": pid, "name": (str(p["name"])[:110] + suffix), "description": str(p.get("description") or "")[:1000], "archived": 0,
                               "settings": p.get("settings") or "{}", "created": now(), "updated": now()})
        return {"id": pid, "name": p["name"] + suffix, "generations": len(meta["generations"]), "missing_audio": missing}

    @app.get("/api/projects/{pid}/bundle")
    def bundle(pid: str):
        p = project(pid)
        f = tempfile.NamedTemporaryFile(suffix=".zip", delete=False, dir=data / "cache")
        with f:
            write_bundle(pid, f)
        fn = quote(safe_filename(p["name"]) + ".mvsproject.zip")
        return FileResponse(f.name, media_type="application/zip", background=BackgroundTask(os.unlink, f.name),
                            headers={"Content-Disposition": f"attachment; filename=\"{pid}.zip\"; filename*=UTF-8''{fn}"})

    @app.post("/api/projects/import")
    async def bundle_import(request: Request):
        size = 0
        with tempfile.TemporaryFile(dir=data / "cache") as f:
            async for part in request.stream():
                size += len(part)
                if size > MAX_IMPORT:
                    raise HTTPException(413, "Багц хэт том байна")
                f.write(part)
            f.seek(0)
            return read_bundle(f)

    @app.post("/api/projects/{pid}/duplicate")
    def duplicate(pid: str):
        buf = io.BytesIO()
        write_bundle(pid, buf)
        buf.seek(0)
        return read_bundle(buf, " (хуулбар)")

    @app.put("/api/projects/{pid}/defaults")
    def defaults(pid: str, body: Defaults):
        project(pid)
        s = {k: v for k, v in body.settings.items() if k in SET_KEYS and isinstance(v, (str, int, float))}
        if s.get("voice_id") and not db.q("SELECT 1 FROM voices WHERE id=?", (s["voice_id"],)):
            raise HTTPException(400, "Хоолой олдсонгүй")
        db.update("projects", {"id": pid}, {"settings": dumps(s), "updated": now()})
        return {"settings": s}

    @app.get("/api/projects/{pid}/check")
    def check(pid: str):
        project(pid)
        g = db.q("SELECT id, name, output_path FROM generations WHERE project_id=? AND status='done'", (pid,))
        return {"audio": len(g), "missing": [{"id": x["id"], "name": x["name"]} for x in g if not x["output_path"] or not inside(data, x["output_path"]).exists()]}

    @app.post("/api/open-folder")
    def open_folder(which: str = "outputs"):
        if which not in ("outputs", "exports", "voices"):
            raise HTTPException(400)
        os.startfile(str((data / which).resolve()))  # fixed folder list, local Explorer window only
        return {"ok": True}
