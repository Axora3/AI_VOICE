"""Numbers for the reports from ~/.cache/mvs-v24/bench, and the pairs to listen to.
  v24_report.py compare <before> <after>   paired: same sentence, voice, seed; 95 % intervals over sentences
  v24_report.py kinds <system> ...         letters wrong per kind of sentence
  v24_report.py modes <engine> <system>    the ways of checking, from v24_takes.py, two extra readings each -> eval/v24_quality.json, shown in the studio
  v24_report.py pairs <before> <after> <story before> <story after>   both stories, then the FIRST sentence of every kind: a rule fixed before anybody looked at the results"""
import json
import statistics as st
import sys

import numpy as np

from v24_bench import BENCH
from v24_common import ROOT, WORK, save

KIND = {"daily": "Энгийн яриа", "narration": "Өгүүлэмж", "question": "Асуулт", "emotion": "Сэтгэл хөдлөл", "manhwa": "Манхва", "long": "Урт өгүүлбэр", "names": "Гадаад нэр", "numbers": "Тоо, огноо", "dialogue": "Харилцан яриа", "hard": "Хэцүү дуудлага", "story": "Өгүүлэмж"}


PRIVATE = {"vd_b90a97f7"}  # the user's own voice is measured but never packed for listening


def items(s):
    return json.loads((BENCH / s / "items.json").read_text(encoding="utf-8"))


def rate(xs, asr):
    return sum(x[asr]["edits"] for x in xs) / max(1, sum(x[asr]["letters"] for x in xs))


def compare(a, b):
    A, B = items(a), items(b)
    keys = sorted(k for k in A if k in B)
    lost = [k for k in keys if A[k]["status"] != "done" or B[k]["status"] != "done"]
    keys = [k for k in keys if k not in lost]
    out = {"n": len(keys), "failed_pairs": lost}
    rng = np.random.default_rng(1)
    groups = {}
    for k in keys:
        groups.setdefault(A[k]["sentence"], []).append(k)
    g = list(groups.values())
    for asr in ("buzz", "ctc"):
        d = []
        for _ in range(4000):
            ks = [k for i in rng.integers(0, len(g), len(g)) for k in g[i]]
            d.append(rate([B[k] for k in ks], asr) - rate([A[k] for k in ks], asr))
        x = [B[k][asr]["edits"] - A[k][asr]["edits"] for k in keys]
        out[asr] = {"before": round(100 * rate([A[k] for k in keys], asr), 2), "after": round(100 * rate([B[k] for k in keys], asr), 2), "difference": round(100 * (rate([B[k] for k in keys], asr) - rate([A[k] for k in keys], asr)), 2),
                    "ci95": [round(100 * float(v), 2) for v in np.percentile(d, [2.5, 97.5])], "better": sum(v < 0 for v in x), "worse": sum(v > 0 for v in x), "same": sum(v == 0 for v in x)}
    for name, f in (("similarity", lambda x: x["similarity"]), ("pitch_sd", lambda x: x["sound"].get("f0", {}).get("sd_semitones")), ("syl_s", lambda x: x["sound"]["syllables_per_s"]), ("lufs", lambda x: x["sound"]["lufs"]), ("true_peak", lambda x: x["sound"]["true_peak_db"]), ("seconds", lambda x: x["sound"]["seconds"])):
        p = [(f(A[k]), f(B[k])) for k in keys if f(A[k]) is not None and f(B[k]) is not None]
        out[name] = [round(st.mean(v[0] for v in p), 3), round(st.mean(v[1] for v in p), 3)]
    out["true_peak_max"] = [max(A[k]["sound"]["true_peak_db"] for k in keys), max(B[k]["sound"]["true_peak_db"] for k in keys)]
    out["extra_readings"] = [sum(x[k]["takes"] - len(x[k]["parts"]) for k in keys) for x in (A, B)]
    return out


def kinds(systems):
    S = {s: items(s) for s in systems}
    print("kind".ljust(12), *[s[:16].rjust(17) for s in systems])
    for k in dict.fromkeys(x["kind"] for x in S[systems[0]].values()):
        print(k.ljust(12), *[f"{100 * rate([x for x in S[s].values() if x['kind'] == k and x['status'] == 'done'], 'buzz'):16.1f}%" for s in systems])
    for v in dict.fromkeys(x["voice"] for x in S[systems[0]].values()):
        print(v.ljust(12), *[f"{100 * rate([x for x in S[s].values() if x['voice'] == v and x['status'] == 'done'], 'buzz'):16.1f}%" for s in systems])


def modes(engine, system):
    f = ROOT / "eval" / "v24_quality.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    r = json.loads((BENCH / system / "policies.json").read_text(encoding="utf-8"))
    out[engine] = {m: {k: r[p][k] for k in ("cer", "difference", "ci95", "time")} | {"n": r["clips"]} for m, p in (("off", "off"), ("critical", "critical2"), ("smart", "smart2"), ("max", "max2"))}
    save(f, out)
    print(json.dumps(out[engine], indent=1))


def pairs(a, b, sa, sb):
    out = []
    for s, t in ((sa, sb), (a, b)):
        A, B, seen = items(s), items(t), set()
        for k in sorted(A):
            x = A[k]
            tag = x["voice"] if s == sa else x["kind"]
            if x["voice"] in PRIVATE or tag in seen or k not in B or x["status"] != "done" or B[k]["status"] != "done":
                continue
            seen.add(tag)
            out.append({"id": f"{len(out) + 1:02}_{x['kind']}", "text": x["text"], "kind": KIND[x["kind"]], "voice": x["voice"], "before": str(BENCH / s / f"{k}.wav"), "after": str(BENCH / t / f"{k}.wav")})
    save(WORK / "pairs.json", out)
    print(len(out), [p["id"] + " " + p["voice"] for p in out])


if __name__ == "__main__":
    c, a = sys.argv[1], sys.argv[2:]
    if c == "compare":
        print(json.dumps(compare(*a), ensure_ascii=False, indent=1))
    else:
        {"kinds": lambda: kinds(a), "modes": lambda: modes(*a), "pairs": lambda: pairs(*a)}[c]()
