"""Recompute CER/WER after running both reference and ASR hypothesis through
mn_layer.normalize, so ASR writing '15000' vs the reference 'арван таван мянган'
is not counted as a TTS error. Reads/writes results.json in place."""
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mn_layer import normalize  # noqa: E402


def clean(s: str) -> str:
    s = normalize(s).text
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


def main(path: str, key: str = "items") -> int:
    p = Path(path)
    d = json.loads(p.read_text(encoding="utf-8"))
    items = d[key]
    te = tn = we = wn = 0
    per_voice: dict[str, list[float]] = {}
    for it in items:
        if "asr_text" not in it:
            continue
        r, h = clean(it["text"]), clean(it["asr_text"])
        e, w = lev(r, h), lev(r.split(), h.split())
        it["cer_norm"] = round(e / max(len(r), 1), 4)
        it["wer_norm"] = round(w / max(len(r.split()), 1), 4)
        te += e; tn += len(r); we += w; wn += len(r.split())
        per_voice.setdefault(it.get("voice") or it.get("voice_key") or it.get("name_mn") or "?", []).append(it["cer_norm"])
    d_out = d
    d_out["cer_norm_overall"] = round(te / max(tn, 1), 4)
    d_out["wer_norm_overall"] = round(we / max(wn, 1), 4)
    d_out["cer_norm_by_voice"] = {k: round(sum(v) / len(v), 4) for k, v in per_voice.items()}
    p.write_text(json.dumps(d_out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: d_out[k] for k in ("cer_norm_overall", "wer_norm_overall", "cer_norm_by_voice")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "items"))
