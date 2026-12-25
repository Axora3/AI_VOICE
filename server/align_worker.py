"""CPU worker: CTC forced alignment of known text to rendered audio (Mongolian wav2vec2, Apache-2.0).

stdin:  JSON [{"audio": path, "text": spoken text}]
        with "serve" as argument: one such list per line, one answer line each, until the input closes
stdout: last line = JSON [[{"w": word, "s": start, "e": end, "p": confidence}] | {"error": ...}]
Times come from the audio itself. A word with no alignable letters gets s=e=None instead of a guess.
"""
import json
import re
import sys

import soundfile as sf
import torch
import torchaudio
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

MODEL, REV = "bayartsogt/wav2vec2-large-xlsr-mongolian", "b615fb8829bce4a3921bc2f2b9984e894f192951"


def main() -> int:
    serve = sys.argv[1:] == ["serve"]
    proc = Wav2Vec2Processor.from_pretrained(MODEL, revision=REV)
    m = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REV).eval()
    vocab = proc.tokenizer.get_vocab()
    blank, sep = proc.tokenizer.pad_token_id, vocab.get("|")
    for raw in iter(sys.stdin.buffer.readline, b"") if serve else [sys.stdin.buffer.read()]:
        print(json.dumps(run(json.loads(raw.decode("utf-8")), proc, m, vocab, blank, sep), ensure_ascii=False), flush=True)
    return 0


def run(jobs, proc, m, vocab, blank, sep) -> list:
    out = []
    for j in jobs:
        try:
            w, sr = sf.read(j["audio"], dtype="float32", always_2d=True)
            w = torchaudio.functional.resample(torch.from_numpy(w.mean(1)), sr, 16000)
            with torch.no_grad():
                lp = m(proc(w.numpy(), sampling_rate=16000, return_tensors="pt").input_values).logits.log_softmax(-1)
            if j.get("transcribe"):
                out.append({"heard": proc.batch_decode(lp.argmax(-1))[0].strip()})
                continue
            words = re.sub(r"\[[a-z-]+\]", " ", j["text"]).split()
            ids, owner = [], []
            for i, word in enumerate(words):
                toks = [vocab[c] for c in word.lower() if c in vocab and vocab[c] not in (blank, sep)]
                if toks and ids and sep is not None:
                    ids.append(sep)
                    owner.append(-1)
                ids += toks
                owner += [i] * len(toks)
            path, scores = torchaudio.functional.forced_align(lp, torch.tensor([ids]), blank=blank)
            spans = torchaudio.functional.merge_tokens(path[0], scores[0].exp(), blank=blank)
            sec = len(w) / 16000 / lp.shape[1]
            res = [{"w": x, "s": None, "e": None, "p": None} for x in words]
            acc: dict[int, list] = {}
            for sp, o in zip(spans, owner):
                if o >= 0:
                    acc.setdefault(o, []).append(sp)
            for o, sps in acc.items():
                n = sum(s.end - s.start for s in sps)
                res[o].update(s=round(sps[0].start * sec, 3), e=round(sps[-1].end * sec, 3),
                              p=round(sum(s.score * (s.end - s.start) for s in sps) / n, 3))
            out.append(res)
        except Exception as e:
            out.append({"error": str(e)[:200]})
    return out


if __name__ == "__main__":
    sys.exit(main())
