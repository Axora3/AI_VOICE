"""V2.4 endpoints: finishing presets, ways of checking, second opinion, blind before/after pairs, selected voices."""
from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import defects, master, prosody, quality, revisions
from .db import dumps, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS ab_votes (set_name TEXT, item TEXT, order_ab TEXT, pick TEXT, scores TEXT, note TEXT, at REAL, PRIMARY KEY (set_name, item));
CREATE TABLE IF NOT EXISTS voice_cards (voice_id TEXT PRIMARY KEY, name TEXT, about TEXT, uses TEXT, styles TEXT, age TEXT, rank INTEGER, numbers TEXT, human TEXT, human_at REAL, made REAL)
"""
SCORES = {"pronunciation": "Дуудлага", "natural": "Байгалийн байдал", "clear": "Ойлгомж", "emotion": "Сэтгэл хөдлөл"}


class MasterIn(BaseModel):
    preset: str = Field("", pattern="^(|" + "|".join(master.PRESETS) + ")$")
    off: list[str] = Field(default_factory=list, max_length=8)
    lufs: float | None = Field(None, ge=-30, le=-9)


class VoteIn(BaseModel):
    pick: str = Field(pattern="^(a|b|same|unsure)$")
    scores: dict[str, dict[str, int]] = Field(default_factory=dict)   # {"a": {"natural": 4}, "b": {...}}
    note: str = Field("", max_length=500)


class CardVote(BaseModel):
    verdict: str = Field(pattern="^(best|ok|no|)$")


def register(app: FastAPI, db, data: Path, jobs, inside, evidence: Path) -> None:
    for t in filter(str.strip, SCHEMA.split(";")):
        db.x(t)

    def gen(gid: str) -> dict:
        g = db.q("SELECT * FROM generations WHERE id=?", (gid,)) if re.fullmatch(r"[a-f0-9]{12}", gid) else None
        if not g:
            raise HTTPException(404, "Аудио олдсонгүй")
        return g[0]

    # ---------------------------------------------------------------- finishing
    @app.get("/api/sound")
    def sound():
        """What the page offers. The measured effect of each way of checking comes from the held-out test, not from hope."""
        f = evidence / "v24_quality.json"
        return {"presets": [{"id": k, "name": p["name"], "mn": p["mn"], "about": p["about"], "lufs": p["lufs"]} for k, p in master.PRESETS.items()], "steps": list(master.STEPS),
                "modes": [{"id": k, "name": v} for k, v in quality.MODES.items()], "extra": list(quality.EXTRA), "pauses": {"sentence": prosody.BASE_SENTENCE, "paragraph": prosody.BASE_PARAGRAPH, "range": prosody.RANGE},
                "measured": json.loads(f.read_text(encoding="utf-8")) if f.exists() else None}

    @app.post("/api/history/{gid}/master")
    def remaster(gid: str, b: MasterIn):
        """Another finish for the same speech. Nothing is spoken again and the parts stay as they are."""
        g = gen(gid)
        if g["status"] != "done" or g["engine"] == "edit":
            raise HTTPException(409, "Зөвхөн үүсгэж дууссан аудиог боловсруулна")
        ch = db.q("SELECT audio_path FROM chunks WHERE generation_id=?", (gid,))
        if not ch or any(not (data / (c["audio_path"] or "?")).exists() for c in ch):
            raise HTTPException(409, "Хэсгүүдийн файл алга. Эхлээд бүтнээр нь дахин үүсгэнэ үү")
        keep = data / "outputs" / "originals" / f"{gid}.wav"
        if not keep.exists():
            keep.parent.mkdir(exist_ok=True)
            shutil.copy2(inside(data, g["output_path"]), keep)
        s = json.loads(g["settings"] or "{}") | {"master": b.preset, "master_off": b.off, "lufs": b.lufs}
        db.update("generations", {"id": gid}, {"settings": dumps(s)})
        jobs.finish(gid)
        return info(gid)

    @app.get("/api/history/{gid}/sound")
    def info(gid: str):
        gen(gid)
        r = db.q("SELECT info FROM gen_sound WHERE gen_id=?", (gid,))
        return {"info": json.loads(r[0]["info"]) if r else None, "raw": (data / f"outputs/{gid}_raw.wav").exists()}

    @app.get("/api/history/{gid}/raw")
    def raw(gid: str):
        """The speech before finishing, at the loudness of the finished one: louder always seems better, so a fair comparison needs this."""
        import soundfile as sf
        g, f = gen(gid), data / f"outputs/{gid}_raw.wav"
        if not f.exists():
            raise HTTPException(404, "Боловсруулаагүй аудио")
        out = data / "cache" / "raw" / f"{gid}_{int(g['updated'] * 1000)}.wav"
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            for old in out.parent.glob(f"{gid}_*.wav"):
                old.unlink(missing_ok=True)
            x, sr = sf.read(str(f), dtype="float32")
            y, _ = sf.read(str(inside(data, g["output_path"])), dtype="float32")
            sf.write(str(out), master.match(x, y, sr), sr, subtype="PCM_16")
        return FileResponse(out, media_type="audio/wav")

    # ---------------------------------------------------------------- second opinion
    @app.post("/api/timeline/{gid}/second")
    def second(gid: str):
        """Doubtful parts are heard by the larger Mongolian Whisper. When it understands the text, the doubt of the small recogniser is taken back.
        It runs as its own process, on the GPU only if nobody needs it."""
        from .asr_mn_worker import installed
        from .routes_subs import ROOT
        import os, subprocess, sys
        gen(gid)
        if not installed():
            raise HTTPException(409, "Том яриа таних загвар суугаагүй байна. «Загварын удирдлага»-аас татна уу")
        cur = {(c["idx"], c["audio_path"]): c for c in db.q("SELECT * FROM chunks WHERE generation_id=?", (gid,))}
        todo = [r for r in db.q("SELECT * FROM chunk_checks WHERE gen_id=?", (gid,)) if (r["idx"], r["audio_path"]) in cur and not r["human"] and {"doubt", "missing", "invented", "repeated"} & set(json.loads(r["flags"] or "[]"))][:60]
        if not todo:
            return {"checked": 0, "cleared": 0}
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8", **({} if jobs.idle() else {"MVS_ASR_DEVICE": "cpu"})}
        r = subprocess.run([sys.executable, "-m", "server.asr_mn_worker"], cwd=str(ROOT), env=env, input=json.dumps({"files": [str(data / t["audio_path"]) for t in todo]}).encode(), capture_output=True, timeout=1800)
        if r.returncode:
            raise HTTPException(500, "Том загвар ажилласангүй: " + r.stderr.decode("utf-8", "replace")[-200:])
        n = 0
        for t, h in zip(todo, json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])):
            heard, text = " ".join(x["text"] for x in h), cur[(t["idx"], t["audio_path"])]["synth_text"]
            from .verify import judge
            j = judge(text, heard)
            if j["score"] <= 0.08:
                left = [x for x in json.loads(t["flags"]) if x not in ("doubt", "missing", "invented", "repeated")]
                db.x("UPDATE chunk_checks SET flags=?, heard=?, score=?, wer=?, asr=? WHERE gen_id=? AND idx=? AND audio_path=?", (dumps(left), heard, j["score"], j["wer"], "BuzzASR/mongolian", gid, t["idx"], t["audio_path"]))
                n += 1
        return {"checked": len(todo), "cleared": n}

    # ---------------------------------------------------------------- blind pairs
    def pairs(name: str) -> tuple[Path, list[dict]]:
        d = data / "ab" / name
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", name) or not (d / "pairs.json").exists():
            raise HTTPException(404, "Ийм багц алга")
        return d, json.loads((d / "pairs.json").read_text(encoding="utf-8"))["items"]

    def order(name: str, item: str) -> str:
        r = db.q("SELECT order_ab FROM ab_votes WHERE set_name=? AND item=?", (name, item))
        if r:
            return r[0]["order_ab"]
        o = random.choice(("xy", "yx"))  # drawn once and kept, so a reload never tells which is which
        db.x("INSERT OR IGNORE INTO ab_votes (set_name,item,order_ab) VALUES (?,?,?)", (name, item, o))
        return db.q("SELECT order_ab FROM ab_votes WHERE set_name=? AND item=?", (name, item))[0]["order_ab"]

    @app.get("/api/ab")
    def ab_sets():
        out = []
        for f in sorted((data / "ab").glob("*/pairs.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            v = db.q("SELECT COUNT(*) n FROM ab_votes WHERE set_name=? AND pick IS NOT NULL", (f.parent.name,))[0]["n"]
            out.append({"id": f.parent.name, "name": d["name"], "about": d.get("about", ""), "n": len(d["items"]), "voted": v})
        return out

    @app.get("/api/ab/{name}")
    def ab_items(name: str):
        _, items = pairs(name)
        votes = {r["item"]: r for r in db.q("SELECT * FROM ab_votes WHERE set_name=?", (name,))}
        out = []
        for i in items:
            v = votes.get(i["id"])
            voted = bool(v and v["pick"])
            out.append({"id": i["id"], "text": i["text"], "kind": i.get("kind", ""), "voted": voted, "pick": v["pick"] if voted else None, "scores": json.loads(v["scores"] or "{}") if voted else {},
                        **({"was": {"a": "V2.3.1" if v["order_ab"] == "xy" else "V2.4", "b": "V2.4" if v["order_ab"] == "xy" else "V2.3.1"}, "voice": i.get("voice")} if voted else {})})
        return {"items": out, "scores": SCORES, "summary": ab_summary(name)}

    @app.get("/api/ab/{name}/{item}/{side}")
    def ab_audio(name: str, item: str, side: str):
        d, items = pairs(name)
        i = next((x for x in items if x["id"] == item), None)
        if not i or side not in ("a", "b"):
            raise HTTPException(404)
        which = order(name, item)[side == "b"]
        return FileResponse(inside(d, i["before" if which == "x" else "after"]), media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/api/ab/{name}/{item}")
    def ab_vote(name: str, item: str, b: VoteIn):
        _, items = pairs(name)
        if item not in {x["id"] for x in items}:
            raise HTTPException(404)
        order(name, item)
        sc = {s: {k: max(1, min(5, int(v))) for k, v in m.items() if k in SCORES} for s, m in b.scores.items() if s in ("a", "b")}
        db.x("UPDATE ab_votes SET pick=?, scores=?, note=?, at=? WHERE set_name=? AND item=?", (b.pick, dumps(sc), b.note, now(), name, item))
        return ab_items(name)

    def ab_summary(name: str) -> dict:
        n = {"before": 0, "after": 0, "same": 0, "unsure": 0}
        sums: dict = {"before": {}, "after": {}}
        for r in db.q("SELECT * FROM ab_votes WHERE set_name=? AND pick IS NOT NULL", (name,)):
            side = {"a": "before" if r["order_ab"] == "xy" else "after", "b": "after" if r["order_ab"] == "xy" else "before"}
            n[side.get(r["pick"], r["pick"])] += 1
            for s, m in json.loads(r["scores"] or "{}").items():
                for k, v in m.items():
                    sums[side[s]].setdefault(k, []).append(v)
        return {"votes": n, "total": sum(n.values()), "scores": {w: {k: round(sum(v) / len(v), 2) for k, v in m.items()} for w, m in sums.items()}, "rated": sum(n.values()) > 0}

    # ---------------------------------------------------------------- selected voices
    @app.get("/api/cards")
    def cards():
        out = []
        for r in db.q("SELECT c.*, v.gender, v.engine, v.kind, v.license, v.rights, v.favorite, v.preview_audio, v.identity_id, v.verification FROM voice_cards c JOIN voices v ON v.id=c.voice_id WHERE v.verification!='quarantined' ORDER BY c.rank, c.name"):
            out.append({k: r[k] for k in ("voice_id", "name", "about", "age", "gender", "engine", "kind", "license", "rights", "human", "identity_id")} | {"favorite": bool(r["favorite"]), "uses": json.loads(r["uses"] or "[]"), "styles": json.loads(r["styles"] or "[]"),
                        "numbers": json.loads(r["numbers"] or "{}"), "preview_url": f"/api/cards/{r['voice_id']}/preview" if (data / "voices" / r["voice_id"] / "card.wav").exists() else f"/api/voices/{r['voice_id']}/preview"})
        return out

    @app.get("/api/cards/{vid}/preview")
    def card_preview(vid: str):
        f = data / "voices" / vid / "card.wav"
        if not re.fullmatch(r"[A-Za-z0-9_]{1,60}", vid) or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="audio/wav")

    @app.put("/api/cards/{vid}/vote")
    def card_vote(vid: str, b: CardVote):
        """Only a person's ear makes a voice one of the best."""
        if not db.x("UPDATE voice_cards SET human=?, human_at=? WHERE voice_id=?", (b.verdict or None, now() if b.verdict else None, vid)):
            raise HTTPException(404, "Хоолой олдсонгүй")
        return {"ok": True}
