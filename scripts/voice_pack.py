"""Build a Mongolian listening pack from OmniVoice *designed* (synthetic) voices.

Step 1 (design): for each instruct candidate x seed, generate one reference
utterance. Each (instruct, seed) result is a distinct synthetic timbre.
Step 2 (clone): reuse a chosen reference as ref_audio+ref_text so the same
identity speaks every test sentence (consistency check).

These voices are synthetic (no real person), licensed under the OmniVoice
weights terms (CC-BY-NC) -> non-commercial only.
"""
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

REF_TEXT = "Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой."

CANDIDATES = [
    ("er_guun", "Гүн эрэгтэй өгүүлэгч", "male, middle-aged, low pitch"),
    ("er_dund", "Дунд насны эрэгтэй", "male, middle-aged, moderate pitch"),
    ("er_zaluu", "Залуу эрэгтэй", "male, young adult, moderate pitch"),
    ("er_ahmad", "Ахмад эрэгтэй", "male, elderly, low pitch"),
    ("em_zaluu", "Залуу эмэгтэй", "female, young adult, moderate pitch"),
    ("em_dund", "Дунд насны эмэгтэй", "female, middle-aged, moderate pitch"),
    ("em_zuuulun", "Зөөлөн эмэгтэй", "female, young adult, low pitch"),
    ("em_tsangi", "Эрч хүчтэй эмэгтэй", "female, young adult, high pitch"),
    # expansion experiment: more distinct timbres via the instruct axes the engine actually supports
    ("er_huuhed", "Хүү (хүүхэд)", "male, child"),
    ("em_huuhed", "Охин (хүүхэд)", "female, child"),
    ("er_osvor", "Өсвөр насны хүү", "male, teenager, moderate pitch"),
    ("em_osvor", "Өсвөр насны охин", "female, teenager, high pitch"),
    ("er_mash_nam", "Маш бүдүүн эрэгтэй", "male, middle-aged, very low pitch"),
    ("er_ondor", "Нарийн хоолойтой эрэгтэй", "male, young adult, high pitch"),
    ("em_ahmad", "Ахмад эмэгтэй", "female, elderly, low pitch"),
    ("em_mash_ondor", "Маш нарийн эмэгтэй", "female, young adult, very high pitch"),
    ("em_dund_nam", "Нам хоолойтой эмэгтэй", "female, middle-aged, low pitch"),
    ("er_ahmad_ondor", "Ахмад эрэгтэй (өндөр)", "male, elderly, moderate pitch"),
]

TEST_SENTENCES = [
    ("hook", "Энэ түүхийг сонссоны дараа та хэзээ ч өмнөх шигээ харахгүй."),
    ("narr", "Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв."),
    ("dialog", "Чи надад үнэнээ хэлээч. Яагаад тэр шөнө ганцаараа гарч явсан юм бэ?"),
    ("info", "Монгол Улсын нийслэл Улаанбаатар хот бөгөөд хүн амын тал орчим нь энд амьдардаг."),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", choices=["design", "clone"], required=True)
    ap.add_argument("--seeds", default="11,22")
    ap.add_argument("--pick", default="", help="comma list of design file stems for clone stage")
    ap.add_argument("--num_step", type=int, default=32)
    ap.add_argument("--dtype", default="float32", help="float32 is 3.8x faster on GTX 16xx and avoided the degenerate outputs seen with float16")
    ap.add_argument("--redo", default="", help="comma list of design files to regenerate")
    args = ap.parse_args()
    from omnivoice.models.omnivoice import OmniVoice

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model = OmniVoice.from_pretrained(args.model, device_map="cuda", dtype=getattr(torch, args.dtype))
    sr = model.sampling_rate
    manifest_path = out / "voices.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"design": [], "clone": []}

    if args.stage == "design":
        redo = {r for r in args.redo.split(",") if r}
        manifest["design"] = [d for d in manifest["design"] if d["file"] not in redo]
        done = {d["file"] for d in manifest["design"]}
        for vid, name_mn, instruct in CANDIDATES:
            for seed in [int(s) for s in args.seeds.split(",")]:
                fname = f"design__{vid}__s{seed}.wav"
                if fname in done:
                    continue
                torch.manual_seed(seed)
                t = time.perf_counter()
                a = model.generate(text=REF_TEXT, language="mn", instruct=instruct, num_step=args.num_step)
                g = time.perf_counter() - t
                wav = a[0].float().cpu().numpy().squeeze()
                sf.write(str(out / fname), wav, sr, subtype="PCM_16")
                rec = {"file": fname, "voice_key": vid, "name_mn": name_mn, "instruct": instruct, "seed": seed,
                       "text": REF_TEXT, "dtype": args.dtype, "duration_s": round(len(wav) / sr, 2), "gen_s": round(g, 1)}
                manifest["design"].append(rec)
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                print(json.dumps(rec, ensure_ascii=False), flush=True)
    else:
        picks = [p for p in args.pick.split(",") if p]
        by_stem = {Path(d["file"]).stem: d for d in manifest["design"]}
        for stem in picks:
            ref = by_stem[stem]
            prompt = model.create_voice_clone_prompt(ref_audio=str(out / ref["file"]), ref_text=ref["text"])
            for sid, text in TEST_SENTENCES:
                fname = f"clone__{stem}__{sid}.wav"
                torch.manual_seed(7)
                t = time.perf_counter()
                a = model.generate(text=text, language="mn", voice_clone_prompt=prompt, num_step=args.num_step)
                g = time.perf_counter() - t
                wav = a[0].float().cpu().numpy().squeeze()
                sf.write(str(out / fname), wav, sr, subtype="PCM_16")
                rec = {"file": fname, "ref": ref["file"], "name_mn": ref["name_mn"], "sentence": sid,
                       "text": text, "duration_s": round(len(wav) / sr, 2), "gen_s": round(g, 1)}
                manifest["clone"].append(rec)
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                print(json.dumps(rec, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
