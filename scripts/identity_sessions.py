"""The identity threshold on what earlier checks lacked: the same person in DIFFERENT recordings, and women.
 same person, different recordings : Expresso (4 actors, many sessions and speaking styles, CC BY-NC). Analysis only: these voices are never cloned.
 different people                   : CSTR VCTK, one sentence each, split into low and high voices
 generated                          : passed Mongolian voices, second sentence against the first of every voice
Usage (server python): identity_sessions.py"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
sys.path.insert(0, str(Path(__file__).parent))
from voice_bank import OUT, REPO, REV  # noqa: E402

EX = OUT / "analysis_only"
if not list(EX.rglob("*.wav")):
    os.environ.update(HF_HUB_OFFLINE="0", HF_HUB_DISABLE_TELEMETRY="1")
    from huggingface_hub import HfApi, snapshot_download
    fs = [f for f in HfApi().list_repo_files(REPO, revision=REV) if re.fullmatch(r"expresso/.*\.wav", f) and not f.endswith("_enhanced.wav")]
    snapshot_download(REPO, revision=REV, allow_patterns=fs, local_dir=EX)
import numpy as np  # noqa: E402

from identity_audit import wilson  # noqa: E402
from identity_calibration import ECAPA, ROOT, load16  # noqa: E402

m = ECAPA()
ex = []
for f in sorted(EX.rglob("*.wav")):
    g = re.match(r"(ex\d+)-(ex\d+)_([a-z-]+)_(\d+)_channel(\d)", f.name)
    ex.append((g[int(g[5])], g[3], g[1] + g[2] + g[3] + g[4], m(load16(f))))
sp, st, ses, E = [x[0] for x in ex], [x[1] for x in ex], [x[2] for x in ex], np.array([x[3] for x in ex])
S = E @ E.T
calm = lambda s: any(k in s for k in ("default", "narration", "calm", "enunciated", "projected"))
P = [(i, j) for i in range(len(ex)) for j in range(i) if ses[i] != ses[j]]
same = np.array([S[i, j] for i, j in P if sp[i] == sp[j]])
plain = np.array([S[i, j] for i, j in P if sp[i] == sp[j] and calm(st[i]) and calm(st[j])])
bank = [b for b in json.loads((OUT / "bank.json").read_text(encoding="utf-8"))]
vc = [b for b in bank if b.get("set") == "vctk"]
V = np.array([m(load16(OUT / "src" / b["source_file"])) for b in vc])
sys.path.insert(0, str(ROOT))
from voice_bank_gate_lib import f0  # noqa: E402
hz = np.array([f0(load16(OUT / "src" / b["source_file"])) for b in vc])
T = V @ V.T
pair = lambda mask: np.array([T[i, j] for i in np.flatnonzero(mask) for j in np.flatnonzero(mask) if j < i])
lo, hi = pair(hz < 165), pair(hz >= 165)
rep = {"expresso": {"speakers": len(set(sp)), "recordings": len(ex)}, "vctk_people": {"low": int((hz < 165).sum()), "high": int((hz >= 165).sum())}}
for t in (0.375, 0.46, 0.5):
    rate = lambda x, f: {"rate": round(float(f(x).mean()), 4), "n": len(x), "ci95": wilson(int(f(x).sum()), len(x))}
    rep[str(t)] = {"same_person_other_recording_missed": rate(same, lambda x: x < t), "same_calm_speech_missed": rate(plain, lambda x: x < t), "different_low_voices_merged": rate(lo, lambda x: x >= t), "different_high_voices_merged": rate(hi, lambda x: x >= t)}
rep["medians"] = {"same_person_other_recording": round(float(np.median(same)), 3), "calm": round(float(np.median(plain)), 3), "low": round(float(np.median(lo)), 3), "high": round(float(np.median(hi)), 3)}
(ROOT / "samples" / "identity_sessions.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
print(json.dumps(rep, indent=1), flush=True)
os._exit(0)
