"""Phase 1 engine proof: generate real Mongolian WAVs with the locally installed
OmniVoice weights (offline). Records timing, VRAM and basic audio stats.

Run with the existing VoiceStudio venv python:
    <venv>\\python.exe scripts\\engine_proof.py --out samples\\phase1
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402

SENTENCES = [
    ("simple", "Сайн байна уу? Өнөөдөр цаг агаар их сайхан байна."),
    ("question", "Та маргааш хэдэн цагт ажилдаа очих вэ?"),
    ("numbers", "Энэ ном хоёр мянга хорин зургаан онд хэвлэгдсэн бөгөөд арван таван мянган төгрөгийн үнэтэй."),
    ("story", "Эрт урьд цагт өндөр уулын бэлд нэгэн өвгөн эмгэн хоёр амьдардаг байжээ. Тэд өдөр бүр хонио хариулж, оройдоо гал голомтоо сахина."),
    ("cinematic", "Шөнө дунд хаалга аажмаар нээгдэв. Хэн ч байсангүй. Гэвч өрөөн доторх хүйтэн салхи түүнд нэг л зүйлийг хэлж байлаа: тэр ганцаараа биш."),
]

VOICES = [
    ("auto", None),
    ("male_mid", "male, middle-aged, low pitch"),
    ("female_young", "female, young adult, moderate pitch"),
]


def stats(wav: np.ndarray, sr: int) -> dict:
    a = np.abs(wav)
    peak = float(a.max()) if a.size else 0.0
    rms = float(np.sqrt(np.mean(wav ** 2))) if a.size else 0.0
    silence = float(np.mean(a < 0.01)) if a.size else 1.0
    clipped = float(np.mean(a >= 0.999)) if a.size else 0.0
    return {
        "duration_s": round(len(wav) / sr, 3),
        "peak": round(peak, 4),
        "rms_dbfs": round(20 * np.log10(rms + 1e-12), 2),
        "silence_ratio": round(silence, 4),
        "clipped_ratio": round(clipped, 6),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Local snapshot dir of k2-fsa/OmniVoice")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--num_step", type=int, default=32)
    ap.add_argument("--limit", type=int, default=0, help="Only first N sentences")
    args = ap.parse_args()

    from omnivoice.models.omnivoice import OmniVoice
    from omnivoice.utils.dtype import tts_dtype_name

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dtype = getattr(torch, tts_dtype_name(args.device))

    if args.device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    model = OmniVoice.from_pretrained(args.model, device_map=args.device, dtype=dtype)
    load_s = time.perf_counter() - t0
    sr = model.sampling_rate
    print(f"loaded in {load_s:.1f}s on {args.device} dtype={dtype} sr={sr}", flush=True)

    results = {"device": args.device, "dtype": str(dtype), "sampling_rate": sr,
               "load_seconds": round(load_s, 2), "num_step": args.num_step, "items": []}
    sents = SENTENCES[: args.limit] if args.limit else SENTENCES
    for vname, instruct in VOICES:
        for sname, text in sents:
            torch.manual_seed(1234)
            t1 = time.perf_counter()
            audios = model.generate(text=text, language="mn", instruct=instruct, num_step=args.num_step)
            gen_s = time.perf_counter() - t1
            wav = audios[0].detach().float().cpu().numpy().squeeze()
            path = out / f"{vname}__{sname}.wav"
            sf.write(str(path), wav, sr, subtype="PCM_16")
            st = stats(wav, sr)
            st.update({"voice": vname, "instruct": instruct, "sentence": sname, "text": text,
                       "file": path.name, "gen_seconds": round(gen_s, 2),
                       "rtf": round(gen_s / max(st["duration_s"], 1e-6), 3)})
            results["items"].append(st)
            print(json.dumps(st, ensure_ascii=False), flush=True)

    if args.device == "cuda":
        results["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 3, 2)
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("peak_vram_gb", results.get("peak_vram_gb"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
