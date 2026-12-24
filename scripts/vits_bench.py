"""Mongolian VITS benchmark (V2.1 section 05). Every stage renders and scores in one go; results in samples/vits/<stage>.json
  screen   5 speakers x 6 short sentences, base and round2 weights
  all      78 speakers x 4 short sentences, both weights
  deep     best weights of each speaker that passed `all` x 12 other sentences
  compare  the same 20 sentences by the 4 best VITS speakers and 4 OmniVoice library voices (needs a free GPU)
  library  previews, identity rules and pass/fail for the studio library
  speed    RTF, RAM and VRAM on CPU and GPU
Score: Mongolian wav2vec2 CTC. It was itself trained on Common Voice, like the VITS, so its scores may flatter the VITS.
Usage (server python): vits_bench.py <stage>"""
import json
import os
import sys
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402

from asr_crosscheck import MODEL, REV, cer, clean  # noqa: E402
from mn_layer.normalize import normalize  # noqa: E402
from server.engine_vits import VitsEngine  # noqa: E402

OUT = ROOT / "samples" / "vits"
SHORT = ["Өглөө эрт босоод цонхоо нээв.", "Чи хэзээ ирэх вэ?", "Би маргааш хөдөө явна.", "Энэ ном надад их таалагдсан.", "Гадаа салхи шуурч байна.", "Ээж минь цай чанаж өгсөн."]
MORE = ["Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв.", "Манай сургууль энэ жил зуун жилийн ойгоо тэмдэглэнэ.", "Хүүхдүүд цасан дээр тоглож, инээлдэнэ.",
        "Тэр юу ч хэлэлгүй хаалгаа хаагаад гарчээ.", "Хөгшин эр удаан бодлогоширсны эцэст толгой дохив.", "Уулын орой дээр мөнх цас гялалзана.", "Та надад жаахан туслаач.",
        "Миний хамгийн сайн найз Дарханд амьдардаг.", "Зах дээр өнөөдөр хүн их байлаа.", "Би энэ асуултад хариулж чадахгүй нь.", "Шөнө дөлөөр утас гэнэт дуугарав.", "Үдээс хойш нар гарч, агаар дулаарна."]
COMPARE = [("энгийн", t) for t in MORE[:6]] + [("асуулт", "Чи үнэхээр тэгж бодож байна уу?"), ("асуулт", "Яагаад өчигдөр ирээгүй юм бэ?"),
           ("тоо", "Нийт 247 хүн бүртгүүлжээ."), ("тоо", "Үнэ нь 38,500₮ болжээ."), ("огноо", "2019 оны 11-р сарын 23-нд төрсөн."), ("цаг", "Хурал 14:45-д эхэлнэ."),
           ("товчлол", "АНУ-ын ерөнхийлөгч айлчиллаа."), ("гадаад", "Би Instagram дээр зураг оруулсан."), ("гадаад", "YouTube-д шинэ бичлэг тавилаа."), ("гадаад", "Tokyo хотод бороо орж байна."),
           ("гадаад", "Naruto бол миний дуртай аниме."), ("үлгэр", "Эрт урьд цагт нэгэн баян хаан амьдарч байжээ."), ("үлгэр", "Өвгөн гал руугаа ширтэн суугаад аажуухан ярьж эхлэв."), ("урт", MORE[4] + " " + MORE[10])]


def wer(r, h):
    r, h = r.split(), h.split()
    d = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        p, d[0] = d[0], i
        for j, b in enumerate(h, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (a != b))
    return d[-1] / max(len(r), 1)


class ASR:
    def __init__(self):
        self.m = None

    def load(self):
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.p = Wav2Vec2Processor.from_pretrained(MODEL, revision=REV)
        self.m = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REV).eval().to(self.dev)

    def __call__(self, w):
        if self.m is None:
            self.load()
        x = torchaudio.functional.resample(torch.from_numpy(w), 24000, 16000).numpy()
        with torch.no_grad():
            return self.p.batch_decode(self.m(self.p(x, sampling_rate=16000, return_tensors="pt").input_values.to(self.dev)).logits.argmax(-1))[0].strip()


def spoken(t):
    n = normalize(t)
    return n if isinstance(n, str) else n.text


def run(asr, e, speaker, texts, folder, tag, extra=None):
    items = []
    for i, t in enumerate(texts):
        cat, t = t if isinstance(t, tuple) else ("", t)
        said, t0 = spoken(t), time.perf_counter()
        w = e.synthesize(said, speaker=speaker, seed=7)
        dt = time.perf_counter() - t0
        fn = f"{tag}_{i:02d}.wav"
        folder.mkdir(parents=True, exist_ok=True)
        sf.write(str(folder / fn), w / max(1e-6, np.abs(w).max()) * .9, 24000, subtype="PCM_16")
        items.append(score(asr, w, dict(file=fn, voice=speaker, category=cat, text=t, normalized=said, rtf=round(dt / (len(w) / 24000), 3), **(extra or {}))))
    return items


def score(asr, w, it):
    ref, hyp = clean(it["normalized"]), asr(w.astype(np.float32))
    return it | {"asr2_text": hyp, "cer2_norm": cer(ref, clean(hyp)), "wer": round(wer(ref, clean(hyp)), 3), "raw_cer": cer(clean(it["text"]), clean(hyp))}


def mean(xs):
    xs = list(xs)
    return round(float(np.mean(xs)), 3) if xs else None


def save(name, items, **kw):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps({"items": items, **kw}, ensure_ascii=False, indent=1), encoding="utf-8")


def by(items, k):
    g = {}
    for i in items:
        g.setdefault(i[k], []).append(i["cer2_norm"])
    return {a: mean(b) for a, b in sorted(g.items(), key=lambda kv: np.mean(kv[1]))}


def screen(asr):
    items = []
    for v in ("base", "round2"):
        e = VitsEngine(variant=v)
        for s in ("spk_0053", "spk_0099", "spk_0115", "spk_0349", "spk_0353"):
            items += run(asr, e, s, SHORT, OUT / "screen", f"{v}_{s}", {"variant": v})
        x = [i for i in items if i["variant"] == v]
        print(v, "CER", mean(i["cer2_norm"] for i in x), "WER", mean(i["wer"] for i in x), "RTF", mean(i["rtf"] for i in x), by(x, "voice"))
    save("screen", items)


def all_(asr):
    items = []
    for v in ("base", "round2"):
        e = VitsEngine(variant=v, device="cuda")
        for s in e.list_voices():
            items += run(asr, e, s, SHORT[:4], OUT / "all", f"{v}_{s}", {"variant": v, "key": f"{v}/{s}"})
        c = by([i for i in items if i["variant"] == v], "voice")
        print(v, "speakers", len(c), "median CER", round(float(np.median(list(c.values()))), 3), {f"<={t}": sum(x <= t for x in c.values()) for t in (.05, .1, .15, .2, .3)}, "best", list(c.items())[:6], flush=True)
    save("all", items, ranking=by(items, "key"))


def deep(asr):
    """The better weights of each speaker, 12 longer sentences. The first six also chose the noise setting on five speakers."""
    rank, best, items = json.loads((OUT / "all.json").read_text(encoding="utf-8"))["ranking"], {}, []
    for k, v in rank.items():
        best.setdefault(k.split("/")[1], (k.split("/")[0], v))
    for var in ("base", "round2"):
        e = VitsEngine(variant=var, device="cuda")
        for s, (v, first) in best.items():
            if v == var and first <= 0.25:
                items += run(asr, e, s, MORE, OUT / "deep", f"{var}_{s}", {"variant": var, "key": f"{var}/{s}"})
    c = by(items, "key")
    save("deep", items, ranking=c)
    print("speakers", len(c), "mean CER", mean(c.values()), {f"<={t}": sum(v <= t for v in c.values()) for t in (.05, .1, .15, .2, .25, .3)}, list(c.items())[:10])


def mixed(asr):
    """V2.2: all 78 speakers with the mixed weights chosen by vits_opt.py; each speaker keeps whichever weights read the 12 sentences better."""
    p = OUT / "deep.json"
    D = json.loads(p.read_text(encoding="utf-8"))
    if not (OUT / "deep_v21.json").exists():
        (OUT / "deep_v21.json").write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    D = json.loads((OUT / "deep_v21.json").read_text(encoding="utf-8"))
    old = {k.split("/")[1]: (k, v) for k, v in D["ranking"].items()}
    e, items = VitsEngine(variant="mix45", device="cuda"), []
    for s in e.list_voices():
        items += run(asr, e, "mix45/" + s, MORE, OUT / "deep", f"mix45_{s}", {"variant": "mix45", "key": f"mix45/{s}"})
    new, best = by(items, "key"), {}
    for k, v in new.items():
        s = k.split("/")[1]
        best[k if s not in old or v <= old[s][1] else old[s][0]] = min(v, old.get(s, (k, v))[1])
    p.write_text(json.dumps({"items": items, "ranking": dict(sorted(best.items(), key=lambda kv: kv[1])), "mix45": new}, ensure_ascii=False, indent=1), encoding="utf-8")
    c = list(best.values())
    print("speakers", len(c), "mean CER", mean(c), {f"<={t}": sum(v <= t for v in c) for t in (.05, .08, .1, .15, .2, .3)}, "mixed weights chosen", sum(k.startswith("mix") for k in best))


def compare(asr):
    import sqlite3
    items, omni = [], []
    (OUT / "compare").mkdir(parents=True, exist_ok=True)
    from server.config import load_config
    from server.engine import OmniVoiceEngine
    cfg = load_config()
    db = sqlite3.connect(f"file:{(ROOT / 'data/studio.db').as_posix()}?mode=ro", uri=True)
    rows = db.execute("SELECT id, ref_audio, ref_text FROM voices WHERE engine='omnivoice' AND voice_role='identity' AND verification='verified' ORDER BY quality_score DESC LIMIT 4").fetchall()
    o = OmniVoiceEngine(cfg["omnivoice_model_dir"])
    for vid, ref, rt in rows:
        for i, (cat, t) in enumerate(COMPARE):
            said, t0 = spoken(t), time.perf_counter()
            w = o.synthesize(said, ref_audio=str(ROOT / "data" / ref), ref_text=rt, speed=0.9, num_step=16, seed=7)
            dt, fn = time.perf_counter() - t0, f"omni_{vid}_{i:02d}.wav"
            sf.write(str(OUT / "compare" / fn), w, 24000, subtype="PCM_16")
            omni.append((w, dict(engine="omnivoice", file=fn, voice=vid, category=cat, text=t, normalized=said, rtf=round(dt / (len(w) / 24000), 3))))
    o.unload()  # 6 GB: the recogniser loads only after the speech model has left
    items += [score(asr, w, d) for w, d in omni]
    for k in list(json.loads((OUT / "deep.json").read_text(encoding="utf-8"))["ranking"])[:4]:
        v, s = k.split("/")
        items += run(asr, VitsEngine(variant=v), s, COMPARE, OUT / "compare", f"vits_{v}_{s}", {"engine": "vits_mn", "key": k})
    save("compare", items)
    for g in ("vits_mn", "omnivoice"):
        x = [i for i in items if i["engine"] == g]
        print(g, "CER", mean(i["cer2_norm"] for i in x), "median", round(float(np.median([i["cer2_norm"] for i in x])), 3), "WER", mean(i["wer"] for i in x), "raw CER", mean(i["raw_cer"] for i in x), "RTF", mean(i["rtf"] for i in x), by(x, "voice"), by(x, "category"))


def library(asr):
    """Previews and identity for the studio library. Pass: mean CER over the 12 `deep` sentences <= 0.20.
    Identity: the same three rules as scripts/voice_bank_gate.py, against every voice already in the library."""
    e = {v: VitsEngine(variant=v, device="cuda") for v in ("base", "round2", "mix45")}
    for x in e.values():
        x.load()  # before speechbrain: its lazy modules break later transformers imports
    from identity_calibration import ECAPA
    from voice_bank import REF_MN, SECOND_MN
    from voice_bank_gate_lib import THR, f0, to16
    spk, d = ECAPA(), OUT / "library"
    d.mkdir(parents=True, exist_ok=True)
    acc = {}
    bank = json.loads((ROOT / "samples/voice_bank/bank.json").read_text(encoding="utf-8"))
    for b in bank:
        if b.get("role") == "identity":
            acc[b["id"]] = spk(to16(ROOT / "samples/voice_bank" / b["mn_file"]))
    for x in json.loads((ROOT / "samples/voice_pack/identity_clusters.json").read_text(encoding="utf-8")):
        acc[x["representative"].replace("design__", "d_").replace(".wav", "")] = spk(to16(ROOT / "samples/voice_pack" / x["representative"]))
    items, second = [], {}
    for k, c in json.loads((OUT / "deep.json").read_text(encoding="utf-8"))["ranking"].items():
        v, s = k.split("/")
        fa, fb = f"{v}_{s}_a.wav", f"{v}_{s}_b.wav"
        for f, t in ((fa, REF_MN), (fb, SECOND_MN)):
            parts = [e[v].synthesize(x.strip() + ".", speaker=s, seed=7) for x in t.split(".") if x.strip()]
            sf.write(str(d / f), np.concatenate([np.concatenate([p, np.zeros(6000, np.float32)]) for p in parts]), 24000, subtype="PCM_16")
        a, b2 = to16(d / fa), to16(d / fb)
        ea, eb = spk(a), spk(b2)
        it = {"id": "mv_" + s[4:], "key": k, "file": fa, "cer": c, "pass": c <= 0.20, "f0": f0(a), "self_sim": round(float(ea @ eb), 3), "checked": time.time(), "role": "style_preset", "identity": "mv_" + s[4:]}
        if it["pass"]:
            near = max(acc, key=lambda x: float(acc[x] @ ea))
            it["nearest"], it["nearest_sim"] = near, round(float(acc[near] @ ea), 3)
            if it["nearest_sim"] < THR and it["self_sim"] >= THR:
                it["role"], acc[it["id"]], second[it["id"]] = "identity", ea, eb
            else:
                it["identity"] = near
        items.append(it)
    for it in items:  # rule 3, once every voice is known
        if it["id"] in second:
            best = max(acc, key=lambda x: float(acc[x] @ second[it["id"]]))
            if best != it["id"]:
                it["role"], it["identity"], it["demoted"] = "style_preset", best, "second sentence is closer to " + best
    save("library", items)
    ok = [i for i in items if i["pass"]]
    print("candidates", len(items), "passed", len(ok), "identities", sum(i["role"] == "identity" for i in ok), "high voice", sum(i["f0"] >= 165 for i in ok if i["role"] == "identity"))


def speed(_):
    import psutil
    out, t = {}, spoken(COMPARE[-1][1])
    for d in ("cpu", "cuda"):
        r0 = psutil.Process().memory_info().rss
        e = VitsEngine(device=d)
        if d == "cuda":
            torch.cuda.reset_peak_memory_stats()
        e.load()
        e.synthesize(t, speaker="spk_0115", seed=1)
        r = []
        for k in range(5):
            t0 = time.perf_counter()
            w = e.synthesize(t, speaker="spk_0115", seed=k)
            r.append((time.perf_counter() - t0) / (len(w) / 24000))
        out[d] = {"rtf": round(float(np.median(r)), 3), "audio_s": round(len(w) / 24000, 1), "load_s": e.status().load_seconds, "ram_mb_added": round((psutil.Process().memory_info().rss - r0) / 1e6),
                  "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 1e6) if d == "cuda" else 0}
    save("speed", [], **out)
    print(json.dumps(out))


if __name__ == "__main__":
    st = sys.argv[1]
    {"screen": screen, "all": all_, "deep": deep, "compare": compare, "mixed": mixed, "library": library, "speed": speed}[st](None if st == "speed" else ASR())
