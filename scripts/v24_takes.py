"""One run in which every sentence is read 1 + N times by the real server (quality=max) gives the result of every way of checking: the first reading is what "off" gives,
and the rules of server/quality.py applied to the stored readings, in order, give "critical" and "smart" exactly as the server would (same seeds, same changes per attempt).
The choice is made with the small recogniser, the result is judged with another one (BuzzASR), so a reading is never praised by the judge that picked it.
Usage: v24_takes.py <system> <data folder>   -> bench/<system>/takes.json and a table"""
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np

from v24_bench import BENCH
from v24_common import WORK, save, score, wait_gpu
from server import quality


def collect(system, data):
    it = json.loads((BENCH / system / "items.json").read_text(encoding="utf-8"))
    db = sqlite3.connect(f"file:{Path(data).as_posix()}/studio.db?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    f = BENCH / system / "takes.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for k, x in it.items():
        if k in out or x["status"] != "done":
            continue
        n = db.execute("SELECT COUNT(*) n FROM chunks WHERE generation_id=?", (x["gid"],)).fetchone()["n"]
        parts = []
        for i in range(n):
            ck = {r["audio_path"]: dict(r) for r in db.execute("SELECT * FROM chunk_checks WHERE gen_id=? AND idx=?", (x["gid"], i))}
            # reports are stored in the order they were read; the seed grows with the attempt
            ts = [dict(r) for r in db.execute("SELECT t.*, o.seed, o.sec FROM chunk_takes t LEFT JOIN take_notes o USING (gen_id, idx, audio_path) WHERE t.gen_id=? AND t.idx=? ORDER BY t.n", (x["gid"], i))]
            parts.append({"want": x["want"] if n == 1 else ts[0]["synth_text"], "takes": [{"path": t["audio_path"], "sec": t["sec"], "seed": t["seed"], "flags": json.loads((ck.get(t["audio_path"]) or {}).get("flags") or "[]"), "score": (ck.get(t["audio_path"]) or {}).get("score")} for t in ts]})
        out[k] = {"kind": x["kind"], "voice": x["voice"], "sentence": x["sentence"], "parts": parts}
    from server.asr_mn_worker import load16, open_asr
    todo = [(p, t) for x in out.values() for p in x["parts"] for t in p["takes"] if "buzz" not in t]
    if todo:
        wait_gpu()
        asr = open_asr()
        for n, (p, t) in enumerate(todo):
            if n % 60 == 0:
                wait_gpu()
                save(f, out)
            t["buzz"] = score(p["want"], asr(load16(Path(data) / t["path"])))
        save(f, out)
    return out


def policy(how, n, takes):
    """(index used, seconds spent)"""
    rs, sec = [], 0.0
    for t in takes[: 1 + n]:
        rs.append(t)
        sec += t["sec"] or 0
        if how == "off" or not quality.again(how, t):
            break
    return (0 if how == "off" else quality.best(rs)), sec, len(rs)


def main(system, data):
    out = collect(system, data)
    most = min(len(p["takes"]) for x in out.values() for p in x["parts"]) - 1
    base = None
    rng = np.random.default_rng(1)
    rows = {}
    for how, n in [("off", 0)] + [(h, k) for h in ("critical", "smart", "max") for k in (1, 2, 3, 5) if k <= most]:
        E, L, C, S, extra, sents, changed = [], [], [], 0.0, 0, {}, 0
        for x in out.values():
            e = l = c = 0
            for p in x["parts"]:
                i, sec, r = policy(how, n, p["takes"])
                e, l, c = e + p["takes"][i]["buzz"]["edits"], l + p["takes"][i]["buzz"]["letters"], c + (p["takes"][i]["score"] or 0)
                S, extra, changed = S + sec, extra + r - 1, changed + (i > 0)
            sents.setdefault(x["sentence"], []).append((e, l))
            E.append(e), L.append(l), C.append(c)
        r = {"cer": round(sum(E) / sum(L), 4), "edits": sum(E), "extra_readings": extra, "changed": changed, "sec": S}
        if how == "off":
            base = {"E": np.array(E), "L": np.array(L), "S": S, "s": [x["sentence"] for x in out.values()]}
        d = np.array(E) - base["E"]
        g = [np.flatnonzero(np.array(base["s"]) == s) for s in dict.fromkeys(base["s"])]
        b = [d[i].sum() / base["L"][i].sum() for i in (np.concatenate([g[q] for q in rng.integers(0, len(g), len(g))]) for _ in range(4000))]
        r |= {"difference": round(float(d.sum() / base["L"].sum()), 4), "ci95": [round(float(v), 4) for v in np.percentile(b, [2.5, 97.5])], "better": int((d < 0).sum()), "worse": int((d > 0).sum()), "time": round(S / base["S"], 2)}
        rows[f"{how}{n or ''}"] = r
        print(f"{how:9}{n}  CER {100 * r['cer']:.2f}%  {100 * r['difference']:+.2f} [{100 * r['ci95'][0]:+.2f}, {100 * r['ci95'][1]:+.2f}]  better {r['better']} worse {r['worse']}  extra readings {extra}  replaced {changed}  speaking time x{r['time']}")
    # the best that choosing could ever give, if the judge itself chose; shows what is left on the table, not a result
    o = sum(min(t["buzz"]["edits"] for t in p["takes"]) for x in out.values() for p in x["parts"]) / sum(p["takes"][0]["buzz"]["letters"] for x in out.values() for p in x["parts"])
    print(f"limit of choosing among {most + 1}: {100 * o:.2f}%")
    save(BENCH / system / "policies.json", rows | {"limit": round(o, 4), "clips": len(out)})


if __name__ == "__main__":
    main(*sys.argv[1:3])
