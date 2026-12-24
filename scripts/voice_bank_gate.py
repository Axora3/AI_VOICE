"""Gate for the donated voice bank. Measures the GENERATED Mongolian clip, not the donor's original.

pass     : speech, no clipping, Mongolian CER <= 0.20
identity : rules fixed before the V2.1 count was known, all three needed:
           1. ECAPA similarity to every already accepted voice (best CER first, designed voices included) below 0.46
           2. a second, unseen sentence in this voice is at least 0.46 similar to the first one
           3. that second sentence is closer to its own voice than to any other accepted voice (closed-set identification)
Everything that passes but breaks a rule is a `style_preset` of its nearest voice, never a new identity.
0.46 (not 0.375): same misses on held-out donors (1 of 114), five times fewer false merges. See docs/V2_VOICE_IDENTITY.md.
Order: gate, voice_bank.py second, gate again.
"""
import json
import os
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # noqa: E402

from asr_crosscheck import MODEL, REV, cer, clean  # noqa: E402
from identity_calibration import ECAPA, ROOT, load16  # noqa: E402
from voice_bank_gate_lib import THR, f0  # noqa: E402
from voice_bank import OUT, REF_MN, SECOND_MN, load, save  # noqa: E402

CER_MAX = 0.20


def main():
    thr = THR
    bank = load()
    p = Wav2Vec2Processor.from_pretrained(MODEL, revision=REV)
    asr = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REV).eval().cuda()
    spk, emb = ECAPA(), {}
    for b in bank:
        for key, ck, text in (("mn_file", "cer2_norm", REF_MN), ("mn2_file", "cer2_second", SECOND_MN)):
            if not b.get(key):
                continue
            w = load16(OUT / b[key])
            if ck not in b:
                with torch.no_grad():
                    ids = asr(p(w.numpy(), sampling_rate=16000, return_tensors="pt").input_values.cuda()).logits.argmax(-1)
                b[ck] = cer(clean(text), clean(p.batch_decode(ids)[0]))
            emb[(b["id"], key)] = spk(w)
            if key == "mn_file":
                raw, _ = sf.read(str(OUT / b[key]), dtype="float32")
                b["f0"] = f0(w)
                why = []
                if float(np.mean(np.abs(np.diff(np.sign(raw))) > 0)) < 0.01:
                    why.append("яриа биш")
                if float(np.mean(np.abs(raw) >= 0.999)) > 0.001:
                    why.append("clipping")
                if b[ck] > CER_MAX:
                    why.append(f"CER {b[ck]:.0%}")
                b["pass"], b["reasons"] = not why, why
        if b.get("mn2_file"):
            b["self_sim"] = round(float(emb[(b["id"], "mn_file")] @ emb[(b["id"], "mn2_file")]), 3)
    pack = ROOT / "samples/voice_pack"
    accepted = {c["representative"].replace("design__", "d_").replace(".wav", ""): spk(load16(pack / c["representative"]))
                for c in json.loads((pack / "identity_clusters.json").read_text(encoding="utf-8"))}
    base = len(accepted)
    for b in sorted((b for b in bank if b.get("pass")), key=lambda b: b["cer2_norm"]):
        e = emb[(b["id"], "mn_file")]
        near = max(accepted, key=lambda k: float(accepted[k] @ e))
        b["nearest"], b["nearest_sim"] = near, round(float(accepted[near] @ e), 3)
        b["role"] = "style_preset" if b["nearest_sim"] >= thr else "identity"
        b["identity"] = near if b["role"] == "style_preset" else b["id"]
        if b["role"] == "identity":
            accepted[b["id"]] = e
    # rules 2 and 3, for voices whose second sentence exists
    for b in bank:
        if b.get("role") != "identity" or (b["id"], "mn2_file") not in emb:
            continue
        s = {k: float(v @ emb[(b["id"], "mn2_file")]) for k, v in accepted.items()}
        best = max(s, key=s.get)
        b["second_rank1"] = best == b["id"]
        if s[b["id"]] < thr or best != b["id"]:
            b["role"], b["identity"], b["demoted"] = "style_preset", max((k for k in s if k != b["id"]), key=s.get), f"own {s[b['id']]:.2f}, nearest {best} {s[best]:.2f}"
    save(bank)
    done = [b for b in bank if b.get("mn_file")]
    ok = [b for b in done if b["pass"]]
    ids = [b for b in ok if b["role"] == "identity"]
    print(json.dumps({"rendered": len(done), "passed": len(ok), "threshold": thr, "new_identities": len(ids),
                      "with_designed": base + len(ids), "median_cer_passed": round(float(np.median([b["cer2_norm"] for b in ok])), 3),
                      "low_voice": sum(b["f0"] < 165 for b in ids), "high_voice": sum(b["f0"] >= 165 for b in ids),
                      "identities_at": {t: 0 for t in ()}}, ensure_ascii=False))
    names = [b["id"] for b in ok]
    M = np.array([emb[(n, "mn_file")] for n in names])
    for t in (0.30, 0.40, 0.46, 0.50, 0.60):  # sensitivity: how much the count depends on the threshold
        acc = []
        for v in M[np.argsort([b["cer2_norm"] for b in ok])]:
            if all(float(v @ a) < t for a in acc):
                acc.append(v)
        print("  donors unique at", t, "=", len(acc))
    sec = [b for b in ok if "self_sim" in b]
    if sec:
        print("second sentence: n", len(sec), "median CER", round(float(np.median([b["cer2_second"] for b in sec])), 3),
              "same-voice similarity median/min", round(float(np.median([b["self_sim"] for b in sec])), 3), min(b["self_sim"] for b in sec),
              "| below threshold:", sum(b["self_sim"] < thr for b in sec))


main()
