"""Dual-ASR error analysis of the 100 evaluation clips -> docs/DUAL_ASR_REPORT.md + samples/eval20/dual_asr.json.

Categories are SUSPICIONS from rules, not verdicts. Two ASRs agreeing on an error still does not prove a TTS error,
so nothing here is ever labelled "confirmed"; those clips go to human review instead.
"""
import collections
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from asr_crosscheck import cer, spoken  # noqa: E402
from fair_cer import clean, lev  # noqa: E402
from mn_layer import normalize  # noqa: E402


def wer(r, h):
    return round(lev(r.split(), h.split()) / max(len(r.split()), 1), 4)


def word_ops(ref, hyp):
    """Words of `ref` that have no similar word in `hyp`, and words repeated back to back in `hyp`."""
    r, h = ref.split(), hyp.split()
    joined = hyp.replace(" ", "")
    missing = [w for w in r if len(w) > 3 and w not in joined
               and max((difflib.SequenceMatcher(None, w, x).ratio() for x in h), default=0) < 0.45]
    rep = [a for a, b in zip(h, h[1:]) if a == b and len(a) > 2 and f"{a} {a}" not in ref]
    return missing, rep


def classify(i):
    c1, c2, cps = i["cer_spoken"], i["cer2_norm"], i["cps"]
    out = []
    if i["normalizer_changed"]:
        out.append("Normalization error")
    if cps > 20 or cps < 9:
        out.append("Incorrect pacing")
    if i["missing"]:
        out.append("Missing words")
    if i["repeated"]:
        out.append("Repeated words")
    if c2 > 0.6 and c1 > 0.6:
        out.append("Non-speech output")
    elif c2 > 0.15 and c1 > 0.15:
        out.append("TTS pronunciation suspected")
    elif c1 - c2 > 0.1:
        out.append("ASR recognition suspected")
    if c2 > 0.15 or i["missing"] or i["repeated"]:
        out.append("Human review required")
    return out or ["No issue detected"]


def main():
    d = json.loads((ROOT / "samples/eval20/results.json").read_text(encoding="utf-8"))["items"]
    rows = []
    for i in d:
        ref, h1, h2 = spoken(i), clean(i["asr_text"]), clean(i["asr2_text"])
        missing, rep = word_ops(ref, h2)
        r = {"voice": i["voice"], "idx": i["idx"], "category": i["category"], "original": i["text"], "normalized": i["normalized"],
             "whisper": i["asr_text"], "wav2vec2": i["asr2_text"], "raw_cer_whisper": i["cer"],
             "raw_cer_wav2vec2": cer(re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", i["text"].lower())).strip(), i["asr2_text"].lower()),
             "cer_spoken": i["cer_spoken"], "cer2_norm": i["cer2_norm"], "wer_whisper": wer(ref, h1), "wer_wav2vec2": wer(ref, h2),
             "asr_disagreement": i["asr_agreement"], "duration_s": i["duration_s"], "cps": round(len(i["normalized"]) / i["duration_s"], 1),
             "missing": missing, "repeated": rep, "normalizer_changed": normalize(i["text"]).text != i["normalized"], "file": i["file"]}
        r["failure_category"] = classify(r)
        rows.append(r)
    (ROOT / "samples/eval20/dual_asr.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    n = len(rows)
    refs = [spoken(i) for i in d]
    macro = {k: sum(r[k] for r in rows) / n for k in ("cer_spoken", "cer2_norm", "wer_whisper", "wer_wav2vec2", "raw_cer_whisper", "raw_cer_wav2vec2", "asr_disagreement")}
    tot = sum(map(len, refs))
    micro = {k: sum(r[k] * len(x) for r, x in zip(rows, refs)) / tot for k in ("cer_spoken", "cer2_norm")}
    cats = collections.Counter(c for r in rows for c in r["failure_category"])
    review = sorted((r for r in rows if "Human review required" in r["failure_category"]), key=lambda r: -r["cer2_norm"])
    p = lambda x: f"{x:.1%}"  # noqa: E731
    out = [f"""# DUAL ASR REPORT

Үүсгэсэн: `scripts/asr_report.py`. {n} аудио, дахин үүсгээгүй. Клип бүрийн бүх талбар: `samples/eval20/dual_asr.json`.

ASR 1: faster-whisper large-v3 (MIT). ASR 2: `bayartsogt/wav2vec2-large-xlsr-mongolian` (Apache-2.0, revision b615fb88, 16 kHz mono).
`sonsyo-whisper-mn-ct2` ашиглаагүй: model card болон лиценз байхгүй, татах зөвшөөрөл аваагүй. Түүний оронд large-v3 ашигласан.

## 1. Дүн

| Үзүүлэлт | Whisper | wav2vec2 |
|---|---|---|
| CER, клипийн дундаж (macro) | {p(macro['cer_spoken'])} | **{p(macro['cer2_norm'])}** |
| CER, нийт тэмдэгтээр (micro) | {p(micro['cer_spoken'])} | {p(micro['cer2_norm'])} |
| Raw CER (эх бичвэртэй, normalize хийгээгүй) | {p(macro['raw_cer_whisper'])} | {p(macro['raw_cer_wav2vec2'])} |
| WER | {p(macro['wer_whisper'])} | {p(macro['wer_wav2vec2'])} |
| Хоёр ASR хоорондоо зөрсөн | {p(macro['asr_disagreement'])} | |

## 2. "28.4%" ба "30%" яагаад зөрсөн бэ

Хоёулаа ижил 100 аудио, ижил whisper transcript дээрх зөв тоо, нэгтгэх арга нь өөр:

- **28.4% (micro):** бүх алдааны тоо ÷ бүх тэмдэгтийн тоо. Урт өгүүлбэр илүү жинтэй. Урт өгүүлбэр цөөн алдаатай тул дүн бага гарна.
- **30.1% (macro):** клип бүрийн CER-ийн энгийн дундаж. Богино өгүүлбэр урт өгүүлбэртэй адил жинтэй.
- Энэ тайлангийн {p(macro['cer_spoken'])} нь мөн macro, гэхдээ эх бичвэр бус **бодитоор уншуулсан** бичвэртэй харьцуулсан тул бага зэрэг өөр.

Цаашид үндсэн үзүүлэлт: **macro, уншуулсан бичвэртэй, wav2vec2**.

## 3. Алдааны ангилал (сэжиг, батлагдсан дүгнэлт биш)

| Ангилал | Клип |
|---|---|"""]
    out += [f"| {k} | {v} |" for k, v in cats.most_common()]
    out += ["\nНэг клип хэд хэдэн ангилалд орж болно. \"Normalization error\" = өнөөгийн normalizer тухайн бичвэрийг өөрөөр уншуулна, өөрөөр хэлбэл аудио нь хуучин дүрмээр үүссэн.",
            f"\n## 4. Хүн сонсох шаардлагатай {len(review)} клип\n", "| Файл | CER | Уншуулсан | wav2vec2 сонссон | Дутуу үг |", "|---|---|---|---|---|"]
    out += [f"| {r['file']} | {p(r['cer2_norm'])} | {r['normalized']} | {r['wav2vec2']} | {', '.join(r['missing']) or '—'} |" for r in review]
    (ROOT / "docs/DUAL_ASR_REPORT.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print({k: round(v, 3) for k, v in macro.items()}, {k: round(v, 3) for k, v in micro.items()}, dict(cats), "review", len(review))


main()
