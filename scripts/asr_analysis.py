"""Compare the two ASR engines on the same clips (run after asr_crosscheck.py)."""
import collections
import json

import numpy as np
import soundfile as sf


def load(f, k="items"):
    return json.load(open(f, encoding="utf-8"))[k]


def m(x, k):
    return round(sum(i[k] for i in x) / len(x), 3)


def by(it, key, ks):
    g = collections.defaultdict(list)
    for i in it:
        g[i[key]].append(i)
    for k, x in sorted(g.items(), key=lambda kv: m(kv[1], ks[-1])):
        print(str(k).ljust(18), len(x), *[f"{q}={m(x, q)}" for q in ks])


e = load("samples/eval20/results.json")
ks = ["cer_spoken", "asr_agreement", "cer2_norm"]
print("ALL", {k: m(e, k) for k in ks}, "per-clip winner: w2v", sum(i["cer2_norm"] < i["cer_spoken"] for i in e),
      "whisper", sum(i["cer2_norm"] > i["cer_spoken"] for i in e))
by(e, "category", ks)
by(e, "voice", ks)
print("-- questions")
for i in e:
    if i["idx"] in (4, 5):
        print(i["voice"][2:], "|", i["normalized"], "|W", i["asr_text"], "|V", i["asr2_text"], i["cer2_norm"])
print("-- pace")
by(load("samples/pace_ab/results.json"), "voice", ["cer2_norm"])
sp = []
for i in load("samples/voice_pack/voices.json", "design"):
    w, _ = sf.read("samples/voice_pack/" + i["file"], dtype="float32")
    if float(np.mean(np.abs(np.diff(np.sign(w))) > 0)) >= 0.01:
        sp.append(i)
print("-- design: speech", len(sp), "cer2<=.35:", sum(i["cer2_norm"] <= 0.35 for i in sp))
by(sp, "voice_key", ["cer2_norm"])