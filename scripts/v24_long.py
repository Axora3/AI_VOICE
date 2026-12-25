"""A narration of several minutes: does the voice stay the same person, at the same level, from beginning to end; are pauses right; how long does it take.
Usage: v24_long.py <server root> <data> <port> <voice> <name> [key=value ...] -> ~/.cache/mvs-v24/long/<name>.json"""
import json
import sys
import time
from pathlib import Path

import numpy as np

from v24_common import ROOT, WORK, save, wait_gpu


def main():
    from v24_bench import Server
    root, data, port, voice, name = sys.argv[1:6]
    kv = {k: json.loads(v) if v[:1] in "0123456789-" else v for k, v in (x.split("=", 1) for x in sys.argv[6:])}
    out = WORK / "long"
    out.mkdir(exist_ok=True)
    s = Server(root, int(port), Path(data))
    try:
        wait_gpu()
        s.wait(s.call("POST", "/api/generate", {"text": "Дасгал өгүүлбэр.", "voice_id": voice, "seed": 1})["ids"][0])
        t = time.time()
        gid = s.call("POST", "/api/generate", {"text": (ROOT / "eval/v24_long.txt").read_text(encoding="utf-8"), "voice_id": voice, "seed": 77, "name": "Урт шалгалт", **kv})["ids"][0]
        j = s.wait(gid, 7200)
        wall = time.time() - t
        assert j["status"] == "done", j["error"]
        (out / f"{name}.wav").write_bytes(s.call("GET", f"/api/history/{gid}/audio"))
        save(out / f"{name}_made.json", {"voice": voice, "gid": gid, "wall_s": wall, "T": s.call("GET", f"/api/timeline/{gid}")})
    finally:
        s.close()
    measure(name)


def measure(name):
    """Only the numbers; the speech stays. Usage: v24_long.py measure <name>"""
    import audio_metrics as m
    from server.speaker import embed_many
    import soundfile as sf
    out = WORK / "long"
    d = json.loads((out / f"{name}_made.json").read_text(encoding="utf-8"))
    T, voice, wall, gid = d["T"], d["voice"], d["wall_s"], d["gid"]
    x, sr = m.load(out / f"{name}.wav")
    n, files = len(T["parts"]), []
    r = {"voice": voice, "parts": n, "seconds": round(len(x) / sr, 1), "wall_s": round(wall, 1), "rtf": round(wall / (len(x) / sr), 2), "gid": gid}
    for k in range(6):
        p = T["parts"][k * n // 6: (k + 1) * n // 6]
        y = x[int(p[0]["start"] * sr): int(p[-1]["end"] * sr)]
        f = out / f"{name}_{k}.wav"
        sf.write(str(f), y, sr)
        files.append(f)
        d = m.measure(y, sr)
        r.setdefault("sixths", []).append({"lufs": d["lufs"], "f0": d["f0"]["median_hz"], "f0_sd": d["f0"]["sd_semitones"], "pause_median": d["pauses"]["median_s"], "pause_max": d["pauses"]["max_s"]})
    e = embed_many(files)
    r["same_voice_as_beginning"] = [round(float(e[0] @ v), 3) for v in e[1:]]
    r["loudness_spread_db"] = round(max(v["lufs"] for v in r["sixths"]) - min(v["lufs"] for v in r["sixths"]), 1)
    whole = m.measure(x, sr, pitch=False)
    r |= {"lufs": whole["lufs"], "true_peak": whole["true_peak_db"], "clipped_pct": whole["clipped_pct"], "pauses": {k: v for k, v in whole["pauses"].items() if k != "all_s"}, "over_1_6_s": sum(p > 1.6 for p in whole["pauses"]["all_s"]),
          "flags": {f: sum(f in [q["id"] for q in (p["check"] or {}).get("flags", [])] for p in T["parts"]) for f in {q["id"] for p in T["parts"] for q in (p["check"] or {}).get("flags", [])}}}
    save(out / f"{name}.json", r)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    measure(sys.argv[2]) if sys.argv[1] == "measure" else main()
