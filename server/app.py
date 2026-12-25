"""MONGOL VOICE STUDIO — local API + static frontend.

Binds 127.0.0.1 only. No auth, no telemetry, no paid services.
Run: <VoiceStudio venv python> -m server.app   (see Start-Studio.cmd)
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")

from fastapi import FastAPI, File, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from mn_layer.chunker import estimate_seconds  # noqa: E402
from mn_layer.dictionary import PronunciationDictionary  # noqa: E402
from mn_layer.tags import CATALOG, CATEGORIES, STATUS_MN, capability_matrix  # noqa: E402
from server.config import load_config  # noqa: E402
from server.db import DB, dumps, new_id, now  # noqa: E402
from server.engine import ENGINE_INFO, OmniVoiceEngine  # noqa: E402
from server.engine_base import EngineHub  # noqa: E402
from server.engine_vits import VitsEngine  # noqa: E402
from server import master, prosody, quality, revisions  # noqa: E402
from server.jobs import JobManager  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("mvs")

CFG = load_config()
if CFG.get("voicestudio_root"):
    # reuse the upstream `omnivoice` package (Apache-2.0) from the installed VoiceStudio runtime
    sys.path.append(str(Path(CFG["voicestudio_root"]) / "project"))
DATA = Path(CFG["data_dir"])
for sub in ("outputs", "voices", "projects", "exports", "cache", "logs", "uploads"):
    (DATA / sub).mkdir(parents=True, exist_ok=True)

db = DB(DATA / "studio.db")
engine = OmniVoiceEngine(CFG["omnivoice_model_dir"], device=CFG.get("device") or None,
                         idle_unload_s=int(CFG.get("idle_unload_s", 900)), dtype=CFG.get("dtype") or None)
gdict = PronunciationDictionary(DATA / "dictionary.json")
hub = EngineHub(engine, VitsEngine())
jobs = JobManager(db, hub, DATA, gdict)

from server import scheduler, thermal  # noqa: E402
monitor = jobs.monitor = thermal.Monitor(db, DATA, jobs.lane, on_note=jobs._note)
sched = scheduler.Scheduler(db, jobs, start=False)

app = FastAPI(title=CFG["app_name"], version="2.5.0",
              description="MONGOL VOICE STUDIO local API (127.0.0.1 only, no auth).")

MAX_BODY = 25 * 1024 * 1024
BIG_UPLOAD = re.compile(r"/api/cinema/[a-f0-9]{12}/(?:video/add|lines/[a-f0-9]{12}/audio)")
IDENTITY_THRESHOLD = float(CFG.get("identity_threshold", 0.46))  # ECAPA cos  # calibrated: docs/VOICE_IDENTITY_REPORT.md
ALLOWED_ORIGINS = {f"http://127.0.0.1:{CFG['port']}", f"http://localhost:{CFG['port']}"}
SAFE_NAME = re.compile(r"[^\w\-. ]+", re.UNICODE)


@app.middleware("http")
async def guard(request: Request, call_next):
    # request size limit
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY and request.url.path not in ("/api/dub/upload", "/api/projects/import", "/api/cinema/open") and not BIG_UPLOAD.fullmatch(request.url.path):  # these stream to the disk, each with its own limit
        return JSONResponse({"detail": "Хүсэлт хэт том"}, status_code=413)
    # host check (DNS rebinding) + origin check for state-changing requests (CSRF from other sites)
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Зөвхөн localhost"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "Гадны origin-оос хориглосон"}, status_code=403)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"  # ask every time (the answer is 304 when nothing changed): after an update no old file is mixed with new ones
    return resp


def safe_filename(name: str, default: str = "audio") -> str:
    name = SAFE_NAME.sub("_", name or "").strip(" ._")[:80]
    return name or default


def inside(base: Path, rel: str) -> Path:
    p = (base / rel).resolve()
    if base.resolve() not in p.parents and p != base.resolve():
        raise HTTPException(400, "Буруу зам")
    return p


def ffmpeg() -> str | None:
    p = CFG.get("ffmpeg")
    if p and Path(p).exists():
        return p
    return shutil.which("ffmpeg")


# ================================================================ system
BUILD = max(int(p.stat().st_mtime) for p in (ROOT / "frontend").iterdir())  # an open page compares it and says when the studio was updated under it


@app.get("/api/health")
def health():
    st = engine.status()
    return {"ok": True, "app": CFG["app_name"], "version": app.version, "build": BUILD, "engine": ENGINE_INFO["id"], "engine_loaded": st.loaded,
            "device": st.device, "dtype": st.dtype, "current_job": jobs.current, "notice": jobs.notice, "device_pref": engine.device_pref or "", "queue": jobs.q.qsize() + (1 if jobs.waiting else 0), "gpu_line": jobs.lane.state(),
            "offline": os.environ.get("HF_HUB_OFFLINE") == "1", "ffmpeg": bool(ffmpeg())}


@app.get("/api/hardware")
def hardware():
    r = monitor.last
    out = {"gpu": r and {k: r[k] for k in ("name", "vram_total_mb", "vram_used_mb", "util", "temp_c", "power_w", "fan_pct")}, "gpu_hot": monitor.guard.hot, "gpu_warn": monitor.guard.warned}
    try:
        import psutil
        vm = psutil.virtual_memory()
        du = psutil.disk_usage(str(DATA))
        out.update(cpu_percent=psutil.cpu_percent(interval=0.2), ram_total_gb=round(vm.total / 1e9, 1),
                   ram_used_gb=round(vm.used / 1e9, 1), disk_free_gb=round(du.free / 1e9, 1))
    except Exception:
        pass
    st = engine.status()
    out["engine"] = {"loaded": st.loaded, "device": st.device, "dtype": st.dtype, "load_seconds": st.load_seconds}
    return out


@app.post("/api/engine/load")
def engine_load():
    engine.load()
    return health()


@app.post("/api/engine/unload")
def engine_unload():
    if not jobs.free():
        raise HTTPException(409, "Ажил явагдаж байна")
    hub.unload_all()
    return health()


@app.get("/api/engines")
def engines():
    return [e.info | {"license_info": e.license_info(), "health": e.health_check(), "voices": db.q("SELECT COUNT(*) n FROM voices WHERE engine=? AND verification='verified'", (k,))[0]["n"]}
            for k, e in hub.engines.items()]


def may_sell(v: dict) -> bool:
    """Commercial Mode: decided on the server from the documented rights (routes_v22)."""
    return bool(v["commercial_use"]) and bool(hub.get(v["engine"]).info["commercial_use"]) and _rights_ok(v)


@app.get("/api/models")
def models():
    lic = json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
    for m in lic:
        p = CFG.get(m.get("path_key", ""), "")
        m["installed"] = bool(p and Path(p).exists()) or bool(m.get("cache") and (Path.home() / ".cache" / "mongol-voice-studio" / m["cache"]).exists())
    return lic


# ================================================================ text tools
class TextIn(BaseModel):
    text: str = Field(max_length=200_000)
    project_id: str | None = None
    engine: str = Field("omnivoice", pattern="^[a-z_]{2,20}$")
    voice_id: str = Field("", max_length=60)
    language: str = Field("mn", pattern="^[a-z]{2}$")


@app.post("/api/text/prepare")
def text_prepare(body: TextIn):
    p = jobs.prepare(body.text, body.project_id, body.engine, jobs.emotions(body.voice_id), body.language, jobs.recorded(body.voice_id))
    p["stats"] = {"chars": len(body.text), "words": len(body.text.split()),
                  "estimated_seconds": estimate_seconds(p["normalized"])}
    return p


@app.get("/api/tags")
def tags():
    return {"categories": CATEGORIES, "status_labels": STATUS_MN, "matrix": capability_matrix(),
            "tags": [{"tag": k, **v} for k, v in CATALOG.items()]}


@app.post("/api/import/text")
async def import_text(file: UploadFile = File(...)):
    raw = await file.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise HTTPException(413, "Файл хэт том")
    name = (file.filename or "").lower()
    if name.endswith(".txt"):
        text = raw.decode("utf-8-sig", errors="replace")
    elif name.endswith(".srt"):
        lines = raw.decode("utf-8-sig", errors="replace").splitlines()
        text = "\n".join(l for l in lines if l.strip() and not l.strip().isdigit() and "-->" not in l)
    elif name.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                xml = z.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError):
            raise HTTPException(400, "DOCX файл уншигдсангүй")
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        root = ET.fromstring(xml)
        paras = ["".join(t.text or "" for t in p.iter(f"{{{ns['w']}}}t")) for p in root.iter(f"{{{ns['w']}}}p")]
        text = "\n\n".join(p for p in paras if p.strip())
    else:
        raise HTTPException(400, "Зөвхөн TXT, DOCX, SRT")
    return {"text": text, "chars": len(text)}


# ================================================================ dictionary
class DictEntry(BaseModel):
    word: str = Field(min_length=1, max_length=100)
    say: str = Field(min_length=1, max_length=200)
    case_sensitive: bool = False
    whole_word: bool = True
    note: str = Field("", max_length=200)
    cat: str = Field("", max_length=10)


def _dict_for(project_id: str | None) -> PronunciationDictionary:
    if not project_id:
        return gdict
    if not re.fullmatch(r"[a-f0-9]{12}", project_id):
        raise HTTPException(400, "Буруу project id")
    return PronunciationDictionary(DATA / "projects" / project_id / "dictionary.json")


@app.get("/api/dictionary")
def dict_list(project_id: str | None = None):
    return [e.__dict__ for e in _dict_for(project_id).entries.values()]


@app.post("/api/dictionary")
def dict_set(e: DictEntry, project_id: str | None = None):
    d = _dict_for(project_id)
    try:
        d.set(e.word, e.say, case_sensitive=e.case_sensitive, whole_word=e.whole_word, note=e.note, cat=e.cat)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    d.save(f"«{e.word}» хадгалсан")
    return {"ok": True}


@app.delete("/api/dictionary/{word}")
def dict_delete(word: str, project_id: str | None = None):
    d = _dict_for(project_id)
    ok = d.delete(word)
    if ok:
        d.save(f"«{word}» хассан")
    return {"ok": ok}


@app.get("/api/dictionary/export")
def dict_export(fmt: str = "json", project_id: str | None = None):
    d = _dict_for(project_id)
    if fmt == "csv":
        return Response(d.dump_csv(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=dictionary.csv"})
    return Response(d.dump_json(), media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=dictionary.json"})


@app.post("/api/dictionary/import")
async def dict_import(file: UploadFile = File(...), project_id: str | None = None):
    raw = (await file.read(2_000_000)).decode("utf-8-sig", errors="replace")
    d = _dict_for(project_id)
    try:
        n = d.load_csv(raw) if (file.filename or "").lower().endswith(".csv") else d.load_json(raw)
    except Exception as ex:
        raise HTTPException(400, f"Импорт амжилтгүй: {ex}")
    d.save(f"{n} үг импортолсон")
    return {"imported": n}


@app.post("/api/dictionary/undo")
def dict_undo(project_id: str | None = None):
    d = _dict_for(project_id)
    try:
        return {"undone": d.undo()}
    except LookupError as ex:
        raise HTTPException(409, str(ex))


class TryIn(BaseModel):
    say: str = Field(min_length=1, max_length=200)
    voice_id: str


@app.post("/api/dictionary/try")
def dict_try(b: TryIn):
    """Speaks one word the way it is written here, without touching the dictionary or the history."""
    v = db.q("SELECT * FROM voices WHERE id=?", (b.voice_id,))
    if not v:
        raise HTTPException(404, "Хоолой олдсонгүй")
    try:
        gid = jobs.create(text=f"{b.say.strip().rstrip('.')}.", voice=v[0], settings={"num_step": 24, "hidden": True, "speed": 0.9}, name="Дуудлага сонсох", seed=5)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    return {"id": gid}


# ================================================================ voices
VOICE_FIELDS = {"name_mn", "gender", "description", "use_cases", "categories", "favorite", "quality_score"}


def _peaks(wav: Path, n: int, cache: Path) -> list[int]:
    """0-100 peak per slice of the real audio; cached, refreshed when the audio changes."""
    st = wav.stat()
    key = [n, st.st_mtime_ns, st.st_size]
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
        if d["key"] == key:
            return d["peaks"]
    except (OSError, ValueError, KeyError):
        pass
    import numpy as np
    import soundfile as sf
    w, _ = sf.read(str(wav), dtype="float32", always_2d=True)
    w = np.abs(w[:, 0])
    edges = np.linspace(0, len(w), n + 1).astype(int)
    p = np.array([w[a:b].max() if b > a else 0.0 for a, b in zip(edges, edges[1:])])
    peaks = [int(x) for x in np.round(p / max(float(p.max()), 1e-6) * 100)]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"key": key, "peaks": peaks}), encoding="utf-8")
    return peaks


def _voice_out(v: dict) -> dict:
    rel = v.get("preview_audio") or v.get("ref_audio")
    try:
        v["peaks"] = _peaks(inside(DATA, rel), 40, DATA / "cache" / "peaks" / f"v_{v['id']}.json") if rel else None
    except Exception:
        v["peaks"] = None  # the UI then shows no waveform instead of an invented one
    for k in ("use_cases", "categories"):
        v[k] = json.loads(v[k] or "[]")
    v["favorite"] = bool(v["favorite"])
    v["emotions"] = sorted(jobs.emotions(v["id"]))
    v["rights"] = v.get("rights") or "non_commercial"
    v["sellable"] = may_sell(v)
    v["recorded"] = bool(v.get("ref_audio"))  # speaks from a recording: style instructions do not reach it
    v["commercial_use"] = bool(v["commercial_use"])
    v["preview_url"] = f"/api/voices/{v['id']}/preview" if v.get("preview_audio") or v.get("ref_audio") else None
    return v


@app.get("/api/voices")
def voices(q: str = "", gender: str = "", category: str = "", favorite: bool = False,
           commercial_only: bool = False, include_quarantined: bool = False):
    rows = [_voice_out(v) for v in db.q("SELECT * FROM voices ORDER BY favorite DESC, quality_score DESC, name_mn")]
    out = []
    for v in rows:
        if v["kind"] == "design_preset":
            continue
        if not include_quarantined and v["verification"] == "quarantined":
            continue
        if q and q.lower() not in (v["name_mn"] + " " + (v["description"] or "")).lower():
            continue
        if gender and v["gender"] != gender:
            continue
        if category and category not in v["categories"] and category not in v["use_cases"]:
            continue
        if favorite and not v["favorite"]:
            continue
        if commercial_only and not v["commercial_use"]:
            continue
        out.append(v)
    return out


@app.get("/api/voices/{vid}/preview")
def voice_preview(vid: str):
    v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
    if not v:
        raise HTTPException(404)
    rel = v[0]["preview_audio"] or v[0]["ref_audio"]
    if not rel:
        raise HTTPException(404, "Preview байхгүй")
    return FileResponse(inside(DATA, rel), media_type="audio/wav")


class VoicePatch(BaseModel):
    name_mn: str | None = Field(None, max_length=80)
    gender: str | None = Field(None, max_length=20)
    description: str | None = Field(None, max_length=500)
    use_cases: list[str] | None = None
    categories: list[str] | None = None
    favorite: bool | None = None
    quality_score: float | None = None


@app.patch("/api/voices/{vid}")
def voice_patch(vid: str, p: VoicePatch):
    row = {k: (dumps(v) if isinstance(v, list) else int(v) if isinstance(v, bool) else v)
           for k, v in p.model_dump(exclude_none=True).items() if k in VOICE_FIELDS}
    if not row or not db.update("voices", {"id": vid}, row):
        raise HTTPException(404)
    return _voice_out(db.q("SELECT * FROM voices WHERE id=?", (vid,))[0])


@app.delete("/api/voices/{vid}")
def voice_delete(vid: str):
    v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
    if not v:
        raise HTTPException(404)
    if v[0]["kind"] not in ("cloned", "designed", "donated", "native", "trained"):
        raise HTTPException(400, "Энэ хоолойг устгах боломжгүй")
    db.x("DELETE FROM voices WHERE id=?", (vid,))
    return {"ok": True}


@app.post("/api/voices/clone")
async def voice_clone(file: UploadFile = File(...), name_mn: str = "", ref_text: str = "",
                      consent: str = "", gender: str = "", denoise: bool = False, source: str = ""):
    """Zero-shot clone from a reference clip. `consent` must be 'own' or 'owner_permission'."""
    if consent not in ("own", "owner_permission"):
        raise HTTPException(400, "Хоолойн эзэмшигчийн зөвшөөрлийг баталгаажуулна уу")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".webm"):
        raise HTTPException(400, "WAV, MP3, FLAC, M4A, OGG, WEBM файл оруулна уу")
    raw = await file.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise HTTPException(413, "Файл хэт том")
    vid = new_id()
    vdir = DATA / "voices" / vid
    vdir.mkdir(parents=True)
    src = vdir / f"source{ext}"
    src.write_bytes(raw)
    ref = vdir / "reference.wav"
    ff = ffmpeg()
    if ext != ".wav" or ff:
        if not ff:
            raise HTTPException(500, "FFmpeg олдсонгүй")
        # 24 kHz mono, trim leading/trailing silence, cap at 20 s (zero-shot needs a short clip)
        r = subprocess.run([ff, "-nostdin", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-t", "20",
                            "-af", ("afftdn=nr=12:nf=-35," if denoise else "") + "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_threshold=-45dB:stop_duration=0.6",
                            str(ref)], capture_output=True, timeout=120)
        if r.returncode != 0:
            raise HTTPException(400, "Аудиог хөрвүүлж чадсангүй")
    else:
        shutil.copy(src, ref)
    from server.audio_check import inspect
    report = inspect(ref)
    if report["duration_s"] < 3:
        shutil.rmtree(vdir, ignore_errors=True)
        raise HTTPException(400, "Reference хэт богино (3 секундээс дээш шаардлагатай)")
    db.insert("voices", {"id": vid, "name_mn": name_mn or "Миний хоолой", "gender": gender or None, "language": "mn",
                         "description": "Хэрэглэгчийн зөвшөөрөлтэй бичлэгээс zero-shot clone",
                         "use_cases": "[]", "categories": "[]", "engine": "omnivoice", "kind": "cloned",
                         "ref_audio": f"voices/{vid}/reference.wav", "ref_text": ref_text or None,
                         "license": "Хоолой: хэрэглэгчийн өөрийн/зөвшөөрөлтэй; Model: CC-BY-NC",
                         "source": "microphone" if source == "microphone" else "user upload", "consent": consent, "commercial_use": 0,
                         "verification": "unverified", "created": now()})
    # speaker embedding: warn if this reference is (nearly) the same speaker as an existing voice
    report["similar_voices"] = []
    try:
        import numpy as np_
        from server import speaker
        others = db.q("SELECT id, name_mn, ref_audio FROM voices WHERE id!=? AND ref_audio IS NOT NULL", (vid,))
        missing = [v for v in others if not (DATA / "voices" / v["id"] / "embedding.npy").exists()]
        embs = speaker.embed_many([ref] + [inside(DATA, v["ref_audio"]) for v in missing])  # one CPU subprocess
        e = embs[0]
        for v, ev in zip(missing, embs[1:]):
            if ev is not None:
                np_.save(DATA / "voices" / v["id"] / "embedding.npy", ev)
        if e is not None:
            np_.save(DATA / "voices" / vid / "embedding.npy", e)
            for v in others:
                ep = DATA / "voices" / v["id"] / "embedding.npy"
                if ep.exists():
                    s = float(e @ np_.load(ep))
                    if s >= IDENTITY_THRESHOLD:
                        report["similar_voices"].append({"id": v["id"], "name_mn": v["name_mn"], "similarity": round(s, 3)})
            report["similar_voices"].sort(key=lambda x: -x["similarity"])
            if report["similar_voices"]:
                report["warnings"].append("Сан дахь өөр хоолойтой ижил хүн байж магадгүй — давхардлыг шалгана уу")
        else:
            report["speaker_check"] = "unavailable: " + str(speaker.status()["error"])
    except Exception as ex:  # embedding is advisory
        log.warning("embedding failed: %s", ex)
    return {"voice": _voice_out(db.q("SELECT * FROM voices WHERE id=?", (vid,))[0]), "inspection": report}


CONSISTENCY_TEXTS = [
    "Өнөөдөр бид шинэ төслийнхөө талаар ярилцах болно.",
    "Чи энэ номыг уншсан уу? Үнэхээр сонирхолтой түүх байна.",
    "Хотын гудамжаар бороо асгарч, хүмүүс гэр гэртээ яарав.",
]


@app.post("/api/voices/{vid}/consistency")
def consistency_start(vid: str):
    """Render 3 unseen sentences with this voice; GET returns WavLM similarity of each to the reference."""
    v = db.q("SELECT * FROM voices WHERE id=?", (vid,))
    if not v or not v[0]["ref_audio"]:
        raise HTTPException(404, "Reference-тэй хоолой олдсонгүй")
    ids = [jobs.create(text=t, voice=v[0], settings={"speed": 0.9, "num_step": 32}, name=f"Consistency {v[0]['name_mn']} #{i + 1}",
                       seed=2024 + i) for i, t in enumerate(CONSISTENCY_TEXTS)]
    p = DATA / "voices" / vid / "consistency.json"
    p.write_text(json.dumps({"ids": ids}), encoding="utf-8")
    return {"ids": ids}


@app.get("/api/voices/{vid}/consistency")
def consistency_result(vid: str):
    if not re.fullmatch(r"[\w]{1,40}", vid):
        raise HTTPException(400)
    p = DATA / "voices" / vid / "consistency.json"
    if not p.exists():
        raise HTTPException(404, "Тест эхлүүлээгүй")
    ids = json.loads(p.read_text(encoding="utf-8"))["ids"]
    v = db.q("SELECT * FROM voices WHERE id=?", (vid,))[0]
    from server import speaker
    gens = []
    for gid in ids:
        g = db.q("SELECT status, output_path, error FROM generations WHERE id=?", (gid,))
        gens.append((gid, g[0] if g else {"status": "missing", "output_path": None, "error": None}))
    sims_by_id: dict[str, float | None] = {}
    if all(g["status"] == "done" for _, g in gens):  # embed once, in one CPU subprocess
        embs = speaker.embed_many([inside(DATA, v["ref_audio"])] + [inside(DATA, g["output_path"]) for _, g in gens])
        ref = embs[0]
        for (gid, _), e in zip(gens, embs[1:]):
            sims_by_id[gid] = round(float(ref @ e), 3) if ref is not None and e is not None else None
    out = [{"id": gid, "status": g["status"], "error": g.get("error"), "similarity": sims_by_id.get(gid),
            "audio_url": f"/api/history/{gid}/audio" if g["output_path"] else None} for gid, g in gens]
    sims = [o["similarity"] for o in out if o["similarity"] is not None]
    res = {"items": out, "mean": round(sum(sims) / len(sims), 3) if sims else None, "threshold": IDENTITY_THRESHOLD,
           "speaker_model": speaker.status()}
    if len(sims) == len(out):
        res["consistent"] = min(sims) >= IDENTITY_THRESHOLD
        db.update("voices", {"id": vid}, {"embedding_sim": res["mean"]})
    return res


class DesignIn(BaseModel):
    instruct: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=500)
    variants: int = Field(2, ge=1, le=4)


@app.post("/api/voices/design")
def voice_design(body: DesignIn):
    """Voice design via OmniVoice instruct (gender/age/pitch/whisper). Each variant = different seed."""
    from omnivoice.models.omnivoice import _resolve_instruct
    try:
        instruct = _resolve_instruct(body.instruct)
    except ValueError as e:
        raise HTTPException(400, f"Дэмжигдээгүй тайлбар: {e}")
    pid = "preset_" + re.sub(r"[^a-z]+", "_", instruct.lower()).strip("_")[:40]
    if not db.q("SELECT id FROM voices WHERE id=?", (pid,)):
        db.insert("voices", {"id": pid, "name_mn": f"Design: {instruct}", "kind": "design_preset", "engine": "omnivoice",
                             "instruct": instruct, "license": "Синтетик — CC-BY-NC", "consent": "synthetic",
                             "commercial_use": 0, "verification": "unverified", "created": now()})
    v = db.q("SELECT * FROM voices WHERE id=?", (pid,))[0]
    import random
    ids = [jobs.create(text=body.text, voice=v, settings={"speed": 0.9, "num_step": 32}, name=f"Design {instruct}",
                       seed=random.randint(0, 2**31 - 1)) for _ in range(body.variants)]
    return {"ids": ids}


class FromGen(BaseModel):
    generation_id: str
    name_mn: str = Field(min_length=1, max_length=80)


@app.post("/api/voices/from-generation")
def voice_from_generation(body: FromGen):
    g = db.q("SELECT * FROM generations WHERE id=?", (body.generation_id,))
    if not g or not g[0]["output_path"]:
        raise HTTPException(404)
    g = g[0]
    src_voice = db.q("SELECT * FROM voices WHERE id=?", (g["voice_id"],))
    if not src_voice or src_voice[0]["kind"] != "design_preset":
        raise HTTPException(400, "Зөвхөн voice design үр дүнг хадгална")
    vid = new_id()
    (DATA / "voices" / vid).mkdir(parents=True)
    shutil.copy(inside(DATA, g["output_path"]), DATA / "voices" / vid / "reference.wav")
    sv = src_voice[0]
    gender = "эмэгтэй" if "female" in (sv["instruct"] or "") else "эрэгтэй" if "male" in (sv["instruct"] or "") else None
    db.insert("voices", {"id": vid, "name_mn": body.name_mn, "gender": gender, "language": "mn",
                         "description": f"OmniVoice voice design ({sv['instruct']}, seed {g['seed']}) — синтетик",
                         "use_cases": "[]", "categories": "[]", "engine": "omnivoice", "kind": "designed",
                         "instruct": sv["instruct"], "seed": g["seed"], "ref_audio": f"voices/{vid}/reference.wav",
                         "ref_text": g["normalized_text"], "preview_audio": f"voices/{vid}/reference.wav",
                         "license": "Синтетик (OmniVoice voice design) — CC-BY-NC, арилжааны бус",
                         "source": f"generation {g['id']}", "consent": "synthetic", "commercial_use": 0,
                         "verification": "unverified", "created": now()})
    return _voice_out(db.q("SELECT * FROM voices WHERE id=?", (vid,))[0])


# ================================================================ generation
class GenIn(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    voice_id: str
    project_id: str | None = None
    name: str | None = Field(None, max_length=120)
    variants: int = Field(1, ge=1, le=4)
    speed: float = Field(0.9, ge=0.6, le=1.5)
    num_step: int = Field(32, ge=8, le=48)
    guidance_scale: float = Field(2.0, ge=1.0, le=4.0)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    sentence_pause_ms: int | None = Field(None, ge=0, le=3000)   # None: the usual one of the chosen rhythm
    paragraph_pause_ms: int | None = Field(None, ge=0, le=5000)
    rhythm: str = Field("heard", pattern="^(heard|old)$")        # heard: pauses are measured and completed; old: as before V2.4
    volume_db: float = Field(0.0, ge=-20, le=6)
    max_chars: int = Field(260, ge=60, le=600)
    pace_cps: float = Field(0.0, ge=0, le=25)
    language: str = Field("mn", pattern="^(mn|en|ru|ko|ja|zh)$")
    temperature: float = Field(5.0, ge=0, le=10)
    verify: bool = False                              # before V2.4: listen with the recogniser, read a suspicious part again
    quality: str | None = Field(None, pattern="^(off|critical|smart|max)$")  # V2.4, wins over `verify`
    retakes: int = Field(1, ge=0, le=5)               # at most this many extra readings of a part
    master: str = Field("", pattern="^(|" + "|".join(master.PRESETS) + ")$")
    master_off: list[str] = Field(default_factory=list, max_length=8)
    pitch: float = Field(0.0, ge=-6, le=6)            # semitones, applied to the finished audio
    lufs: float | None = Field(None, ge=-30, le=-9)   # loudness target; None keeps the peak level
    commercial: bool = False
    reuse_from: str | None = Field(None, pattern="^[a-f0-9]{12}$")  # keep the parts that did not change since this one
    start: str = Field("now", pattern="^(now|at|idle)$")
    run_at: float | None = None                       # start="at": seconds since 1970
    missed: str = Field("ask", pattern="^(ask|skip|run)$")


@app.post("/api/generate")
def generate(body: GenIn):
    v = db.q("SELECT * FROM voices WHERE id=?", (body.voice_id,))
    if not v:
        raise HTTPException(404, "Хоолой олдсонгүй")
    v = v[0]
    if body.commercial and not may_sell(v):
        raise HTTPException(403, "Энэ хоолойг арилжаанд ашиглах эрхгүй, эсвэл эрхийн асуулт нь нээлттэй байна. Тохиргооны «Арилжааны эрх» хэсгийг үзнэ үү.")
    settings = body.model_dump(exclude={"text", "voice_id", "project_id", "name", "variants", "seed", "reuse_from", "start", "run_at", "missed"})
    for k, (new, old_) in {"sentence_pause_ms": (prosody.BASE_SENTENCE, 250), "paragraph_pause_ms": (prosody.BASE_PARAGRAPH, 700)}.items():
        settings[k] = settings[k] if settings[k] is not None else new if body.rhythm == "heard" else old_
    import random
    if body.start != "now":
        try:
            sched.check(body.start, body.run_at, body.missed)
        except ValueError as e:
            raise HTTPException(400, str(e))
    old = db.q("SELECT seed FROM generations WHERE id=? AND voice_id=?", (body.reuse_from, body.voice_id)) if body.reuse_from else None
    base_seed = body.seed if body.seed is not None else old[0]["seed"] if old and old[0]["seed"] is not None else random.randint(0, 2**31 - 1)
    ids, first = [], None
    for i in range(body.variants):
        gid = jobs.create(text=body.text, voice=v, settings=settings, project_id=body.project_id,
                          name=(body.name or None) and (body.name + (f" #{i+1}" if body.variants > 1 else "")),
                          variant_of=first, seed=base_seed + i * 1000, start=body.start == "now")
        if body.start != "now":
            sched.add(gid, body.start, body.run_at, body.missed)
        first = first or gid
        ids.append(gid)
    return {"ids": ids}


def _gen_out(g: dict) -> dict:
    g["settings"] = json.loads(g["settings"] or "{}")
    g["audio_url"] = f"/api/history/{g['id']}/audio" if g.get("output_path") else None
    g["favorite"] = bool(g["favorite"])
    return g


@app.get("/api/jobs/{gid}")
def job(gid: str):
    g = db.q("SELECT * FROM generations WHERE id=?", (gid,))
    if not g:
        raise HTTPException(404)
    g = _gen_out(g[0])
    g["elapsed_s"] = round(time.time() - jobs.started, 1) if jobs.current == gid and jobs.started else None
    g["chunks"] = db.q("SELECT idx,text,synth_text,COALESCE(shown,text) AS shown,COALESCE(locked,0) AS locked,status,duration_s,error,pause_after_ms,gap_ms,speaker,voice_id,take,instruct,emotion,line FROM chunks "
                       "WHERE generation_id=? ORDER BY idx", (gid,))
    speakers = sorted({c["speaker"] for c in g["chunks"] if c["speaker"]})
    g["left"] = jobs.left(gid)
    g["stats"] = jobs.eta.stats(gid)
    g["tracks"] = [{"speaker": sp, "url": f"/api/history/{gid}/tracks/{i}"} for i, sp in enumerate(speakers)
                   if (DATA / "outputs" / f"{gid}_track{i}.wav").exists()]
    return g


class DialogueLine(BaseModel):
    speaker: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=20_000)
    line: int | None = Field(None, ge=0)              # scene number
    speed: float | None = Field(None, ge=0.6, le=1.5)  # overrides the speaker for this line
    pause_ms: int | None = Field(None, ge=0, le=8000)


class Speaker(BaseModel):
    voice_id: str
    speed: float = Field(0.9, ge=0.6, le=1.5)
    volume_db: float = Field(0.0, ge=-20, le=6)
    pause_ms: int = Field(400, ge=0, le=5000)
    tone: str = Field("", max_length=40)              # default emotion or tone tag of this speaker


class DialogueIn(BaseModel):
    lines: list[DialogueLine] = Field(min_length=1, max_length=2000)
    speakers: dict[str, Speaker]
    project_id: str | None = None
    name: str | None = Field(None, max_length=120)
    num_step: int = Field(32, ge=8, le=48)
    guidance_scale: float = Field(2.0, ge=1.0, le=4.0)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    sentence_pause_ms: int = Field(prosody.BASE_SENTENCE, ge=0, le=3000)
    volume_db: float = Field(0.0, ge=-20, le=6)
    lufs: float | None = Field(None, ge=-30, le=-9)
    verify: bool = False
    quality: str | None = Field(None, pattern="^(off|critical|smart|max)$")
    retakes: int = Field(1, ge=0, le=5)
    master: str = Field("", pattern="^(|" + "|".join(master.PRESETS) + ")$")
    master_off: list[str] = Field(default_factory=list, max_length=8)
    scenes: bool = False                              # lines are scenes of one narration (TOON ARCHIVE)
    commercial: bool = False


@app.post("/api/dialogue")
def dialogue(body: DialogueIn):
    if len(body.speakers) > 50:
        raise HTTPException(400, "Хэт олон яригч")
    for name, sp in body.speakers.items():
        v = db.q("SELECT commercial_use, engine, verification, rights FROM voices WHERE id=?", (sp.voice_id,))
        if not v:
            raise HTTPException(404, f"'{name}' яригчийн хоолой олдсонгүй")
        if body.commercial and not may_sell(v[0]):
            raise HTTPException(403, f"'{name}' яригчийн хоолойг арилжаанд ашиглах эрхгүй.")
    import random
    seed = body.seed if body.seed is not None else random.randint(0, 2**31 - 1)
    try:
        gid = jobs.create_dialogue(lines=[l.model_dump() for l in body.lines],
                                   speakers={k: v.model_dump() for k, v in body.speakers.items()},
                                   settings=body.model_dump(include={"num_step", "guidance_scale", "sentence_pause_ms", "volume_db", "lufs", "scenes", "verify", "quality", "retakes", "master", "master_off"}),
                                   project_id=body.project_id, name=body.name, seed=seed)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": gid}


@app.get("/api/history/{gid}/tracks/{i}")
def track(gid: str, i: int, download: bool = False):
    if not re.fullmatch(r"[a-f0-9]{12}", gid):
        raise HTTPException(400)
    p = DATA / "outputs" / f"{gid}_track{int(i)}.wav"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/wav", filename=f"{gid}_track{i}.wav" if download else None)


@app.post("/api/jobs/{gid}/cancel")
def job_cancel(gid: str):
    jobs.request_cancel(gid)
    return {"ok": True}


class RetryIn(BaseModel):
    chunks: list[int] | None = None
    all: bool = False


@app.post("/api/jobs/{gid}/retry")
def job_retry(gid: str, body: RetryIn | None = None):
    body = body or RetryIn()
    if not db.q("SELECT id FROM generations WHERE id=?", (gid,)):
        raise HTTPException(404)
    return {"ok": True, "parts": jobs.enqueue(gid, only_failed=not body.all, chunk_idx=body.chunks)}


# ================================================================ history
@app.get("/api/history")
def history(q: str = "", project_id: str = "", status: str = "", limit: int = 200):
    sql, args = "SELECT * FROM generations WHERE status!='draft' AND settings NOT LIKE '%\"hidden\": true%'", []
    if q:
        sql += " AND (name LIKE ? OR original_text LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if project_id:
        sql += " AND project_id=?"
        args.append(project_id)
    if status:
        sql += " AND status=?"
        args.append(status)
    sql += " ORDER BY created DESC LIMIT ?"
    args.append(max(1, min(limit, 1000)))
    return [_gen_out(g) for g in db.q(sql, tuple(args))]


@app.get("/api/history/{gid}/audio")
def history_audio(gid: str, fmt: str = "wav", download: bool = False, rate: int = 24000):
    """rate: 44100 or 48000 for video editors. The engines produce 24 kHz, so this converts, it does not add detail."""
    if rate not in (24000, 44100, 48000):
        raise HTTPException(400, "24000, 44100, 48000")
    g = db.q("SELECT * FROM generations WHERE id=?", (gid,))
    if not g or not g[0]["output_path"]:
        raise HTTPException(404)
    g = g[0]
    src = inside(DATA, g["output_path"])
    fname = safe_filename(g["name"] or gid)
    if fmt == "wav" and rate == 24000:
        return FileResponse(src, media_type="audio/wav",
                            filename=f"{fname}.wav" if download else None)
    if fmt not in ("wav", "mp3", "flac"):
        raise HTTPException(400, "wav, mp3, flac")
    out = DATA / "exports" / (f"{gid}.{fmt}" if rate == 24000 else f"{gid}_{rate}.{fmt}")
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        ff = ffmpeg()
        if not ff:
            raise HTTPException(500, "FFmpeg олдсонгүй")
        codec = {"mp3": ["-codec:a", "libmp3lame", "-b:a", "192k"], "flac": ["-codec:a", "flac"], "wav": ["-codec:a", "pcm_s16le"]}[fmt] + (["-ar", str(rate)] if rate != 24000 else [])
        r = subprocess.run([ff, "-nostdin", "-y", "-i", str(src), *codec, str(out)], capture_output=True, timeout=600)
        if r.returncode != 0:
            raise HTTPException(500, "Экспорт амжилтгүй")
    return FileResponse(out, media_type={"mp3": "audio/mpeg", "flac": "audio/flac", "wav": "audio/wav"}[fmt],
                        filename=f"{fname}.{fmt}" if download else None)


@app.get("/api/history/{gid}/peaks")
def history_peaks(gid: str, n: int = 600):
    if not re.fullmatch(r"[a-f0-9]{12}", gid) or not 50 <= n <= 2000:
        raise HTTPException(400)
    g = db.q("SELECT output_path FROM generations WHERE id=?", (gid,))
    if not g or not g[0]["output_path"]:
        raise HTTPException(404)
    return _peaks(inside(DATA, g[0]["output_path"]), n, DATA / "cache" / "peaks" / f"g_{gid}.json")


@app.get("/api/speed")
def speed(num_step: int = 32, engine: str = "omnivoice"):
    """Speed measured on this computer: median render-seconds per audio-second of recent jobs, scaled by steps
    (cost is linear in steps, see BENCHMARK_REPORT)."""
    rows = db.q("SELECT gen_seconds, duration_s, settings FROM generations WHERE status='done' AND engine=? "
                "AND gen_seconds>0 AND duration_s>4 ORDER BY created DESC LIMIT 40", (engine,))
    if engine != "omnivoice":  # no diffusion steps
        r = sorted(x["gen_seconds"] / x["duration_s"] for x in rows)
        return {"rtf": round(r[len(r) // 2], 3) if r else None, "samples": len(r)}
    r = sorted(x["gen_seconds"] / x["duration_s"] * 32 / max(8, int(json.loads(x["settings"] or "{}").get("num_step", 32))) for x in rows)
    return {"rtf": round(r[len(r) // 2] * num_step / 32, 3) if r else None, "samples": len(r)}


class GenPatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    project_id: str | None = None
    favorite: bool | None = None


@app.patch("/api/history/{gid}")
def history_patch(gid: str, p: GenPatch):
    row = p.model_dump(exclude_none=True)
    if "favorite" in row:
        row["favorite"] = int(row["favorite"])
    if not row or not db.update("generations", {"id": gid}, row):
        raise HTTPException(404)
    return _gen_out(db.q("SELECT * FROM generations WHERE id=?", (gid,))[0])


class BulkDelete(BaseModel):
    ids: list[str]


@app.post("/api/history/delete")
def history_delete(body: BulkDelete):
    n = 0
    for gid in body.ids[:500]:
        g = db.q("SELECT output_path FROM generations WHERE id=?", (gid,))
        if not g or gid in (jobs.current, jobs.waiting):
            continue
        if g[0]["output_path"]:
            p = inside(DATA, g[0]["output_path"])
            p.unlink(missing_ok=True)
        for ext in ("mp3", "flac"):
            (DATA / "exports" / f"{gid}.{ext}").unlink(missing_ok=True)
        if re.fullmatch(r"[a-f0-9]{12}", gid):
            for tr in (DATA / "outputs").glob(f"{gid}_track*.wav"):
                tr.unlink(missing_ok=True)
        (DATA / "outputs" / f"{gid}_raw.wav").unlink(missing_ok=True) if re.fullmatch(r"[a-f0-9]{12}", gid) else None
        for t in ("chunk_takes", "chunk_checks", "take_notes", "gen_revisions", "gen_heads", "gen_stats", "gen_votes", "gen_sound", "schedule"):
            db.x(f"DELETE FROM {t} WHERE gen_id=?", (gid,))
        db.x("DELETE FROM chunks WHERE generation_id=?", (gid,))
        n += db.x("DELETE FROM generations WHERE id=?", (gid,))
    return {"deleted": n}


@app.get("/api/history/{gid}/subtitles")
def subtitles(gid: str, fmt: str = "srt"):
    """Sentence/chunk-level timestamps from the ACTUAL rendered chunk durations + pauses.
    This is chunk-level timing, not word-level alignment."""
    g = job(gid)
    if g["status"] != "done":
        raise HTTPException(409, "Аудио бэлэн болоогүй")
    t, cues = 0.0, []
    for c in g["chunks"]:
        d = float(c["duration_s"] or 0)
        if (c["instruct"] or "").startswith("sfx:"):  # a sound effect is heard, not read
            t += d + revisions.gap(c) / 1000
            continue
        # engine nonverbal tokens ([sigh], [laughter]…) are sound events, not subtitle text
        text = re.sub(r"\s*\[[a-z]+(?:-[a-z]+)?\]\s*", " ", c["shown"]).strip()  # what the user wrote, not how it is said
        cues.append({"start": round(t, 3), "end": round(t + d, 3), "text": text})
        t += d + revisions.gap(c) / 1000
    if fmt == "json":
        return {"level": "chunk", "note": "Chunk-level timing from rendered audio (word-level alignment not available)", "cues": cues}

    def ts(x, sep):
        h, r = divmod(x, 3600)
        m, s = divmod(r, 60)
        return f"{int(h):02}:{int(m):02}:{int(s):02}{sep}{int((s % 1) * 1000):03}"
    if fmt == "vtt":
        body = "WEBVTT\n\n" + "\n".join(f"{ts(c['start'], '.')} --> {ts(c['end'], '.')}\n{c['text']}\n" for c in cues)
        return Response(body, media_type="text/vtt; charset=utf-8")
    body = "\n".join(f"{i+1}\n{ts(c['start'], ',')} --> {ts(c['end'], ',')}\n{c['text']}\n" for i, c in enumerate(cues))
    from urllib.parse import quote
    fn = quote(f"{safe_filename(g['name'] or gid)}.srt")
    return Response(body, media_type="application/x-subrip; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=\"{gid}.srt\"; filename*=UTF-8''{fn}"})


@app.get("/api/history/{gid}/bundle")
def export_bundle(gid: str, commercial: bool = False):
    """TOON ARCHIVE / video-editor bundle: master.wav, master.mp3, subtitles.srt/.vtt, scenes/*.wav,
    scenes.json (Remotion / HyperFrames friendly timing), LICENSE.txt. License check is mandatory."""
    g = job(gid)
    if g["status"] != "done":
        raise HTTPException(409, "Аудио бэлэн болоогүй")
    voice_ids = {c["voice_id"] or g["voice_id"] for c in g["chunks"]}
    vs = [db.q("SELECT name_mn, license, commercial_use, engine, rights FROM voices WHERE id=?", (v,)) for v in voice_ids]
    vs = [v[0] for v in vs if v]
    commercial_ok = len(vs) == len(voice_ids) and all(may_sell(v) for v in vs)  # a deleted voice cannot prove its license
    names = sorted({hub.get(v["engine"]).info["name"] for v in vs}) or ["Тодорхойгүй"]
    if commercial and not commercial_ok:
        raise HTTPException(403, "Арилжааны экспорт хориглогдсон: ашигласан хоолой эсвэл загвар арилжааны эрхгүй. "
                                 "Monetized YouTube-д ашиглах боломжгүй.")
    import soundfile as sf
    mp3 = history_audio(gid, fmt="mp3")  # ensures exports/<gid>.mp3 exists
    srt = subtitles(gid, "srt").body
    vtt = subtitles(gid, "vtt").body
    cues = subtitles(gid, "json")["cues"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(inside(DATA, g["output_path"]), "master.wav")
        z.write(mp3.path, "master.mp3")
        z.writestr("subtitles.srt", srt)
        al = DATA / "align" / f"{gid}.json"
        words = json.loads(al.read_text(encoding="utf-8")) if al.exists() else None
        if words and words.get("generation_updated") == g["updated"]:  # measured word times, only when they belong to this audio
            z.writestr("words.json", json.dumps({"method": words["method"], "words": words["words"]}, ensure_ascii=False, indent=1))
        else:
            words = None
        z.writestr("subtitles.vtt", vtt)
        chunk_rows = db.q("SELECT idx, speaker FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
        master, sr = sf.read(str(inside(DATA, g["output_path"])), dtype="int16", always_2d=True)
        scenes = []
        spoken = [k for k, c in enumerate(g["chunks"]) if not (c["instruct"] or "").startswith("sfx:")]
        for c, cue, row in zip([g["chunks"][k] for k in spoken], cues, [chunk_rows[k] for k in spoken]):
            fn = f"scenes/scene_{c['idx'] + 1:03d}.wav"
            part = io.BytesIO()  # cut from the master: same level as the master, and works for imported or edited audio without a render cache
            sf.write(part, master[int(cue["start"] * sr):int(cue["end"] * sr)], sr, format="WAV", subtype="PCM_16")
            if not g["settings"].get("scenes"):
                z.writestr(fn, part.getvalue())
            scenes.append({"id": c["idx"] + 1, "start": cue["start"], "end": cue["end"], "duration": round(cue["end"] - cue["start"], 3),
                           "startFrame30": round(cue["start"] * 30), "durationInFrames30": max(1, round((cue["end"] - cue["start"]) * 30)),
                           "text": cue["text"], "speaker": row["speaker"], "audio": fn})
        if g["settings"].get("scenes"):  # one WAV per scene instead of per sentence group, effects included
            t, at = 0.0, {}
            for c in g["chunks"]:
                e = t + float(c["duration_s"] or 0)
                a, _, txt, sp = at.get(c["line"], (t, e, [], c["speaker"]))
                if not (c["instruct"] or "").startswith("sfx:"):
                    txt = txt + [re.sub(r"\s*\[[a-z]+(?:-[a-z]+)?\]\s*", " ", c["shown"]).strip()]
                at[c["line"]] = (a, e, txt, sp)
                t = e + revisions.gap(c) / 1000
            z2 = {f"scenes/scene_{int(k or 0) + 1:03d}.wav": v for k, v in sorted(at.items(), key=lambda kv: kv[1][0])}
            scenes = []
            for n, (fn, (a, b, txt, sp)) in enumerate(z2.items(), 1):
                part = io.BytesIO()
                a, b = round(a, 3), round(b, 3)  # the times written into scenes.json, so both cut at the same sample
                sf.write(part, master[int(a * sr):int(b * sr)], sr, format="WAV", subtype="PCM_16")
                z.writestr(fn, part.getvalue())
                scenes.append({"id": n, "start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3), "startFrame30": round(a * 30), "durationInFrames30": max(1, round((b - a) * 30)), "text": " ".join(txt), "speaker": sp, "audio": fn})
        meta = {"title": g["name"], "generation_id": gid, "duration": g["duration_s"], "sample_rate": 24000, "fps_hint": 30,
                "timing_level": "chunk/sentence (rendered audio durations)" + ("; word times in words.json" if words else "; for word times run Subtitle Studio alignment first"),
                "engine": ", ".join(names), "license": {"commercial_use": commercial_ok, "model": "Apache-2.0" if commercial_ok else "CC-BY-NC",
                                                           "voices": [{"name": v["name_mn"], "license": v["license"]} for v in vs]},
                "scenes": scenes}
        from server import video_export
        meta["chapters"] = video_export.chapters(scenes, g["original_text"] or "")
        z.writestr("index.html", video_export.hyperframes(g["name"], g["duration_s"], scenes))
        z.writestr("Narration.tsx", video_export.remotion(g["duration_s"], scenes))
        z.writestr("scenes.json", json.dumps(meta, ensure_ascii=False, indent=2))
        z.writestr("LICENSE.txt", ("АРИЛЖААНЫ БУС ХЭРЭГЛЭЭНД ЗӨВХӨН / NON-COMMERCIAL USE ONLY\n\n" if not commercial_ok else "") +
                   ("Generated with MONGOL VOICE STUDIO using Mongolian VITS (Bokhbat/mongolian-vits-tts, almas/mn-tts), Apache-2.0.\n"
                    "Training data: Mozilla Common Voice (CC0) according to the training script stored with the model.\n"
                    "COMMERCIAL REVIEW REQUIRED: the publisher has not confirmed the training data formally. The studio user accepted this open point.\n" if commercial_ok else
                    "Generated with MONGOL VOICE STUDIO using OmniVoice by Han Zhu et al. (k2-fsa).\n"
                    "Model weights: CC-BY-NC. Audio tokenizer: Boson AI Higgs Audio 2 and Meta Llama 3 terms (Built with Llama).\n"))
    from urllib.parse import quote
    fn = quote(f"{safe_filename(g['name'] or gid)}_bundle.zip")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f"attachment; filename=\"{gid}_bundle.zip\"; filename*=UTF-8''{fn}"})


# ================================================================ projects
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000)


@app.get("/api/projects")
def projects(include_archived: bool = False):
    sql = "SELECT p.*, (SELECT COUNT(*) FROM generations g WHERE g.project_id=p.id) AS generations FROM projects p"
    if not include_archived:
        sql += " WHERE archived=0"
    return db.q(sql + " ORDER BY updated DESC")


@app.post("/api/projects")
def project_create(p: ProjectIn):
    pid = new_id()
    db.insert("projects", {"id": pid, "name": p.name, "description": p.description, "archived": 0,
                           "settings": "{}", "created": now(), "updated": now()})
    (DATA / "projects" / pid).mkdir(parents=True, exist_ok=True)
    return db.q("SELECT * FROM projects WHERE id=?", (pid,))[0]


class ProjectPatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=1000)
    archived: bool | None = None


@app.patch("/api/projects/{pid}")
def project_patch(pid: str, p: ProjectPatch):
    row = p.model_dump(exclude_none=True)
    if "archived" in row:
        row["archived"] = int(row["archived"])
    row["updated"] = now()
    if not db.update("projects", {"id": pid}, row):
        raise HTTPException(404)
    return db.q("SELECT * FROM projects WHERE id=?", (pid,))[0]


@app.delete("/api/projects/{pid}")
def project_delete(pid: str, delete_audio: bool = False):
    """Deleting a project never deletes audio unless delete_audio=true is explicitly passed."""
    if not db.q("SELECT id FROM projects WHERE id=?", (pid,)):
        raise HTTPException(404)
    gens = [g["id"] for g in db.q("SELECT id FROM generations WHERE project_id=?", (pid,))]
    if delete_audio:
        history_delete(BulkDelete(ids=gens))
    else:
        db.x("UPDATE generations SET project_id=NULL WHERE project_id=?", (pid,))
    db.x("DELETE FROM projects WHERE id=?", (pid,))
    return {"ok": True, "audio_deleted": delete_audio, "generations": len(gens)}


# ================================================================ audio editor (non-destructive)
class EditIn(BaseModel):
    source_id: str = Field(pattern=r"^[a-f0-9]{12}$")
    trim_start: float = Field(0.0, ge=0)
    trim_end: float | None = Field(None, ge=0)
    fade_in: float = Field(0.0, ge=0, le=10)
    fade_out: float = Field(0.0, ge=0, le=10)
    gain_db: float = Field(0.0, ge=-30, le=20)
    tempo: float = Field(1.0, ge=0.5, le=2.0)
    remove_silence: bool = False
    loudnorm: bool = False          # EBU R128 two-pass-free single pass, -16 LUFS (podcast/YouTube)
    limiter: bool = True
    name: str | None = Field(None, max_length=120)
    op: str = Field("keep", pattern="^(keep|cut|duplicate|split)$")  # what to do with the selected region
    eq_low: float = Field(0.0, ge=-12, le=12)
    eq_mid: float = Field(0.0, ge=-12, le=12)
    eq_high: float = Field(0.0, ge=-12, le=12)
    denoise: float = Field(0.0, ge=0, le=30)   # dB of broadband noise reduction (FFT)
    draft: bool = False             # editor working step: hidden from history until kept


def _ff(args: list[str], timeout: int = 600) -> None:
    ff = ffmpeg()
    if not ff:
        raise HTTPException(500, "FFmpeg олдсонгүй")
    r = subprocess.run([ff, "-nostdin", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise HTTPException(500, "FFmpeg алдаа: " + r.stderr.decode("utf-8", "replace")[-300:])


def _noise_floor(p: Path) -> float:
    """dBFS of the quietest 5 % of the 30 ms frames that are not digital silence."""
    import numpy as np
    import soundfile as sf
    w, sr = sf.read(str(p), dtype="float32", always_2d=True)
    n = max(1, int(sr * 0.03))
    r = np.sqrt((w[: len(w) // n * n, 0].reshape(-1, n) ** 2).mean(1))
    r = r[r > 1e-5]
    return float(20 * np.log10(np.percentile(r, 5))) if len(r) else -80.0


def _region_edit(src: Path, dst: Path, op: str, t0: float, t1: float) -> None:
    """Remove or repeat [t0, t1] with an 8 ms crossfade at every joint so no click is introduced."""
    import numpy as np
    import soundfile as sf
    w, sr = sf.read(str(src), dtype="float32")
    a, b, n = int(t0 * sr), min(len(w), int(t1 * sr)), int(0.008 * sr)
    parts = [w[:a], w[b:]] if op == "cut" else [w[:b], w[a:b], w[b:]]
    parts = [p for p in parts if len(p) > n]
    if not parts:
        raise HTTPException(400, "Бүх аудиог таслах боломжгүй")
    out = parts[0]
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    for p in parts[1:]:
        out = np.concatenate([out[:-n], out[-n:] * (1 - ramp) + p[:n] * ramp, p[n:]])
    sf.write(str(dst), out, sr, subtype="PCM_16")


def _new_audio_generation(src_rows: list[dict], out_rel: str, name: str, settings: dict, status: str = "done") -> dict:
    import soundfile as _sf
    gid = out_rel.split("/")[-1].split(".")[0]
    info = _sf.info(str(DATA / out_rel))
    first = src_rows[0]
    db.insert("generations", {"id": gid, "name": name, "project_id": first["project_id"], "voice_id": first["voice_id"],
                              "engine": "edit", "original_text": "\n".join(r["original_text"] or "" for r in src_rows),
                              "normalized_text": "\n".join(r["normalized_text"] or "" for r in src_rows),
                              "settings": dumps(settings), "status": status, "progress": 1, "output_path": out_rel,
                              "duration_s": round(info.duration, 2), "file_size": (DATA / out_rel).stat().st_size,
                              "gen_seconds": 0, "license": first["license"], "variant_of": first["id"],
                              "created": now(), "updated": now()})
    return _gen_out(db.q("SELECT * FROM generations WHERE id=?", (gid,))[0])


@app.post("/api/edit")
def edit_audio(e: EditIn):
    """Creates a NEW history item; the source audio is never modified."""
    src = db.q("SELECT * FROM generations WHERE id=?", (e.source_id,))
    if not src or not src[0]["output_path"]:
        raise HTTPException(404)
    src = src[0]
    dur = float(src["duration_s"] or 0)
    end = min(e.trim_end, dur) if e.trim_end else dur
    if end - e.trim_start < 0.1:
        raise HTTPException(400, "Сонгосон хэсэг хэт богино")
    status = "draft" if e.draft else "done"
    if e.op == "split":
        at = e.trim_start
        if not 0.1 < at < dur - 0.1:
            raise HTTPException(400, "Хуваах цэгээ аудионы дунд сонгоно уу")
        out = []
        for i, (a, b) in enumerate(((0.0, at), (at, dur)), 1):
            rel = f"outputs/{new_id()}.wav"
            _ff(["-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(inside(DATA, src["output_path"])), "-c:a", "pcm_s16le", str(DATA / rel)])
            out.append(_new_audio_generation([src], rel, f"{e.name or src['name']} ({i}/2)"[:120], {"edit": e.model_dump()}, status))
        return {"parts": out}
    region_tmp = None
    if e.op in ("cut", "duplicate"):
        region_tmp = DATA / "cache" / f"edit_{new_id()}.wav"
        _region_edit(inside(DATA, src["output_path"]), region_tmp, e.op, e.trim_start, end)
        import soundfile as sf
        e.trim_start, end = 0.0, sf.info(str(region_tmp)).duration
    filt = []
    if e.denoise:
        # the measured floor, a little above: FFmpeg's own tracking (tn=1) removed 3 dB when 20 were asked for
        nf = min(-20, max(-80, _noise_floor(region_tmp or inside(DATA, src["output_path"])) + 7))
        filt.append(f"afftdn=nr={e.denoise:.0f}:nf={nf:.0f}")
    for freq, width, g in ((120, 1.2, e.eq_low), (1000, 1.4, e.eq_mid), (6000, 1.2, e.eq_high)):
        if g:
            filt.append(f"equalizer=f={freq}:t=o:w={width}:g={g:.1f}")
    if e.remove_silence:
        filt.append("silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_threshold=-45dB:stop_duration=0.5")
    if e.tempo != 1.0:
        filt.append(f"atempo={e.tempo:.3f}")  # pitch-preserving time stretch
    if e.gain_db:
        filt.append(f"volume={e.gain_db:.2f}dB")
    if e.loudnorm:
        filt.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    new_len = (end - e.trim_start) / e.tempo
    if e.fade_in:
        filt.append(f"afade=t=in:st=0:d={e.fade_in:.2f}")
    if e.fade_out and not e.remove_silence:
        filt.append(f"afade=t=out:st={max(0, new_len - e.fade_out):.2f}:d={e.fade_out:.2f}")
    if e.limiter:
        filt.append("alimiter=limit=0.89")
    gid = new_id()
    out_rel = f"outputs/{gid}.wav"
    args = ["-ss", f"{e.trim_start:.3f}", "-to", f"{end:.3f}", "-i", str(region_tmp or inside(DATA, src["output_path"]))]
    if filt:
        args += ["-af", ",".join(filt)]
    _ff(args + ["-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(DATA / out_rel)])
    if region_tmp:
        region_tmp.unlink(missing_ok=True)
    base = re.sub(r"( \(засвар\))+$", "", src["name"] or "Аудио")
    return _new_audio_generation([src], out_rel, e.name or f"{base} (засвар)", {"edit": e.model_dump()}, status)


@app.post("/api/edit/{gid}/keep")
def edit_keep(gid: str):
    if not db.x("UPDATE generations SET status='done', updated=? WHERE id=? AND status='draft'", (now(), gid)):
        raise HTTPException(404)
    return {"ok": True}


class MergeIn(BaseModel):
    ids: list[str] = Field(min_length=2, max_length=50)
    crossfade: float = Field(0.0, ge=0, le=3)
    gap_ms: int = Field(300, ge=0, le=5000)
    name: str | None = Field(None, max_length=120)


@app.post("/api/merge")
def merge_audio(m: MergeIn):
    rows = []
    for gid in m.ids:
        r = db.q("SELECT * FROM generations WHERE id=?", (gid,))
        if not r or not r[0]["output_path"]:
            raise HTTPException(404, f"{gid} олдсонгүй")
        rows.append(r[0])
    gid = new_id()
    out_rel = f"outputs/{gid}.wav"
    args, labels = [], []
    for i, r in enumerate(rows):
        args += ["-i", str(inside(DATA, r["output_path"]))]
    if m.crossfade > 0:
        chain, prev = [], "[0:a]"
        for i in range(1, len(rows)):
            outl = f"[x{i}]"
            chain.append(f"{prev}[{i}:a]acrossfade=d={m.crossfade:.2f}{outl}")
            prev = outl
        fc = ";".join(chain)
        args += ["-filter_complex", fc, "-map", prev]
    else:
        parts = []
        for i in range(len(rows)):
            parts.append(f"[{i}:a]apad=pad_dur={m.gap_ms / 1000:.3f}[p{i}]" if i < len(rows) - 1 else f"[{i}:a]anull[p{i}]")
            labels.append(f"[p{i}]")
        args += ["-filter_complex", ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(rows)}:v=0:a=1[out]", "-map", "[out]"]
    _ff(args + ["-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(DATA / out_rel)])
    return _new_audio_generation(rows, out_rel, m.name or f"Нэгтгэсэн ({len(rows)})", {"merge": m.model_dump()})


# ================================================================ batch queue
class QueueIn(BaseModel):
    paused: bool


@app.get("/api/queue")
def queue_status():
    rows = db.q("SELECT id,name,status,progress,duration_s,created FROM generations WHERE status IN ('queued','running','paused','failed') ORDER BY created")
    for r in rows:
        r["left"] = jobs.left(r["id"]) if r["status"] in ("queued", "running", "paused") else None
    return {"paused": jobs.paused, "current": jobs.current or jobs.waiting, "jobs": rows, "line": jobs.lane.state(), "schedule": sched.rows(), "zone": scheduler.zone()}


@app.post("/api/queue")
def queue_set(q: QueueIn):
    jobs.paused = q.paused
    return queue_status()


class BatchIn(BaseModel):
    items: list[dict] = Field(min_length=1, max_length=500)  # [{name, text}]
    voice_id: str
    project_id: str | None = None
    speed: float = Field(0.9, ge=0.6, le=1.5)
    num_step: int = Field(32, ge=8, le=48)
    pace_cps: float = Field(0.0, ge=0, le=25)
    start: str = Field("now", pattern="^(now|at|idle)$")
    run_at: float | None = None
    missed: str = Field("ask", pattern="^(ask|skip|run)$")


@app.post("/api/batch")
def batch(b: BatchIn):
    v = db.q("SELECT * FROM voices WHERE id=?", (b.voice_id,))
    if not v:
        raise HTTPException(404, "Хоолой олдсонгүй")
    if b.start != "now":
        try:
            sched.check(b.start, b.run_at, b.missed)
        except ValueError as e:
            raise HTTPException(400, str(e))
    existing = {(r["name"], r["original_text"]) for r in db.q("SELECT name, original_text FROM generations WHERE status IN ('queued','running','paused','scheduled')")}
    ids, skipped = [], 0
    for it in b.items:
        text, name = str(it.get("text", "")).strip(), str(it.get("name", ""))[:120] or None
        if not text:
            continue
        if (name, text) in existing:  # duplicate job prevention
            skipped += 1
            continue
        existing.add((name, text))
        ids.append(jobs.create(text=text, voice=v[0], settings={"speed": b.speed, "num_step": b.num_step, "pace_cps": b.pace_cps},
                               project_id=b.project_id, name=name, start=b.start == "now"))
        if b.start != "now":
            sched.add(ids[-1], b.start, b.run_at, b.missed)
    return {"ids": ids, "skipped_duplicates": skipped}


# ================================================================ listening lab
SAMPLES = ROOT / "samples"
LAB_SETS = {"eval20": "eval20/results.json", "pace_ab": "pace_ab/results.json", "phase1": "phase1/results.json"}


def _lab_items(set_name: str) -> list[dict]:
    if set_name not in LAB_SETS:
        raise HTTPException(404, "Ийм багц алга")
    p = SAMPLES / LAB_SETS[set_name]
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return [i for i in data.get("items", []) if i.get("file")]


@app.get("/api/lab/sets")
def lab_sets():
    return [{"id": k, "count": len(_lab_items(k))} for k in LAB_SETS]


@app.get("/api/lab/items")
def lab_items(set: str = "eval20"):
    ratings = {r["file"]: r for r in db.q("SELECT * FROM lab_ratings WHERE set_name=?", (set,))}
    out = []
    for i in _lab_items(set):
        out.append({k: i.get(k) for k in ("voice", "idx", "category", "text", "normalized", "asr_text", "cer", "wer",
                                          "cer_norm", "wer_norm", "asr2_text", "cer2_norm", "duration_s", "gen_s", "rtf", "file")}
                   | {"url": f"/api/lab/audio/{set}/{i['file']}", "rating": ratings.get(i["file"])})
    return out


def _quick_pick() -> list[dict]:
    """~16 representative clips: every requested situation once, voices rotated, no file twice."""
    ev, pace = _lab_items("eval20"), _lab_items("pace_ab")
    out, seen, used = [], set(), {}

    def take(pool, why, set_name, n=1):
        for _ in range(n):
            c = [i for i in pool if (set_name, i["file"]) not in seen]
            if not c:
                return
            i = min(c, key=lambda x: (used.get(x["voice"], 0), x["file"]))
            seen.add((set_name, i["file"]))
            used[i["voice"]] = used.get(i["voice"], 0) + 1
            out.append({"set": set_name, "why": why, **{k: i.get(k) for k in ("file", "voice", "text")},
                        "url": f"/api/lab/audio/{set_name}/{i['file']}"})

    def cat(*names):
        return [i for i in ev if i.get("category") in names]
    take(cat("simple"), "Энгийн өгүүлбэр", "eval20", 2)
    take(cat("question"), "Асуулт", "eval20", 2)
    take(cat("numbers", "money", "date"), "Тоо, огноо, мөнгө", "eval20", 2)
    take(cat("foreign", "abbrev"), "Гадаад үг, товчлол", "eval20", 2)
    take(cat("emotion"), "Сэтгэл хөдлөл", "eval20", 2)
    take(cat("cinematic", "story"), "Өгүүлэмж", "eval20", 2)
    take(cat("long"), "Урт өгүүлбэр", "eval20")
    take(sorted(ev, key=lambda i: -(i.get("asr_agreement") or 0))[:5], "Хоёр ASR санал зөрсөн", "eval20")
    if pace:
        idx = max(i["idx"] for i in pace)
        for v, why in (("auto", "Хэмнэл: engine-ийн өөрийн"), ("pace12.5", "Хэмнэл: удаан")):
            take([i for i in pace if i["voice"] == v and i["idx"] == idx], why, "pace_ab")
    return out


@app.get("/api/lab/quick")
def lab_quick():
    rated = {(r["set_name"], r["file"]): r for r in db.q("SELECT * FROM lab_ratings")}
    return [{**i, "rating": rated.get((i["set"], i["file"]))} for i in _quick_pick()]


@app.get("/api/lab/audio/{set_name}/{file}")
def lab_audio(set_name: str, file: str):
    if set_name not in LAB_SETS or not re.fullmatch(r"[\w\-.]+\.wav", file):
        raise HTTPException(400)
    return FileResponse(inside(SAMPLES / set_name, file), media_type="audio/wav")


class LabRate(BaseModel):
    set: str
    file: str = Field(max_length=200)
    voice: str = Field(max_length=80)
    naturalness: int | None = Field(None, ge=1, le=5)
    pronunciation: int | None = Field(None, ge=1, le=5)
    rhythm: int | None = Field(None, ge=1, le=5)
    emotion: int | None = Field(None, ge=1, le=5)
    human: int | None = Field(None, ge=1, le=5)
    reuse: int | None = Field(None, ge=1, le=5)
    note: str = Field("", max_length=500)


@app.post("/api/lab/rate")
def lab_rate(r: LabRate):
    if r.set not in LAB_SETS:
        raise HTTPException(400)
    db.x("INSERT OR REPLACE INTO lab_ratings (set_name,file,voice,naturalness,pronunciation,rhythm,emotion,human,reuse,note,updated) "
         "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
         (r.set, r.file, r.voice, r.naturalness, r.pronunciation, r.rhythm, r.emotion, r.human, r.reuse, r.note, now()))
    return {"ok": True}


class LabAB(BaseModel):
    set: str
    idx: int
    a_voice: str
    b_voice: str
    winner: str = Field(pattern="^(a|b|tie)$")


@app.post("/api/lab/ab")
def lab_ab(v: LabAB):
    if v.set not in LAB_SETS:
        raise HTTPException(400)
    db.x("INSERT INTO lab_ab (set_name, idx, a_voice, b_voice, winner, created) VALUES (?,?,?,?,?,?)",
         (v.set, v.idx, v.a_voice, v.b_voice, v.winner, now()))
    return {"ok": True}


@app.get("/api/lab/summary")
def lab_summary(set: str = "eval20"):
    items = _lab_items(set)
    voices: dict[str, dict] = {}
    for i in items:
        v = voices.setdefault(i["voice"], {"voice": i["voice"], "n": 0, "cer": [], "cer_norm": [], "cer2_norm": [], "rtf": [], "dur": 0.0})
        v["n"] += 1
        for k in ("cer", "cer_norm", "cer2_norm", "rtf"):
            if i.get(k) is not None:
                v[k].append(i[k])
        v["dur"] += i.get("duration_s") or 0
    for r in db.q("SELECT * FROM lab_ratings WHERE set_name=?", (set,)):
        v = voices.get(r["voice"])
        if v:
            for k in ("naturalness", "pronunciation", "rhythm", "emotion"):
                if r[k]:
                    v.setdefault(k, []).append(r[k])
    for ab in db.q("SELECT * FROM lab_ab WHERE set_name=?", (set,)):
        for side, vid in (("a", ab["a_voice"]), ("b", ab["b_voice"])):
            v = voices.get(vid)
            if not v:
                continue
            v["ab_games"] = v.get("ab_games", 0) + 1
            if ab["winner"] == side:
                v["ab_wins"] = v.get("ab_wins", 0) + 1
            elif ab["winner"] == "tie":
                v["ab_wins"] = v.get("ab_wins", 0) + 0.5
    avg = lambda xs: round(sum(xs) / len(xs), 3) if xs else None  # noqa: E731
    names = {v["id"]: v["name_mn"] for v in db.q("SELECT id, name_mn FROM voices")}
    out = []
    for v in voices.values():
        out.append({"voice": v["voice"], "name_mn": names.get(v["voice"], v["voice"]), "clips": v["n"],
                    "cer_raw": avg(v["cer"]), "cer_norm": avg(v["cer_norm"]), "cer2_norm": avg(v["cer2_norm"]), "rtf": avg(v["rtf"]),
                    "audio_s": round(v["dur"], 1),
                    **{k: avg(v.get(k, [])) for k in ("naturalness", "pronunciation", "rhythm", "emotion")},
                    "ratings": len(v.get("naturalness", [])), "ab_games": v.get("ab_games", 0),
                    "ab_winrate": round(v.get("ab_wins", 0) / v["ab_games"], 3) if v.get("ab_games") else None})
    return sorted(out, key=lambda x: (x["cer2_norm"] is None, x["cer2_norm"] or 0))


# ================================================================ studio modules
from server import routes_dub, routes_projects, routes_subs, routes_system, routes_train  # noqa: E402

routes_subs.register(app, db, DATA, safe_filename)
from server import separate_worker, training  # noqa: E402


def take_voice_out(wav: Path) -> None:
    """Replaces the working copy with the voice alone. The user's own file is not touched."""
    if not separate_worker.installed():
        raise RuntimeError("Яриа салгах загвар суугаагүй байна. «Загварын удирдлага» хуудаснаас 84 MB татаж суулгана уу")
    out = wav.with_name("_source_voice.wav")
    r = subprocess.run([sys.executable, "-m", "server.separate_worker", str(wav), str(out)], cwd=str(ROOT), capture_output=True, timeout=6 * 3600)
    if r.returncode:
        raise RuntimeError("Яриаг салгаж чадсангүй: " + r.stderr.decode("utf-8", "replace").strip()[-200:])
    out.replace(wav)


usable = routes_train.register(app, db, DATA, ffmpeg, take_voice_out, lambda: jobs.lane.use("asr"))
training.register(app, db, DATA, hub, jobs, usable)
routes_system.register(app, CFG, DATA, engine, jobs)
from server import assistant  # noqa: E402
assistant.register(app, hub, jobs)
from server import downloads, routes_v22, routes_v23  # noqa: E402
_rights_ok = routes_v22.register(app, db, DATA, hub, jobs, inside, ffmpeg, safe_filename, _new_audio_generation, new_id, ROOT)
downloads.register(app, hub, jobs)
routes_projects.register(app, db, DATA, inside, safe_filename)
routes_dub.register(app, db, jobs, DATA, ffmpeg, safe_filename)
thermal.register(app, monitor)
scheduler.register(app, sched)


def _estimate_settings(s: dict) -> dict:
    """The settings an estimate may use, checked like those of a real job."""
    names = set(GenIn.model_fields) - {"text", "voice_id"}
    try:
        g = GenIn(text="x", voice_id="x", **{k: v for k, v in s.items() if k in names and v not in ("", None)})
    except ValueError:
        raise HTTPException(400, "Тохиргооны утга буруу байна")
    return g.model_dump(exclude={"text", "voice_id"})


routes_v23.register(app, db, DATA, hub, jobs, inside, _dict_for, may_sell, _estimate_settings)
from server import routes_v24  # noqa: E402
routes_v24.register(app, db, DATA, jobs, inside, ROOT / "eval")
from server import routes_cinema  # noqa: E402
routes_cinema.register(app, db, jobs, DATA, ffmpeg, safe_filename, monitor, may_sell)


# ================================================================ static frontend
@app.get("/")
def index():
    return FileResponse(ROOT / "frontend" / "index.html")


app.mount("/static", StaticFiles(directory=str(ROOT / "frontend")), name="static")


def main():
    # editor working steps nobody kept (files and rows created only by the editor)
    for g in db.q("SELECT id, output_path FROM generations WHERE status='draft'"):
        inside(DATA, g["output_path"]).unlink(missing_ok=True)
        db.x("DELETE FROM generations WHERE id=?", (g["id"],))
    from server.seed import seed_donated, seed_vits, seed_voices
    seed_voices(db, DATA, ROOT)
    seed_donated(db, DATA, ROOT)
    seed_vits(db, DATA, ROOT)
    import threading
    threading.Thread(target=sched._run, daemon=True, name="mvs-scheduler").start()
    host = "127.0.0.1"  # never expose: no authentication
    from server.netloop import serve
    serve(app, host, int(CFG["port"]))


if __name__ == "__main__":
    main()
