"""Is a full-length sentence read worse on its own than in a paragraph? OmniVoice, development passages written for this question only (not in v24_heldout.tsv).
Every sentence has at least 20 letters, so this is apart from v24_short.py. Each sentence alone, and the passage in one breath; both joined with nothing between, so no judge hears a longer pause.
Usage: v24_context.py | v24_context.py judge   -> ~/.cache/mvs-v24/context/"""
import json
import sqlite3
import sys
import time

import numpy as np

from v24_common import WORK, save, score, wait_gpu

P = [("Хөгшин загасчин завиа түлхэж, нам гүм нуур руу орлоо.", "Усан дээр манан татаж, эрэг аажмаар үзэгдэхээ болив."),
     ("Тэр хуучин зургийн цомгийг нээгээд удаан ширтлээ.", "Зураг бүрийн цаана мартагдсан нэг түүх нуугдаж байв."),
     ("Галт тэрэг хөдлөхөд цонхны цаана хот алсарч эхэллээ.", "Би эргэж ирэх эсэхээ тэр үед мэдээгүй."),
     ("Багш самбарын өмнө зогсоод ангиа тойруулан харав.", "Хүүхдүүд бүгд чимээгүй болж, түүний үгийг хүлээлээ."),
     ("Уулын оройд гарахад салхи улам хүчтэй болж байлаа.", "Бид гар гараасаа барилцаад алхам алхмаар урагшиллаа."),
     ("Дэлгүүрийн эзэн жижигхэн хайрцаг гаргаж ирэв.", "Дотор нь хэдэн зуун жилийн настай мөнгөн бөгж байлаа."),
     ("Орой болоход гудамжны гэрлүүд нэг нэгээрээ асав.", "Тэр малгайгаа дарж өмсөөд хурдан алхаж одлоо."),
     ("Манай баг гурван сарын турш энэ төсөл дээр ажилласан.", "Өнөөдөр бид үр дүнгээ анх удаа танилцуулах гэж байна.")]
OUT, VOICES, SEEDS = WORK / "context", ("vd_6c3a2264", "vd_8ab2dcfd"), (0, 1)


def main():
    import soundfile as sf
    import torch
    from server import prosody
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    OUT.mkdir(exist_ok=True)
    f = OUT / "items.json"
    it = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    db = sqlite3.connect(f"file:{(WORK / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    wait_gpu()
    e = OmniVoiceEngine(load_config()["omnivoice_model_dir"])
    e.load()
    for v in VOICES:
        r = db.execute("SELECT ref_audio, ref_text FROM voices WHERE id=?", (v,)).fetchone()
        e._prompt_cache[v] = e._model.create_voice_clone_prompt(ref_audio=str(WORK / "data" / r[0]), ref_text=r[1])

    def say(t, v, seed):
        wait_gpu()
        e._last_used = time.time()
        torch.manual_seed(seed)
        return prosody.tidy(e._model.generate(text=t, language="mn", num_step=32, guidance_scale=2.0, speed=0.9, voice_clone_prompt=e._prompt_cache[v])[0].detach().float().cpu().numpy().squeeze(), 24000)
    for i, (a, b) in enumerate(P):
        for v in VOICES:
            for s in SEEDS:
                k, seed = f"{i}_{v}_{s}", 8100 + 97 * s + 10 * i
                if k in it:
                    continue
                for how, w in (("apart", np.concatenate([say(a, v, seed), say(b, v, seed + 1)])), ("together", say(f"{a} {b}", v, seed))):
                    sf.write(str(OUT / f"{how}_{k}.wav"), w, 24000, subtype="PCM_16")
                it[k] = {"text": f"{a} {b}"}
                save(f, it)
    e.unload()


def judge():
    from types import SimpleNamespace

    import audio_metrics as m
    from server.asr_mn_worker import load16, open_asr
    from v24_bench import ctc_gpu
    f = OUT / "items.json"
    it = json.loads(f.read_text(encoding="utf-8"))
    ck = SimpleNamespace(_m=None, _p=None)
    pad = lambda p: np.pad(load16(p), 4800)
    for k, x in it.items():
        for h in ("apart", "together"):
            x.setdefault(h, {})
            if "ctc" not in x[h]:
                x[h]["ctc"] = score(x["text"], ctc_gpu(ck, pad(OUT / f"{h}_{k}.wav"), x["text"])["heard"])
                y, sr = m.load(OUT / f"{h}_{k}.wav")
                q = m.f0(y, sr)
                x[h]["f0_sd"] = float(np.std(12 * np.log2(q / np.median(q))))
    ck._m = None
    wait_gpu()
    asr = open_asr()
    for k, x in it.items():
        for h in ("apart", "together"):
            if "buzz" not in x[h]:
                x[h]["buzz"] = score(x["text"], asr(pad(OUT / f"{h}_{k}.wav")))
    save(f, it)
    K = list(it)
    G = [[k for k in K if k.startswith(f"{i}_")] for i in range(len(P))]
    rng = np.random.default_rng(1)
    for j in ("ctc", "buzz"):
        rate = lambda ks, h: sum(it[k][h][j]["edits"] for k in ks) / sum(it[k][h][j]["letters"] for k in ks)
        d = [rate(ks, "together") - rate(ks, "apart") for ks in ([k for i in rng.integers(0, len(G), len(G)) for k in G[i]] for _ in range(4000))]
        e = [it[k]["together"][j]["edits"] - it[k]["apart"][j]["edits"] for k in K]
        print(f"{j}: apart {100 * rate(K, 'apart'):.1f}%  together {100 * rate(K, 'together'):.1f}%  difference {100 * (rate(K, 'together') - rate(K, 'apart')):+.1f} [{100 * np.percentile(d, 2.5):+.1f}, {100 * np.percentile(d, 97.5):+.1f}]  together better {sum(v < 0 for v in e)} worse {sum(v > 0 for v in e)} of {len(e)}")
    print("pitch movement", {h: round(float(np.mean([it[k][h]["f0_sd"] for k in K])), 2) for h in ("apart", "together")})


if __name__ == "__main__":
    judge() if sys.argv[1:] == ["judge"] else main()
