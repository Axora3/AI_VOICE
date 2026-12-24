"""Consented voice bank: Kyutai "Unmute Voice Donation Project" (CC0, adults, donors explicitly accepted
commercial/non-commercial reuse and synthetic speech in their voice; terms v1, 26 June 2025).

Stages (each one resumes from samples/voice_bank/bank.json):
  fetch       download the 228 original donated clips (110 MB, pinned revision)
  transcribe  reference transcript with Parakeet v3 int8 (CPU, already in the VoiceStudio cache)
  render      cross-lingual zero-shot clone: one Mongolian sentence per donor (OmniVoice, FP32)
  second      re-clone from the Mongolian clip itself with an unseen sentence (production path)
Donor file names can be personal names, so they are kept only as `source_file` (needed to honour withdrawals).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from server.config import load_config  # noqa: E402

CFG = load_config()
OUT = ROOT / "samples" / "voice_bank"
MAN = OUT / "bank.json"
REPO, REV = "kyutai/tts-voices", "323332d33f997de8394f24a193e1a76df720e01a"
REF_MN = "Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой."
SECOND_MN = "Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв."


def load():
    return json.loads(MAN.read_text(encoding="utf-8")) if MAN.exists() else []


def save(b):
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = MAN.with_suffix(".tmp")
    tmp.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(MAN)


# set -> file pattern, id prefix, licence, consent evidence. Everything is personal-use only because OmniVoice (CC-BY-NC) speaks it.
SETS = {
    "donations": {"re": r"voice-donations/[^/]+\.wav", "prefix": "vd_", "license": "CC0", "consent": "donor_terms_2025-06-26"},
    # "English Multi-speaker Corpus for CSTR Voice Cloning Toolkit", recorded for speaker-adaptive speech synthesis (Univ. of Edinburgh README, v0.92)
    "vctk": {"re": r"vctk/p\d+_023\.wav|vctk/s5_023\.wav", "prefix": "vc_", "license": "CC BY 4.0, CSTR VCTK Corpus (University of Edinburgh)", "consent": "recorded_for_voice_cloning"},
}


def fetch(which="donations"):
    os.environ["HF_HUB_OFFLINE"] = "0"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import HfApi, snapshot_download
    s = SETS[which]
    files = [f for f in HfApi().list_repo_files(REPO, revision=REV) if re.fullmatch(s["re"], f) and not f.endswith("_enhanced.wav")]
    snapshot_download(REPO, revision=REV, allow_patterns=files, local_dir=OUT / "src")
    have = {b["source_file"] for b in load()}
    bank = load() + [{"id": s["prefix"] + hashlib.sha1(f.encode()).hexdigest()[:8], "source_file": f, "set": which} for f in files if f not in have]
    save(sorted(bank, key=lambda b: b["id"]))
    print(which, len(files), "total", len(bank))


def transcribe():
    import numpy as np
    import sherpa_onnx
    import soundfile as sf
    d = glob.glob(CFG["voicestudio_root"] + r"\models\models--csukuangfj--sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8\snapshots\*")[0]
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=f"{d}/encoder.int8.onnx", decoder=f"{d}/decoder.int8.onnx", joiner=f"{d}/joiner.int8.onnx",
        tokens=f"{d}/tokens.txt", model_type="nemo_transducer", num_threads=6)
    t = glob.glob(CFG["voicestudio_root"] + r"\models\models--csukuangfj--sherpa-onnx-whisper-tiny\snapshots\*")[0]
    part = lambda k: next(f for f in sorted(glob.glob(t + "/*"), key=len) if k in Path(f).name)
    tiny = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=part("encoder"), decoder=part("decoder"), tokens=part("tokens"), num_threads=6)
    bank = load()
    for b in bank:
        if b.get("ref_text"):
            continue
        w, sr = sf.read(str(OUT / "src" / b["source_file"]), dtype="float32", always_2d=True)
        b["ref_s"] = round(len(w) / sr, 1)
        w = w.mean(1)
        w = w / max(float(np.abs(w).max()), 1e-6) * 0.9
        w = np.concatenate([np.zeros(sr, np.float32), w, np.zeros(sr, np.float32)])  # clips that start mid-word gave an empty result without this
        for r in (rec, tiny):
            s = r.create_stream()
            s.accept_waveform(sr, w)
            r.decode_stream(s)
            b["ref_text"] = s.result.text.strip()
            if b["ref_text"]:
                break
    save(bank)
    print("transcribed", sum(bool(b.get("ref_text")) for b in bank), "empty", sum(not b.get("ref_text") for b in bank))


def engine():
    import torch
    sys.path.append(CFG["voicestudio_root"] + r"\project")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TORCH_COMPILE_DISABLE="1")
    from omnivoice.models.omnivoice import OmniVoice
    return torch, OmniVoice.from_pretrained(CFG["omnivoice_model_dir"], device_map="cuda", dtype=torch.float32)


def render(limit, steps, stage):
    import soundfile as sf
    bank = load()
    key, text = ("mn_file", REF_MN) if stage == "render" else ("mn2_file", SECOND_MN)
    todo = [b for b in bank if b.get("ref_text") and key not in b and (stage == "render" or b.get("role") == "identity")]
    todo = todo[:limit] if limit else todo
    if not todo:
        return print("nothing to do")
    torch, m = engine()
    t0 = time.time()
    for n, b in enumerate(todo, 1):
        src, rt = (OUT / "src" / b["source_file"], b["ref_text"]) if stage == "render" else (OUT / b["mn_file"], REF_MN)
        torch.manual_seed(7)
        try:
            a = m.generate(text=text, language="mn", num_step=steps,
                           duration=round(len(text) / 13.5, 1),  # donors' own pace/transcript gaps made the estimate drift to 20 s
                           voice_clone_prompt=m.create_voice_clone_prompt(ref_audio=str(src), ref_text=rt))
            fn = f"{b['id']}__{'a' if stage == 'render' else 'b'}.wav"
            sf.write(str(OUT / fn), a[0].float().cpu().numpy().squeeze(), m.sampling_rate, subtype="PCM_16")
            b[key] = fn
        except Exception as e:
            b[key + "_error"] = str(e)[:200]
        if n % 5 == 0 or n == len(todo):
            save(bank)
    print(f"{stage}: {len(todo)} in {time.time() - t0:.0f}s, errors {sum(key + '_error' in b for b in todo)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["fetch", "transcribe", "render", "second"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--set", choices=list(SETS), default="donations")
    ap.add_argument("--steps", type=int, default=16)
    a = ap.parse_args()
    if a.stage == "fetch":
        fetch(a.set)
    elif a.stage == "transcribe":
        transcribe()
    else:
        render(a.limit, a.steps, a.stage)
