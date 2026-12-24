"""Speaker-threshold calibration on 228 consenting real people (Kyutai donations): ECAPA FAR / FRR with a held-out split.

same person      : first vs second half of one recording (same session, so this is an optimistic FRR)
different people : full clips, same side of the F0 split only ("same gender"), which is the hard case
Half the donors choose the threshold (equal error rate); the other half reports the error at that threshold.
"""
import json
import os
import sys
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="")
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402
from identity_calibration import ECAPA, ROOT, load16  # noqa: E402

OUT = ROOT / "samples" / "voice_bank"


def f0(w):
    x = torchaudio.functional.detect_pitch_frequency(w.unsqueeze(0), 16000, freq_low=70, freq_high=350)[0]
    e = w.unfold(0, 160, 160).pow(2).mean(1)[: len(x)]
    return float(torch.median(x[: len(e)][e > e.median()]))


def main():
    bank = json.loads((OUT / "bank.json").read_text(encoding="utf-8"))
    m, full, a, b, pitch = ECAPA(), [], [], [], []
    for d in bank:
        w = load16(OUT / "src" / d["source_file"])
        h = len(w) // 2
        full.append(m(w)); a.append(m(w[:h])); b.append(m(w[h:])); pitch.append(f0(w))
    full, a, b, pitch = map(np.array, (full, a, b, pitch))
    np.savez(OUT / "donor_ecapa.npz", ids=[d["id"] for d in bank], emb=full, f0=pitch)
    S, same = full @ full.T, (a * b).sum(1)
    n = len(bank)
    perm = np.random.default_rng(5).permutation(n)
    low = pitch < 165

    def pairs(ix):
        return np.array([S[i, j] for k, i in enumerate(ix) for j in ix[k + 1:] if low[i] == low[j]])
    cal, held = perm[: n // 2], perm[n // 2:]
    dc, dh = pairs(cal), pairs(held)
    # near-identical "different" donors may be one person submitting twice: report, do not hide
    dup = [(bank[i]["id"], bank[j]["id"], round(float(S[i, j]), 3)) for i in range(n) for j in range(i + 1, n) if S[i, j] > 0.7]
    grid = np.arange(0.05, 0.95, 0.005)
    thr = float(min(grid, key=lambda t: abs((dc >= t).mean() - (same[cal] < t).mean())))
    rep = {"donors": n, "low_f0": int(low.sum()), "threshold_eer": round(thr, 3), "possible_same_person_pairs": dup,
           "different_same_gender_percentiles_50_95_99_max": [round(float(x), 3) for x in (*np.percentile(dh, [50, 95, 99]), dh.max())],
           "same_person_percentiles_min_1_5_50": [round(float(x), 3) for x in (same.min(), *np.percentile(same, [1, 5, 50]))],
           "held_out": {str(t): {"false_accept": round(float((dh >= t).mean()), 4), "false_reject": round(float((same[held] < t).mean()), 4)}
                        for t in sorted({0.25, 0.30, 0.35, 0.40, 0.46, 0.5, round(thr, 3)})}}
    (ROOT / "samples" / "identity_far_frr.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))


main()
