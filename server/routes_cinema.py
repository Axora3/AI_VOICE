"""HTTP side of the film dubbing. The work itself is in cinema_script.py (reading), cinema.py (speaking) and cinema_export.py (giving it back)."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from xml.etree import ElementTree as ET

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import cinema_export, cinema_script
from .cinema import SETTINGS, SR, Cinema, letters, load
from .cinema_script import UNKNOWN, name_key
from .db import new_id, now

MAX_SCRIPT, MAX_AUDIO, MAX_VIDEO, MAX_ZIP = 12 << 20, 300 << 20, 8 << 30, 8 << 30
VIDEO = {".mp4", ".mkv", ".mov", ".webm"}
SOUND = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}


class NewPart(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_SCRIPT)
    kind: str = Field("", pattern="^(json)?$")
    filename: str = Field("", max_length=260)
    series_id: str | None = Field(None, pattern="^[a-f0-9]{12}$")
    series: str = Field("", max_length=120)
    name: str = Field("", max_length=120)
    again: bool = False


class PartEdit(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    duration_ms: int | None = Field(None, ge=0, le=24 * 3600 * 1000)
    settings: dict | None = None


class Change(BaseModel):
    label: str = Field("Засвар", max_length=120)
    lines: dict[str, dict] = Field(max_length=5000)


class Char(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    aliases: list[str] | None = Field(None, max_length=30)
    gender: Literal["", "эрэгтэй", "эмэгтэй"] | None = None
    age: Literal["", "Хүүхэд", "Залуу", "Дунд нас", "Ахмад"] | None = None
    trait: str | None = Field(None, max_length=300)
    voice_id: str | None = Field(None, max_length=60)
    speed: float | None = Field(None, ge=.7, le=1.3)
    volume_db: float | None = Field(None, ge=-12, le=12)
    tone: str | None = Field(None, max_length=40)
    emotion_scale: float | None = Field(None, ge=0, le=1.5)
    pron: dict[str, str] | None = Field(None, max_length=200)
    locked: bool | None = None
    approved: bool | None = None


class Run(BaseModel):
    what: Literal["all", "missing", "failed", "changed", "char", "scene", "lines"] = "all"
    ids: list[str] = Field([], max_length=5000)


class Mix(BaseModel):
    original: float = Field(0.2, ge=0, le=1.5)
    dialogue: float = Field(1.0, ge=0, le=2)
    background_only: bool = False
    subtitles: bool = False


def docx_text(raw: bytes) -> str:
    """Rows as they stand in Word: a paragraph is a row, an empty paragraph an empty row, a line break inside one too."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.getinfo("word/document.xml").file_size > 60 << 20:
                raise HTTPException(413, "DOCX хэт том")
            root = ET.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise HTTPException(400, "DOCX файл уншигдсангүй")
    w, rows = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}", []
    for p in root.iter(f"{w}p"):
        rows.append("".join((t.text or "") if t.tag == f"{w}t" else "\n" if t.tag in (f"{w}br", f"{w}cr") else " " if t.tag == f"{w}tab" else "" for t in p.iter()))
    return "\n".join(rows)


def register(app: FastAPI, db, jobs, data: Path, ffmpeg, safe_filename, monitor=None, may_sell=lambda v: False) -> Cinema:
    cin = app.state.cinema = Cinema(db, jobs, data, ffmpeg)
    tasks: dict[str, dict] = {}   # exports of this run of the server; a finished file is found on the disk

    def part(eid: str) -> dict:
        e = cin.ep(eid) if re.fullmatch(r"[a-f0-9]{12}", eid) else None
        if not e:
            raise HTTPException(404, "Хэсэг олдсонгүй")
        return e

    def row(eid: str, lid: str) -> dict:
        x = cin.line(lid)
        if not x or x["ep_id"] != eid:
            raise HTTPException(404, "Мөр олдсонгүй")
        return x

    def person(cid: str) -> dict:
        c = cin.char(cid)
        if not c:
            raise HTTPException(404, "Дүр олдсонгүй")
        return c

    def idle(e: dict) -> None:
        if e["run"] and e["run"]["state"] in ("running", "paused"):
            raise HTTPException(409, "Үүсгэлт явагдаж байна. Дууссаны дараа эсвэл зогсоогоод оролдоно уу")

    def ok(fn, *a):
        try:
            return fn(*a)
        except ValueError as x:
            raise HTTPException(409, str(x))

    async def body(req: Request, to: Path, most: int) -> int:
        """Straight to the disk: a film is not held in memory."""
        n, tmp = 0, to.with_suffix(to.suffix + ".part")
        try:
            with open(tmp, "wb") as f:
                async for b in req.stream():
                    n += len(b)
                    if n > most:
                        raise HTTPException(413, "Файл хэт том")
                    f.write(b)
            if not n:
                raise HTTPException(400, "Файл хоосон байна")
            tmp.replace(to)
        finally:
            tmp.unlink(missing_ok=True)
        return n

    def probe(f: Path) -> dict:
        exe = ffmpeg()
        p = exe and Path(exe).with_name("ffprobe" + Path(exe).suffix)
        if p and p.exists():
            r = subprocess.run([str(p), "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height", "-of", "json", str(f)], capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            d = json.loads(r.stdout or b"{}")
            return {"duration": float((d.get("format") or {}).get("duration") or 0), "streams": d.get("streams") or []}
        if not exe:
            raise HTTPException(503, "FFmpeg олдсонгүй")
        t = subprocess.run([exe, "-hide_banner", "-i", str(f)], capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stderr.decode("utf-8", "replace")
        m = re.search(r"Duration: (\d+):(\d\d):(\d\d\.\d+)", t)
        return {"duration": int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0, "streams": [{"codec_type": k.lower()} for k in re.findall(r"Stream #\S+.*?: (Video|Audio)", t)]}

    # ---------------------------------------------------------------- script in
    @app.get("/api/cinema")
    def cinema_all():
        out = []
        for s in db.q("SELECT * FROM cinema_series ORDER BY updated DESC"):
            eps = db.q("SELECT id, name, duration_ms, updated, run, (SELECT COUNT(*) FROM cinema_lines l WHERE l.ep_id=e.id AND l.dup_of IS NULL) lines, (SELECT COUNT(*) FROM cinema_lines l WHERE l.ep_id=e.id AND l.dup_of IS NULL AND l.cur>=0) made FROM cinema_eps e WHERE series_id=? ORDER BY name", (s["id"],))
            out.append({"id": s["id"], "name": s["name"], "characters": db.q("SELECT COUNT(*) n FROM cinema_chars WHERE series_id=?", (s["id"],))[0]["n"], "parts": [{**{k: v for k, v in e.items() if k != "run"}, "state": (json.loads(e["run"] or "null") or {}).get("state")} for e in eps]})
        return out

    @app.post("/api/cinema/read")
    async def cinema_read(req: Request, filename: str = ""):
        """A file as text, and what is in it. Nothing is stored yet."""
        raw = await req.body()
        if len(raw) > MAX_SCRIPT:
            raise HTTPException(413, "Скрипт 12 MB-аас том байна")
        ext, note = Path(filename).suffix.lower(), ""
        if ext == ".docx":
            text = docx_text(raw)
        elif ext in (".txt", ".srt", ".vtt", ".json", ".md", ""):
            try:
                text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
            except UnicodeDecodeError:
                text, note = raw.decode("cp1251", "replace"), "UTF-8 биш файл. Windows-1251 гэж уншлаа, ө, ү үсгээ шалгана уу"
        else:
            raise HTTPException(400, "TXT, DOCX, SRT, VTT, JSON файл дэмжинэ")
        return look(text, "json" if ext == ".json" else "") | {"text": text, "note": note}

    def look(text: str, kind: str = "") -> dict:
        try:
            r = cinema_script.parse(text, kind)
        except (ValueError, KeyError, TypeError) as x:
            raise HTTPException(400, str(x) if isinstance(x, ValueError) and not isinstance(x, json.JSONDecodeError) else "JSON бүтэц буруу байна")
        L = [x for x in r["lines"] if x["dup"] is None]
        ppl: dict = {}
        for x in L:
            p = ppl.setdefault(x["name"], {"name": x["shown_name"], "lines": 0, "ms": 0})
            p["lines"] += 1
            p["ms"] += max(0, (x["end"] or 0) - (x["start"] or 0)) if x["start"] is not None and x["end"] is not None else 0
        return {"kind": kind, "lines": len(L), "duplicates": r["duplicates"], "characters": list(ppl.values()), "left": r["left"], "scenes": r["scenes"], "episode": r["episode"], "end_ms": max([x["end"] or x["start"] or 0 for x in L] or [0]), "speech_ms": sum(p["ms"] for p in ppl.values()),
                "songs": sum(x["tags"]["singing"] for x in L), "monologues": sum(x["tags"]["monologue"] for x in L), "sounds": sum(len(x["cues"]) for x in L), "unknown": sum(x["uncertain"] for x in L), "timed": any(x["start"] is not None for x in L)}

    @app.post("/api/cinema/look")
    def cinema_look(b: NewPart):
        return look(b.text, b.kind)

    @app.post("/api/cinema/import")
    def cinema_import(b: NewPart):
        import hashlib
        r = look(b.text, b.kind)
        sha = hashlib.sha256(cinema_script.clean(b.text).strip().encode()).hexdigest()
        if not b.again and (old := db.q("SELECT e.id, e.name, s.name series FROM cinema_eps e JOIN cinema_series s ON s.id=e.series_id WHERE e.source_sha=?", (sha,))):
            raise HTTPException(409, f"Энэ скрипт аль хэдийн орсон: {old[0]['series']}, {old[0]['name']}")
        if b.series_id and not db.q("SELECT 1 FROM cinema_series WHERE id=?", (b.series_id,)):
            raise HTTPException(404, "Цуврал олдсонгүй")
        eid = cin.add(cinema_script.parse(b.text, b.kind), source=b.text, source_name=Path(b.filename).name, series_id=b.series_id, series=b.series, name=b.name)
        return {"id": eid, "lines": r["lines"], "duplicates": r["duplicates"]}

    # ---------------------------------------------------------------- one part
    def people(e: dict, L: list[dict]) -> list[dict]:
        out = []
        for c in cin.chars(e["series_id"]):
            mine = [x for x in L if x["char_id"] == c["id"] and not x["dup_of"]]
            v = cin.voice(c["voice_id"])
            t = [x["status"] for x in mine if not cin.silent(x)]
            out.append(c | {"here": bool(mine), "lines": len(mine), "ms": sum(x["end_ms"] - x["start_ms"] for x in mine if x["start_ms"] is not None and x["end_ms"] and x["end_ms"] > x["start_ms"]), "made": sum(x["cur"] >= 0 for x in mine), "review": t.count("review"), "failed": t.count("failed"),
                            "voice_name": v and v["name_mn"], "voice_ok": bool(v), "sellable": bool(v and may_sell(v)), "unknown": name_key(c["name"]) == UNKNOWN})
        return out

    @app.get("/api/cinema/{eid}")
    def cinema_part(eid: str):
        e = part(eid)
        L, chk = cin.lines(eid), cin.check(eid)
        s = db.q("SELECT id, name FROM cinema_series WHERE id=?", (e["series_id"],))[0]
        for x in L:
            x |= chk["lines"][x["id"]] | {"silent": cin.silent(x)}
            x["takes"] = [{k: t.get(k) for k in ("kind", "voice_id", "speed", "text", "at", "flags", "name", "heard")} for t in x["takes"]]
        return {**{k: e[k] for k in ("id", "name", "source_name", "notes", "duration_ms", "settings", "video", "run")}, "series": s, "characters": people(e, L), "lines": L, "count": chk["count"], "stops": chk["stops"], "steps": cin.steps(eid), "total_ms": cinema_export.total(e, L, {}), "export": export_state(eid)}

    @app.get("/api/cinema/{eid}/progress")
    def cinema_progress(eid: str):
        e = part(eid)
        n = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM cinema_lines WHERE ep_id=? AND dup_of IS NULL GROUP BY status", (eid,))}
        r, g = e["run"], monitor.last if monitor else None
        out = {"run": None, "states": n, "gpu": g and {"temp_c": g["temp_c"], "vram_mb": g["vram_used_mb"], "vram_total_mb": g["vram_total_mb"]}, "waiting": jobs.lane.state().get("owner_text") if r and r["state"] == "running" else ""}
        if r:
            x = cin.line(r["line"]) if r["line"] else None
            left = len(r["todo"])
            each = r["spent"] / r["done"] if r["done"] else None
            out["run"] = {k: r[k] for k in ("state", "what", "all", "done", "failed", "review")} | {"left": left, "percent": round(100 * r["done"] / max(1, r["all"])), "elapsed_s": round(r["spent"]), "left_s": round(each * left) if each else None, "line": x and {"id": x["id"], "text": x["text"][:160], "character": cin.char(x["char_id"])["name"]}}
        return out

    @app.put("/api/cinema/{eid}")
    def cinema_put(eid: str, b: PartEdit):
        e, k = part(eid), {}
        if b.name:
            k["name"] = b.name.strip()
        if b.duration_ms is not None:
            k["duration_ms"] = b.duration_ms
        if b.settings is not None:
            s, lim = {}, {"cast": ("auto", "manual"), "quality": ("off", "critical", "smart", "max"), "retakes": (0, 5), "refit": (0, 2), "max_tempo": (1.0, 1.25), "slack_ms": (0, 1000), "num_step": (8, 48), "fx": (False, True), "lufs": (-30.0, -14.0)}
            for a, v in b.settings.items():
                if a not in SETTINGS or type(v) not in (type(SETTINGS[a]), int if isinstance(SETTINGS[a], float) else type(SETTINGS[a])) or (v not in lim[a] if isinstance(v, (str, bool)) else not lim[a][0] <= v <= lim[a][1]):
                    raise HTTPException(400, f"Тохиргооны утга буруу: {a[:40]}")
                s[a] = v
            idle(e)
            k["settings"] = e["settings"] | s
        cin.save_ep(eid, **k)
        if b.settings is not None and {"max_tempo", "slack_ms", "fx", "lufs"} & set(b.settings):
            for x in cin.lines(eid):
                if x["cur"] >= 0:
                    cin.judge(x["id"])
        return cinema_part(eid)

    @app.delete("/api/cinema/{eid}")
    def cinema_delete(eid: str):
        """Only this part: its lines and placed clips. The readings stay in the studio's files, the characters in their series."""
        idle(part(eid))
        for t in ("cinema_lines", "cinema_undo", "cinema_heads"):
            db.x(f"DELETE FROM {t} WHERE ep_id=?", (eid,))
        db.x("DELETE FROM cinema_eps WHERE id=?", (eid,))
        shutil.rmtree(cin.base / eid, ignore_errors=True)
        return {"ok": True}

    # ---------------------------------------------------------------- lines
    @app.put("/api/cinema/{eid}/lines")
    def cinema_lines(eid: str, b: Change):
        part(eid)
        for k in b.lines.values():
            for a, v in k.items():
                good = {"start_ms": lambda: v is None or type(v) is int and 0 <= v < 1 << 40, "end_ms": lambda: v is None or type(v) is int and 0 <= v < 1 << 40, "text": lambda: isinstance(v, str) and len(v) <= 4000, "char_id": lambda: isinstance(v, str) and (c := cin.char(v)) and c["series_id"] == part(eid)["series_id"], "tags": lambda: isinstance(v, dict) and len(json.dumps(v)) < 4000,
                        "volume_db": lambda: type(v) in (int, float) and -24 <= v <= 12, "trim_in": lambda: type(v) is int and 0 <= v < 600000, "trim_out": lambda: type(v) is int and 0 <= v < 600000, "locked": lambda: v in (0, 1), "approved": lambda: v in (-1, 0, 1), "cur": lambda: type(v) is int and v >= -1}.get(a)
                if not good or not good():
                    raise HTTPException(400, f"Утга буруу: {a[:40]}")
                if type(v) is bool:
                    k[a] = int(v)
        for lid, k in b.lines.items():
            x = row(eid, lid)
            if "cur" in k and k["cur"] >= len(x["takes"]):
                raise HTTPException(400, "Ийм уншлага алга")
            if "text" in k:
                k["text"] = cinema_script.clean(k["text"]).strip()
            if "char_id" in k and k["char_id"] != x["char_id"]:   # the user has said who it is
                db.x("UPDATE cinema_lines SET uncertain=0 WHERE id=?", (lid,))
            if k.get("approved") == 1:
                db.x("UPDATE cinema_lines SET uncertain=0 WHERE id=?", (lid,))
        n = ok(cin.change, eid, b.label, b.lines)
        return {"changed": n, "steps": cin.steps(eid)}

    @app.post("/api/cinema/{eid}/{way}")
    def cinema_way(eid: str, way: Literal["undo", "redo", "pause", "resume", "cancel"]):
        part(eid)
        if way in ("undo", "redo"):
            t = cin.undo(eid, -1 if way == "undo" else 1)
            if t is None:
                raise HTTPException(409, "Буцаах алхам алга" if way == "undo" else "Дахин хийх алхам алга")
            return {"label": t, "steps": cin.steps(eid)}
        return {"state": ok(cin.steer, eid, way)["state"]}

    @app.get("/api/cinema/{eid}/lines/{lid}/shorter")
    def cinema_shorter(eid: str, lid: str):
        row(eid, lid)
        return cin.shorter(lid) or {"text": None}

    def clip_of(eid: str, lid: str, take: int | None):
        e, x = part(eid), row(eid, lid)
        r = cin.clip(x, cin.char(x["char_id"]), e["settings"], take)
        if not r:
            raise HTTPException(404, "Энэ мөрийн аудио алга")
        return r

    @app.get("/api/cinema/{eid}/lines/{lid}/clip.wav")
    def cinema_clip(eid: str, lid: str, take: int | None = None):
        return FileResponse(clip_of(eid, lid, take)[0], media_type="audio/wav", headers={"Cache-Control": "no-cache"})

    @app.get("/api/cinema/{eid}/lines/{lid}/peaks")
    def cinema_peaks(eid: str, lid: str):
        """100 values a second for the wave on the timeline, kept beside the clip."""
        f = clip_of(eid, lid, None)[0]
        j = f.with_suffix(".peaks")
        if not j.exists():
            w, n = np.abs(load(f)), SR // 100
            k = -(-len(w) // n)
            j.write_text(json.dumps((np.pad(w, (0, k * n - len(w))).reshape(k, n).max(1) * 100).round().astype(int).tolist()), encoding="utf-8")
        return json.loads(j.read_text(encoding="utf-8"))

    @app.post("/api/cinema/{eid}/lines/{lid}/audio")
    async def cinema_audio(eid: str, lid: str, req: Request, filename: str = "audio.wav", mine: bool = False):
        """A song, a breath or any other sound the user has the rights to."""
        row(eid, lid)
        if not mine:
            raise HTTPException(400, "Энэ аудиог ашиглах эрхтэйгээ баталгаажуулна уу")
        ext = Path(filename).suffix.lower()
        if ext not in SOUND:
            raise HTTPException(400, "WAV, MP3, FLAC, M4A, OGG")
        d = cin.base / eid / "imported"
        d.mkdir(parents=True, exist_ok=True)
        k = new_id()
        src = d / f"{k}{ext}"
        await body(req, src, MAX_AUDIO)
        wav = d / f"{k}_24k.wav"
        r = subprocess.run([ffmpeg() or "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR), "-t", "1200", str(wav)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode or not wav.exists() or wav.stat().st_size < 1000:
            src.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
            raise HTTPException(400, "Аудио файл уншигдсангүй")
        cin.import_audio(lid, wav.relative_to(data).as_posix(), Path(filename).name)
        return {"ok": True}

    # ---------------------------------------------------------------- characters
    @app.put("/api/cinema/char/{cid}")
    def cinema_char(cid: str, b: Char):
        c, k = person(cid), b.model_dump(exclude_unset=True)
        if db.q("SELECT 1 FROM cinema_lines WHERE char_id=? AND status='running'", (cid,)):
            raise HTTPException(409, "Энэ дүрийн яриа яг одоо үүсэж байна")
        if c["locked"] and set(k) - {"locked", "approved"}:
            raise HTTPException(409, f"{c['name']}: түгжээтэй. Эхлээд түгжээг нь тайлна уу")
        if "name" in k or "aliases" in k:
            names = {name_key(n) for n in ([k.get("name") or c["name"]] + (k.get("aliases") if k.get("aliases") is not None else c["aliases"]))}
            for o in cin.chars(c["series_id"]):
                if o["id"] != cid and names & {name_key(n) for n in (o["name"], *o["aliases"])}:
                    raise HTTPException(409, f"Ийм нэр {o['name']}-д бий. Нэг хүн бол «Нэгтгэх»-ийг ашиглана уу")
            if "name" in k and name_key(k["name"]) != name_key(c["name"]) and name_key(c["name"]) != UNKNOWN:  # the next part of the film may still use the old one
                k["aliases"] = list(dict.fromkeys([*(k.get("aliases") if k.get("aliases") is not None else c["aliases"]), c["name"]]))
        if "voice_id" in k:
            v = k.pop("voice_id")
            ok(cin.give, cid, v, bool(k.get("approved", True)))
        if {"gender", "age"} & set(k):
            k["guess"] = 0
        from .db import dumps
        d = {a: dumps(v) if a in ("aliases", "pron") else int(v) if isinstance(v, bool) else v for a, v in k.items() if v is not None}
        if d:
            db.update("cinema_chars", {"id": cid}, d)
        if "volume_db" in k:
            cin.after_char(cid)
        return cin.char(cid)

    @app.post("/api/cinema/char/{cid}/merge")
    def cinema_merge(cid: str, into: str):
        """Two spellings of one person. The lines move, the name stays as an alias."""
        a, b = person(cid), person(into)
        if a["series_id"] != b["series_id"] or cid == into:
            raise HTTPException(400, "Нэг цувралын хоёр өөр дүрийг нэгтгэнэ")
        if db.q("SELECT 1 FROM cinema_lines WHERE char_id=? AND status IN ('running','queued')", (cid,)):
            raise HTTPException(409, "Энэ дүрийн яриа үүсэж байна")
        from .db import dumps
        extra = [n for n in (a["name"], *a["aliases"]) if name_key(n) != UNKNOWN]
        db.update("cinema_chars", {"id": into}, {"aliases": dumps(list(dict.fromkeys(b["aliases"] + extra)))})
        db.x("UPDATE cinema_lines SET char_id=? WHERE char_id=?", (into, cid))
        db.x("DELETE FROM cinema_chars WHERE id=?", (cid,))
        for r in db.q("SELECT DISTINCT ep_id FROM cinema_lines WHERE char_id=?", (into,)):   # older steps would bring back a character that is gone
            db.x("DELETE FROM cinema_undo WHERE ep_id=?", (r["ep_id"],))
            db.x("DELETE FROM cinema_heads WHERE ep_id=?", (r["ep_id"],))
        return cin.char(into)

    @app.post("/api/cinema/{eid}/people/cast")
    def cinema_cast(eid: str, again: bool = False):
        idle(part(eid))
        return cin.cast(eid, again)

    # ---------------------------------------------------------------- speaking
    @app.post("/api/cinema/{eid}/run/start")
    def cinema_run(eid: str, b: Run):
        e = part(eid)
        if e["settings"]["cast"] == "auto" and b.what != "lines":
            cin.cast(eid)
        chk = cin.check(eid)["lines"]
        todo = cin.wanted(eid, b.what, b.ids)
        held = [i for i in todo if any(q["level"] == "stop" for q in chk[i]["issues"])]
        go = [i for i in todo if i not in held]
        novoice = sum(any(q["id"] == "no_voice" for q in r["issues"]) for r in chk.values())
        if not go:
            return {"lines": 0, "held": len(held), "no_voice": novoice}
        return ok(cin.start, eid, "lines", go) | {"held": len(held), "no_voice": novoice}

    # ---------------------------------------------------------------- everything back out
    def export_state(eid: str) -> dict | None:
        t = tasks.get(eid)
        if t:
            return {k: v for k, v in t.items() if k != "stop"}
        f = cin.base / eid / "export.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        return d if d and (data / d["path"]).exists() else None

    @app.post("/api/cinema/{eid}/export/start")
    def cinema_export_start(eid: str, o: dict):
        e = part(eid)
        if (tasks.get(eid) or {}).get("state") == "running":
            raise HTTPException(409, "Экспорт явагдаж байна")
        D = cinema_export.OPTIONS
        if set(o) - set(D) or any(type(v) is not type(D[k]) for k, v in o.items()) or o.get("format", "wav") not in ("wav", "mp3", "flac") or o.get("rate", 48000) not in (24000, 44100, 48000) or not 0 <= o.get("duration_ms", 0) <= 24 * 3600 * 1000:
            raise HTTPException(400, "Экспортын тохиргоо буруу")
        t = tasks[eid] = {"state": "running", "percent": 0, "text": "Эхэлж байна", "started": now(), "stop": False}

        def run():
            work = cin.base / eid / "work"
            try:
                r = cinema_export.build(cin, eid, o, work, lambda p, s: t.update(percent=p, text=s), lambda: t["stop"])
                out = data / "exports" / "cinema"
                out.mkdir(parents=True, exist_ok=True)
                f = out / r["file"].name
                k = 2
                while f.exists():  # an earlier export is never overwritten
                    f = out / f"{r['file'].stem}_{k}.zip"
                    k += 1
                shutil.move(r["file"], f)
                r |= {"path": f.relative_to(data).as_posix(), "name": f.name, "at": now(), "options": cinema_export.OPTIONS | o}
                r.pop("file")
                t.update(state="done", percent=100, text="Бэлэн", **r)
                (cin.base / eid / "export.json").write_text(json.dumps({k: v for k, v in t.items() if k != "stop"}, ensure_ascii=False), encoding="utf-8")
            except InterruptedError:
                t.update(state="cancelled", text="Зогсоосон")
            except Exception as x:
                t.update(state="failed", text=str(x)[:300])
            finally:
                shutil.rmtree(work, ignore_errors=True)
        threading.Thread(target=run, daemon=True, name="cinema-export").start()
        return export_state(eid)

    @app.get("/api/cinema/{eid}/export/state")
    def cinema_export_state(eid: str):
        part(eid)
        return export_state(eid) or {"state": "none"}

    @app.post("/api/cinema/{eid}/export/stop")
    def cinema_export_stop(eid: str):
        if eid in tasks:
            tasks[eid]["stop"] = True
        return {"ok": True}

    @app.get("/api/cinema/{eid}/export/file")
    def cinema_export_file(eid: str):
        part(eid)
        s = export_state(eid)
        if not s or s["state"] != "done" or not (data / s["path"]).exists():
            raise HTTPException(404, "Экспорт хараахан бэлэн болоогүй")
        return FileResponse(data / s["path"], media_type="application/zip", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(s['name'])}"})

    @app.post("/api/cinema/open")
    async def cinema_open(req: Request):
        """An exported ZIP becomes a film again: script, characters, times and the sound of every line."""
        tmp = cin.base / f"open_{new_id()}.zip"
        try:
            await body(req, tmp, MAX_ZIP)
            try:
                with zipfile.ZipFile(tmp) as z:
                    return {"id": restore(z)}
            except (zipfile.BadZipFile, KeyError, TypeError, json.JSONDecodeError):
                raise HTTPException(400, "ZIP эсвэл төслийн файл гэмтсэн байна")
            except ValueError as x:
                raise HTTPException(400, str(x))
        finally:
            tmp.unlink(missing_ok=True)

    def restore(z: zipfile.ZipFile) -> str:
        from .db import dumps
        d = cinema_export.read_project(z)
        sid, eid, t, ids, lids = new_id(), new_id(), now(), {}, {}
        db.insert("cinema_series", {"id": sid, "name": str(d["series"])[:110] + " (импорт)", "created": t, "updated": t})
        for c in d["characters"]:
            ids[c["id"]] = k = new_id()
            v = cin.voice(c.get("voice_id"))
            db.insert("cinema_chars", {"id": k, "series_id": sid, "name": str(c["name"])[:80], "aliases": dumps(c.get("aliases") or []), "gender": c.get("gender") or "", "age": c.get("age") or "", "trait": c.get("trait") or "", "speed": float(c.get("speed") or 1), "volume_db": float(c.get("volume_db") or 0), "tone": c.get("tone") or "", "emotion_scale": float(c.get("emotion_scale") if c.get("emotion_scale") is not None else 1),
                                       "pron": dumps(c.get("pronunciation") or {}), "guess": 0, "created": now()})
            if v:
                cin.give(k, v["id"], True)
        folder = cin.base / eid / "imported"
        folder.mkdir(parents=True)
        for x in d["dialogues"]:
            lids[x["id"]] = new_id()
        for n, x in enumerate(d["dialogues"]):
            k, takes, clip = lids[x["id"]], [], x.get("clip") or {}
            if x.get("audio"):
                src = folder / f"{k}{Path(x['audio']).suffix}"
                with z.open(x["audio"]) as a, open(src, "wb") as b:
                    shutil.copyfileobj(a, b, 1 << 20)
                # already fitted and at its level: taken over as finished sound, not worked on again
                takes = [{"kind": "finished", "path": src.relative_to(data).as_posix(), "name": Path(x["audio"]).name, "text": x["text"], "at": t, "flags": []}]
            db.insert("cinema_lines", {"id": k, "ep_id": eid, "n": n, "row": 0, "start_ms": x["start_ms"], "end_ms": x["end_ms"], "char_id": ids[x["character_id"]], "original": x.get("original_text") or "", "text": x.get("text") or "",
                                       "tags": dumps({"emotions": x.get("emotions") or [], "strength": x.get("emotion_strength"), **{f: bool(x.get(f)) for f in ("monologue", "singing", "whisper", "offscreen", "nonverbal")}, "other": [], "raw": []}), "cues": dumps(x.get("sounds") or []), "scene": x.get("scene") or "", "episode": x.get("episode") or "", "uncertain": int(bool(x.get("speaker_uncertain"))),
                                       "dup_of": lids.get(x.get("duplicate_of")), "takes": dumps(takes), "cur": len(takes) - 1, "approved": int(bool(x.get("approved"))), "volume_db": 0.0})
        s = {k: v for k, v in (d.get("settings") or {}).items() if k in SETTINGS and type(v) is type(SETTINGS[k])}
        db.insert("cinema_eps", {"id": eid, "series_id": sid, "name": str(d["name"])[:120], "source_name": "project.json", "source_sha": "", "source": "", "notes": dumps({"left": [], "scenes": [], "titles": [], "duplicates": 0}), "duration_ms": int(d["duration_ms"]), "settings": dumps(s), "created": t, "updated": t})
        for x in cin.lines(eid):
            cin.judge(x["id"])
        return eid

    # ---------------------------------------------------------------- video, when there is one
    @app.post("/api/cinema/{eid}/video/add")
    async def cinema_video(eid: str, req: Request, filename: str, mine: bool = False):
        part(eid)
        ext = Path(filename).suffix.lower()
        if not mine:
            raise HTTPException(400, "Энэ видеог ашиглах эрхтэйгээ баталгаажуулна уу")
        if ext not in VIDEO:
            raise HTTPException(400, "MP4, MKV, MOV, WEBM")
        d = cin.base / eid
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"video_{new_id()}{ext}"
        await body(req, f, MAX_VIDEO)
        p = probe(f)
        kinds = {s.get("codec_type") for s in p["streams"]}
        if "video" not in kinds or not p["duration"]:
            f.unlink()
            raise HTTPException(400, "Видео файл уншигдсангүй")
        old = part(eid)["video"]
        cin.save_ep(eid, video={"file": f.name, "name": Path(filename).name[:200], "duration_ms": round(p["duration"] * 1000), "audio": "audio" in kinds, "codec": next((s.get("codec_name") for s in p["streams"] if s.get("codec_type") == "video"), None)})
        if old and (d / old["file"]).exists():
            (d / old["file"]).unlink()   # our own earlier copy, never the user's file
        return part(eid)["video"]

    def video_file(e: dict) -> Path:
        if not e["video"] or not (f := cin.base / e["id"] / e["video"]["file"]).exists():
            raise HTTPException(404, "Видео оруулаагүй байна")
        return f

    @app.get("/api/cinema/{eid}/video/source")
    def cinema_video_source(eid: str):
        return FileResponse(video_file(part(eid)))

    @app.get("/api/cinema/{eid}/video/can")
    def cinema_video_can(eid: str):
        from .separate_worker import installed
        part(eid)
        return {"separate": installed(), "why": "" if installed() else "Яриа, хөгжмийг салгах Demucs загвар суугаагүй (84 MB). Эх дууны түвшнийг л бууруулна"}

    @app.post("/api/cinema/{eid}/video/make")
    def cinema_video_make(eid: str, b: Mix):
        """A new MP4: the picture copied as it is, the original sound at the wished level, the Mongolian speech on top."""
        e = part(eid)
        src, d, key = video_file(e), cin.base / eid, f"{eid}/video"
        if (tasks.get(key) or {}).get("state") == "running":
            raise HTTPException(409, "Видео бэлтгэж байна")
        from .separate_worker import installed
        if b.background_only and not installed():
            raise HTTPException(409, "Demucs загвар суугаагүй")
        t = tasks[key] = {"state": "running", "percent": 5, "text": "Монгол яриа", "started": now(), "stop": False}

        def run():
            work, out = d / "video_work", d / "dubbed.mp4"
            try:
                shutil.rmtree(work, ignore_errors=True)
                work.mkdir()
                C, items = {c["id"]: c for c in cin.chars(e["series_id"])}, []
                L = [x for x in cin.lines(eid) if not x["dup_of"]]
                for x in L:
                    if x["start_ms"] is not None and (r := cin.clip(x, C.get(x["char_id"]), e["settings"])):
                        f = r[0].with_name(f"{r[0].stem}_48000.wav")
                        cinema_export.resampled(r[0], f, 48000)
                        items.append((x["start_ms"], f))
                if not items:
                    raise RuntimeError("Нэг ч ярианы аудио алга")
                top = cinema_export.track(work / "mn.wav", items, e["video"]["duration_ms"], 48000)
                bed = src
                if b.background_only and e["video"]["audio"]:
                    t.update(percent=30, text="Яриа, хөгжмийг салгаж байна")
                    cinema_export.ff(ffmpeg(), "-i", str(src), "-vn", "-ac", "2", "-ar", "44100", str(work / "a.wav"))
                    import sys
                    r = subprocess.run([sys.executable, "-m", "server.separate_worker", str(work / "a.wav"), str(work / "voice.wav")], capture_output=True, cwd=str(Path(__file__).resolve().parents[1]))
                    if r.returncode:
                        raise RuntimeError("Салгаж чадсангүй")
                    cinema_export.ff(ffmpeg(), "-i", str(work / "a.wav"), "-i", str(work / "voice.wav"), "-filter_complex", "[1:a]aformat=channel_layouts=stereo,aresample=44100,volume=-1[v];[0:a][v]amix=inputs=2:normalize=0", str(work / "bed.wav"))
                    bed = work / "bed.wav"
                t.update(percent=60, text="Видеотой нийлүүлж байна")
                g = b.dialogue * min(1.0, .89 / max(top, 1e-6))
                a = ["-i", str(src), "-i", str(work / "mn.wav")] + (["-i", str(bed)] if bed != src else [])
                has = e["video"]["audio"] and b.original > 0
                bedin = "2:a" if bed != src else "0:a"
                fc = f"[1:a]volume={g:.4f},aformat=channel_layouts=stereo[m]" + (f";[{bedin}]aresample=48000,aformat=channel_layouts=stereo,volume={b.original:.4f}[o];[o][m]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.89:level=0[a]" if has else ";[m]anull[a]")
                sub = []
                if b.subtitles:
                    (work / "s.srt").write_text(cinema_export.srt(cinema_export.cues(L, C)), encoding="utf-8")
                    a += ["-i", str(work / "s.srt")]
                    sub = ["-map", f"{3 if bed != src else 2}:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=mon"]
                common = [*a, "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]", *sub, "-c:a", "aac", "-b:a", "192k", "-t", f"{e['video']['duration_ms'] / 1000:.3f}", "-movflags", "+faststart"]
                try:
                    cinema_export.ff(ffmpeg(), *common, "-c:v", "copy", str(work / "out.mp4"))
                except RuntimeError:  # a picture MP4 cannot carry as it is
                    t.update(text="Дүрсийг MP4 рүү хөрвүүлж байна")
                    cinema_export.ff(ffmpeg(), *common, "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(work / "out.mp4"))
                p = probe(work / "out.mp4")
                if abs(p["duration"] * 1000 - e["video"]["duration_ms"]) > 250:
                    raise RuntimeError(f"Бэлэн видеоны урт эхийнхээс зөрж байна: {p['duration']:.2f} с")
                (work / "out.mp4").replace(out)
                t.update(state="done", percent=100, text="Бэлэн", lines=len(items), of=sum(not cin.silent(x) or x["cur"] >= 0 for x in L))
            except Exception as x:
                t.update(state="failed", text=str(x)[:300])
            finally:
                shutil.rmtree(work, ignore_errors=True)
        threading.Thread(target=run, daemon=True, name="cinema-video").start()
        return {"state": "running"}

    @app.get("/api/cinema/{eid}/video/state")
    def cinema_video_state(eid: str):
        part(eid)
        t = tasks.get(f"{eid}/video")
        return {k: v for k, v in t.items() if k != "stop"} if t else {"state": "done" if (cin.base / eid / "dubbed.mp4").exists() else "none"}

    @app.get("/api/cinema/{eid}/video/file")
    def cinema_video_out(eid: str):
        e = part(eid)
        f = cin.base / eid / "dubbed.mp4"
        if not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="video/mp4", headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(safe_filename(e['name']) + '_mn.mp4')}"})

    return cin
