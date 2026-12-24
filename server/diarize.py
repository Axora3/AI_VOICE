"""Who speaks in which segment: ECAPA embedding per segment, then average-link clustering. Groups are found on
segments of 1.8 s and longer; shorter ones join the group they sound most like, because so little speech is not reliable on its own. The user can always change a speaker by hand."""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np

JOIN = 0.32  # chosen on conversations of 120 people; on other people 97.6% of segments were right (scripts/diarize_eval.py)


def cluster(E: np.ndarray, join: float = JOIN, max_speakers: int = 8) -> list[int]:
    groups = [[i] for i in range(len(E))]
    S = E @ E.T
    while len(groups) > 1:
        best, bi = -2.0, (0, 1)
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                v = float(S[np.ix_(groups[i], groups[j])].mean())
                if v > best:
                    best, bi = v, (i, j)
        if best < join and len(groups) <= max_speakers:
            break
        i, j = bi
        groups[i] += groups.pop(j)
    lab = [0] * len(E)
    for k, g in enumerate(sorted(groups, key=min)):  # numbered in order of first appearance
        for i in g:
            lab[i] = k
    return lab


def assign(E: np.ndarray, long: list[int], join: float = JOIN) -> list[int]:
    lab = cluster(E[long], join)
    C = np.array([E[[i for i, x in zip(long, lab) if x == k]].mean(0) for k in range(max(lab) + 1)])
    C /= np.linalg.norm(C, axis=1, keepdims=True)
    known = dict(zip(long, lab))
    out = [known.get(i, int(np.argmax(C @ E[i]))) for i in range(len(E))]
    first = {k: n for n, k in enumerate(dict.fromkeys(out))}  # numbered in order of first appearance
    return [first[k] for k in out]


def embed_segments(audio: Path, segments: list[dict], embed_many) -> tuple[list[int], np.ndarray]:
    import soundfile as sf
    w, sr = sf.read(str(audio), dtype="float32")
    use = [i for i, s in enumerate(segments) if s["end"] - s["start"] >= 0.5]
    with tempfile.TemporaryDirectory() as d:
        ps = []
        for i in use:
            s, p = segments[i], Path(d) / f"{i}.wav"
            sf.write(str(p), w[int(s["start"] * sr):int(min(s["end"], s["start"] + 12) * sr)], sr, subtype="PCM_16")
            ps.append(p)
        embs = embed_many(ps)
    ok = [(i, e) for i, e in zip(use, embs) if e is not None]
    if not ok:
        raise RuntimeError("Яригчдыг ялгаж чадсангүй")
    return [i for i, _ in ok], np.array([e for _, e in ok])


def label(audio: Path, segments: list[dict], embed_many) -> list[str]:
    use, E = embed_segments(audio, segments, embed_many)
    dur = [segments[i]["end"] - segments[i]["start"] for i in use]
    long = [k for k, d in enumerate(dur) if d >= 1.8] or list(range(len(use)))
    lab = dict(zip(use, assign(E, long)))
    mid = lambda i: (segments[i]["start"] + segments[i]["end"]) / 2
    return [f"Яригч {lab[i if i in lab else min(lab, key=lambda k: abs(mid(k) - mid(i)))] + 1}" for i in range(len(segments))]
