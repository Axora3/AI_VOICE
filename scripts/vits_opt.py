"""Can the Mongolian VITS speak more clearly without training? (V2.2 section 06). Nothing in the installed model is changed.
  tune    weight mixes of the two published checkpoints x noise x speed, on 12 tuning sentences, scored by the CTC recogniser
  test    current settings against the chosen ones on 24 NEW sentences, scored by both recognisers (CTC and BuzzASR). Run once.
The best-of-N option picks among takes with the CTC recogniser, so only the BuzzASR score judges it fairly.
Usage (server python): vits_opt.py tune | test"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402

from vits_bench import ASR, MORE, OUT, VitsEngine, score, spoken  # noqa: E402

# written for this test on 2026-12-25, never used before
NEW = [("энгийн", "Манай хөрш өчигдөр шинэ машин худалдаж авчээ."), ("энгийн", "Багш самбар дээр урт тэгшитгэл бичиж тайлбарлав."), ("энгийн", "Голын ус намрын улиралд их татардаг."), ("энгийн", "Тэд үдийн хоолоо идчихээд ажилдаа буцлаа."),
       ("энгийн", "Номын санд чимээгүй байх хэрэгтэй."), ("энгийн", "Дүү маань хөлбөмбөгийн багт тоглодог."), ("асуулт", "Энэ зам хаашаа явдаг вэ?"), ("асуулт", "Та түүнийг сүүлд хэзээ харсан бэ?"), ("асуулт", "Яагаад гэрэл унтарчихав аа?"),
       ("үлгэр", "Хаан ордныхоо өндөр цонхоор алсыг ширтэн зогсоно."), ("үлгэр", "Чоно ойн захад ирээд чимээ чагнан хөдөлсөнгүй."), ("үлгэр", "Хүү сэрэхэд хуучин хайрцаг ор дэргэд нь нээлттэй байв."), ("үлгэр", "Гэнэт хонгилын гүнээс бүдэгхэн инээх дуу гарлаа."),
       ("тоо", "Уралдаанд 86 морь бүртгүүлсэн."), ("тоо", "Тасалбар нь 12,000₮ байсан."), ("огноо", "Музей 1998 оны 5-р сарын 7-нд нээгдсэн."), ("цаг", "Кино 19:30-д эхэлнэ."), ("товчлол", "ЭМЯ шинэ журам баталлаа."), ("гадаад", "Би Netflix дээр кино үзсэн."),
       ("гадаад", "Sakura модны цэцэг хавар дэлгэрдэг."), ("гадаад", "Шинэ laptop минь их хөнгөн."), ("гадаад", "Seoul хотод намар сайхан байдаг."), ("урт", "Салхи улам ширүүсэж, цонхны шил чичрэхэд хүмүүс нэг өрөөнд цугларан гэрлээ бүгдийг нь асаав."),
       ("урт", "Анч удаан мөрдсөний эцэст ханын ёроолд хүрч ирсэн боловч амьтны мөр гэнэт тасарчээ.")]
SPK = ["spk_0105", "spk_0137", "spk_0138", "spk_0331", "spk_0250", "spk_0078"]


class Mixed(VitsEngine):
    """Weights = (1 - a) * base + a * round2. The second is a fine-tune of the first, so a point between them is a valid model."""
    def mix(self, a: float):
        self._load_locked("base")
        self._load_locked("round2")
        m = self._models["base"]
        if not hasattr(self, "_w"):
            self._w = ({k: v.detach().clone() for k, v in m.state_dict().items()}, {k: v.detach().clone() for k, v in self._models["round2"].state_dict().items()})
        b, r = self._w
        m.load_state_dict({k: (b[k] * (1 - a) + r[k] * a) if b[k].is_floating_point() else b[k] for k in b})

    def noise(self, n: float, d: float):
        self._models["base"].noise_scale, self._models["base"].noise_scale_duration = n, d


def tune():
    asr, e, rows = ASR(), Mixed(variant="base", device="cuda"), []
    T = MORE[:12]
    for a in (0.0, 0.15, 0.3, 0.45, 0.6, 1.0):
        e.mix(a)
        for n, d in ((0.0, 0.0), (0.1, 0.1), (0.1, 0.4)):
            for sp in (1.0, 0.9):
                e.noise(n, d)
                c = [score(asr, e.synthesize(t, speaker="base/" + s, seed=7, speed=sp), {"normalized": t, "text": t})["cer2_norm"] for s in SPK for t in T]
                rows.append({"mix": a, "noise": n, "noise_dur": d, "speed": sp, "cer": round(float(np.mean(c)), 4), "se": round(float(np.std(c) / len(c) ** .5), 4)})
                print(rows[-1], flush=True)
    rows.sort(key=lambda r: r["cer"])
    (OUT / "opt_tune.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("best", rows[:5])


def test():
    best = json.loads((OUT / "opt_tune.json").read_text(encoding="utf-8"))[0]
    asr, e, d = ASR(), Mixed(variant="base", device="cuda"), OUT / "opt"
    d.mkdir(exist_ok=True)
    CONF = {"A_current": (dict(mix=0.0, noise=0.1, noise_dur=0.1, speed=1.0), 1), "B_tuned": (best, 1), "C_best_of_4": (best, 4)}
    items = []
    for name, (c, takes) in CONF.items():
        e.mix(c["mix"])
        for s in SPK[:4]:
            for i, (cat, t) in enumerate(NEW):
                said, t0, got = spoken(t), time.perf_counter(), None
                for k in range(takes):
                    e.noise(c["noise"] if k == 0 else 0.15, c["noise_dur"] if k == 0 else 0.3)
                    w = e.synthesize(said, speaker="base/" + s, seed=7 + k, speed=c["speed"])
                    q = score(asr, w, {"normalized": said, "text": t})
                    if got is None or q["cer2_norm"] < got[0]["cer2_norm"]:
                        got = (q, w)
                f = d / f"{name}_{s}_{i:02d}.wav"
                sf.write(str(f), got[1], 24000, subtype="PCM_16")
                items.append({**got[0], "conf": name, "voice": s, "category": cat, "file": f.name, "seconds": round(time.perf_counter() - t0, 2), "audio_s": round(len(got[1]) / 24000, 2)})
        print(name, "CTC", round(float(np.mean([x["cer2_norm"] for x in items if x["conf"] == name])), 4), flush=True)
    e.unload()
    del asr
    torch.cuda.empty_cache()
    (OUT / "opt_test.json").write_text(json.dumps({"items": items, "configs": {k: v[0] | {"takes": v[1]} for k, v in CONF.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("run: vits_opt.py judge")


def judge():
    """BuzzASR; continues where it stopped. `judge cuda` is for an idle GPU."""
    from server.asr_mn_worker import MongolianASR, load16
    from asr_crosscheck import cer, clean
    p = OUT / "opt_test.json"
    D = json.loads(p.read_text(encoding="utf-8"))
    m, t0 = MongolianASR(device=(sys.argv[2:] or ["cpu"])[0]), time.time()
    for x in sorted(D["items"], key=lambda x: (int(x["file"][-6:-4]) * 7 % 24, x["voice"], x["conf"])):  # settings and sentence types advance together, so a partial result is fair
        if "buzz" not in x:
            x["buzz"] = m(load16(OUT / "opt" / x["file"]))
            # the recogniser writes numbers as digits: read them out like the reference
            x["cer_buzz"] = cer(clean(x["normalized"]), clean(spoken(x["buzz"])))
            if time.time() - t0 > 540:
                break
    p.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
    done = [x for x in D["items"] if "buzz" in x]
    print(len(done), "/", len(D["items"]))
    for c in D["configs"]:
        r = [x for x in done if x["conf"] == c]
        if r:
            print(c, "n", len(r), "BuzzASR", round(float(np.mean([x["cer_buzz"] for x in r])), 4), "CTC", round(float(np.mean([x["cer2_norm"] for x in r])), 4))


if __name__ == "__main__":
    {"tune": tune, "test": test, "judge": judge}[sys.argv[1]]()
