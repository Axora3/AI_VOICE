"""V2.3 endpoints: timeline, checking and reading again, blind comparison, quality, suggestions, pronunciation review, the user's own checks."""
from __future__ import annotations

import csv
import io
import json
import random
import re
import shutil
import threading
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from . import consistency, defects, master, quality, revisions, smart, verify
from .db import dumps, new_id, now
from .jobs import MAX_CHARS, SR

NONVERBAL = re.compile(r"\s*\[[a-z]+(?:-[a-z]+)?\]\s*")
LABELS = "АБВГ"
SCHEMA = """
CREATE TABLE IF NOT EXISTS comparisons (id TEXT PRIMARY KEY, created REAL, text TEXT, entries TEXT, ratings TEXT, picked INTEGER, note TEXT, confirmed REAL, blind INTEGER);
CREATE TABLE IF NOT EXISTS gen_votes (gen_id TEXT PRIMARY KEY, score INTEGER, note TEXT, at REAL);
CREATE TABLE IF NOT EXISTS pron_decisions (project_id TEXT, word TEXT, decision TEXT, say TEXT, at REAL, PRIMARY KEY (project_id, word));
CREATE TABLE IF NOT EXISTS user_checks (id TEXT PRIMARY KEY, state TEXT, at REAL)
"""
MIC_FAKE = re.compile(r"fake|virtual|dummy|cable|vb-audio|stereo mix", re.I)


def shown(c: dict) -> str:
    """What the user wrote for this part, without sound tokens."""
    return NONVERBAL.sub(" ", c.get("shown") or c["text"]).strip()


class EditPart(BaseModel):
    idx: int = Field(ge=0)
    text: str | None = Field(None, min_length=1, max_length=2000)
    pause_ms: int | None = Field(None, ge=0, le=20000)


class Again(BaseModel):
    chunks: list[int] = Field(min_length=1, max_length=5000)


class Pick(BaseModel):
    idx: int
    n: int


class Lock(BaseModel):
    chunks: list[int] = Field(min_length=1, max_length=5000)
    on: bool = True


class Human(BaseModel):
    idx: int
    verdict: str = Field(pattern="^(ok|bad|)$")


class Entry(BaseModel):
    voice_id: str = Field(max_length=60)
    tag: str = Field("", max_length=40)


class CompareIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    entries: list[Entry] = Field(min_length=2, max_length=4)
    blind: bool = True
    num_step: int = Field(24, ge=8, le=48)


class Rate(BaseModel):
    pos: int = Field(ge=0, le=3)
    score: int | None = Field(None, ge=1, le=5)
    note: str = Field("", max_length=300)


class Confirm(BaseModel):
    picked: int = Field(ge=-1, le=3)      # -1: no difference
    note: str = Field("", max_length=500)


class Vote(BaseModel):
    score: int | None = Field(None, ge=1, le=5)
    note: str = Field("", max_length=500)


class SmartIn(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    voice_id: str
    purpose: str = Field("recap", pattern="^(" + "|".join(smart.PURPOSE) + ")$")
    locked: list[str] = Field(default_factory=list, max_length=20)
    settings: dict = Field(default_factory=dict)
    project_id: str | None = None


class ReviewIn(BaseModel):
    text: str = Field(min_length=1, max_length=60_000)
    project_id: str | None = Field(None, pattern="^[a-f0-9]{12}$")
    engine: str = Field("omnivoice", pattern="^[a-z_]{2,20}$")


class Decide(BaseModel):
    word: str = Field(min_length=1, max_length=100)
    say: str = Field("", max_length=200)
    decision: str = Field(pattern="^(apply|reject|undo)$")
    project_id: str | None = Field(None, pattern="^[a-f0-9]{12}$")


class CheckIn(BaseModel):
    data: dict = Field(default_factory=dict)


def register(app: FastAPI, db, data: Path, hub, jobs, inside, dict_for, may_sell, estimate_settings) -> None:
    for t in filter(str.strip, SCHEMA.split(";")):
        db.x(t)
    tasks: dict[str, dict] = {}

    def gen(gid: str) -> dict:
        g = db.q("SELECT * FROM generations WHERE id=?", (gid,)) if re.fullmatch(r"[a-f0-9]{12}", gid) else None
        if not g:
            raise HTTPException(404, "Аудио олдсонгүй")
        return g[0]

    def chunks(gid: str) -> list[dict]:
        return db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))

    def editable(gid: str) -> dict:
        g = gen(gid)
        if g["status"] in ("queued", "running", "paused", "scheduled"):
            raise HTTPException(409, "Энэ аудио үүсэж байна. Дууссаны дараа засна уу")
        if not g["output_path"]:
            raise HTTPException(409, "Дууссан аудио биш байна")
        ch = chunks(gid)
        if not ch or g["engine"] == "edit":
            raise HTTPException(409, "Засварлагчаас гарсан аудиог хэсэгчлэн засах боломжгүй. Эх аудиог нь нээнэ үү")
        if any(c["status"] == "done" and not (data / (c["audio_path"] or "?")).exists() for c in ch):
            raise HTTPException(409, "Хэсгүүдийн түр файл алга байна (нөөцөөс сэргээсэн эсвэл төслийн багцаас оруулсан). Эхлээд бүтнээр нь дахин үүсгэнэ үү")
        keep = data / "outputs" / "originals" / f"{gid}.wav"
        if not keep.exists() and not revisions.head(db, gid):  # the first version as a whole file
            keep.parent.mkdir(exist_ok=True)
            shutil.copy2(inside(data, g["output_path"]), keep)
        return g

    def checks(gid: str) -> dict[tuple, dict]:
        return {(r["idx"], r["audio_path"]): r | {"flags": json.loads(r["flags"] or "[]")} for r in db.q("SELECT * FROM chunk_checks WHERE gen_id=?", (gid,))}

    def suspicious(r: dict | None) -> bool:
        return bool(r) and (r["human"] == "bad" or any(x != "not_heard" for x in r["flags"]) and r["human"] != "ok")

    # ---------------------------------------------------------------- timeline
    @app.get("/api/timeline/{gid}")
    def timeline(gid: str):
        from mn_layer.chunker import CHAPTER
        g, ck, t, out, chapter = gen(gid), checks(gid), 0.0, [], None
        n = {r["idx"]: r["n"] for r in db.q("SELECT idx, COUNT(*) n FROM chunk_takes WHERE gen_id=? GROUP BY idx", (gid,))}
        f = data / "cache" / "consistency" / f"{gid}.json"
        same = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        if same and same.get("updated") != g["updated"]:
            same = None
        names = {v["id"]: v["name_mn"] for v in db.q("SELECT id, name_mn FROM voices")}
        for c in chunks(gid):
            d, sound = float(c["duration_s"] or 0), (c["instruct"] or "").startswith("sfx:")
            txt = c["text"] if sound else shown(c)
            if m := CHAPTER.match(txt):
                chapter = re.split(r"(?<=[.!?])\s", m.group(0).lstrip("# "))[0][:80]
            r = ck.get((c["idx"], c["audio_path"]))
            out.append({"idx": c["idx"], "start": round(t, 3), "end": round(t + d, 3), "pause_ms": c["pause_after_ms"] or 0, "gap_ms": revisions.gap(c), "text": txt, "spoken": c["synth_text"], "status": c["status"], "error": c["error"], "locked": bool(c["locked"]),
                        "speaker": c["speaker"], "voice": names.get(c["voice_id"] or g["voice_id"]), "scene": c["line"], "chapter": chapter, "sfx": sound, "takes": n.get(c["idx"], 0), "suspicious": suspicious(r),
                        "check": r and {"score": r["score"], "wer": r["wer"], "heard": r["heard"], "flags": [{"id": x, "text": defects.FLAGS.get(x, x), "serious": x in defects.SERIOUS} for x in r["flags"]], "numbers": json.loads(r.get("numbers") or "{}"), "human": r["human"], "asr": r["asr"]},
                        "marks": (same or {}).get("marks", {}).get(str(c["idx"]), [])})
            t += d + revisions.gap(c) / 1000
        return {"id": gid, "name": g["name"], "status": g["status"], "error": g["error"], "duration_s": g["duration_s"], "updated": g["updated"], "audio_url": f"/api/history/{gid}/audio?v={g['updated']}", "parts": out,
                "revisions": revisions.history(db, gid), "consistency": same and {k: same[k] for k in ("thirds", "parts", "with_timbre")}, "task": tasks.get(gid), "original": (data / "outputs" / "originals" / f"{gid}.wav").exists(),
                "eta": jobs.left(gid), "settings": {k: v for k, v in json.loads(g["settings"] or "{}").items() if k in ("master", "quality", "retakes", "rhythm")}}

    @app.get("/api/timeline/{gid}/peaks")
    def peaks(gid: str, start: float = 0, end: float = 0, n: int = 800):
        """Real peaks of any stretch, 0-100 of full scale."""
        import soundfile as sf
        g = gen(gid)
        if not g["output_path"] or not 10 <= n <= 4000:
            raise HTTPException(404)
        with sf.SoundFile(str(inside(data, g["output_path"]))) as f:
            a = min(max(0, int(start * f.samplerate)), len(f))
            b = min(len(f), int(end * f.samplerate)) if end else len(f)
            if b <= a:
                raise HTTPException(400, "Хоосон хэсэг")
            f.seek(a)
            out, step = [], max(1, (b - a) // n)
            for w in f.blocks(blocksize=step * 200, frames=(b - a) // step * step, dtype="float32"):
                w = w if w.ndim == 1 else w[:, 0]
                k = len(w) // step
                out += np.abs(w[: k * step]).reshape(k, step).max(1).tolist()
        return [round(min(1.0, x) * 100) for x in out[:n]]

    @app.get("/api/timeline/{gid}/original")
    def original(gid: str):
        gen(gid)
        f = data / "outputs" / "originals" / f"{gid}.wav"
        if not f.exists():
            raise HTTPException(404, "Засвар хийгээгүй")
        return FileResponse(f, media_type="audio/wav")

    @app.post("/api/timeline/{gid}/edit")
    def edit(gid: str, b: EditPart):
        g = editable(gid)
        c = next((c for c in chunks(gid) if c["idx"] == b.idx), None)
        if not c:
            raise HTTPException(404, "Хэсэг олдсонгүй")
        if c["locked"]:
            raise HTTPException(409, "Энэ хэсэг түгжээтэй байна")
        label = []
        if b.pause_ms is not None and b.pause_ms != c["pause_after_ms"]:
            label.append(f"{b.idx + 1}-р хэсгийн завсар")
        new = None
        if b.text is not None and " ".join(b.text.split()) != shown(c):
            if (c["instruct"] or "").startswith("sfx:"):
                raise HTTPException(400, "Эффектийн нэрийг засахгүй")
            new = spoken(g, c, b.text)
            label.append(f"{b.idx + 1}-р хэсгийн бичвэр")
        if not label:
            return timeline(gid)
        revisions.begin(db, gid, ", ".join(label))
        if b.pause_ms is not None:
            db.x("UPDATE chunks SET pause_after_ms=? WHERE generation_id=? AND idx=?", (b.pause_ms, gid, b.idx))
        if new:
            db.update("chunks", {"generation_id": gid, "idx": b.idx}, new | {"status": "pending"})
            jobs.enqueue(gid)
        else:
            jobs.finish(gid)
        return timeline(gid)

    def spoken(g: dict, c: dict, text: str) -> dict:
        """The columns of one part for new words. A part keeps one speed and one tone."""
        vid = c["voice_id"] or g["voice_id"]
        v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
        if not v:
            raise HTTPException(409, "Энэ хэсгийн хоолой сангаас устсан байна")
        try:
            _, rows = jobs.plan(" ".join(text.split()), v[0], json.loads(g["settings"] or "{}") | {"max_chars": 600}, g["project_id"])
        except ValueError as e:
            raise HTTPException(400, str(e))
        keys = {(r["speed"] if "speed" in r else None, r.get("instruct"), r.get("emotion")) for r in rows}
        if len(keys) > 1 or any((r.get("instruct") or "").startswith("sfx:") for r in rows):
            raise HTTPException(400, "Нэг хэсэгт нэг өнгө аяс, нэг хурд байна. Эффект болон дундуур нь солигдох тэмдэглэгээг студид шинээр үүсгэнэ үү")
        synth, limit = " ".join(r["synth_text"] for r in rows), MAX_CHARS.get(v[0]["engine"], 600)
        if len(synth) > limit:
            raise HTTPException(400, f"Хэт урт. Энэ хоолой нэг хэсэгт {limit} хүртэл тэмдэгт уншина, одоо {len(synth)}")
        k = next(iter(keys))
        return {"text": synth, "synth_text": synth, "shown": " ".join(r["shown"] for r in rows), "speed": k[0] or c["speed"], "instruct": k[1] or c["instruct"], "emotion": k[2] or c["emotion"], "breath": None}

    @app.post("/api/timeline/{gid}/again")
    def again(gid: str, b: Again):
        """Only these parts are spoken again. All other parts keep the very same file."""
        editable(gid)
        have = {c["idx"]: c for c in chunks(gid)}
        want = [i for i in dict.fromkeys(b.chunks) if i in have and not have[i]["locked"] and not (have[i]["instruct"] or "").startswith("sfx:")]
        if not want:
            raise HTTPException(409, "Дахин уншуулах түгжээгүй хэсэг алга")
        jobs.enqueue(gid, chunk_idx=want, label=f"{len(want)} хэсэг дахин уншуулсан" if len(want) > 1 else f"{want[0] + 1}-р хэсэг дахин уншуулсан")
        return {"parts": len(want), "locked": sum(1 for i in b.chunks if i in have and have[i]["locked"])}

    @app.post("/api/timeline/{gid}/lock")
    def lock(gid: str, b: Lock):
        gen(gid)
        for i in b.chunks:
            db.x("UPDATE chunks SET locked=? WHERE generation_id=? AND idx=?", (int(b.on), gid, i))
        return {"ok": True}

    @app.get("/api/timeline/{gid}/takes/{idx}")
    def takes(gid: str, idx: int):
        gen(gid)
        cur = db.q("SELECT audio_path FROM chunks WHERE generation_id=? AND idx=?", (gid, idx))
        if not cur:
            raise HTTPException(404)
        ck, no = checks(gid), revisions.notes(db, gid, idx)
        return [{"n": r["n"], "source": r["source"], "text": r["shown"] or r["text"], "at": r["created"], "current": r["audio_path"] == cur[0]["audio_path"], "url": f"/api/timeline/{gid}/takes/{idx}/{r['n']}/audio",
                 "score": (ck.get((idx, r["audio_path"])) or {}).get("score"), "flags": [defects.FLAGS.get(x, x) for x in (ck.get((idx, r["audio_path"])) or {}).get("flags", [])], "heard": (ck.get((idx, r["audio_path"])) or {}).get("heard"), **{k: (no.get(r["audio_path"]) or {}).get(k) for k in ("seed", "sec", "why")}}
                for r in db.q("SELECT * FROM chunk_takes WHERE gen_id=? AND idx=? ORDER BY n", (gid, idx)) if (data / r["audio_path"]).exists()]

    def take_row(gid: str, idx: int, n: int) -> dict:
        r = db.q("SELECT * FROM chunk_takes WHERE gen_id=? AND idx=? AND n=?", (gid, idx, n))
        if not r or not (data / r[0]["audio_path"]).exists():
            raise HTTPException(404, "Энэ уншлага алга")
        return r[0]

    @app.get("/api/timeline/{gid}/takes/{idx}/{n}/audio")
    def take_audio(gid: str, idx: int, n: int):
        return FileResponse(inside(data, take_row(gid, idx, n)["audio_path"]), media_type="audio/wav")

    @app.post("/api/timeline/{gid}/pick")
    def pick(gid: str, b: Pick):
        import soundfile as sf
        editable(gid)
        r = take_row(gid, b.idx, b.n)
        c = next(c for c in chunks(gid) if c["idx"] == b.idx)
        if c["locked"]:
            raise HTTPException(409, "Энэ хэсэг түгжээтэй байна")
        if c["audio_path"] != r["audio_path"]:
            revisions.begin(db, gid, f"{b.idx + 1}-р хэсгийн {b.n}-р уншлага")
            db.update("chunks", {"generation_id": gid, "idx": b.idx}, {"audio_path": r["audio_path"], "text": r["text"], "shown": r["shown"], "synth_text": r["synth_text"], "status": "done", "error": None,
                                                                      "duration_s": round(sf.info(str(data / r["audio_path"])).duration, 3)})
            jobs.finish(gid)
        return timeline(gid)

    @app.post("/api/timeline/{gid}/undo")
    def undo(gid: str):
        return step(gid, -1)

    @app.post("/api/timeline/{gid}/redo")
    def redo(gid: str):
        return step(gid, 1)

    def step(gid: str, by: int) -> dict:
        g = gen(gid)
        if g["status"] in ("queued", "running", "paused"):
            raise HTTPException(409, "Энэ аудио үүсэж байна")
        try:
            revisions.move(db, gid, by)
        except LookupError as e:
            raise HTTPException(409, str(e))
        jobs.finish(gid)
        return timeline(gid)

    # ---------------------------------------------------------------- listening by the recogniser, and by the user
    def task(gid: str, kind: str, fn) -> dict:
        if tasks.get(gid, {}).get("status") == "running":
            raise HTTPException(409, "Энэ аудиог шалгаж байна")
        t = tasks[gid] = {"kind": kind, "status": "running", "done": 0, "total": 0}

        def run():
            try:
                fn(t)
                t["status"] = "done"
            except Exception as e:
                t.update(status="failed", error=str(e)[:300])
        threading.Thread(target=run, daemon=True).start()
        return t

    def speech(gid: str) -> list[dict]:
        return [c for c in chunks(gid) if c["status"] == "done" and c["synth_text"] and c["audio_path"] and (data / c["audio_path"]).exists()]

    @app.post("/api/timeline/{gid}/listen")
    def listen(gid: str):
        """Mongolian recognition on the CPU. Parts that were already heard are not repeated."""
        import soundfile as sf
        gen(gid)

        def fn(t):
            have = checks(gid)
            todo = [c for c in speech(gid) if (c["idx"], c["audio_path"]) not in have]
            t["total"] = len(todo)
            for c in todo:
                w, sr = sf.read(str(data / c["audio_path"]), dtype="float32")
                revisions.checked(db, gid, c["idx"], c["audio_path"], jobs.inspect(w, c["synth_text"], (json.loads(gen(gid)["settings"] or "{}").get("language") or "mn") == "mn"))
                t["done"] += 1
        return task(gid, "listen", fn)

    @app.post("/api/timeline/{gid}/human")
    def human(gid: str, b: Human):
        """The user's ear wins over the recogniser."""
        c = next((c for c in chunks(gid) if c["idx"] == b.idx), None)
        if not c or not c["audio_path"]:
            raise HTTPException(404)
        db.x("INSERT INTO chunk_checks (gen_id,idx,audio_path,flags,human,at) VALUES (?,?,?,'[]',?,?) ON CONFLICT(gen_id,idx,audio_path) DO UPDATE SET human=excluded.human", (gid, b.idx, c["audio_path"], b.verdict or None, now()))
        return {"ok": True}

    @app.post("/api/timeline/{gid}/consistency")
    def same_voice(gid: str):
        import soundfile as sf

        from . import speaker
        g = gen(gid)

        def fn(t):
            ch, at, parts = chunks(gid), 0.0, []
            ok = {c["idx"] for c in speech(gid)}
            t["total"] = len(ok)
            for c in ch:
                if c["idx"] in ok:
                    w, sr = sf.read(str(data / c["audio_path"]), dtype="float32")
                    parts.append({"idx": c["idx"], "voice": c["voice_id"] or g["voice_id"], "start": at, "emb": None, "path": data / c["audio_path"]} | consistency.measure(w, sr, c["synth_text"]))
                    t["done"] += 1
                at += float(c["duration_s"] or 0) + revisions.gap(c) / 1000
            long = [p for p in parts if p["seconds"] >= 1.5]
            some = long if len(long) <= 48 else [long[int(i * (len(long) - 1) / 47)] for i in range(48)]  # evenly from start to end
            for p, e in zip(some, speaker.embed_many([p["path"] for p in some])):
                p["emb"] = e
            r = consistency.compare(parts)
            f = data / "cache" / "consistency" / f"{gid}.json"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(dumps(r | {"updated": g["updated"]}), encoding="utf-8")
        return task(gid, "consistency", fn)

    # ---------------------------------------------------------------- blind comparison
    def comparison(cid: str) -> dict:
        r = db.q("SELECT * FROM comparisons WHERE id=?", (cid,))
        if not r:
            raise HTTPException(404, "Харьцуулалт олдсонгүй")
        return r[0] | {"entries": json.loads(r[0]["entries"]), "ratings": json.loads(r[0]["ratings"] or "{}")}

    def public(c: dict) -> dict:
        """Names appear only after the choice is confirmed (or when it was never blind)."""
        open_, names = bool(c["confirmed"]) or not c["blind"], {v["id"]: v["name_mn"] for v in db.q("SELECT id, name_mn FROM voices")}
        out = []
        for i, e in enumerate(c["entries"]):
            g = db.q("SELECT status, error, duration_s FROM generations WHERE id=?", (e["gid"],))
            g = g[0] if g else {"status": "missing", "error": "Аудио устсан", "duration_s": None}
            out.append({"pos": i, "label": f"{LABELS[i]} хоолой", "status": g["status"], "error": g["error"] if open_ else g["error"] and "Үүсгэж чадсангүй", "url": f"/api/compare/{c['id']}/audio/{i}" if g["status"] == "done" else None,
                        "rating": c["ratings"].get(str(i))} | ({"voice_id": e["voice_id"], "name": names.get(e["voice_id"], "Устгасан хоолой") + (f" [{e['tag']}]" if e["tag"] else "")} if open_ else {}))
        return {"id": c["id"], "created": c["created"], "text": c["text"], "blind": bool(c["blind"]), "confirmed": c["confirmed"], "picked": c["picked"], "note": c["note"], "entries": out}

    @app.post("/api/compare")
    def compare_start(b: CompareIn):
        """The same words, seed and speed at the same loudness, in an order nobody is told."""
        if len({(e.voice_id, e.tag) for e in b.entries}) < len(b.entries):
            raise HTTPException(400, "Нэг хоолойг хоёр удаа сонгосон байна")
        es = [e.model_dump() for e in b.entries]
        for e in es:
            v = db.q("SELECT * FROM voices WHERE id=?", (e["voice_id"],))
            if not v or v[0]["verification"] == "quarantined":
                raise HTTPException(404, "Хоолой олдсонгүй")
            if e["tag"] and e["tag"] not in jobs.emotions(e["voice_id"]):
                raise HTTPException(400, f"{v[0]['name_mn']} хоолойд [{e['tag']}] жишээ бичлэг алга")
            e["voice"] = v[0]
        if b.blind:
            random.SystemRandom().shuffle(es)
        for e in es:
            e["gid"] = jobs.create(text=(f"[{e['tag']}] " if e["tag"] else "") + b.text, voice=e.pop("voice"), settings={"speed": 0.9, "num_step": b.num_step, "lufs": -18, "hidden": True}, name="Харьцуулалт", seed=7)
        cid = new_id()
        db.insert("comparisons", {"id": cid, "created": now(), "text": b.text, "entries": dumps(es), "ratings": "{}", "picked": None, "note": "", "confirmed": None, "blind": int(b.blind)})
        return public(comparison(cid))

    @app.get("/api/compare")
    def compare_list():
        return [public(comparison(r["id"])) for r in db.q("SELECT id FROM comparisons ORDER BY created DESC LIMIT 50")]

    @app.get("/api/compare/{cid}")
    def compare_get(cid: str):
        return public(comparison(cid))

    @app.get("/api/compare/{cid}/audio/{pos}")
    def compare_audio(cid: str, pos: int):
        c = comparison(cid)
        if not 0 <= pos < len(c["entries"]):
            raise HTTPException(404)
        g = gen(c["entries"][pos]["gid"])
        if not g["output_path"]:
            raise HTTPException(404)
        return FileResponse(inside(data, g["output_path"]), media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/api/compare/{cid}/rate")
    def compare_rate(cid: str, b: Rate):
        c = comparison(cid)
        if b.pos >= len(c["entries"]):
            raise HTTPException(400)
        c["ratings"][str(b.pos)] = {"score": b.score, "note": b.note, "at": now()}
        db.update("comparisons", {"id": cid}, {"ratings": dumps(c["ratings"])})
        return public(comparison(cid))

    @app.post("/api/compare/{cid}/confirm")
    def compare_confirm(cid: str, b: Confirm):
        c = comparison(cid)
        if c["confirmed"]:
            raise HTTPException(409, "Сонголт аль хэдийн баталгаажсан")
        if b.picked >= len(c["entries"]):
            raise HTTPException(400)
        db.update("comparisons", {"id": cid}, {"picked": b.picked, "note": b.note, "confirmed": now()})
        return public(comparison(cid))

    # ---------------------------------------------------------------- the user's score, quality page
    @app.put("/api/history/{gid}/vote")
    def vote(gid: str, b: Vote):
        gen(gid)
        if b.score is None and not b.note.strip():
            db.x("DELETE FROM gen_votes WHERE gen_id=?", (gid,))
        else:
            db.x("INSERT OR REPLACE INTO gen_votes VALUES (?,?,?,?)", (gid, b.score, b.note.strip(), now()))
        return {"score": b.score, "note": b.note.strip()}

    def quality_rows(engine: str, voice: str, project: str, since: float, until: float) -> list[dict]:
        sql, a = "SELECT g.*, v.name_mn, v.kind, v.rights, v.commercial_use, v.engine AS vengine, w.score AS human, w.note AS human_note FROM generations g LEFT JOIN voices v ON v.id=g.voice_id LEFT JOIN gen_votes w ON w.gen_id=g.id WHERE g.status IN ('done','failed') AND g.engine!='edit' AND COALESCE(g.settings,'') NOT LIKE '%\"hidden\": true%'", []
        for col, val in (("g.engine", engine), ("g.voice_id", voice), ("g.project_id", project)):
            if val:
                sql += f" AND {col}=?"
                a.append(val)
        if since:
            sql += " AND g.created>=?"
            a.append(since)
        if until:
            sql += " AND g.created<?"
            a.append(until)
        out = []
        for g in db.q(sql + " ORDER BY g.created DESC LIMIT 2000", tuple(a)):
            s, st = json.loads(g["settings"] or "{}"), jobs.eta.stats(g["id"])
            ch = db.q("SELECT c.duration_s d, LENGTH(c.synth_text) n, k.score, k.wer, k.asr, k.flags, k.human FROM chunks c LEFT JOIN chunk_checks k ON k.gen_id=c.generation_id AND k.idx=c.idx AND k.audio_path=c.audio_path WHERE c.generation_id=? AND COALESCE(c.synth_text,'')!=''", (g["id"],))
            hs = [c for c in ch if c["score"] is not None]
            letters, w = sum(c["n"] for c in hs), lambda k: round(sum(c[k] * c["n"] for c in hs) / letters, 4) if hs and letters else None
            sec, sp = g["gen_seconds"] or None, sum(c["d"] or 0 for c in ch)
            fresh = (st.get("chunks") or 0) - (st.get("cache_hits") or 0)
            out.append({"id": g["id"], "name": g["name"], "created": g["created"], "status": g["status"], "error": g["error"], "engine": g["engine"], "voice_id": g["voice_id"], "voice": g["name_mn"], "private_voice": g["kind"] in ("cloned", "trained"),
                        "steps": s.get("num_step") if g["engine"] != "vits_mn" else None, "audio_s": g["duration_s"], "work_s": sec, "rtf": round(sec / g["duration_s"], 3) if sec and g["duration_s"] else None, "wait_s": st.get("wait_s"), "hold_s": st.get("hold_s"),
                        "load_s": st.get("load_s"), "render_s": st.get("render_s"), "listen_s": st.get("listen_s"), "device": st.get("device"), "cer": w("score"), "wer": w("wer"), "asr": hs[0]["asr"] if hs else None, "checked_parts": len(hs), "parts": len(ch),
                        "suspicious": sum(bool(json.loads(c["flags"] or "[]")) and c["human"] != "ok" or c["human"] == "bad" for c in ch) if hs else None, "retries": max(0, (st.get("takes") or 0) - fresh) if st else None,
                        "cache_hits": st.get("cache_hits"), "cache_saved_s": st.get("cache_saved_s"), "pace_cps": round(sum(c["n"] for c in ch) / sp, 1) if sp else None, "peak_vram_mb": st.get("peak_vram_mb"), "max_temp_c": st.get("max_temp_c"),
                        "eta_low_s": st.get("first_low"), "eta_high_s": st.get("first_high"), "human": g["human"], "human_note": g["human_note"], "rights": g["rights"] or "non_commercial" if g["name_mn"] else None})
        return out

    @app.get("/api/quality")
    def quality(engine: str = "", voice: str = "", project: str = "", since: float = 0, until: float = 0):
        rows = quality_rows(engine, voice, project, since, until)
        done = [r for r in rows if r["status"] == "done"]
        col = lambda k, rs=done: [r[k] for r in rs if r[k] is not None]
        total = lambda k: sum(col(k))
        timed = [r for r in done if r["work_s"] and r["audio_s"] and not r["cache_hits"]]  # reused audio would make the speed look better than it is
        votes = col("human", rows)
        by_cer = [(r["cer"], r["audio_s"] or 0) for r in done if r["cer"] is not None]
        return {"rows": rows, "summary": {"jobs": len(rows), "failed": len(rows) - len(done), "audio_s": round(total("audio_s"), 1), "work_s": round(total("work_s"), 1),
                                          "rtf_jobs": len(timed), "rtf": round(sum(r["work_s"] for r in timed) / sum(r["audio_s"] for r in timed), 3) if timed else None,  # real sums, not a mean of ratios
                                          "cer": round(sum(c * a for c, a in by_cer) / sum(a for _, a in by_cer), 4) if by_cer and sum(a for _, a in by_cer) else None, "cer_jobs": len(by_cer), "cache_saved_s": round(total("cache_saved_s"), 1),
                                          "retries": total("retries"), "human_n": len(votes), "human_mean": round(sum(votes) / len(votes), 2) if votes else None}}

    @app.get("/api/quality/export")
    def quality_export(fmt: str = "csv", engine: str = "", voice: str = "", project: str = "", since: float = 0, until: float = 0):
        """Numbers only: no text, names, notes, paths or ids. The user's own voices are all called "own voice"."""
        import time
        keep = ("engine", "steps", "device", "audio_s", "work_s", "rtf", "wait_s", "hold_s", "load_s", "render_s", "listen_s", "cer", "wer", "asr", "checked_parts", "parts", "suspicious", "retries", "cache_hits", "cache_saved_s", "pace_cps", "peak_vram_mb", "max_temp_c",
                "eta_low_s", "eta_high_s", "human", "rights")
        rows = [{"date": time.strftime("%Y-%m-%d", time.localtime(r["created"])), "ok": r["status"] == "done", "voice": "own voice" if r["private_voice"] else r["voice"] or "deleted voice"} | {k: r[k] for k in keep}
                for r in quality_rows(engine, voice, project, since, until)]
        if fmt == "json":
            return Response(json.dumps(rows, ensure_ascii=False, indent=1), media_type="application/json", headers={"Content-Disposition": "attachment; filename=quality.json"})
        if fmt != "csv":
            raise HTTPException(400, "csv, json")
        f = io.StringIO()
        w = csv.DictWriter(f, ["date", "ok", "voice", *keep], restval="N/A")
        w.writeheader()
        w.writerows({k: "N/A" if v is None else v for k, v in r.items()} for r in rows)
        return Response("\ufeff" + f.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=quality.csv"})

    # ---------------------------------------------------------------- suggestions, estimate
    def voice_row(vid: str) -> dict:
        v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
        if not v:
            raise HTTPException(404, "Хоолой олдсонгүй")
        return v[0]

    def estimator(b: SmartIn, v: dict):
        def run(settings: dict) -> dict:
            s = estimate_settings(settings)
            _, rows = jobs.plan(b.text, v, s, b.project_id)
            return jobs.estimate([dict(r) for r in rows], v["id"], s)
        return run

    @app.post("/api/estimate")
    def estimate(b: SmartIn):
        try:
            r = estimator(b, voice_row(b.voice_id))(b.settings)
        except ValueError as e:
            raise HTTPException(400, str(e))
        wait = 0.0
        for x in [jobs.current, jobs.waiting, *list(jobs.q.queue)]:
            if x and (o := jobs.left(x)):
                wait += o["mid_s"]
        return r | {"wait_s": round(wait, 1), "holds": list(jobs.lane.holds.values()), "owner": jobs.lane.state()["owner_text"]}

    @app.post("/api/smart")
    def smart_settings(b: SmartIn):
        v = voice_row(b.voice_id)
        try:
            return smart.suggest(b.text, v, hub.get(v["engine"]).info, b.settings, b.purpose, set(b.locked), estimator(b, v)) | {"purposes": smart.PURPOSE}
        except ValueError as e:
            raise HTTPException(400, str(e))

    # ---------------------------------------------------------------- pronunciation review
    RULE = {"foreign_word": "Гадаад үг", "abbreviation": "Товчлол", "dictionary": "Таны толь", "currency": "Мөнгө", "date": "Огноо", "time": "Цаг", "number": "Тоо", "percent": "Хувь", "unit": "Нэгж", "ordinal": "Дэс тоо", "roman": "Ром тоо", "range": "Тооны муж",
            "number_suffix": "Нөхцөлтэй тоо", "phone": "Утас", "negative": "Хасах тоо", "email": "И-мэйл", "url": "Холбоос", "mixed_script_word": "Холимог үсэг", "guess": "Таамаг", "suffix": "Анхаарах"}
    SILENT = ("quotes", "ellipsis", "unicode_lookalike", "harmony", "case_suffix")  # nothing for the user to decide

    def strange(text: str) -> list[dict]:
        """Things the rules read, but which are probably written wrongly. The writing is never corrected here."""
        out = []
        for m in re.finditer(r"\b(\d{4})[-./](\d{1,2})[-./](\d{1,2})\b", text):
            if not (1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31):
                out.append({"word": m[0], "why": "Ийм огноо байхгүй", "at": m.start()})
        for m in re.finditer(r"\b\d+[а-яёөү]{2,}\b", text, re.I):
            out.append({"word": m[0], "why": "Тоо, нөхцөл хоёр зураасгүй залгасан", "at": m.start()})
        for m in re.finditer(r"\b([A-Za-z][A-Za-z'’]+)-?([а-яёөү]{1,5})\b", text):
            out.append({"word": m[0], "why": "Гадаад үг дээр Монгол нөхцөл залгасан. Дуудлагыг нь сонсоорой", "at": m.start()})
        for m in re.finditer(r"\b[а-яёөү]*[a-z][а-яёөү]+\b|\b[а-яёөү]+[a-z][а-яёөү]*\b", text, re.I):
            if re.search(r"[а-яёөү]", m[0], re.I) and re.search(r"[aceopxy]", m[0]) and len(re.findall(r"[a-z]", m[0], re.I)) <= 2:
                out.append({"word": m[0], "why": "Нэг үгэнд латин, кирилл үсэг холилдсон", "at": m.start()})
        from mn_layer.numbers import BACK_VOWELS, _last_vowel, number_to_words
        for m in re.finditer(r"\b(\d{1,12})-(ийн|ын|ний|ны|аас|ээс|оос|өөс)(?![а-яёөү])", text):
            say = number_to_words(int(m[1]))
            back = _last_vowel(say) in BACK_VOWELS
            if back != (m[2] in ("ын", "ны", "аас", "оос")):
                out.append({"word": m[0], "why": f"«{say}» гэдэг үгэнд энэ нөхцөлийн эгшиг зохицохгүй байж магадгүй", "at": m.start()})
        return out

    @app.post("/api/pronunciation/review")
    def review(b: ReviewIn):
        """Every place where the voice will say something other than the letters: what is written, what will be said, and why. Nothing is applied here."""
        from mn_layer.normalize import spell_latin
        d, pid = jobs.prepare(b.text, b.project_id, b.engine), b.project_id or ""
        past = {r["word"]: r for r in db.q("SELECT * FROM pron_decisions WHERE project_id IN ('',?)", (pid,))}
        items, seen = [], set()

        def add(word, say, rule, sure, why=""):
            if word in seen or not word.strip():
                return
            seen.add(word)
            at = b.text.find(word)
            p = past.get(word)
            items.append({"word": word, "say": say, "kind": RULE.get(rule, "Дүрэм"), "rule": rule, "sure": sure, "why": why, "context": b.text[max(0, at - 30): at + len(word) + 30].replace("\n", " ") if at >= 0 else "", "count": b.text.count(word),
                          "decision": p and p["decision"], "can_edit": len(word) <= 100})
        for c in d["changes"]:
            if c["rule"] in SILENT:
                continue
            add(c["original"], c["replacement"], c["rule"], c["rule"] not in ("guess",))
        unknown = [m[1] for x in d["warnings"] if (m := re.search(r"Танигдаагүй латин үг[^:]*: (\S+)", x))]
        for w in unknown:
            add(w, spell_latin(w), "guess", False, "Толинд байхгүй тул үсгээр нь таамаглана")
        for x in strange(b.text):
            old = next((i for i in items if i["word"] == x["word"]), None)
            if old:
                old["why"] = x["why"]
            else:
                add(x["word"], "", "suffix", False, x["why"])
        return {"items": items[:400], "open": sum(not i["sure"] and not i["decision"] for i in items), "text_unchanged": True}

    @app.post("/api/pronunciation/decide")
    def decide(b: Decide):
        """apply: into the project's or the general dictionary. reject: do not ask again. undo: takes either back."""
        pid, d = b.project_id or "", dict_for(b.project_id)
        old = db.q("SELECT * FROM pron_decisions WHERE project_id=? AND word=?", (pid, b.word))
        if b.decision == "undo":
            if old and old[0]["decision"] == "apply":
                before = old[0]["say"]
                if before:  # what the dictionary said earlier comes back
                    d.set(b.word, before)
                else:
                    d.delete(b.word)
                d.save()
            db.x("DELETE FROM pron_decisions WHERE project_id=? AND word=?", (pid, b.word))
            return {"ok": True}
        before = ""
        if b.decision == "apply":
            e = d.entries.get(b.word) or d.entries.get(b.word.lower())
            before = old[0]["say"] if old and old[0]["decision"] == "apply" else e.say if e else ""
            try:
                d.set(b.word, b.say)
            except ValueError as x:
                raise HTTPException(400, str(x))
            d.save()
        db.x("INSERT OR REPLACE INTO pron_decisions VALUES (?,?,?,?,?)", (pid, b.word, b.decision, before, now()))
        return {"ok": True}

    # ---------------------------------------------------------------- five things only the user can do
    CHECKS = [("mic", "Микрофон", "Микрофоноо сонгож, өрөөний чимээ, дууны түвшингээ шалгана", "R-15.4"), ("record", "30 өгүүлбэр бичих", "Space товчоор бичиж, дахин бичиж, алгасаж үзнэ", "R-15.3"),
              ("clone", "Хоолойгоо хувилах", "Жинхэнэ бичлэгээрээ хоолой үүсгээд сонсоно", "R-13.2"), ("blind", "Нэр нуусан харьцуулалт", "Нэрийг нь харахгүйгээр хоолой сонгоно", "R-20.4"), ("listen", "Сонсголын үнэлгээ", "Дор хаяж 10 аудиог 1–5 оноогоор үнэлнэ", "R-20.6")]

    @app.get("/api/checks")
    def user_checks():
        saved = {r["id"]: json.loads(r["state"]) | {"at": r["at"]} for r in db.q("SELECT * FROM user_checks")}
        mic, rec = saved.get("mic", {}), db.q("SELECT COUNT(DISTINCT sid) n FROM rec_takes WHERE profile_id='default' AND selected=1 AND approved_at IS NOT NULL AND broken IS NULL")[0]["n"]
        used = saved.get("record", {})
        clones = db.q("SELECT id FROM voices WHERE kind='cloned' AND source='microphone'")
        blinds = db.q("SELECT COUNT(*) n FROM comparisons WHERE confirmed IS NOT NULL AND blind=1")[0]["n"]
        rated = db.q("SELECT COUNT(*) n FROM gen_votes WHERE score IS NOT NULL")[0]["n"] + db.q("SELECT COUNT(*) n FROM lab_ratings WHERE naturalness IS NOT NULL")[0]["n"]
        need = [k for k in ("space", "retake", "skip", "resume") if not used.get(k)]
        fact = {"mic": (bool(mic.get("ok")) and not mic.get("simulated"), "Дуурайлгасан микрофон тооцохгүй" if mic.get("simulated") else f"{mic.get('device') or 'Микрофон'}: чимээ {mic.get('floor')} dB, түвшин {round(100 * mic.get('peak', 0))}%" if mic else "Хийгээгүй"),
                "record": (rec >= 30 and not need, f"{rec} / 30 баталсан" + ("" if not need else ". Туршаагүй: " + ", ".join({"space": "Space", "retake": "дахин бичих", "skip": "алгасах", "resume": "үргэлжлүүлэх"}[k] for k in need))),
                "clone": (bool(clones) and bool(saved.get("clone", {}).get("heard")), f"{len(clones)} хоолой микрофоноос" + (", сонссон" if saved.get("clone", {}).get("heard") else ", сонсоогүй") if clones else "Хийгээгүй"),
                "blind": (blinds >= 1, f"{blinds} харьцуулалт баталгаажсан"), "listen": (rated >= 10, f"{rated} / 10 аудио үнэлсэн")}
        return [{"id": i, "title": t, "help": h, "requirement": r, "done": fact[i][0], "evidence": fact[i][1], "at": saved.get(i, {}).get("at")} for i, t, h, r in CHECKS]

    @app.put("/api/checks/{cid}")
    def user_check(cid: str, b: CheckIn):
        if cid not in {c[0] for c in CHECKS} or len(dumps(b.data)) > 2000:
            raise HTTPException(400)
        old = db.q("SELECT state FROM user_checks WHERE id=?", (cid,))
        d = b.data
        if cid == "record" and MIC_FAKE.search(str(d.get("device") or "fake")):
            return {"ok": False}  # practice with a simulated microphone proves nothing
        if cid == "mic":
            d = d | {"simulated": bool(MIC_FAKE.search(str(d.get("device") or "")))}
        db.x("INSERT OR REPLACE INTO user_checks VALUES (?,?,?)", (cid, dumps((json.loads(old[0]["state"]) if old else {}) | d), now()))
        return {"ok": True}
