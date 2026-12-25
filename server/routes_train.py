"""Voice Training: the recorder's web routes, per-clip quality checks, dataset export, honest LoRA readiness. The records themselves: server/recorder.py.

Recordings stay in data/training/<profile>/takes (48 kHz mono WAV). Nothing is uploaded anywhere.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import random
import re
import threading
import time
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import sentences as S
from .listener import Listener
from .recorder import MIN_CLIPS, MIN_SNR, PRESETS, SESSIONS, PlanError, Recorder, fit, problems, wav_ok


def sentences() -> list[dict]:
    return S.bank()


def split_of(ids: list[int], seed: int = 13) -> dict[int, str]:
    """90/5/5 split of an exported dataset, deterministic, no overlap. Training here uses recorder.split, which stays the same when the collection grows."""
    ids = sorted(ids)
    random.Random(seed).shuffle(ids)
    n = max(1, round(len(ids) * 0.05)) if len(ids) >= 20 else 0
    return {i: "validation" if k < n else "test" if k < 2 * n else "train" for k, i in enumerate(ids)}


LOW_PEAK = 0.06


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
    if rep["peak"] < 0.003:
        return False, ["Микрофоноос дуу ирэхгүй байна. Windows-ийн дууны тохиргоонд энэ микрофон хаалттай эсвэл өөр төхөөрөмж сонгогдсон байж магадгүй"]
    if rep["peak"] < 0.03:
        bad.append("Дуу бараг сонсогдохгүй")
    elif rep["peak"] < LOW_PEAK:
        warn.append("Дуу сул байна. Микрофондоо ойртоорой")
    if rep.get("speech_s") is not None and rep["speech_s"] < 0.3:
        bad.append("Яриа сонсогдсонгүй")
    if not bad and cps > 28:
        bad.append("Өгүүлбэр дутуу бичигдсэн бололтой")
    if rep.get("hum", 0) > 0.3:
        (bad if rep["snr_estimate_db"] < MIN_SNR else warn).append("50 Гц-ийн цахилгааны дүнгэнэх чимээ байна. Микрофоны залгуур, утсаа шалгаж, зөөврийн компьютер бол цэнэглэгчээ салгаж үзнэ үү")
    if rep["snr_estimate_db"] < MIN_SNR:
        bad.append("Чимээ яриаг дарж байна")
    elif rep["snr_estimate_db"] < 20:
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


def missing_words(said: str, heard: str) -> list[str]:
    """Words of the sentence that left no trace in what was recognised. Letters are aligned, not words, because recognition often joins or misspells them:
    on 31 good recordings of the user it named no word, and it noticed 28 of 30 words taken out on purpose."""
    words = re.sub(r"[^а-яёөү ]", "", said.lower().replace("-", " ")).split()
    a, b = [(c, i) for i, w in enumerate(words) for c in w], re.sub(r"[^а-яёөү]", "", heard.lower())
    d = [[i + j if not i or not j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1][0] != b[j - 1]))
    gone, i, j = [0] * len(words), len(a), len(b)
    while i:
        if j and d[i][j] == d[i - 1][j - 1] + (a[i - 1][0] != b[j - 1]):
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            gone[a[i - 1][1]] += 1
            i -= 1
        else:
            j -= 1
    return [w for w, g in zip(words, gone) if len(w) > 1 and g >= 0.6 * len(w)]


def checks(t: dict) -> list[dict]:
    """The nine questions asked of every take, for the page. state: ok, warn (the user decides), err (not for training), none (not measured)."""
    m = t["metrics"] | t["metrics"].get("now", {})
    none, low = lambda k: m.get(k) is None, (m.get("peak") or 0) < 0.003
    st = lambda bad, warn=False: "err" if bad else "warn" if warn else "ok"
    snr, cps, heard = m.get("snr_db"), len(t["text"]) / max(t["duration_s"] or 0, 0.01), t["read_error"] is not None
    miss = m.get("missing") or []
    r = {"speech": "err" if low else "none" if none("speech_s") else st(m["speech_s"] < 0.3), "silence": "none" if low else st(False, cps < 5), "noise": "none" if low or snr is None else st(snr < MIN_SNR, snr < 20),
         "hum": "none" if low or none("hum") else st(m["hum"] > 0.3 and (snr or 0) < MIN_SNR, m["hum"] > 0.3), "clipping": "none" if none("clipped") else st(m["clipped"] > 0.001), "volume": st((m.get("peak") or 0) < 0.03, (m.get("peak") or 0) < LOW_PEAK),
         "words": st(False, bool(miss)) if heard else "none", "sentence": st(False, t["read_error"] > READ_ERROR_MAX) if heard else "none", "duplicate": "none" if none("dup") else st(m["dup"])}
    return [{"id": k, "state": v} | ({"words": miss} if k == "words" and miss else {}) for k, v in r.items()]


class ImportEdit(BaseModel):
    text: str = Field("", max_length=600)
    use: bool = False


class PlanIn(BaseModel):
    total: int | float | str | None = None
    session: int | float | str | None = None
    daily: int | float | str | None = None
    mix: str | None = Field(None, max_length=20)
    auto_next: bool | None = None
    auto_approve: bool | None = None
    countdown: int | None = None
    check: bool | None = None
    offer: bool | None = None
    hold_bad: bool | None = None
    retry_end: bool | None = None
    retry_mode: str | None = Field(None, max_length=10)
    retry_limit: int | None = None


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)


class AddIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=5000)


def register(app: FastAPI, db, data: Path, ffmpeg=lambda: "ffmpeg", demucs=None, gpu=contextlib.nullcontext):
    from .audio_check import inspect, same_recording
    rec, listen = Recorder(db, data), Listener()
    q = (judge, inspect, same_recording)
    rec.remeasure(judge, inspect)
    PID = "^(default|p[0-9a-f]{10})$"

    def guard(fn):
        try:
            return fn()
        except KeyError:
            raise HTTPException(404, "Олдсонгүй")
        except PlanError as e:
            raise HTTPException(409, str(e))

    def prof(pid: str) -> str:
        if not re.fullmatch(PID, pid) or not rec.profile(pid, False):
            raise HTTPException(404, "Профайл олдсонгүй")
        return pid

    def out(t: dict) -> dict:
        return {k: v for k, v in t.items() if k not in ("path", "sha256", "bytes")} | {"metrics": {k: v for k, v in t["metrics"].items() if k not in ("fp", "now")} | {k: v for k, v in t["metrics"].get("now", {}).items() if k not in ("ok", "notes")}, "fit": fit(t), "notes": problems(t), "checks": checks(t), "url": f"/api/train/takes/{t['id']}/audio"}

    # ---------------------------------------------------------------- profiles and plan
    @app.get("/api/train/profiles")
    def profiles():
        return rec.profiles()

    @app.post("/api/train/profiles")
    def profile_add(b: NameIn):
        return guard(lambda: rec.create(b.name))

    @app.patch("/api/train/profiles/{pid}")
    def profile_name(pid: str, b: NameIn):
        db.update("rec_profiles", {"id": prof(pid)}, {"name": S.clean(b.name)[:80]})
        return rec.profile(pid)

    @app.get("/api/train/plan")
    def plan_get(profile: str = "default"):
        p = rec.profile(prof(profile))
        return {"profile": p, "plan": p["plan"], "status": rec.status(profile), "presets": PRESETS, "sessions": SESSIONS, "kinds": S.KINDS, "statuses": S.STATUS_MN}

    @app.post("/api/train/plan/preview")
    def plan_preview(b: PlanIn, profile: str = "default"):
        return guard(lambda: rec.preview(prof(profile), b.model_dump()))

    @app.put("/api/train/plan")
    def plan_put(b: PlanIn, profile: str = "default"):
        guard(lambda: rec.set_plan(prof(profile), b.model_dump()))
        return plan_get(profile)

    @app.get("/api/train/items")
    def items(profile: str = "default", all: bool = False):
        """The sentences the plan asks for (or the whole list) with every take of each."""
        pid = prof(profile)
        ok, takes = rec.approved(pid), {}
        for t in rec.takes(pid):
            takes.setdefault(t["sid"], []).append(out(t))
        rows, ask = rec.items(pid, True), set(rec.attention(pid))
        if not all:
            w = {x["sid"] for x in rec.window(pid)["queue"]}
            rows = [x for x in rows if x["sid"] in ok or x["sid"] in w or x["sid"] in takes and not x["retired"]]
        return [{k: x[k] for k in ("sid", "text", "kind", "source")} | {"skipped": bool(x["skipped"]), "retired": bool(x["retired"]), "takes": takes.get(x["sid"], []), "approved": x["sid"] in ok, "held": x["sid"] in ok and not fit(ok[x["sid"]]), "attention": x["sid"] in ask} for x in rows]

    @app.post("/api/train/import-sentences/preview")
    async def import_preview(request: Request, profile: str = "default", fmt: str = "txt"):
        raw = await request.body()
        if len(raw) > 2_000_000:
            raise HTTPException(413, "2 MB хүртэл файл")
        text, note = S.decode(raw)
        rows = rec.import_check(prof(profile), S.rows_of(text, "csv" if fmt == "csv" else "txt")[:5001])
        return {"note": note, "rows": rows[:5000], "ok": sum(r["ok"] for r in rows)}

    @app.post("/api/train/items")
    def items_add(b: AddIn, profile: str = "default"):
        return guard(lambda: rec.add(prof(profile), b.texts))

    @app.put("/api/train/items/{sid}")
    def item_edit(sid: str, b: TextIn, profile: str = "default"):
        return guard(lambda: rec.edit(prof(profile), sid, b.text))

    @app.delete("/api/train/items/{sid}")
    def item_remove(sid: str, profile: str = "default"):
        guard(lambda: rec.remove(prof(profile), sid))
        return {"ok": True}

    @app.post("/api/train/items/{sid}/skip")
    def item_skip(sid: str, profile: str = "default", on: bool = True):
        guard(lambda: rec.skip(prof(profile), sid, on))
        return rec.status(profile)

    @app.post("/api/train/session")
    def session(profile: str = "default"):
        rec.session_start(prof(profile))
        return rec.status(profile)

    # ---------------------------------------------------------------- takes
    @app.put("/api/train/takes/{tid}")
    async def take_put(tid: str, sid: str, request: Request, profile: str = "default", text: str = ""):
        raw = await request.body()  # first: an answer before the body is read looks like a lost connection in the browser
        prof(profile)
        if not re.fullmatch(r"[0-9a-f-]{12,40}", tid):
            raise HTTPException(400, "Буруу дугаар")
        if not rec.profile(profile)["consent"]:
            raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
        if not wav_ok(raw):
            raise HTTPException(400, "Бичлэг бүтэн ирсэнгүй. 16-bit mono WAV хэрэгтэй, дахин уншина уу")
        t = await run_in_threadpool(guard, lambda: rec.save(profile, sid, raw, text, tid, *q))
        return out(t) | {"status": rec.status(profile)}

    @app.post("/api/train/takes/{tid}/decide")
    def take_decide(tid: str, good: bool):
        t = guard(lambda: rec.decide(tid, good))
        return out(t) | {"status": rec.status(t["profile_id"])}

    @app.post("/api/train/takes/{tid}/withdraw")
    def take_withdraw(tid: str, back: str | None = None):
        t = guard(lambda: rec.withdraw(tid, back))
        return out(t) | {"status": rec.status(t["profile_id"])}

    @app.post("/api/train/takes/{tid}/verify")
    def take_verify(tid: str):
        """Compares one take with its sentence. A take without usable sound is not listened to: recognition would only invent words."""
        t = guard(lambda: rec.take(tid))
        full = next(x for x in rec.takes(t["profile_id"], t["sid"]) if x["id"] == tid)
        if t["read_error"] is None and not t["broken"] and fit(full):
            with checking:
                compare([t])
            full = next(x for x in rec.takes(t["profile_id"], t["sid"]) if x["id"] == tid)
        return out(full) | {"status": rec.status(t["profile_id"])}

    @app.get("/api/train/takes/{tid}/audio")
    def take_audio(tid: str):
        p = guard(lambda: rec.path(tid))
        if not p.exists():
            raise HTTPException(404, "Файл алга")
        return FileResponse(p, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/api/train/health")
    def health(profile: str = "default", deep: bool = False):
        return rec.health(prof(profile), deep)

    @app.post("/api/train/health/recover")
    def recover(profile: str = "default"):
        return {"recovered": rec.recover(prof(profile), *q)}

    @app.get("/api/train/selection")
    def selection(profile: str = "default", count: int | None = None):
        r = rec.selection(prof(profile), count)
        return r | {"clips": [{k: v for k, v in c.items() if k not in ("path", "sha256")} for c in r["clips"]]}

    # ---------------------------------------------------------------- the numbered routes of V2.2 (default profile)
    def one(idx: int) -> str:
        if not 0 <= idx < 300:
            raise HTTPException(404)
        return f"b{idx:04d}"

    def shown(pid: str = "default") -> dict[str, dict]:
        """sid -> the latest take, as V2.2 kept only one."""
        return {t["sid"]: t for t in rec.takes(pid) if not t["broken"]}

    def old_clip(t: dict) -> dict:
        ok = t["ok"] and t["approved_by"] not in ("asr", "rejected", "cancelled")
        return {"ok": ok, "notes": t["notes"] + (["Бичвэрээс өөр сонсогдож байна. Дахин уншина уу"] if t["approved_by"] == "asr" else []), "duration_s": t["duration_s"], "at": t["created"],
                **{k: v for k, v in t["metrics"].items() if k != "fp"}} | ({"read_error": t["read_error"], "heard": t["heard"]} if t["read_error"] is not None else {})

    @app.get("/api/train/state")
    def train_state():
        cl = {str(int(s[1:])): old_clip(t) for s, t in shown().items() if s[0] == "b"}
        good = [c for c in cl.values() if c["ok"]]
        return {"sentences": S.bank(), "clips": cl, "skipped": [int(x["sid"][1:]) for x in rec.items("default") if x["skipped"] and x["sid"][0] == "b"], "consent": rec.profile("default")["consent"],
                "recorded": len(cl), "usable": len(good), "usable_minutes": round(sum(c["duration_s"] for c in good) / 60, 1)}

    @app.post("/api/train/consent")
    def train_consent(profile: str = "default"):
        rec.consent(prof(profile))
        return {"ok": True}

    @app.put("/api/train/clips/{idx}")
    async def clip_put(idx: int, request: Request):
        r = await take_put(f"{time.time_ns():016x}", one(idx), request, "default", "")
        if r["ok"] and not r["approved_at"]:
            rec.decide(r["id"], True)
        return old_clip(next(t for t in rec.takes("default", one(idx)) if t["id"] == r["id"]))

    @app.get("/api/train/clips/{idx}")
    def clip_get(idx: int):
        t = shown().get(one(idx))
        if not t:
            raise HTTPException(404)
        return take_audio(t["id"])

    @app.post("/api/train/skip/{idx}")
    def clip_skip(idx: int):
        rec.skip("default", one(idx))
        return {"ok": True}

    checking = threading.Lock()

    def compare(todo: list[dict]) -> tuple[list, int]:
        from mn_layer.normalize import normalize
        res, bad = listen([str(rec.path(t["id"])) for t in todo]), 0
        for t, r in zip(todo, res):
            if "heard" in r:
                said = normalize(t["text"]).text
                bad += rec.heard(t["id"], read_error(said, r["heard"]), r["heard"], READ_ERROR_MAX, missing_words(said, r["heard"]))
        return res, bad

    @app.post("/api/train/check")
    def train_check(profile: str = "default"):
        """Compare chosen clips with their sentence by Mongolian speech recognition (CPU, one pass at a time). A mismatch waits for the user's ear."""
        todo = [t for t in rec.approved(prof(profile)).values() if t["read_error"] is None][:40]
        if not todo:
            return {"checked": 0, "suspicious": 0, "left": 0}
        if not checking.acquire(blocking=False):
            raise HTTPException(409, "Шалгалт явагдаж байна")
        try:
            res, bad = compare(todo)
        finally:
            checking.release()
        left = sum(t["read_error"] is None for t in rec.approved(profile).values())
        return {"checked": len(todo), "suspicious": bad, "left": left if any("heard" in r for r in res) else 0}

    # ---------------------------------------------------------------- the user's own audio and video
    def imports(pid: str) -> dict:
        d = rec.dir(pid)
        for f, get in ((d / "imports.json", lambda j: j), (d / "state.json", lambda j: j.get("imports", {}))):  # state.json: V2.2
            if f.exists():
                return get(json.loads(f.read_text(encoding="utf-8")))
        return {}

    def save_imports(pid: str, s: dict) -> None:
        p = rec.dir(pid) / "imports.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)

    importing: dict = {}

    @app.post("/api/train/import")
    async def train_import(request: Request, filename: str, profile: str = "default", separate: bool = False):
        """The user's own audio or video: cut at pauses into 3-12 s clips with a draft text. Nothing is used until the user has checked the text."""
        base = rec.dir(prof(profile))
        if not rec.profile(profile)["consent"]:
            raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
        ext = Path(filename).suffix.lower()
        if ext not in (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".webm", ".mp4", ".mkv", ".mov"):
            raise HTTPException(400, "Аудио эсвэл видео файл сонгоно уу")
        if importing.get("status") == "running":
            raise HTTPException(409, "Өөр файл боловсруулж байна")
        d = base / "imports"
        d.mkdir(parents=True, exist_ok=True)
        src, size = d / f"_source{ext}", 0
        with open(src, "wb") as f:
            async for part in request.stream():
                size += len(part)
                if size > 4 * 1024**3:
                    raise HTTPException(413, "Файл хэт том (4 GB-аас их)")
                f.write(part)
        importing.clear()
        importing.update(status="running", clips=0, profile=profile, stage="")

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
                if separate:
                    importing["stage"] = "Яриаг хөгжмөөс салгаж байна…"
                    demucs(wav)
                    importing["stage"] = ""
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
                    with gpu():  # recognition uses the GPU when it can, so it waits its turn
                        q = subprocess.run([sys.executable, "-m", "server.asr_mn_worker"], cwd=str(Path(__file__).resolve().parents[1]), input=json.dumps({"files": [str(d / f"{i}.wav") for i in ids]}).encode(), capture_output=True, timeout=6 * 3600)
                    if q.returncode == 0:
                        texts = [" ".join(p["text"] for p in x) for x in json.loads(q.stdout.decode("utf-8").strip().splitlines()[-1])]
                st = imports(profile)
                for i, t in zip(ids, texts):
                    rep = inspect(d / f"{i}.wav")
                    ok, notes = judge(rep, t or "x" * int(rep["duration_s"] * 12))
                    st[i] = {"text": t, "use": False, "ok": ok, "notes": notes, "duration_s": rep["duration_s"], "source": Path(filename).name[:80]}
                save_imports(profile, st)
                importing.update(status="done", clips=len(ids))
            except Exception as e:
                importing.update(status="failed", error=str(e)[:300])
            finally:
                for f in d.glob("_source*"):
                    f.unlink(missing_ok=True)
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    @app.get("/api/train/import")
    def import_state(profile: str = "default"):
        return {**(importing if importing.get("profile") == prof(profile) else {}), "items": [{"id": k, **v} for k, v in sorted(imports(profile).items())]}

    @app.put("/api/train/import/{iid}")
    def import_put(iid: str, b: ImportEdit, profile: str = "default"):
        s = imports(prof(profile))
        if iid not in s:
            raise HTTPException(404)
        if b.use and not b.text.strip():
            raise HTTPException(400, "Бичвэргүй бичлэгийг ашиглах боломжгүй")
        s[iid].update(text=b.text.strip(), use=b.use)
        save_imports(profile, s)
        return {"ok": True}

    @app.delete("/api/train/import/{iid}")
    def import_delete(iid: str, profile: str = "default"):
        s = imports(prof(profile))
        if not s.pop(iid, None):
            raise HTTPException(404)
        (rec.dir(profile) / "imports" / f"{iid}.wav").unlink(missing_ok=True)
        save_imports(profile, s)
        return {"ok": True}

    @app.get("/api/train/import/{iid}/audio")
    def import_audio(iid: str, profile: str = "default"):
        if iid not in imports(prof(profile)):
            raise HTTPException(404)
        return FileResponse(rec.dir(profile) / "imports" / f"{iid}.wav", media_type="audio/wav")

    @app.get("/api/train/export")
    def train_export(profile: str = "default"):
        hold = rec.profile(prof(profile))["plan"]["hold_bad"]
        ok = [t for t in rec.approved(profile).values() if fit(t) or not hold]
        if not ok:
            raise HTTPException(409, "Ашиглах боломжтой бичлэг алга")
        sp, buf, rows = split_of(list(range(len(ok)))), io.BytesIO(), {"train": [], "validation": [], "test": []}
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for i, t in enumerate(ok):
                name = t["sid"][1:] if t["sid"][0] == "b" else t["sid"]
                z.write(rec.root / t["path"], f"wavs/{name}.wav")
                rows[sp[i]].append(json.dumps({"id": name, "audio_path": f"wavs/{name}.wav", "text": t["text"], "language_id": "mn", "duration": t["duration_s"]}, ensure_ascii=False))
            for k, r in rows.items():
                z.writestr(f"{k}.jsonl", "\n".join(r) + ("\n" if r else ""))
            z.writestr("test_texts.txt", "\n".join(S.heldout()) + "\n")
            z.writestr("README.txt", f"{len(ok)} clips, 48 kHz master WAV. Only chosen and approved takes. test_texts.txt: never recorded, for judging the result.\n"
                                     "Speaker consent: confirmed in the app by the recording user.\n")
        return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": "attachment; filename=voice_dataset.zip"})

    @app.get("/api/train/readiness")
    def readiness(profile: str = "default", count: int | None = None):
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
        r = rec.selection(prof(profile), count)
        extra = sum(v["use"] for v in imports(profile).values())
        good = len(r["clips"]) + extra
        why = [] if good >= MIN_CLIPS and r["seconds"] >= 60 and (r["val"] >= 3 or extra) else r["why"]
        checks = [{"name": "Сургалтын код", "ok": code, "note": "" if code else "OmniVoice-ийн суулгалт дутуу"},
                  {"name": "GPU санах ой", "ok": bool(vram and vram >= 5.5), "note": f"{vram} GB байна. Сургалтад 3.3 GB орчим хэрэглэнэ"},
                  {"name": "Сайн бичлэг", "ok": good >= MIN_CLIPS, "note": f"{good} байна, дор хаяж {MIN_CLIPS}, 100 ба түүнээс олон бол илүү"},
                  {"name": "Ярианы хугацаа, шалгах бичлэг", "ok": not why, "note": f"{r['seconds'] / 60:.1f} минут, шалгах бичлэг {r['val']}"}]
        if r["unfit"]:
            checks.append({"name": "Урт нь тохирохгүй", "ok": True, "note": f"{r['unfit']} бичлэг 1–12 секундээс гадуур тул сургалтад орохгүй"})
        if r["held"]:
            checks.append({"name": "Чанарын шалгалт", "ok": True, "note": f"{r['held']} баталсан бичлэг тэнцээгүй тул сургалтад орохгүй. «Бичлэг шалгах» алхамд дахин уншина уу"})
        return {"can_train": all(c["ok"] for c in checks), "checks": checks, "why": why,
                "alternative": "Сургалтгүйгээр: 10 орчим секундийн бичлэгээр «Хоолой хувилах» ашиглана."}

    def usable(profile: str = "default", count: int | None = None, sids: list[str] | None = None):
        """For the trainer: consent and the chosen clips with their spoken text. The words are those that were read, not today's list."""
        from mn_layer.normalize import normalize
        r = rec.selection(profile, count, sids)
        rows = [{"sid": c["sid"], "take": c["take"], "sha256": c["sha256"], "path": rec.root / c["path"], "text": normalize(c["text"]).text, "split": c["split"], "duration": c["duration"]} for c in r["clips"]]
        for i, v in sorted(imports(profile).items()):
            if v["use"] and v["text"].strip() and sids is None:
                rows.append({"sid": "i" + i, "take": i, "sha256": None, "path": rec.dir(profile) / "imports" / f"{i}.wav", "text": normalize(v["text"]).text, "split": "train", "duration": v["duration_s"]})
        return rec.profile(profile)["consent"], rows, r["plan_version"]
    usable.recorder = rec
    return usable
