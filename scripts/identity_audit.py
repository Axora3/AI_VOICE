"""Audit of the voice-identity threshold (V2.1 section 02). Writes samples/identity_audit.json; measures, never changes the library.

Checks score direction, speaker-disjoint split, pair counts, how the threshold moves with other splits, 95% intervals,
clustering at 0.375 and 0.46 (greedy as used, transitive single-link, strict complete-link), and generated voice against its own donor.
Embeddings are cached in samples/voice_bank/audit_ecapa.npz."""
import json
import os
import sys
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="")
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
from identity_calibration import ECAPA, ROOT, load16  # noqa: E402

OUT = ROOT / "samples" / "voice_bank"
CACHE = OUT / "audit_ecapa.npz"


def embeddings(bank):
    if CACHE.exists():
        return dict(np.load(CACHE))
    m, e = ECAPA(), {}
    for d in bank:
        w = load16(OUT / "src" / d["source_file"])
        h = len(w) // 2
        e[d["id"] + "|h1"], e[d["id"] + "|h2"], e[d["id"] + "|ref"] = m(w[:h]), m(w[h:]), m(w)
        for k, f in (("a", d.get("mn_file")), ("b", d.get("mn2_file"))):
            if f:
                e[f"{d['id']}|{k}"] = m(load16(OUT / f))
    pack = ROOT / "samples/voice_pack"
    for c in json.loads((pack / "identity_clusters.json").read_text(encoding="utf-8")):
        e["design|" + c["representative"]] = m(load16(pack / c["representative"]))
    np.savez(CACHE, **e)
    return e


def wilson(k, n):
    if not n:
        return [0, 1]
    p, z = k / n, 1.96
    c, r = (p + z * z / 2 / n) / (1 + z * z / n), z * np.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return [round(float(c - r), 4), round(float(c + r), 4)]


def greedy(ids, S, t):
    acc = []
    for i in ids:
        if all(S[i, a] < t for a in acc):
            acc.append(i)
    return acc


def components(n, S, t):
    p = list(range(n))

    def f(x):
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x
    for i in range(n):
        for j in range(i + 1, n):
            if S[i, j] >= t:
                p[f(i)] = f(j)
    g = {}
    for i in range(n):
        g.setdefault(f(i), []).append(i)
    return list(g.values())


def complete_link(n, S, t):
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    D = np.clip(1 - S, 0, None)
    np.fill_diagonal(D, 0)
    lab = fcluster(linkage(squareform((D + D.T) / 2, checks=False), "complete"), 1 - t, "distance")
    return [list(np.flatnonzero(lab == k)) for k in set(lab)]


def main():
    bank = json.loads((OUT / "bank.json").read_text(encoding="utf-8"))
    e = embeddings(bank)
    ids = [d["id"] for d in bank]
    ref, h1, h2 = (np.array([e[f"{i}|{k}"] for i in ids]) for k in ("ref", "h1", "h2"))
    f0 = np.load(OUT / "donor_ecapa.npz")["f0"]
    low, S, same, n = f0 < 165, ref @ ref.T, (h1 * h2).sum(1), len(ids)

    def diff(ix):
        return np.array([S[i, j] for k, i in enumerate(ix) for j in ix[k + 1:] if low[i] == low[j]])
    grid = np.arange(0.05, 0.95, 0.005)

    def eer(ix):
        d = diff(ix)
        return float(min(grid, key=lambda t: abs((d >= t).mean() - (same[ix] < t).mean())))
    perm = np.random.default_rng(5).permutation(n)
    cal, held = perm[: n // 2], perm[n // 2:]
    dh, sh = diff(held), same[held]
    splits = [eer(np.random.default_rng(s).permutation(n)[: n // 2]) for s in range(40)]
    far = {f"{t}": {"false_accept": round(float((dh >= t).mean()), 4), "false_accept_ci": wilson(int((dh >= t).sum()), len(dh)),
                    "false_reject": round(float((sh < t).mean()), 4), "false_reject_count": int((sh < t).sum()), "false_reject_ci": wilson(int((sh < t).sum()), len(sh))}
           for t in (0.375, 0.46)}
    ok = sorted((b for b in bank if b.get("pass")), key=lambda b: b["cer2_norm"])
    des = [k for k in e if k.startswith("design|")]
    G = np.array([e[k] for k in des] + [e[b["id"] + "|a"] for b in ok])
    SG, N = G @ G.T, len(G)
    clusters = {}
    for t in (0.375, 0.46):
        g, comp, cpl = greedy(range(N), SG, t), components(N, SG, t), complete_link(N, SG, t)
        worst = min((float(SG[np.ix_(c, c)].min()) for c in comp if len(c) > 1), default=None)
        clusters[f"{t}"] = {"greedy_used": len(g), "transitive_single_link": len(comp), "largest_transitive_group": max(map(len, comp)),
                            "least_similar_pair_inside_a_transitive_group": round(worst, 3), "complete_link": len(cpl)}
    # generated voice against donors: does the Mongolian clip still sound like its own donor, and like nobody else more?
    R = np.array([e[b["id"] + "|ref"] for b in ok])
    A = np.array([e[b["id"] + "|a"] for b in ok])
    X = A @ ref.T
    own = (A * R).sum(1)
    ix = {i: k for k, i in enumerate(ids)}
    rank1 = sum(int(X[k].argmax() == ix[b["id"]]) for k, b in enumerate(ok))
    idn = [k for k, b in enumerate(ok) if b["role"] == "identity"]
    B = [(k, float(A[k] @ e[ok[k]["id"] + "|b"])) for k in idn if ok[k]["id"] + "|b" in e]
    cross = np.array([float(A[i] @ e[ok[j]["id"] + "|b"]) for i in idn for j in idn if i != j and ok[j]["id"] + "|b" in e])
    donor_pairs = [(float(S[ix[ok[i]["id"]], ix[ok[j]["id"]]])) for a, i in enumerate(idn) for j in idn[a + 1:]]
    rep = {
        "score_direction": {"meaning": "cosine, higher = more alike", "median_same_person": round(float(np.median(same)), 3), "median_different": round(float(np.median(diff(np.arange(n)))), 3)},
        "split": {"calibration_donors": len(cal), "held_out_donors": len(held), "shared_donors": len(set(cal) & set(held))},
        "pairs": {"held_out_same_person": len(sh), "held_out_different": len(dh), "low_low_pairs": int(sum(low[i] and low[j] for a, i in enumerate(held) for j in held[a + 1:])),
                  "calibration_same_person": len(cal), "calibration_different": len(diff(cal))},
        "objective": "equal error rate on the calibration half (false accept = false reject)",
        "threshold_over_40_random_splits": {"median": round(float(np.median(splits)), 3), "min": round(min(splits), 3), "max": round(max(splits), 3)},
        "held_out": far, "clusters_passed_voices_plus_designed": clusters, "voices_clustered": N,
        "generated_vs_own_donor": {"n": len(ok), "median": round(float(np.median(own)), 3), "p5": round(float(np.percentile(own, 5)), 3),
                                   "below_0.375": int((own < 0.375).sum()), "own_donor_is_closest_of_228": rank1},
        "second_sentence": {"n": len(B), "same_voice_median": round(float(np.median([x for _, x in B])), 3), "same_voice_min": round(min(x for _, x in B), 3),
                            "other_voice_p99": round(float(np.percentile(cross, 99)), 3), "other_voice_max": round(float(cross.max()), 3),
                            "other_pairs_at_or_above": {str(t): f"{int((cross >= t).sum())} / {len(cross)}" for t in (0.375, 0.46)}},
        "identity_donor_pairs_above_0.7": sum(x > 0.7 for x in donor_pairs),
    }
    (ROOT / "samples" / "identity_audit.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
