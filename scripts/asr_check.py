"""Transcribe generated WAVs with a local Mongolian-capable ASR and compute CER
against the source text. CER here includes ASR error, so it is an upper bound
on TTS intelligibility error, not a naturalness score."""
import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def lev(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def is_speech(path) -> bool:
    import numpy as np
    import soundfile as sf
    w, _ = sf.read(str(path), dtype="float32")
    return float(np.mean(np.abs(np.diff(np.sign(w))) > 0)) >= 0.01


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True, help="results.json from engine_proof.py")
    ap.add_argument("--whisper", required=True, help="Local faster-whisper model dir")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--key", default="items", help="list key inside the json (items/design/clone)")
    args = ap.parse_args()
    from faster_whisper import WhisperModel

    rpath = Path(args.results)
    data = json.loads(rpath.read_text(encoding="utf-8"))
    model = WhisperModel(args.whisper, device=args.device, compute_type="float16" if args.device == "cuda" else "int8",
                         cpu_threads=max(1, (os.cpu_count() or 8) // 2))  # physical cores
    for it in data[args.key]:
        if not it.get("file") or "asr_text" in it:
            continue
        if not is_speech(rpath.parent / it["file"]):  # hum/DC output: transcribing it only triggers slow retries
            it.update(asr_text="", cer=1.0, wer=1.0, asr_skipped="not speech (zcr)")
            continue
        segs, _ = model.transcribe(str(rpath.parent / it["file"]), language="mn", beam_size=5)
        hyp = " ".join(s.text for s in segs).strip()
        ref_n, hyp_n = norm(it["text"]), norm(hyp)
        e = lev(ref_n, hyp_n)
        we = lev(ref_n.split(), hyp_n.split())
        it["asr_text"] = hyp
        it["cer"] = round(e / max(len(ref_n), 1), 4)
        it["wer"] = round(we / max(len(ref_n.split()), 1), 4)
        rpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")  # checkpoint per clip
        print(json.dumps({"file": it["file"], "cer": it["cer"], "wer": it["wer"], "asr": hyp}, ensure_ascii=False), flush=True)
    data["asr_model"] = Path(args.whisper).name
    done = [i for i in data[args.key] if "cer" in i]  # all clips, including ones from earlier runs
    n = [len(norm(i["text"])) for i in done]
    data["cer_overall"] = round(sum(i["cer"] * k for i, k in zip(done, n)) / max(sum(n), 1), 4)
    rpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CER overall", data["cer_overall"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
