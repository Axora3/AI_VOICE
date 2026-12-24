"""Speaker-identity calibration with two embedding models (WavLM-base-plus-sv, SpeechBrain ECAPA).

Groups:
  human_same   : real human, same speaker, different sentences (LibriSpeech test wavs shipped in the
                 sherpa-onnx whisper-tiny cache: 1.wav and 8k.wav = speaker 1221; plus halves of 1.wav)
  human_diff   : real humans, different speakers (0.wav = speaker 1089 vs 1221)
  design_same_gender / design_cross_gender : OmniVoice designed voices (same sentence)
  clone_same   : one voice profile, different sentences (eval20 clip vs its own reference)
  clone_diff_same_gender / clone_diff_cross_gender : different voice profiles, different sentences
Writes samples/identity_calibration.json. CPU only.
"""
import glob
import itertools
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load16(path, start=None, end=None):
    w, sr = sf.read(str(path), dtype="float32", always_2d=True)
    w = w.mean(1)
    if start is not None:
        w = w[int(start * sr): int(end * sr) if end else None]
    return torchaudio.functional.resample(torch.from_numpy(w), sr, 16000)


class WavLM:
    name = "wavlm-base-plus-sv"

    def __init__(self):
        from transformers import AutoFeatureExtractor, WavLMForXVector
        self.fe = AutoFeatureExtractor.from_pretrained("microsoft/wavlm-base-plus-sv")
        self.m = WavLMForXVector.from_pretrained("microsoft/wavlm-base-plus-sv").eval()

    def __call__(self, w):
        with torch.no_grad():
            e = self.m(**self.fe(w.numpy(), sampling_rate=16000, return_tensors="pt")).embeddings[0]
        return torch.nn.functional.normalize(e, dim=-1).numpy()


class ECAPA:
    name = "ecapa-voxceleb"

    def __init__(self):
        from speechbrain.inference.speaker import EncoderClassifier
        from huggingface_hub import snapshot_download
        src = snapshot_download("speechbrain/spkrec-ecapa-voxceleb", revision=os.environ.get("ECAPA_REV"))
        from speechbrain.utils.fetching import LocalStrategy  # Windows: no symlinks without admin
        self.m = EncoderClassifier.from_hparams(source=src, savedir=str(ROOT / "cache" / "ecapa"), run_opts={"device": "cpu"},
                                                local_strategy=LocalStrategy.COPY, overrides={"pretrained_path": src})

    def __call__(self, w):
        with torch.no_grad():
            e = self.m.encode_batch(w.unsqueeze(0)).squeeze()
        return torch.nn.functional.normalize(e, dim=-1).numpy()


def main() -> int:
    whisper_tw = glob.glob(str(Path(os.environ["APPDATA"]).parent.parent / "OneDrive/Desktop/youtube/VoiceStudio/models/"
                               "models--csukuangfj--sherpa-onnx-whisper-tiny/snapshots/*/test_wavs"))
    tw = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(whisper_tw[0])
    clips = {
        "h1089": load16(tw / "0.wav"),
        "h1221_a": load16(tw / "1.wav", 0, 8.0),
        "h1221_b": load16(tw / "1.wav", 8.5, None),
        "h1221_c": load16(tw / "8k.wav"),
    }
    pack = ROOT / "samples" / "voice_pack"
    gate = json.loads((pack / "voice_gate.json").read_text(encoding="utf-8"))
    design = [k for k, v in gate.items() if v["pass"]]
    for k in design:
        clips["D:" + k] = load16(pack / k)
    ev = json.loads((ROOT / "samples/eval20/results.json").read_text(encoding="utf-8"))["items"]
    voices = sorted({i["voice"] for i in ev if i.get("file")})
    for i in ev:
        if i.get("file") and i["idx"] in (2, 5, 9, 17):  # 4 different sentences per voice
            clips[f"E:{i['voice']}:{i['idx']}"] = load16(ROOT / "samples/eval20" / i["file"])
    gender = lambda key: "m" if "__er_" in key or ":d_er_" in key else "f"  # noqa: E731

    report = {"n_clips": len(clips), "models": {}}
    for M in (WavLM, ECAPA):
        try:
            m = M()
        except Exception as e:
            report["models"][M.name] = {"error": str(e)[:300]}
            print(M.name, "skipped:", e)
            continue
        E = {k: m(w) for k, w in clips.items()}
        sim = lambda a, b: float(E[a] @ E[b])  # noqa: E731
        groups = {"human_same": [sim("h1221_a", "h1221_b"), sim("h1221_a", "h1221_c"), sim("h1221_b", "h1221_c")],
                  "human_diff": [sim("h1089", x) for x in ("h1221_a", "h1221_b", "h1221_c")]}
        dk = ["D:" + k for k in design]
        groups["design_same_gender"] = [sim(a, b) for a, b in itertools.combinations(dk, 2) if gender(a) == gender(b)]
        groups["design_cross_gender"] = [sim(a, b) for a, b in itertools.combinations(dk, 2) if gender(a) != gender(b)]
        ek = [k for k in E if k.startswith("E:")]
        vid = lambda k: k.split(":")[1]  # noqa: E731
        groups["clone_same"] = [sim(a, b) for a, b in itertools.combinations(ek, 2) if vid(a) == vid(b)]
        groups["clone_diff_same_gender"] = [sim(a, b) for a, b in itertools.combinations(ek, 2) if vid(a) != vid(b) and gender(a) == gender(b)]
        groups["clone_diff_cross_gender"] = [sim(a, b) for a, b in itertools.combinations(ek, 2) if gender(a) != gender(b)]
        stats = {g: {"n": len(v), "mean": round(float(np.mean(v)), 3), "min": round(float(np.min(v)), 3),
                     "max": round(float(np.max(v)), 3)} for g, v in groups.items() if v}
        # per-voice clone consistency
        per_voice = {v: round(float(np.mean([sim(a, b) for a, b in itertools.combinations([k for k in ek if vid(k) == v], 2)])), 3)
                     for v in voices}
        # pairwise matrix of voice profiles (mean over their eval clips)
        mat = {a: {b: round(float(np.mean([sim(x, y) for x in ek if vid(x) == a for y in ek if vid(y) == b and x != y])), 3)
                   for b in voices} for a in voices}
        thr = (stats["human_same"]["min"] + stats["human_diff"]["max"]) / 2
        report["models"][M.name] = {"groups": stats, "clone_consistency": per_voice, "voice_matrix": mat,
                                    "calibrated_threshold_midpoint": round(thr, 3)}
        print(M.name, json.dumps(stats, ensure_ascii=False))
        print(" per-voice consistency", per_voice, "threshold", round(thr, 3))
    (ROOT / "samples" / "identity_calibration.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
