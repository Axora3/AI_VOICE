"""CPU worker: Mongolian speech to text with BuzzASR/mongolian (Whisper-large-v3 fine-tune, MIT) in CTranslate2 int8.

Based on almas/mn-stt (MIT): the fine-tune replaced Whisper's tokenizer, so its special-token ids are written into the converted vocabulary.
stdin : JSON {"files": [path, ...], "segments": true}   (segments: split long audio at pauses, with times)
stdout: last line = JSON [[{"start", "end", "text"}, ...], ...]
`python -m server.asr_mn_worker convert` prepares the int8 copy once after the download.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

HOME = Path.home() / ".cache" / "mongol-voice-studio" / "asr"
SRC, DST = HOME / "buzzasr-mongolian", HOME / "buzzasr-mongolian-int8"
SR = 16000


def convert() -> None:
    if (DST / "model.bin").exists():
        return
    os.environ["HF_HUB_OFFLINE"] = "1"
    import ctranslate2
    from ctranslate2.converters import transformers as conv
    langs = list(json.loads((SRC / "generation_config.json").read_text(encoding="utf-8"))["lang_to_id"].values())
    conv.WhisperLoader._get_lang_ids_from_tokenizer = lambda self, tok: langs  # the old converter asks for a tokenizer field transformers 5 removed
    tmp = DST.with_name(DST.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    ctranslate2.converters.TransformersConverter(str(SRC), low_cpu_mem_usage=True).convert(str(tmp), quantization="int8")
    g = json.loads((SRC / "generation_config.json").read_text(encoding="utf-8"))
    v = json.loads((tmp / "vocabulary.json").read_text(encoding="utf-8"))
    want = {g["eos_token_id"]: "<|endoftext|>", g["decoder_start_token_id"]: "<|startoftranscript|>", g["task_to_id"]["transcribe"]: "<|transcribe|>",
            g["task_to_id"]["translate"]: "<|translate|>", g["no_timestamps_token_id"]: "<|notimestamps|>", **{i: t for t, i in g["lang_to_id"].items()}}
    for i, name in enumerate(v):
        if name in want.values() and want.get(i) != name:
            v[i] = f"<|unused_{i}|>"
    for i, name in want.items():
        v[i] = name
    (tmp / "vocabulary.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    c = json.loads((tmp / "config.json").read_text(encoding="utf-8"))
    for k, x in c.items():
        if isinstance(x, list) and x and isinstance(x[0], int):
            c[k] = [i for i in x if i < len(v)]
    (tmp / "config.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
    tmp.replace(DST)
    (SRC / "model.safetensors").unlink(missing_ok=True)  # 3 GB that only the conversion needs


def installed() -> bool:
    return (DST / "model.bin").exists()


def spans(w, limit: float = 28.0):
    """Speech regions grouped into pieces no longer than `limit` seconds."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    ts = get_speech_timestamps(w, VadOptions(min_silence_duration_ms=500, speech_pad_ms=200))
    out, lim = [], int(limit * SR)
    for t in ts:
        s, e = t["start"], t["end"]
        while e - s > lim:
            n = lim if e - s > 1.5 * lim else (e - s + 1) // 2  # never a crumb at the end: Whisper invents a whole sentence for 0.06 s of sound
            out.append([s, s + n])
            s += n
        out.append([s, e])
    return out


class MongolianASR:
    def __init__(self, threads: int | None = None, device: str = "cpu"):
        os.environ["HF_HUB_OFFLINE"] = "1"
        if device == "cuda":  # CTranslate2 needs cuDNN 8; VoiceStudio ships it beside torch's cuDNN 9
            d = next((Path(p) / "cudnn8_compat/nvidia/cudnn/bin" for p in sys.path if (Path(p) / "cudnn8_compat/nvidia/cudnn/bin").is_dir()), None)
            if not d:
                raise RuntimeError("cuDNN 8 алга")
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
        import ctranslate2
        from transformers import WhisperProcessor
        self.proc = WhisperProcessor.from_pretrained(str(SRC))
        self.m = ctranslate2.models.Whisper(str(DST), device=device, compute_type="int8", intra_threads=threads or max(1, (os.cpu_count() or 8) // 2))
        g = json.loads((SRC / "generation_config.json").read_text(encoding="utf-8"))
        lang = (g.get("lang_to_id") or {}).get("<|mn|>")
        self.eos = g["eos_token_id"]
        self.prompt = [g["decoder_start_token_id"], *([lang] if lang is not None else []), g["task_to_id"]["transcribe"], g["no_timestamps_token_id"]]

    def __call__(self, w, beams: int = 1) -> str:
        import ctranslate2
        import numpy as np
        f = self.proc([w], sampling_rate=SR, return_tensors="np").input_features
        r = self.m.generate(ctranslate2.StorageView.from_array(np.ascontiguousarray(f, dtype=np.float32)), [self.prompt], beam_size=beams, max_length=440)
        return self.proc.tokenizer.decode([i for i in r[0].sequences_ids[0] if i < self.eos], skip_special_tokens=True).strip()


def open_asr() -> MongolianASR:
    """On the GPU (about ten times faster) when 2.4 GB of it is free, otherwise on the CPU. Speech that needs the GPU always comes first."""
    import subprocess
    if os.environ.get("MVS_ASR_DEVICE") != "cpu":
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if int(r.stdout.split()[0]) >= 2400:
                asr = MongolianASR(device="cuda")
                import numpy as np
                asr(np.zeros(SR, np.float32))  # a missing library or full memory shows here, not in the middle of the work
                return asr
        except Exception as e:
            print("GPU not used:", str(e)[:200], file=sys.stderr)
    return MongolianASR()


def load16(path):
    import soundfile as sf
    import torch
    import torchaudio
    w, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return torchaudio.functional.resample(torch.from_numpy(w.mean(1)), sr, SR).numpy()


def main() -> None:
    job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    asr, out = open_asr(), []
    for p in job["files"]:
        w = load16(p)
        parts = spans(w) if job.get("segments") else [[0, len(w)]]
        out.append([{"start": round(a / SR, 2), "end": round(b / SR, 2), "text": t} for a, b in parts if (t := asr(w[a:b]))])
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    convert() if sys.argv[1:] == ["convert"] else main()
