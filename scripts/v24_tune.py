"""One lever at a time on the DEVELOPMENT text (eval/v24_dev.tsv), never on the held-out sentences. Direct calls of the engine, same seeds everywhere.
v24_tune.py <name>=<json of generate() arguments> ...   -> ~/.cache/mvs-v24/tune/<name>/   (resumable)"""
import json
import sys
import time

import numpy as np

from v24_common import ROOT, WORK, save, score, sentences, wait_gpu
from v24_bench import sound

OUT = WORK / "tune"


def main():
    import sqlite3
    from concurrent.futures import ProcessPoolExecutor

    import soundfile as sf
    import torch
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    e = None
    db = sqlite3.connect(f"file:{(WORK / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    vs = {v["id"]: db.execute("SELECT ref_audio, ref_text FROM voices WHERE id=?", (v["id"],)).fetchone() for v in json.loads((ROOT / "eval/v24_voices.json").read_text(encoding="utf-8"))["omnivoice"]}
    rows = sentences("v24_dev.tsv")
    names = []
    for a in sys.argv[1:]:
        name, kw = a.split("=", 1)
        kw = json.loads(kw)
        names.append(name)
        f = OUT / name / "items.json"
        it = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        for n, r in enumerate(rows):
            for v in [list(vs)[n % 4], list(vs)[(n + 1) % 4]]:  # one man, one woman per sentence
                k = f"{r['id']:02}_{v}"
                if k in it:
                    continue
                if e is None:
                    wait_gpu()
                    e = OmniVoiceEngine(load_config()["omnivoice_model_dir"])
                    e.load()
                wait_gpu()
                torch.manual_seed(2400 + r["id"] + 5000 * name.endswith("_s2"))
                p = e._prompt_cache.get(v) or e._model.create_voice_clone_prompt(ref_audio=str(WORK / "data" / vs[v][0]), ref_text=vs[v][1])
                e._prompt_cache[v] = p
                e._last_used = time.time()
                t = time.time()
                w = e._model.generate(**({"text": r["want"], "language": "mn", "num_step": 32, "guidance_scale": 2.0, "speed": 0.9, "voice_clone_prompt": p} | kw))[0].detach().float().cpu().numpy().squeeze()
                (OUT / name).mkdir(parents=True, exist_ok=True)
                sf.write(str(OUT / name / f"{k}.wav"), w, 24000, subtype="PCM_16")
                it[k] = {"voice": v, "want": r["want"], "wall_s": round(time.time() - t, 2)}
            save(f, it)
    if e:
        e.unload()
    from server.asr_mn_worker import load16, open_asr
    from server.speaker import embed_many
    asr = None
    for name in names:
        f = OUT / name / "items.json"
        it = json.loads(f.read_text(encoding="utf-8"))
        new = [k for k in it if "buzz" not in it[k]]
        if new:
            asr = asr or open_asr()
            for k in new:
                it[k]["buzz"] = score(it[k]["want"], asr(load16(OUT / name / f"{k}.wav")))
            with ProcessPoolExecutor(5) as ex:
                for k, d in zip(new, ex.map(sound, [(OUT / name / f"{k}.wav", it[k]["want"]) for k in new])):
                    it[k]["sound"] = d
            em = embed_many([WORK / "data" / vs[v][0] for v in vs] + [OUT / name / f"{k}.wav" for k in new])
            b = dict(zip(vs, em))
            for k, x in zip(new, em[len(vs):]):
                it[k]["similarity"] = round(float(np.dot(b[it[k]["voice"]], x)), 4)
            save(f, it)
        show(name, it)


def show(name, it):
    d = list(it.values())
    m = lambda g: float(np.mean([g(x) for x in d]))
    print(f"{name:18} n={len(d)} CER {sum(x['buzz']['edits'] for x in d) / sum(x['buzz']['letters'] for x in d):.3f}  pitch sd {m(lambda x: x['sound'].get('f0', {}).get('sd_semitones', 0)):.2f}  same voice {m(lambda x: x['similarity']):.3f}  syl/s {m(lambda x: x['sound']['syllables_per_s']):.2f}  noise {m(lambda x: x['sound']['noise_floor_db'] or -120):.0f} dB  2-5k {m(lambda x: x['sound']['bands_pct']['2k-5k']):.2f}%  end drop min {min(x['sound']['end_drop_db'] for x in d):.0f}  edges {m(lambda x: x['sound']['lead_s']):.2f}/{m(lambda x: x['sound']['tail_s']):.2f} s  sec/audio-sec {sum(x['wall_s'] for x in d) / sum(x['sound']['seconds'] for x in d):.2f}", flush=True)


if __name__ == "__main__":
    main()
