"""Does "listen and read again" help OmniVoice? The CTC recogniser chooses the take, so an independent one (BuzzASR) is the judge.
16 of the sentences written for vits_opt.py, 2 library voices, 24 steps. Usage (server python): verify_eval.py render | judge [cuda]"""
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

OUT = ROOT / "samples" / "verify"
MAN = OUT / "items.json"


def render():
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    from server.verify import Checker, best_take
    from vits_bench import spoken
    from vits_opt import NEW
    OUT.mkdir(parents=True, exist_ok=True)
    e, ck, items = OmniVoiceEngine(load_config()["omnivoice_model_dir"]), Checker(), []
    db = sqlite3.connect(f"file:{(ROOT / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    rows = db.execute("SELECT id, ref_audio, ref_text FROM voices WHERE engine='omnivoice' AND voice_role='identity' AND verification='verified' AND kind='donated' ORDER BY quality_score LIMIT 60 OFFSET 40").fetchall()[::30]
    pick = [x for i, x in enumerate(NEW) if i % 3 != 2]
    for vid, ref, rt in rows:
        for i, (cat, t) in enumerate(pick):
            said, first = spoken(t), {}

            def take(k):
                if k == 0 and first:
                    return first["w"]
                return e.synthesize(said, ref_audio=str(ROOT / "data" / ref), ref_text=rt, speed=0.9, num_step=24, seed=7 + 7919 * k)
            t0 = time.perf_counter()
            first["w"] = take(0)
            one = time.perf_counter() - t0
            w, err, used = best_take(take, lambda x: ck.error(x, said), 4)
            total = time.perf_counter() - t0
            for conf, x, s in (("single", first["w"], one), ("verified", w, total)):
                f = f"{conf}_{vid}_{i:02d}.wav"
                sf.write(str(OUT / f), x, 24000, subtype="PCM_16")
                items.append({"conf": conf, "voice": vid, "i": i, "category": cat, "said": said, "file": f, "takes": used if conf == "verified" else 1, "seconds": round(s, 1), "audio_s": round(len(x) / 24000, 2)})
    MAN.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    v = [x for x in items if x["conf"] == "verified"]
    print("clips", len(items), "mean takes", np.mean([x["takes"] for x in v]), "time x", round(sum(x["seconds"] for x in v) / sum(x["seconds"] for x in items if x["conf"] == "single"), 2))


def judge():
    from server.asr_mn_worker import MongolianASR, load16
    from server.verify import distance
    from vits_bench import spoken
    items, m, t0, seen = json.loads(MAN.read_text(encoding="utf-8")), MongolianASR(device=(sys.argv[2:] or ["cpu"])[0]), time.time(), {}
    for x in sorted(items, key=lambda x: (x["i"], x["voice"], x["conf"])):
        if "heard" not in x and time.time() - t0 < 540:
            same = x["conf"] == "verified" and x["takes"] == 1 and seen.get((x["voice"], x["i"]))
            x["heard"] = same or m(load16(OUT / x["file"]))
            x["error"] = round(distance(x["said"], spoken(x["heard"])), 4)
        if x["conf"] == "single":
            seen[(x["voice"], x["i"])] = x.get("heard")
    MAN.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    done = [x for x in items if "error" in x]
    print(len(done), "/", len(items), {c: round(float(np.mean([x["error"] for x in done if x["conf"] == c])), 4) for c in ("single", "verified")})


{"render": render, "judge": judge}[sys.argv[1]]()
