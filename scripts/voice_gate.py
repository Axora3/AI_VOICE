"""Smoke-test gate for designed voices: measured CER (normalized), clipping,
silence and duration. Writes samples/voice_pack/voice_gate.json.
Speaker-uniqueness check (ECAPA): voices with cos >= DUP are one identity, so style
presets are never counted as unique voices."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

CER_MAX = 0.20      # Mongolian wav2vec2; working voices score 0.03-0.13 (docs/AUDIO_QUALITY_REPORT.md)
DUP = float(os.environ.get("MVS_ID_THRESHOLD", "0.46"))
# ECAPA midpoint between different humans (max 0.299) and same human (min 0.627): scripts/identity_human_check.py


def embeddings(files):
    """Speaker embeddings for identity clustering. Uses SpeechBrain ECAPA (calibrated in
    scripts/identity_calibration.py: it separates same-gender designed voices; WavLM-sv does not)."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    sys.path.insert(0, str(Path(__file__).parent))
    os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
    try:
        from identity_calibration import ECAPA, load16
        m = ECAPA()
    except Exception as e:  # model not usable offline -> skip honestly
        print("speaker check skipped:", e)
        return None
    return {f.name: m(load16(f)) for f in files}

def main(pack: str) -> int:
    p = Path(pack)
    man = json.loads((p / "voices.json").read_text(encoding="utf-8"))
    design = man["design"]
    emb = embeddings([p / d["file"] for d in design])
    gate = {}
    for d in design:
        w, sr = sf.read(str(p / d["file"]), dtype="float32")
        a = np.abs(w)
        clipped = float(np.mean(a >= 0.999))
        silence = float(np.mean(a < 0.01))
        cer = d.get("cer2_norm")
        zcr = float(np.mean(np.abs(np.diff(np.sign(w))) > 0))
        reasons = []
        if zcr < 0.01:
            reasons.append(f"яриа биш дохио (zcr={zcr:.4f})")
        if cer is None:
            reasons.append("CER хэмжигдээгүй")
        elif cer > CER_MAX:
            reasons.append(f"CER {cer:.0%} > {CER_MAX:.0%}")
        if clipped > 0.001:
            reasons.append("clipping")
        if silence > 0.6:
            reasons.append("чимээгүй хэсэг хэт их")
        quality = round(max(0.0, 1 - (1 if cer is None else cer)) * 100, 1)
        gate[d["file"]] = {"pass": not reasons, "reasons": reasons, "cer_norm": cer, "clipped": clipped, "zcr": round(zcr, 4),
                           "silence_ratio": round(silence, 3), "quality": quality}
    clusters = []
    if emb:
        names = [k for k in emb if gate[k]["pass"]]
        for a in emb:
            sims = {b: float(emb[a] @ emb[b]) for b in emb if b != a}
            best = max(sims, key=sims.get)
            gate[a]["nearest"], gate[a]["nearest_sim"] = best, round(sims[best], 3)
        # identity clusters among passing voices: connected components with cos >= DUP
        parent = {n: n for n in names}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if float(emb[a] @ emb[b]) >= DUP:
                    parent[find(a)] = find(b)
        groups = {}
        for n in names:
            groups.setdefault(find(n), []).append(n)
        for members in groups.values():
            rep = max(members, key=lambda m: gate[m]["quality"])
            clusters.append({"representative": rep, "members": sorted(members)})
            for m in members:
                gate[m]["identity"] = rep
                gate[m]["identity_sim"] = round(float(emb[m] @ emb[rep]), 3)
                if m != rep:
                    gate[m]["duplicate_of"] = rep
    (p / "voice_gate.json").write_text(json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8")
    (p / "identity_clusters.json").write_text(json.dumps(clusters, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"total": len(gate), "passed": sum(v["pass"] for v in gate.values()),
                      "unique_identities": len(clusters) if emb else None, "style_presets": len([k for k, v in gate.items() if v["pass"]]), "speaker_check": bool(emb)}, ensure_ascii=False))
    for k, v in sorted(gate.items(), key=lambda kv: -kv[1]["quality"]):
        print(k, v["quality"], v["pass"], v.get("nearest_sim"), v.get("duplicate_of", ""), ";".join(v["reasons"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
