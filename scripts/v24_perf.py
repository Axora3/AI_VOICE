"""Clean times and peaks of both versions on the same development text, nothing else running: cold start, every reading, a repeat from the cache, RAM and VRAM.
Usage: v24_perf.py <name> <server root> <data> <port> <engine> <voice>   -> ~/.cache/mvs-v24/perf/<name>.json"""
import json
import statistics as st
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from v24_bench import Server
from v24_common import WORK, save, sentences, wait_gpu

name, root, data, port, engine, voice = sys.argv[1:7]
idle_vram = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
s, peak, stop = Server(root, int(port), Path(data)), {"ram_mb": 0, "vram_mb": 0, "temp_c": 0}, threading.Event()


def watch():
    while not stop.wait(0.5):
        ram = 0
        for p in [psutil.Process(s.p.pid), *psutil.Process(s.p.pid).children(recursive=True)]:
            try:
                ram += p.memory_info().rss
            except psutil.Error:
                pass
        v, t = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split(",")
        for k, x in (("ram_mb", ram // 2**20), ("vram_mb", int(v) - idle_vram), ("temp_c", int(t))):
            peak[k] = max(peak[k], x)


threading.Thread(target=watch, daemon=True).start()
say = lambda text, **k: s.wait(s.call("POST", "/api/generate", {"text": text, "voice_id": voice, "seed": 90, **k})["ids"][0])
rows, rest = [], 0.0
try:
    rest += wait_gpu()
    t = time.time()
    assert say("Дасгал өгүүлбэр уншиж байна.", reuse=False)["status"] == "done"
    cold = time.time() - t
    for r in sentences("v24_dev.tsv"):
        rest += wait_gpu() if engine == "omnivoice" else 0
        t = time.time()
        j = say(r["text"], reuse=False)
        rows.append({"wall": time.time() - t, "audio": j["duration_s"], "ok": j["status"] == "done"})
    t = time.time()
    say(r["text"])
    first = time.time() - t
    t = time.time()
    say(r["text"])
    hit = time.time() - t
finally:
    stop.set()
    s.close()
w, a = sum(x["wall"] for x in rows), sum(x["audio"] or 0 for x in rows)
out = {"engine": engine, "n": len(rows), "failed": sum(not x["ok"] for x in rows), "cold_first_s": round(cold, 1), "rtf": round(w / a, 2), "median_s": round(st.median(x["wall"] for x in rows), 1), "audio_s": round(a, 1), "cache_hit_s": round(min(hit, first), 2), "cooling_rest_s": round(rest, 1), "peak": peak, "vram_before_mb": idle_vram}
save(WORK / "perf" / f"{name}.json", out)
print(name, json.dumps(out))
