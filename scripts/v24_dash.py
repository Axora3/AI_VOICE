"""Mongolian VITS and short lines, on development text only (none is in v24_heldout.tsv): is a short sentence read worse on its own than together with its neighbour?
First question asked was whether the dash in front of a line does harm: 12 lines x 4 voices, BuzzASR 32.0 % with it, 39.2 % without, difference not proven. It stays.
Control: the very same "together" sound with only the silence between the sentences made longer ("widened"). If that alone costs letters, it is the judge and not the voice.
Usage: v24_dash.py speak | widen | judge ctc | judge buzz"""
import json
import sys

import numpy as np
import soundfile as sf

from v24_common import WORK, save, score, wait_gpu
from server.engine_vits import SR_OUT, VitsEngine

PAIRS = [("— Сайн байна уу?", "— Удаан уулзсангүй шүү."), ("— Чи гэртээ юу?", "— Тийм, чи хүрээд ир."), ("— Маргааш хэдэд гарах вэ?", "— Өглөө эртхэн."), ("— Гэмтсэн үү?", "— Зүв зүгээр, санаа зоволтгүй."),
         ("— Тэр хэн байсан юм?", "— Миний дүү."), ("— Үүнийг өнөөдөр дуусга.", "— Ойлголоо, би хийчихье."), ("— Жолооч нь хэн бэ?", "— Мэдэхгүй ээ."), ("— Энэ үнэн үү?", "— Арай ч дээ, худлаа ярьж байна."),
         ("Салхи намдав.", "Хот унтаж байлаа."), ("Тэр зогслоо.", "Ард нь хэн нэгэн амьсгалж байв."), ("Гэрэл унтарлаа.", "Хэн ч дуугарсангүй."), ("— Хоолоо идсэн үү?", "— Идсэн, цай л ууя."), ("— Дэлгүүр онгорхой юу?", "— Хаагдчихсан байна лээ."), ("Хаалга хаагдав.", "Одоо буцах зам байхгүй.")]
V = ["spk_0250", "spk_0105", "spk_0255", "spk_0074"]
OUT = WORK / "dash"


def speak():
    OUT.mkdir(exist_ok=True)
    e, gap = VitsEngine(), np.zeros(int(SR_OUT * 0.2), np.float32)  # 0.16 s stays at both ends, so about 0.45 s is heard
    for i, (a, b) in enumerate(PAIRS):
        for v in V:
            kw = {"speaker": v, "seed": 500 + i, "speed": 0.9}
            x, y = e.synthesize(a, **kw), e.synthesize(b, **kw)
            sf.write(str(OUT / f"apart_{i}_{v}.wav"), np.concatenate([gap, x, gap, y, gap]), SR_OUT)
            sf.write(str(OUT / f"together_{i}_{v}.wav"), np.concatenate([gap, e.synthesize(f"{a} {b}", **kw), gap]), SR_OUT)


def widen():
    """The longest quiet stretch in the middle of the clip grows by 0.3 s. No sound is touched."""
    n = SR_OUT // 100
    for f in sorted(OUT.glob("together_*.wav")):
        w, _ = sf.read(str(f), dtype="float32")
        e = np.sqrt((w[: len(w) // n * n].reshape(-1, n) ** 2).mean(1))
        quiet, best, run = e < 0.03 * e.max(), (0, 0), 0
        on = np.flatnonzero(~quiet)
        for i in range(on[0], on[-1] + 1):
            run = run + 1 if quiet[i] else 0
            best = max(best, (run, i))
        k = (best[1] - best[0] // 2) * n
        sf.write(str(OUT / f.name.replace("together", "widened")), np.concatenate([w[:k], np.zeros(int(0.3 * SR_OUT), np.float32), w[k:]]), SR_OUT)


def judge(which):
    from server.asr_mn_worker import load16, open_asr
    if which == "buzz":
        wait_gpu()
        asr = open_asr()
    else:
        from types import SimpleNamespace
        from v24_bench import ctc_gpu
        ck = SimpleNamespace(_m=None, _p=None)
        asr = lambda w: ctc_gpu(ck, w, "а")["heard"]
    f = OUT / f"{which}.json"
    res = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for how in ("apart", "together", "widened"):
        for i, (a, b) in enumerate(PAIRS):
            for v in V:
                k = f"{how}_{i}_{v}"
                if k not in res:
                    h = asr(load16(OUT / f"{k}.wav"))
                    res[k] = score(f"{a} {b}", h) | {"text": h}
        save(f, res)
    N = {h: np.array([[res[f"{h}_{i}_{v}"]["edits"] for v in V] for i in range(len(PAIRS))]) for h in ("apart", "together", "widened")}
    L = np.array([[res[f"apart_{i}_{v}"]["letters"] for v in V] for i in range(len(PAIRS))])
    for x, y in (("apart", "together"), ("together", "widened"), ("apart", "widened")):
        d, rng = N[y] - N[x], np.random.default_rng(1)
        b = [d[k].sum() / L[k].sum() for k in rng.integers(0, len(d), (4000, len(d)))]
        print(f"{which}: {x} {100 * N[x].sum() / L.sum():.1f}%  {y} {100 * N[y].sum() / L.sum():.1f}%  difference {100 * d.sum() / L.sum():+.1f} [{100 * np.percentile(b, 2.5):+.1f}, {100 * np.percentile(b, 97.5):+.1f}]  better {(d < 0).sum()} worse {(d > 0).sum()} of {d.size}")


if __name__ == "__main__":
    {"speak": speak, "widen": widen}[sys.argv[1]]() if sys.argv[1] != "judge" else judge(sys.argv[2])
