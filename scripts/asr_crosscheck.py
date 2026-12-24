"""Second Mongolian ASR (wav2vec2-large-xlsr-mongolian, CTC, Apache-2.0) over a results manifest.

Adds asr2_text / cer2 / cer2_norm / asr_agreement to every item and checkpoints as it goes.
CTC has no language model, so it writes what it hears: digits never appear and it cannot "guess" a word.
Reference text = the text that was actually synthesized (`normalized` when present).
Usage: python scripts/asr_crosscheck.py <manifest.json[=key]> ... [--device cuda|cpu]"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
import torch  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from fair_cer import clean, lev  # noqa: E402

MODEL = "bayartsogt/wav2vec2-large-xlsr-mongolian"
REV = "b615fb8829bce4a3921bc2f2b9984e894f192951"


def spoken(it: dict) -> str:
    return clean(re.sub(r"\[[a-z-]+\]", " ", it.get("normalized") or it["text"]))


def cer(ref: str, hyp: str) -> float:
    return round(lev(ref, hyp) / max(len(ref), 1), 4)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifests", nargs="+", help="manifest.json or manifest.json=key")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    import soundfile as sf
    import torchaudio
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    proc = Wav2Vec2Processor.from_pretrained(MODEL, revision=REV)
    m = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REV).eval().to(a.device)
    for spec in a.manifests:
        path, _, key = spec.partition("=")
        key = key or "items"
        p = Path(path)
        d = json.loads(p.read_text(encoding="utf-8"))
        todo = [i for i in d[key] if i.get("file") and "asr2_text" not in i]
        t = time.time()
        for n, it in enumerate(todo, 1):
            w, sr = sf.read(str(p.parent / it["file"]), dtype="float32", always_2d=True)
            w = torchaudio.functional.resample(torch.from_numpy(w.mean(1)), sr, 16000).numpy()
            x = proc(w, sampling_rate=16000, return_tensors="pt")
            with torch.no_grad():
                ids = m(x.input_values.to(a.device), attention_mask=x.get("attention_mask", torch.ones_like(x.input_values)).to(a.device)).logits.argmax(-1)
            hyp = proc.batch_decode(ids)[0].strip()
            ref = spoken(it)
            it["asr2_text"], it["cer2_norm"] = hyp, cer(ref, clean(hyp))
            if it.get("asr_text"):
                it["cer_spoken"] = cer(ref, clean(it["asr_text"]))
                it["asr_agreement"] = cer(clean(it["asr_text"]), clean(hyp))
            if n % 20 == 0 or n == len(todo):
                d["asr2_model"] = MODEL
                p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        done = [i for i in d[key] if "cer2_norm" in i]
        print(f"{p.parent.name}: {len(todo)} clips in {time.time() - t:.0f}s, mean cer2 {sum(i['cer2_norm'] for i in done) / max(len(done), 1):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
