"""Same-gender check for the ECAPA identity threshold, using every human clip already on disk.
Reports median F0 (gender proxy) and all pairwise ECAPA similarities, plus SpeechBrain's own default threshold."""
import glob
import inspect
import itertools
import json
import os
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
sys.path.insert(0, str(Path(__file__).parent))
import torch  # noqa: E402
import torchaudio  # noqa: E402
from identity_calibration import ECAPA, ROOT, load16  # noqa: E402

sys.path.insert(0, str(ROOT))
from server.config import load_config  # noqa: E402

M = load_config()["voicestudio_root"] + r"\models\models--csukuangfj--sherpa-onnx-"
wt = Path(glob.glob(M + r"whisper-tiny\snapshots\*\test_wavs")[0])
pk = Path(glob.glob(M + r"nemo-parakeet*\snapshots\*\test_wavs")[0])
clips = {"libri_0": load16(wt / "0.wav"), "libri_1": load16(wt / "1.wav", 0, 8), "libri_8k": load16(wt / "8k.wav")}
clips |= {f"pk_{p.stem}": load16(p) for p in sorted(pk.glob("*.wav"))}


def f0(w):
    x = torchaudio.functional.detect_pitch_frequency(w.unsqueeze(0), 16000, freq_low=70, freq_high=350)[0]
    e = w.unfold(0, 160, 160).pow(2).mean(1)[: len(x)]
    x = x[: len(e)]
    return float(torch.median(x[e > e.median()]))


m = ECAPA()
E = {k: m(w) for k, w in clips.items()}
F = {k: round(f0(w)) for k, w in clips.items()}
print("median F0 Hz:", F)
pairs = [{"a": a, "b": b, "sim": round(float(E[a] @ E[b]), 3), "same_side_165hz": (F[a] < 165) == (F[b] < 165)}
         for a, b in itertools.combinations(clips, 2)]
for p in sorted(pairs, key=lambda p: -p["sim"]):
    print(f"{p['a']:9} {p['b']:9} {p['sim']:6.3f}  {'same-gender?' if p['same_side_165hz'] else 'cross-gender?'}")
from speechbrain.inference.speaker import SpeakerRecognition  # noqa: E402
default = inspect.signature(SpeakerRecognition.verify_batch).parameters["threshold"].default
print("SpeechBrain default verification threshold:", default)
(ROOT / "samples" / "identity_human_check.json").write_text(
    json.dumps({"f0": F, "pairs": pairs, "speechbrain_default_threshold": default}, indent=2), encoding="utf-8")
