"""Subtitle Studio: word-level forced alignment, readable cues, manual timing correction, export."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import revisions

ROOT = Path(__file__).resolve().parents[1]


def run_align(items: list[dict]) -> list:
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "server.align_worker"], cwd=str(ROOT), env=env, timeout=3600,
                       input=json.dumps(items, ensure_ascii=False).encode("utf-8"), capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
    return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])


def written(words: list[dict], text: str) -> list[dict]:
    """Measured times of the spoken words, shown the way the user wrote them: "2026" instead of its five spoken words."""
    from mn_layer.origins import origins
    o = origins(re.sub(r"\[[a-z]+(?:-[a-z]+)?\]", " ", text), " ".join(w["w"] for w in words))
    if len(o) != len(words):
        return words
    out: list[dict] = []
    for w, x in zip(words, o):
        if x or not out:
            out.append(w | {"w": x or w["w"]})
        else:  # goes on saying the word before
            last = out[-1]
            last["s"] = last["s"] if last["s"] is not None else w["s"]
            last["e"] = w["e"] if w["e"] is not None else last["e"]
            last["p"] = min((p for p in (last["p"], w["p"]) if p is not None), default=None)
    return out


def build_cues(words: list[dict], max_chars: int = 42, max_s: float = 6.0, gap_s: float = 0.6) -> list[dict]:
    """Group timed words into subtitle lines: break on sentence end, long pause, length or duration."""
    cues: list[dict] = []
    cur: list[dict] = []

    def flush():
        timed = [w for w in cur if w["s"] is not None]
        if timed:
            cues.append({"start": timed[0]["s"], "end": timed[-1]["e"], "text": " ".join(w["w"] for w in cur)})
        cur.clear()
    for w in words:
        last = next((x for x in reversed(cur) if x["e"] is not None), None)
        first = next((x for x in cur if x["s"] is not None), None)
        if cur and (re.search(r"[.!?…][\"»)]*$", cur[-1]["w"]) or len(" ".join(x["w"] for x in cur)) + len(w["w"]) + 1 > max_chars
                    or (w["s"] is not None and last and w["s"] - last["e"] > gap_s)
                    or (w["e"] is not None and first and w["e"] - first["s"] > max_s)):
            flush()
        cur.append(w)
    flush()
    for a, b in zip(cues, cues[1:]):  # hold a cue on screen a little, never into the next one
        a["end"] = round(min(a["end"] + 0.3, b["start"]), 3)
    return cues


def ts(x: float, sep: str) -> str:
    ms = round(x * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{sep}{ms % 1000:03}"


def to_srt(cues: list[dict]) -> str:
    return "\n".join(f"{i}\n{ts(c['start'], ',')} --> {ts(c['end'], ',')}\n{c['text']}\n" for i, c in enumerate(cues, 1))


def to_vtt(cues: list[dict]) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{ts(c['start'], '.')} --> {ts(c['end'], '.')}\n{c['text']}\n" for c in cues)


class Cue(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str = Field(max_length=500)


class Cues(BaseModel):
    cues: list[Cue] = Field(max_length=20000)


def register(app: FastAPI, db, data: Path, safe_filename) -> None:
    adir = data / "align"
    adir.mkdir(parents=True, exist_ok=True)
    running: dict[str, str] = {}

    def gen(gid: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{12}", gid):
            raise HTTPException(400, "Буруу id")
        g = db.q("SELECT * FROM generations WHERE id=?", (gid,))
        if not g:
            raise HTTPException(404)
        return g[0]

    def current(gid: str, g: dict) -> dict | None:
        p = adir / f"{gid}.json"
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return d if d and d["generation_updated"] == g["updated"] else None  # stale after a re-render

    def work(gid: str, g: dict) -> None:
        try:
            ch = db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
            spoken = [c for c in ch if c["synth_text"]]  # sound effects have no words
            done = iter(run_align([{"audio": str(data / c["audio_path"]), "text": c["synth_text"]} for c in spoken]))
            res = [next(done) if c["synth_text"] else [] for c in ch]
            t, words, failed = 0.0, [], 0
            for c, r in zip(ch, res):
                if isinstance(r, dict):
                    failed += 1
                else:
                    r = written(r, c["shown"]) if c.get("shown") else r
                    words += [{**w, "s": None if w["s"] is None else round(w["s"] + t, 3), "e": None if w["e"] is None else round(w["e"] + t, 3),
                               "speaker": c["speaker"]} for w in r]
                t += float(c["duration_s"] or 0) + revisions.gap(c) / 1000
            out = {"level": "word", "method": "CTC forced alignment (wav2vec2-large-xlsr-mongolian)", "generation_updated": g["updated"],
                   "failed_chunks": failed, "words": words, "cues": build_cues(words), "edited": False}
            (adir / f"{gid}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            running.pop(gid, None)
        except Exception as e:
            running[gid] = "error: " + str(e)[:300]

    @app.post("/api/history/{gid}/align")
    def align(gid: str):
        g = gen(gid)
        if g["status"] != "done" or not db.q("SELECT 1 FROM chunks WHERE generation_id=? LIMIT 1", (gid,)):
            raise HTTPException(409, "Зөвхөн Студид үүсгэж дууссан аудиог тааруулна (засварласан хуулбарыг биш)")
        if running.get(gid) != "running":
            running[gid] = "running"
            threading.Thread(target=work, args=(gid, g), daemon=True).start()
        return {"status": "running"}

    @app.get("/api/history/{gid}/align")
    def align_get(gid: str):
        g = gen(gid)
        if gid in running:
            return {"status": running[gid]}
        d = current(gid, g)
        return {"status": "done", **d} if d else {"status": "none"}

    @app.put("/api/history/{gid}/cues")
    def cues_put(gid: str, body: Cues):
        d = current(gid, gen(gid))
        if not d:
            raise HTTPException(409, "Эхлээд үг бүрийн хугацааг тааруулна уу")
        cues = [c.model_dump() for c in body.cues]
        for i, c in enumerate(cues):
            if c["end"] <= c["start"]:
                raise HTTPException(400, f"{i + 1}-р мөр: төгсгөл нь эхлэлээс хойш байх ёстой")
            if i and c["start"] < cues[i - 1]["end"] - 0.001:
                raise HTTPException(400, f"{i + 1}-р мөр өмнөхтэйгөө давхцаж байна")
        d.update(cues=cues, edited=True)
        (adir / f"{gid}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "cues": len(cues)}

    @app.get("/api/history/{gid}/cues.{fmt}")
    def cues_export(gid: str, fmt: str):
        g = gen(gid)
        d = current(gid, g)
        if not d:
            raise HTTPException(409, "Эхлээд үг бүрийн хугацааг тааруулна уу")
        body = {"srt": lambda: to_srt(d["cues"]), "vtt": lambda: to_vtt(d["cues"]),
                "json": lambda: json.dumps({k: d[k] for k in ("level", "method", "edited", "cues", "words")}, ensure_ascii=False, indent=1)}.get(fmt)
        if not body:
            raise HTTPException(400, "srt, vtt, json")
        fn = quote(f"{safe_filename(g['name'] or gid)}.{fmt}")
        return Response(body(), media_type="application/json" if fmt == "json" else "text/plain; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=\"{gid}.{fmt}\"; filename*=UTF-8''{fn}"})
