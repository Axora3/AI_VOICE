"""Runs scripts/train_lora.py for the recorded voice and turns the result into a library voice. Progress is what the trainer wrote, never an estimate made here."""
from __future__ import annotations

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

from .db import DB, new_id, now

ROOT = Path(__file__).resolve().parents[1]
MIN_CLIPS = 30
# never part of the 300 recorder sentences
EVAL_TEXTS = ["Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв.", "Чи үнэхээр энэ бүхнийг ганцаараа хийсэн юм уу?", "Маргааш өглөө эрт гарч, уулын орой дээр нар мандахыг хүлээнэ."]
STEPS = int(os.environ.get("MVS_TRAIN_STEPS", 0))  # 0: by the number of clips


def steps_for(clips: int) -> int:
    """30 clips gained nothing from 300 steps over 75 (docs/V2_VOICE_TRAINING.md), so the length follows the data."""
    return STEPS or max(100, min(400, 3 * clips))


def register(app: FastAPI, db: DB, data: Path, hub, jobs, usable) -> None:
    """usable() -> (consent, [(idx, path, spoken text, split, duration)])"""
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
        if d["status"] in ("loading", "training") and not alive():
            d["status"] = "interrupted"
            d.setdefault("error", "Сургалт тасарсан. Үргэлжлүүлж болно." if (run / "state.pt").exists() else "Сургалт эхлэхдээ зогссон.")
        return d | {"run": run.name, "adapter": (run / "adapter.safetensors").exists(), "resumable": (run / "state.pt").exists()}

    def launch(run: Path, resume: bool, steps: int) -> None:
        jobs.paused = True  # one user of the GPU at a time; queued speech waits
        hub.unload_all()
        cmd = [sys.executable, str(ROOT / "scripts" / "train_lora.py"), "--data", str(run), "--out", str(run), "--steps", str(steps)] + (["--resume"] if resume else [])
        proc["p"] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=open(run / "log.txt", "ab"), stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        def wait(p):
            p.wait()
            jobs.paused = False
        threading.Thread(target=wait, args=(proc["p"],), daemon=True).start()

    @app.get("/api/train/run")
    def run_get():
        r = newest()
        return {"min_clips": MIN_CLIPS, "run": read(r) if r else None}

    @app.post("/api/train/run")
    def run_start(resume: bool = False):
        with lock:
            if alive():
                raise HTTPException(409, "Сургалт явагдаж байна")
            if jobs.current:
                raise HTTPException(409, "Яриа үүсгэж байна. Дууссаны дараа эхлүүлнэ үү")
            if resume:
                r = newest()
                if not r or not (r / "state.pt").exists():
                    raise HTTPException(404, "Үргэлжлүүлэх сургалт алга")
                d = json.loads((r / "progress.json").read_text(encoding="utf-8"))
                d.pop("error", None)
                (r / "progress.json").write_text(json.dumps(d | {"status": "loading"}, ensure_ascii=False), encoding="utf-8")  # not "stopped" while the model loads
                launch(r, True, d["steps"])
                return {"run": r.name}
            consent, clips = usable()
            if not consent:
                raise HTTPException(403, "Эхлээд энэ нь таны өөрийн хоолой гэдгийг баталгаажуулна уу")
            if len(clips) < MIN_CLIPS:
                raise HTTPException(409, f"Дор хаяж {MIN_CLIPS} сайн бичлэг хэрэгтэй. Одоо {len(clips)} байна")
            run = base / time.strftime("%Y%m%d-%H%M%S")
            run.mkdir(parents=True)
            n_val = max(3, len(clips) // 12)
            rows = [{"file": str(p), "text": t, "idx": i, "duration": d, "split": "val" if k % max(2, len(clips) // n_val) == 1 else "train"} for k, (i, p, t, _, d) in enumerate(clips)]
            (run / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            (run / "progress.json").write_text(json.dumps({"status": "loading", "step": 0, "steps": steps_for(len(clips)), "history": []}), encoding="utf-8")
            launch(run, False, steps_for(len(clips)))
            return {"run": run.name}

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
        return [x for x in json.loads((r / "manifest.json").read_text(encoding="utf-8")) if x["split"] == split]

    def reference(r: Path) -> dict:
        return min(rows_of(r, "train"), key=lambda x: abs(x["duration"] - 7))  # a 5-10 s reference works best

    def adapter_file(r: Path, step: int) -> Path:
        f = r / "checkpoints" / f"{step:04d}.safetensors" if step else r / "adapter.safetensors"
        if not f.exists():
            raise HTTPException(404, "Checkpoint олдсонгүй")
        return f

    @app.get("/api/train/runs")
    def runs():
        out = []
        for r in sorted((p for p in base.glob("*") if (p / "progress.json").exists()), reverse=True) if base.exists() else []:
            d = read(r)
            ev = r / "eval.json"
            out.append({k: d.get(k) for k in ("run", "status", "step", "steps", "val_before", "best", "clips", "peak_vram_gb", "resumable")} | {
                "checkpoints": checkpoints(r), "eval": json.loads(ev.read_text(encoding="utf-8")) if ev.exists() else None, "evaluating": evals.get(r.name)})
        return out

    evals: dict[str, str] = {}

    @app.post("/api/train/runs/{name}/evaluate")
    def evaluate(name: str):
        """Plain cloning against every kept checkpoint: held-out recordings for similarity, recognition for words. Nothing is chosen by the last step."""
        r = run_dir(name)
        if alive() or jobs.current or jobs.q.qsize():
            raise HTTPException(409, "GPU завгүй байна. Дууссаны дараа дахин оролдоно уу")
        if evals.get(name) == "running":
            return {"ok": True}
        cps = [0, *[x["step"] for x in checkpoints(r)]]
        if len(cps) < 2:
            raise HTTPException(409, "Харьцуулах checkpoint алга")
        evals[name] = "running"
        jobs.paused = True

        def work():
            try:
                import numpy as np
                import soundfile as sf

                from . import asr_mn_worker, speaker
                eng, ref, d = hub.use("omnivoice"), reference(r), r / "eval"
                d.mkdir(exist_ok=True)
                files = []
                for s in cps:
                    for i, t in enumerate(EVAL_TEXTS):
                        w = eng.synthesize(t, ref_audio=ref["file"], ref_text=ref["text"], speed=0.9, num_step=16, seed=11 + i, adapter=str(adapter_file(r, s)) if s else None)
                        f = d / f"{s:04d}_{i}.wav"
                        sf.write(str(f), w, 24000, subtype="PCM_16")
                        files.append(f)
                eng.unload()
                held = [Path(x["file"]) for x in rows_of(r, "val")]
                E = speaker.embed_many(held + files)
                H = np.array([e for e in E[:len(held)] if e is not None])
                heard = None
                if asr_mn_worker.installed():
                    q = subprocess.run([sys.executable, "-m", "server.asr_mn_worker"], cwd=str(ROOT), input=json.dumps({"files": [str(f) for f in files]}).encode(), capture_output=True, timeout=3600)
                    if q.returncode == 0:
                        heard = [" ".join(p["text"] for p in x) for x in json.loads(q.stdout.decode("utf-8").strip().splitlines()[-1])]
                from .routes_train import read_error
                res, k = [], 0
                for s in cps:
                    e = [x for x in E[len(held) + k:len(held) + k + len(EVAL_TEXTS)] if x is not None]
                    res.append({"step": s, "similarity": round(float(np.mean([np.mean(H @ x) for x in e])), 3) if len(H) and e else None,
                                "word_error": round(float(np.mean([read_error(EVAL_TEXTS[i], heard[k + i]) for i in range(len(EVAL_TEXTS))])), 3) if heard else None})
                    k += len(EVAL_TEXTS)
                ok = [x for x in res if x["similarity"] is not None]
                # similarity decides; a checkpoint that garbles words more than plain cloning is not recommended
                base_err = next((x["word_error"] for x in res if x["step"] == 0), None)
                fine = [x for x in ok if x["word_error"] is None or base_err is None or x["word_error"] <= base_err + 0.03]
                (r / "eval.json").write_text(json.dumps({"results": res, "recommended": max(fine or ok, key=lambda x: x["similarity"])["step"] if ok else None, "texts": EVAL_TEXTS,
                                                         "votes": {}}, ensure_ascii=False), encoding="utf-8")
                evals.pop(name, None)
            except Exception as e:
                evals[name] = "error: " + str(e)[:200]
            finally:
                jobs.paused = False
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "clips": len(cps) * len(EVAL_TEXTS)}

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
        if d["status"] in ("loading", "training"):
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
