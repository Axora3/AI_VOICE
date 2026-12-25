"""The same sentences, voices, seeds and steps through two real servers: V2.3.1 (another checkout) and this one. Resumable; the user's studio has priority.
  v24_bench.py speak <system> <server root> <sentence file> [key=value ...]   makes the audio through the server's own HTTP interface
  v24_bench.py judge <system> [<system> ...]                                  recognition (two models), voice similarity, sound measurements
key=value: settings of the request, `voices=a,b` `per=2` (voices per sentence), `engine=...`, `seed=1000`
Files: ~/.cache/mvs-v24/bench/<system>/"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from v24_common import OPEN, give_way, user_busy, ROOT, WORK, save, score, sentences, wait_gpu

BENCH = WORK / "bench"


def voices() -> dict:
    return json.loads((ROOT / "eval" / "v24_voices.json").read_text(encoding="utf-8"))


class Server:
    """A real server of any checkout with its own copy of the library, never the user's data."""

    def __init__(self, root: str, port: int, data: Path):
        self.b, self.p = f"http://127.0.0.1:{port}", None
        env = {**os.environ, "MVS_PORT": str(port), "MVS_DATA_DIR": str(data), "PYTHONUTF8": "1"}
        OPEN.append(self)
        self.log = open(data.parent / f"server_{port}.log", "ab")
        self.p = subprocess.Popen([sys.executable, "-m", "server.app"], cwd=root, env=env, stdout=self.log, stderr=self.log)
        for _ in range(120):
            try:
                if self.call("GET", "/api/health")["ok"]:
                    return
            except OSError:
                time.sleep(1)
        raise RuntimeError("server did not start")

    def call(self, m, path, body=None):
        r = urllib.request.Request(self.b + path, method=m, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=300) as x:
            d = x.read()
            return json.loads(d) if "json" in x.headers.get("content-type", "") else d

    def wait(self, gid, limit=900):
        t = seen = time.time()
        while time.time() - t < limit:
            j = self.call("GET", f"/api/jobs/{gid}")
            if j["status"] in ("done", "failed", "cancelled"):
                return j
            if time.time() - seen > 1.5:
                seen = time.time()
                if user_busy():
                    give_way()
            time.sleep(0.15)
        raise TimeoutError(gid)

    def close(self):
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.p.pid)], capture_output=True)  # the venv's python.exe is only a launcher of the real one
        self.p.wait()
        self.log.close()
        if self in OPEN:
            OPEN.remove(self)


def plan(rows, eng, per):
    """Each sentence is read by `per` voices in turn, so every voice and both sexes get the same share of every kind of sentence."""
    vs = voices()[eng]
    return [(r, vs[(i * per + k) % len(vs)]) for i, r in enumerate(rows) for k in range(per)]


def speak(system, root, name, kv):
    out = BENCH / system
    out.mkdir(parents=True, exist_ok=True)
    rows, per, seed, eng = sentences(name), int(kv.pop("per", 2)), int(kv.pop("seed", 1000)), kv.pop("engine", "omnivoice")
    if "voices" in kv:
        ids = kv.pop("voices").split(",")
        jobs = [(r, {"id": v}) for r in rows for v in ids]
    else:
        jobs = plan(rows, eng, per)
    settings = {k: json.loads(v) if v[:1] in "0123456789-{[tfn\"" else v for k, v in kv.items()}
    f = out / "items.json"
    have = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    todo = [(r, v) for r, v in jobs if f"{r['id']:03}_{v['id']}" not in have]
    if not todo:
        return print(system, "complete", len(have))
    port = int(os.environ.get("BENCH_PORT", "3930"))
    s = Server(root, port, WORK / "data" if "BENCH_DATA" not in os.environ else Path(os.environ["BENCH_DATA"]))
    try:
        wait_gpu()
        t = time.time()  # the first job pays for loading the model and is not part of the measurement
        w = s.wait(s.call("POST", "/api/generate", {"text": "Эхлэхээс өмнөх дасгал өгүүлбэр.", "voice_id": todo[0][1]["id"], "seed": 7, **settings})["ids"][0])
        cold = round(time.time() - t, 1)
        assert w["status"] == "done", w.get("error")
        for n, (r, v) in enumerate(todo):
            rest = wait_gpu() if eng == "omnivoice" else 0
            t = time.time()
            j = s.wait(s.call("POST", "/api/generate", {"text": r["text"], "voice_id": v["id"], "seed": seed + r["id"], **settings})["ids"][0])
            k = f"{r['id']:03}_{v['id']}"
            it = {"sentence": r["id"], "kind": r["kind"], "voice": v["id"], "text": r["text"], "want": r["want"], "said": j.get("normalized_text"), "status": j["status"], "error": j.get("error"), "wall_s": round(time.time() - t, 2), "rest_s": round(rest, 1),
                  "cold_s": cold if n == 0 else 0, "seed": seed + r["id"], "settings": settings, "gid": j["id"], "takes": sum(c.get("n_takes") or 1 for c in j["chunks"]), "parts": [{x: c.get(x) for x in ("synth_text", "duration_s", "pause_after_ms")} for c in j["chunks"]]}
            if j["status"] == "done":
                (out / f"{k}.wav").write_bytes(s.call("GET", f"/api/history/{j['id']}/audio"))
            have[k] = it
            if n % 20 == 19:
                save(f, have)
                print(system, n + 1, "/", len(todo), flush=True)
    finally:
        save(f, have)
        s.close()
    print(system, len(have), "made,", sum(x["status"] != "done" for x in have.values()), "failed")


def sound(a):
    import audio_metrics as m
    p, text = a
    return m.measure(*m.load(p), text)


def ctc_gpu(ck, w, text):
    """The studio's small recogniser, on the GPU when there is room: the same weights, only faster."""
    import torch
    from server import verify
    if ck._m is None:
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        ck._p = Wav2Vec2Processor.from_pretrained(verify.MODEL, revision=verify.REV, local_files_only=True)
        ck._m = Wav2Vec2ForCTC.from_pretrained(verify.MODEL, revision=verify.REV, local_files_only=True).eval()
        try:
            ck._m.to("cuda")
        except Exception:
            ck._m.to("cpu")
    with torch.inference_mode():
        x = ck._p(w, sampling_rate=16000, return_tensors="pt").input_values.to(ck._m.device)
        heard = ck._p.batch_decode(ck._m(x).logits.argmax(-1))[0]
    return verify.judge(text, heard)


def judge(systems):
    from server.speaker import embed_many
    from server.verify import Checker
    from server.asr_mn_worker import load16, open_asr, spans
    import numpy as np
    db = __import__("sqlite3").connect(f"file:{(WORK / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    ref = dict(db.execute("SELECT id, COALESCE(ref_audio, preview_audio) FROM voices"))
    asr, ck = None, Checker()
    for system in systems:
        f = BENCH / system / "items.json"
        it = json.loads(f.read_text(encoding="utf-8"))
        ok = [k for k, x in it.items() if x["status"] == "done"]
        new = [k for k in ok if "buzz" not in it[k]]
        if new:
            wait_gpu()
            asr = asr or open_asr()
            for n, k in enumerate(new):
                if n % 40 == 0:
                    wait_gpu()
                # the same quiet lead-in for every system: 0.1 s less silence before the very same sound cost 30 letters in 89 clips
                w = np.pad(load16(BENCH / system / f"{k}.wav"), int(0.3 * 16000))
                h = asr(w) if len(w) < 9.6 * 16000 else " ".join(asr(w[a:b]) for a, b in spans(w, 9.0))  # Whisper stops at long pauses
                it[k]["buzz"] = {"heard": h} | score(it[k]["want"], h)
            save(f, it)
        for k in [k for k in ok if "ctc" not in it[k]]:
            r = ctc_gpu(ck, load16(BENCH / system / f"{k}.wav"), it[k]["want"])
            it[k]["ctc"] = {"heard": r["heard"], "flags": r["flags"]} | score(it[k]["want"], r["heard"]) if r else None
        save(f, it)
        new = [k for k in ok if "sound" not in it[k]]
        with ProcessPoolExecutor(5) as ex:
            for k, d in zip(new, ex.map(sound, [(BENCH / system / f"{k}.wav", it[k]["want"]) for k in new], chunksize=4)):
                it[k]["sound"] = d
        new = [k for k in ok if "similarity" not in it[k]]
        if new:
            vs = sorted({it[k]["voice"] for k in new})
            e = embed_many([WORK / "data" / ref[v] for v in vs] + [BENCH / system / f"{k}.wav" for k in new])
            base = dict(zip(vs, e))
            for k, x in zip(new, e[len(vs):]):
                it[k]["similarity"] = round(float(np.dot(base[it[k]["voice"]], x)), 4) if x is not None else None
        save(f, it)
        print(system, summary(it))


def summary(it: dict) -> dict:
    import statistics as st
    d = [x for x in it.values() if x["status"] == "done" and x.get("buzz")]
    r = {"n": len(it), "failed": len(it) - len(d)}
    for a in ("buzz", "ctc"):
        y = [x[a] for x in d if x.get(a)]
        r[a] = {"cer": round(sum(v["edits"] for v in y) / sum(v["letters"] for v in y), 4), "edits": sum(v["edits"] for v in y), "letters": sum(v["letters"] for v in y), "clip_mean": round(st.mean(v["edits"] / v["letters"] for v in y), 4), "wer": round(sum(v["word_edits"] for v in y) / sum(v["words"] for v in y), 4), "raw": round(st.mean(v["raw"] for v in y), 4)}
    if all(x.get("sound") for x in d):
        s = [x["sound"] for x in d]
        r |= {"similarity": round(st.mean(x["similarity"] for x in d if x.get("similarity") is not None), 3) if d[0].get("similarity") else None, "lufs": round(st.mean(x["lufs"] for x in s), 1), "peak_max": max(x["true_peak_db"] for x in s), "syl_s": round(st.mean(x["syllables_per_s"] for x in s), 2), "end_drop_min": min(x["end_drop_db"] for x in s),
              "f0_sd": round(st.mean(x["f0"]["sd_semitones"] for x in s if "f0" in x), 2), "audio_s": round(sum(x["seconds"] for x in s), 1), "wall_s": round(sum(x["wall_s"] for x in d), 1), "rtf": round(sum(x["wall_s"] for x in d) / sum(x["seconds"] for x in s), 3), "rest_s": round(sum(x["rest_s"] for x in d), 1)}
    return r


if __name__ == "__main__":
    if sys.argv[1] == "speak":
        speak(sys.argv[2], sys.argv[3], sys.argv[4], dict(x.split("=", 1) for x in sys.argv[5:]))
    else:
        judge(sys.argv[2:])
