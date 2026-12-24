"""Benchmark OmniVoice dtype / num_step combos on one Mongolian sentence.
Writes WAVs + bench.json so speed AND audio can be compared by ear."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import soundfile as sf  # noqa: E402
import torch  # noqa: E402

TEXT = "Эрт урьд цагт өндөр уулын бэлд нэгэн өвгөн эмгэн хоёр амьдардаг байжээ. Тэд өдөр бүр хонио хариулж, оройдоо гал голомтоо сахина."


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dtypes", default="float16,float32")
    ap.add_argument("--steps", default="32,16,8")
    ap.add_argument("--speeds", default="0.85")
    args = ap.parse_args()
    from omnivoice.models.omnivoice import OmniVoice

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for dt in args.dtypes.split(","):
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        t0 = time.perf_counter()
        model = OmniVoice.from_pretrained(args.model, device_map="cuda", dtype=getattr(torch, dt))
        load = time.perf_counter() - t0
        sr = model.sampling_rate
        # warmup
        model.generate(text="Сайн уу.", language="mn", num_step=4)
        combos = [(int(s), 1.0) for s in args.steps.split(",")] + [(int(s), float(sp)) for s in args.steps.split(",")[:1] for sp in args.speeds.split(",") if sp and float(sp) != 1.0]
        for st, speed in combos:
            torch.manual_seed(1234)
            torch.cuda.synchronize()
            t1 = time.perf_counter()
            a = model.generate(text=TEXT, language="mn", num_step=st, speed=speed)
            torch.cuda.synchronize()
            g = time.perf_counter() - t1
            wav = a[0].detach().float().cpu().numpy().squeeze()
            dur = len(wav) / sr
            name = f"{dt}_steps{st}_speed{speed}.wav"
            sf.write(str(out / name), wav, sr, subtype="PCM_16")
            r = {"dtype": dt, "num_step": st, "speed": speed, "text": TEXT, "load_s": round(load, 1), "gen_s": round(g, 2),
                 "audio_s": round(dur, 2), "rtf": round(g / dur, 3),
                 "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1024 ** 3, 2), "file": name}
            rows.append(r)
            print(json.dumps(r), flush=True)
        del model
    (out / "results.json").write_text(json.dumps({"items": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
