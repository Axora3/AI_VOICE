"""N22-06.3, N22-06.4: OmniVoice errors on new sentences with many voices, and "listen and read again" on against off from the SAME first reading.
The CTC recogniser chooses the take, so an independent one (BuzzASR) judges. 8 voices x 10 unseen sentences, 32 steps. Stops between items when the GPU is hot.
Usage (server python): retake_eval.py render <data dir with studio.db and voices> <out dir> | judge - <out dir>"""
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from mn_layer.normalize import normalize  # noqa: E402

OUT = Path(sys.argv[3])
MAN = OUT / "items.json"
save = lambda it: MAN.write_text(json.dumps(it, ensure_ascii=False, indent=1), encoding="utf-8")


def render():
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    from server.sentences import heldout
    from server.thermal import read_sensor
    from server.verify import GOOD, Checker
    D = Path(sys.argv[2])
    OUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{(D / 'studio.db').as_posix()}?mode=ro", uri=True)
    rows = db.execute("SELECT id, ref_audio, ref_text FROM voices WHERE engine='omnivoice' AND voice_role='identity' AND verification='verified' AND kind='donated' ORDER BY id").fetchall()
    rows = [rows[int(i * len(rows) / 8)] for i in range(8)]
    e, ck, items = OmniVoiceEngine(load_config()["omnivoice_model_dir"]), Checker(), []
    e.synthesize("Эхлэл.", instruct="male", num_step=8)  # loading is not part of any time below
    ck.error(np.zeros(24000, "f"), "эхлэл")
    for i, t in enumerate(heldout()[5:15]):
        said = normalize(t).text
        for vid, ref, rt in rows:
            while (s := read_sensor()) is None or s["temp_c"] is None or s["temp_c"] >= 84:
                time.sleep(10)
            say = lambda k: e.synthesize(said, ref_audio=str(D / ref), ref_text=rt, speed=0.9, num_step=32, seed=101 + i + 15485863 * k)
            t0 = time.perf_counter()
            a = say(0)
            one = time.perf_counter() - t0
            ra = ck.report(a, said)
            best, rb = a, None
            if ra["score"] > GOOD:
                b = say(1)
                rb = ck.report(b, said)
                best = b if rb["score"] < ra["score"] else a
            both = time.perf_counter() - t0
            f = f"{vid}_{i:02d}"
            sf.write(str(OUT / f"{f}_off.wav"), a, 24000, subtype="PCM_16")
            if best is not a:
                sf.write(str(OUT / f"{f}_on.wav"), best, 24000, subtype="PCM_16")
            items.append({"voice": vid, "i": i, "said": said, "off": f"{f}_off.wav", "on": f"{f}_{'on' if best is not a else 'off'}.wav", "retaken": rb is not None, "changed": best is not a, "ctc_off": ra["score"], "ctc_on": min(ra["score"], rb["score"] if rb else 9),
                          "s_off": round(one, 2), "s_on": round(both, 2), "audio_s": round(len(a) / 24000, 2)})
            save(items)
    print("pairs", len(items), "retaken", sum(x["retaken"] for x in items), "changed", sum(x["changed"] for x in items))


def judge():
    from server.asr_mn_worker import MongolianASR, load16
    from server.verify import distance, letters
    items = json.loads(MAN.read_text(encoding="utf-8"))
    m = MongolianASR(device="cpu" if "cpu" in sys.argv else "cuda")
    heard = {}
    for x in items:
        for k in ("off", "on"):
            if x[k] not in heard:
                heard[x[k]] = m(load16(OUT / x[k]))
            x["heard_" + k] = heard[x[k]]
            x["cer_" + k] = round(distance(x["said"], normalize(heard[x[k]]).text), 4)
    save(items)
    n = np.array([len(letters(x["said"])) for x in items], float)
    A, B = (np.array([x["cer_" + k] for x in items]) for k in ("off", "on"))
    w = lambda e, idx: float((e[idx] * n[idx]).sum() / n[idx].sum())
    vs = sorted({x["voice"] for x in items})
    by = {v: np.array([i for i, x in enumerate(items) if x["voice"] == v]) for v in vs}
    rng, boot = np.random.default_rng(0), []
    for _ in range(4000):  # voices are drawn again, then their sentences: readings of one voice are not independent
        idx = np.concatenate([rng.choice(by[v], len(by[v])) for v in rng.choice(vs, len(vs))])
        boot.append((w(A, idx), w(B, idx), w(B, idx) - w(A, idx)))
    ci = np.percentile(np.array(boot), [2.5, 97.5], axis=0).round(4)
    al = np.arange(len(items))
    r = {"pairs": len(items), "voices": len(vs), "sentences": len({x["i"] for x in items}), "cer_off": round(w(A, al), 4), "cer_off_ci95": ci[:, 0].tolist(), "cer_on": round(w(B, al), 4), "cer_on_ci95": ci[:, 1].tolist(), "change": round(w(B, al) - w(A, al), 4),
         "change_ci95": ci[:, 2].tolist(), "changed": sum(x["changed"] for x in items), "retaken": sum(x["retaken"] for x in items), "better": int((B < A).sum()), "worse": int((B > A).sum()), "seconds_off": round(sum(x["s_off"] for x in items), 1), "seconds_on": round(sum(x["s_on"] for x in items), 1),
         "audio_s": round(sum(x["audio_s"] for x in items), 1), "per_voice_off": {v: round(w(A, by[v]), 4) for v in vs}, "judge": "BuzzASR/mongolian", "chooser": "wav2vec2-large-xlsr-mongolian"}
    (OUT / "result.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False, indent=1))


{"render": render, "judge": judge}[sys.argv[1]]()
