"""Runs scripts/train_lora.py for the recorded voice and turns the result into a library voice. Progress is what the trainer wrote, never an estimate made here."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import sentences as S
from .db import DB, new_id, now
from .gpu import Busy
from .recorder import MIN_CLIPS, MIN_VAL, file_sha

ROOT = Path(__file__).resolve().parents[1]
# Sentences nobody records and no import accepts, the same ones for every training, so a voice from 30, 100 and 300 clips can be compared.
EVAL_TEXTS = list(S.heldout()[:5])
LIVE = ("loading", "training", "paused")
STEPS = int(os.environ.get("MVS_TRAIN_STEPS", 0))  # 0: by the number of clips


def steps_for(clips: int) -> int:
    """30 clips gained nothing from 300 steps over 75 (docs/V2_VOICE_TRAINING.md), so the length follows the data."""
    return STEPS or max(100, min(400, 3 * clips))


class Start(BaseModel):
    count: int | None = Field(None, ge=1, le=5000)          # the first N approved clips in the plan's order
    sids: list[str] | None = Field(None, max_length=5000)   # or exactly these


class CompareIn(BaseModel):
    runs: list[str] = Field(min_length=1, max_length=6)


def register(app: FastAPI, db: DB, data: Path, hub, jobs, usable) -> None:
    """usable(profile, count, sids) -> (consent, rows, plan version); see routes_train."""
    base = data / "training" / "lora"
    proc: dict = {"p": None}
    lock = threading.Lock()

    def newest() -> Path | None:
        runs = sorted((p for p in base.glob("*") if (p / "progress.json").exists()), key=lambda p: p.stat().st_mtime) if base.exists() else []
        return runs[-1] if runs else None

    def alive() -> bool:
        return proc["p"] is not None and proc["p"].poll() is None

    def read(run: Path) -> dict:
        d = json.loads((run / "progress.json").read_text(encoding="utf-8"))
        if d["status"] in LIVE and not alive():
            d["status"] = "interrupted"
            d.setdefault("error", "Сургалт тасарсан. Үргэлжлүүлж болно." if (run / "state.pt").exists() else "Сургалт эхлэхдээ зогссон.")
        return d | config(run) | {"run": run.name, "adapter": (run / "adapter.safetensors").exists(), "resumable": (run / "state.pt").exists()}

    def config(run: Path) -> dict:
        f = run / "run.json"
        c = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        return {"profile": c.get("profile", "default"), "clips_used": c.get("clips"), "plan_version": c.get("plan_version"), "manifest_sha256": c.get("manifest_sha256"), "minutes": c.get("minutes"), "compared": c.get("compared")}

    def launch(run: Path, resume: bool, steps: int) -> None:
        """One user of the GPU at a time: speech, recognition and the assistant wait in the same line until the training ends."""
        try:
            jobs.lane.acquire("training", 0)
        except Busy as e:
            raise HTTPException(409, f"GPU завгүй байна: {e}")
        try:
            hub.unload_all()
            (run / "PAUSE").unlink(missing_ok=True)
            (run / "STOP").unlink(missing_ok=True)
            cmd = [sys.executable, str(ROOT / "scripts" / "train_lora.py"), "--data", str(run), "--out", str(run), "--steps", str(steps)] + (["--resume"] if resume else [])
            with open(run / "log.txt", "ab") as out:
                proc["p"] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=out, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            (run / "pid").write_text(str(proc["p"].pid), encoding="utf-8")
        except BaseException:
            jobs.lane.release("training")
            raise

        def watch(p):
            while p.poll() is None:  # too hot or no sensor: the trainer saves its state and rests until the file is gone
                if jobs.lane.unsafe():
                    (run / "PAUSE").write_text(jobs.lane.unsafe(), encoding="utf-8")
                else:
                    (run / "PAUSE").unlink(missing_ok=True)
                time.sleep(1)
            (run / "PAUSE").unlink(missing_ok=True)
            jobs.lane.release("training")
        threading.Thread(target=watch, args=(proc["p"],), daemon=True).start()

    def frozen(run: Path) -> str:
        """Empty when the data is exactly what the training began with, otherwise what changed."""
        c, m = config(run), run / "manifest.json"
        if c["manifest_sha256"] and hashlib.sha256(m.read_bytes()).hexdigest() != c["manifest_sha256"]:
            return "Сургалтын жагсаалт өөрчлөгдсөн"
        for x in json.loads(m.read_text(encoding="utf-8")):
            f = Path(x["file"]) if Path(x["file"]).is_absolute() else run / x["file"]
            if not f.exists() or x.get("sha256") and file_sha(f) != x["sha256"]:
                return f"Бичлэгийн файл алга эсвэл өөрчлөгдсөн: {f.name}"
        return ""

    @app.get("/api/train/run")
    def run_get():
        r = newest()
        return {"min_clips": MIN_CLIPS, "run": read(r) if r else None}

    @app.post("/api/train/run")
    def run_start(resume: bool = False, profile: str = "default", run: str = "", body: Start | None = None):
        body = body or Start()
        with lock:
            last = newest()
            if alive() and last and json.loads((last / "progress.json").read_text(encoding="utf-8"))["status"] not in LIVE:
                try:  # stopped or done: its process needs a few seconds to leave the GPU
                    proc["p"].wait(30)
                    until = time.time() + 5
                    while jobs.lane.owner == "training" and time.time() < until:
                        time.sleep(0.1)
                except subprocess.TimeoutExpired:
                    pass
            if alive():
                raise HTTPException(409, "Сургалт явагдаж байна")
            if not jobs.free():
                raise HTTPException(409, "Яриа үүсгэж байна. Дууссаны дараа эхлүүлнэ үү")
            if resume:
                r = run_dir(run) if run else newest()
                if not r or not (r / "state.pt").exists():
                    raise HTTPException(404, "Үргэлжлүүлэх сургалт алга")
                if why := frozen(r):
                    raise HTTPException(409, why + ". Энэ сургалтыг үргэлжлүүлэхгүй, шинээр эхлүүлнэ үү")
                d = json.loads((r / "progress.json").read_text(encoding="utf-8"))
                old = dict(d)
                d.pop("error", None)
                (r / "progress.json").write_text(json.dumps(d | {"status": "loading"}, ensure_ascii=False), encoding="utf-8")  # not "stopped" while the model loads
                try:
                    launch(r, True, d["steps"])
                except HTTPException:
                    (r / "progress.json").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
                    raise
                return {"run": r.name}
            try:
                consent, clips, version = usable(profile, body.count, body.sids)
            except KeyError:
                raise HTTPException(404, "Профайл олдсонгүй")
            if not consent:
                raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
            if len(clips) < MIN_CLIPS:
                raise HTTPException(409, f"Дор хаяж {MIN_CLIPS} сайн бичлэг хэрэгтэй. Одоо {len(clips)} байна")
            if sum(c["split"] == "val" for c in clips) < MIN_VAL:  # imported audio only: hold some of it out
                for c in clips[:: max(2, len(clips) // MIN_VAL)][:MIN_VAL]:
                    c["split"] = "val"
            name = time.strftime("%Y%m%d-%H%M%S")
            while (base / name).exists():
                time.sleep(1)
                name = time.strftime("%Y%m%d-%H%M%S")
            r = base / name
            (r / "clips").mkdir(parents=True)
            rows = []
            for c in clips:  # a recording is never rewritten, so a hard link freezes it without using space
                f = r / "clips" / f"{c['sid']}.wav"
                try:
                    os.link(c["path"], f)
                except OSError:
                    shutil.copy2(c["path"], f)
                sha = file_sha(f)
                if c["sha256"] and sha != c["sha256"]:
                    shutil.rmtree(r)
                    raise HTTPException(409, f"Бичлэг эвдэрсэн байна: {c['text'][:60]}. «Бичлэг шалгах» алхамд шалгана уу")
                rows.append({"file": f"clips/{f.name}", "text": c["text"], "idx": c["sid"], "take": c["take"], "sha256": sha, "duration": c["duration"], "split": c["split"]})
            raw = json.dumps(rows, ensure_ascii=False, indent=0).encode()
            (r / "manifest.json").write_bytes(raw)
            steps = steps_for(len(clips))
            (r / "run.json").write_text(json.dumps({"profile": profile, "clips": len(rows), "minutes": round(sum(c["duration"] for c in clips) / 60, 2), "plan_version": version, "steps": steps, "seed": 1,
                                                    "manifest_sha256": hashlib.sha256(raw).hexdigest(), "created": now()}, ensure_ascii=False, indent=1), encoding="utf-8")
            (r / "progress.json").write_text(json.dumps({"status": "loading", "step": 0, "steps": steps, "history": []}), encoding="utf-8")
            try:
                launch(r, False, steps)
            except HTTPException:
                shutil.rmtree(r)
                raise
            return {"run": r.name}

    @app.post("/api/train/run/stop")
    def run_stop():
        r = newest()
        if not alive() or not r:
            raise HTTPException(409, "Сургалт явагдаагүй байна")
        (r / "STOP").touch()
        return {"ok": True}

    def checkpoints(r: Path) -> list[dict]:
        h = {x["step"]: x["val"] for x in json.loads((r / "progress.json").read_text(encoding="utf-8")).get("history", [])}
        fs = sorted((r / "checkpoints").glob("*.safetensors")) if (r / "checkpoints").exists() else []
        return [{"step": int(f.stem), "val": h.get(int(f.stem)), "mb": round(f.stat().st_size / 1e6)} for f in fs]

    def run_dir(name: str) -> Path:
        if not re.fullmatch(r"\d{8}-\d{6}", name) or not (base / name / "progress.json").exists():
            raise HTTPException(404, "Сургалт олдсонгүй")
        return base / name

    def rows_of(r: Path, split: str) -> list[dict]:
        rows = [x for x in json.loads((r / "manifest.json").read_text(encoding="utf-8")) if x["split"] == split]
        return [x | {"file": str(r / x["file"])} for x in rows]  # an absolute path (before V2.3) stays as it is

    def reference(r: Path) -> dict:
        return min(rows_of(r, "train"), key=lambda x: abs(x["duration"] - 7))  # a 5-10 s reference works best

    def adapter_file(r: Path, step: int) -> Path:
        f = r / "checkpoints" / f"{step:04d}.safetensors" if step else r / "adapter.safetensors"
        if not f.exists():
            raise HTTPException(404, "Checkpoint олдсонгүй")
        return f

    @app.get("/api/train/runs")
    def runs(profile: str = ""):
        out = []
        for r in sorted((p for p in base.glob("*") if (p / "progress.json").exists()), reverse=True) if base.exists() else []:
            d = read(r)
            if profile and d["profile"] != profile:
                continue
            ev = r / "eval.json"
            out.append({k: d.get(k) for k in ("run", "status", "step", "steps", "val_before", "best", "clips", "peak_vram_gb", "resumable", "profile", "clips_used", "minutes", "plan_version", "sec_per_step", "compared")} | {
                "checkpoints": checkpoints(r), "eval": json.loads(ev.read_text(encoding="utf-8")) if ev.exists() else None, "evaluating": evals.get(r.name)})
        return out

    evals: dict[str, str] = {}

    @app.post("/api/train/runs/{name}/evaluate")
    def evaluate(name: str):
        """Plain cloning against every kept checkpoint: held-out recordings for similarity, recognition for words. Nothing is chosen by the last step."""
        r = run_dir(name)
        if evals.get(name) == "running":
            return {"ok": True}
        cps = [0, *[x["step"] for x in checkpoints(r)]]
        if len(cps) < 2:
            raise HTTPException(409, "Харьцуулах checkpoint алга")

        def work():
            d = r / "eval"
            res = measure([(f"{c:04d}", str(adapter_file(r, c)) if c else None, reference(r)) for c in cps], EVAL_TEXTS, d, [Path(x["file"]) for x in rows_of(r, "val")])
            res = [{"step": c} | x for c, x in zip(cps, res)]
            ok = [x for x in res if x["similarity"] is not None]
            # similarity decides; a checkpoint that garbles words more than plain cloning is not recommended
            base_err = next((x["word_error"] for x in res if x["step"] == 0), None)
            fine = [x for x in ok if x["word_error"] is None or base_err is None or x["word_error"] <= base_err + 0.03]
            (r / "eval.json").write_text(json.dumps({"results": res, "recommended": max(fine or ok, key=lambda x: x["similarity"])["step"] if ok else None, "texts": EVAL_TEXTS,
                                                     "votes": {}}, ensure_ascii=False), encoding="utf-8")
        background(name, work)
        return {"ok": True, "clips": len(cps) * len(EVAL_TEXTS)}

    def background(key: str, work) -> None:
        """Runs work() alone on the GPU. Refused at once when somebody else has it."""
        if alive() or not jobs.free():
            raise HTTPException(409, "GPU завгүй байна. Дууссаны дараа дахин оролдоно уу")
        try:
            jobs.lane.acquire("eval", 0)
        except Busy as e:
            raise HTTPException(409, f"GPU завгүй байна: {e}")
        evals[key] = "running"

        def run():
            try:
                work()
                evals.pop(key, None)
            except Exception as e:
                evals[key] = "error: " + str(e)[:200]
            finally:
                jobs.lane.release("eval")
        threading.Thread(target=run, daemon=True).start()

    def measure(versions: list[tuple], texts: list[str], d: Path, held: list[Path]) -> list[dict]:
        """Speaks the same unseen sentences with every version, then measures likeness to recordings that were not trained on, and the words."""
        import numpy as np
        import soundfile as sf

        from . import asr_mn_worker, speaker
        from .routes_train import read_error
        eng, files = hub.use("omnivoice"), []
        d.mkdir(exist_ok=True, parents=True)
        for tag, adapter, ref in versions:
            for i, t in enumerate(texts):
                while jobs.lane.unsafe():  # rest between sentences when the GPU is too hot
                    time.sleep(1)
                w = eng.synthesize(t, ref_audio=ref["file"], ref_text=ref["text"], speed=0.9, num_step=16, seed=11 + i, adapter=adapter)
                f = d / f"{tag}_{i}.wav"
                sf.write(str(f), w, 24000, subtype="PCM_16")
                files.append(f)
        eng.unload()
        E = speaker.embed_many(held + files)
        H = np.array([e for e in E[:len(held)] if e is not None])
        heard = None
        if asr_mn_worker.installed():
            q = subprocess.run([sys.executable, "-m", "server.asr_mn_worker"], cwd=str(ROOT), input=json.dumps({"files": [str(f) for f in files]}).encode(), capture_output=True, timeout=3600)
            if q.returncode == 0:
                heard = [" ".join(p["text"] for p in x) for x in json.loads(q.stdout.decode("utf-8").strip().splitlines()[-1])]
        out, n = [], len(texts)
        for v in range(len(versions)):
            e = [x for x in E[len(held) + v * n:len(held) + (v + 1) * n] if x is not None]
            err = [read_error(texts[i], heard[v * n + i]) for i in range(n)] if heard else None
            out.append({"similarity": round(float(np.mean([np.mean(H @ x) for x in e])), 3) if len(H) and e else None, "word_error": round(float(np.mean(err)), 3) if err else None})
        return out

    @app.post("/api/train/compare")
    def compare(b: CompareIn):
        """Trainings of different size against each other and against plain cloning: all 20 unseen sentences, one reference, the same held-out recordings."""
        rs = sorted({run_dir(x) for x in b.runs})
        if len({config(r)["profile"] for r in rs}) > 1:
            raise HTTPException(400, "Нэг профайлын сургалтуудыг харьцуулна")
        # held-out by the sentence itself, so what one run held out no other run trained on; checked anyway
        trained = {x["idx"] for r in rs for x in rows_of(r, "train")}
        held = {x["idx"]: Path(x["file"]) for r in rs for x in rows_of(r, "val") if x["idx"] not in trained}
        if len(held) < MIN_VAL:
            raise HTTPException(409, "Аль ч сургалтад ороогүй шалгах бичлэг хүрэлцэхгүй байна")
        ref = reference(rs[0])

        def best(r: Path) -> int:
            f = r / "eval.json"
            return (json.loads(f.read_text(encoding="utf-8")).get("recommended") if f.exists() else 0) or 0

        def work():
            steps = [best(r) for r in rs]
            res = measure([("clone", None, ref)] + [(r.name, str(adapter_file(r, k)), ref) for r, k in zip(rs, steps)], list(S.heldout()), base / "compare", list(held.values()))
            rows = [{"run": None, "clips": 0, "minutes": None} | res[0]] + [{"run": r.name, "step": k, "clips": config(r)["clips_used"], "minutes": config(r)["minutes"]} | x for r, k, x in zip(rs, steps, res[1:])]
            (base / "compare.json").write_text(json.dumps({"rows": rows, "texts": len(S.heldout()), "held_out": len(held), "at": now()}, ensure_ascii=False), encoding="utf-8")
        background("compare", work)
        return {"ok": True}

    @app.get("/api/train/compare")
    def compare_get():
        f = base / "compare.json"
        return {"status": evals.get("compare"), "result": json.loads(f.read_text(encoding="utf-8")) if f.exists() else None}

    @app.get("/api/train/runs/{name}/blind")
    def blind(name: str):
        """Shuffled pairs without names: plain cloning against the recommended checkpoint."""
        r = run_dir(name)
        ev = json.loads((r / "eval.json").read_text(encoding="utf-8")) if (r / "eval.json").exists() else None
        if not ev:
            raise HTTPException(409, "Эхлээд үнэлгээ хийнэ үү")
        cand = ev["recommended"] or max((x["step"] for x in ev["results"]), default=0)
        rnd = random.Random(name + str(len(ev["votes"])))
        out = []
        for i, t in enumerate(ev["texts"]):
            pair = [0, cand]
            rnd.shuffle(pair)
            blinds[(name, i)] = pair
            out.append({"i": i, "text": t, "a": f"/api/train/runs/{name}/clip/{i}/a?t={time.time():.0f}", "b": f"/api/train/runs/{name}/clip/{i}/b?t={time.time():.0f}"})
        return {"pairs": out, "reference": f"/api/train/runs/{name}/reference"}

    blinds: dict = {}

    @app.get("/api/train/runs/{name}/clip/{i}/{side}")
    def blind_clip(name: str, i: int, side: str):
        r, pair = run_dir(name), blinds.get((name, i))
        if not pair or side not in ("a", "b"):
            raise HTTPException(404)
        return FileResponse(r / "eval" / f"{pair[side == 'b']:04d}_{i}.wav", media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/api/train/runs/{name}/reference")
    def ref_clip(name: str):
        return FileResponse(reference(run_dir(name))["file"], media_type="audio/wav")

    @app.post("/api/train/runs/{name}/vote")
    def vote(name: str, i: int, side: str):
        r, pair = run_dir(name), blinds.get((name, i))
        if not pair or side not in ("a", "b", "same"):
            raise HTTPException(400)
        ev = json.loads((r / "eval.json").read_text(encoding="utf-8"))
        ev["votes"][str(i)] = "same" if side == "same" else "clone" if pair[side == "b"] == 0 else "trained"
        (r / "eval.json").write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
        return {"chosen": ev["votes"][str(i)], "votes": ev["votes"]}

    @app.delete("/api/train/runs/{name}")
    def run_delete(name: str):
        """Only the training result. Recordings and voices already saved to the library stay."""
        r = run_dir(name)
        if alive() and r == newest():
            raise HTTPException(409, "Сургалт явагдаж байна")
        shutil.rmtree(r)
        return {"ok": True}

    @app.post("/api/train/run/voice")
    def run_voice(name: str = "Миний сургасан хоолой", run: str = "", step: int = 0):
        """step 0: the checkpoint with the lowest error on held-out recordings."""
        r = run_dir(run) if run else newest()
        if not r or not (r / "adapter.safetensors").exists():
            raise HTTPException(409, "Дууссан сургалт алга")
        d = read(r)
        if d["status"] in LIVE:
            raise HTTPException(409, "Сургалт дуусаагүй байна")
        if alive():  # the trainer reports "done" a moment before its process ends
            try:
                proc["p"].wait(60)
            except subprocess.TimeoutExpired:
                raise HTTPException(409, "Сургалт дуусаагүй байна")
        if not step and (not d.get("best") or d["best"] >= d.get("val_before", 0)):
            raise HTTPException(409, "Сургалт хоолойг сайжруулаагүй тул хадгалсангүй. Энгийн «Хоолой хувилах» ашиглана уу")
        src, ref = adapter_file(r, step), reference(r)
        vid = new_id()
        vdir = data / "voices" / vid
        vdir.mkdir(parents=True)
        shutil.copy(ref["file"], vdir / "reference.wav")
        shutil.copy(src, vdir / "adapter.safetensors")
        db.insert("voices", {"id": vid, "name_mn": name.strip()[:80] or "Миний сургасан хоолой", "language": "mn", "description": f"Өөрийн {len(rows_of(r, 'train'))} бичлэгээр энэ компьютер дээр сургасан хоолой.",
                             "use_cases": "[]", "categories": "[]", "engine": "omnivoice", "kind": "trained", "engine_voice": f"lora:voices/{vid}/adapter.safetensors",
                             "ref_audio": f"voices/{vid}/reference.wav", "ref_text": ref["text"], "license": "Хоолой: миний өөрийн. Загвар: CC-BY-NC, арилжааны бус", "source": f"LoRA {r.name}" + (f" step {step}" if step else ""),
                             "consent": "own", "commercial_use": 0, "verification": "unverified", "created": now()})
        return {"id": vid}

    @app.post("/api/train/voices/{vid}/checkpoint")
    def swap(vid: str, run: str, step: int):
        """Go back to another checkpoint of the same training for a saved voice."""
        v = db.q("SELECT * FROM voices WHERE id=? AND kind='trained'", (vid,))
        if not v or not (v[0]["source"] or "").startswith("LoRA " + run):
            raise HTTPException(404, "Энэ хоолой тэр сургалтаас гараагүй байна")
        shutil.copy(adapter_file(run_dir(run), step), data / "voices" / vid / f"adapter_{step}.safetensors")
        db.update("voices", {"id": vid}, {"engine_voice": f"lora:voices/{vid}/adapter_{step}.safetensors", "source": f"LoRA {run}" + (f" step {step}" if step else "")})
        return {"ok": True}
