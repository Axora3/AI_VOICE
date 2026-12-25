"""How long will it take? Answered from what this computer really did, part by part, with a range that is wide while little is known.

perf rows: kind = render | load | listen | finish. `sec` is work, `audio` the seconds of speech it made, `chars` its text."""
from __future__ import annotations

import json
import statistics
import time

SCHEMA = """CREATE TABLE IF NOT EXISTS perf (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, kind TEXT, gen_id TEXT, engine TEXT, device TEXT, steps INTEGER, voice_id TEXT, speed REAL, chars INTEGER, audio REAL, sec REAL)"""
STATS = """CREATE TABLE IF NOT EXISTS gen_stats (gen_id TEXT PRIMARY KEY, started REAL, finished REAL, wall_s REAL, wait_s REAL, hold_s REAL, load_s REAL, render_s REAL, listen_s REAL, finish_s REAL, takes INTEGER, chunks INTEGER,
 cache_hits INTEGER, cache_saved_s REAL, device TEXT, first_low REAL, first_high REAL, first_audio REAL, peak_vram_mb REAL, max_temp_c REAL)"""
# measured on the GTX 1660 and its CPU (docs/V22_PERFORMANCE.md); used, and called a guess, until this computer has its own numbers
START = {("omnivoice", "cuda"): 2.27, ("omnivoice", "cpu"): 12.0, ("vits_mn", "cpu"): 0.48}
CPS, NEED = 13.5, 6
ZERO = {"wait_s": 0, "hold_s": 0, "load_s": 0, "render_s": 0, "listen_s": 0, "finish_s": 0, "takes": 0, "cache_hits": 0, "cache_saved_s": 0}


def quantiles(x: list[float]) -> tuple[float, float, float]:
    """Low, middle, high (15 %, 50 %, 85 %)."""
    if len(x) == 1:
        return x[0] * 0.7, x[0], x[0] * 1.5
    s = sorted(x)
    at = lambda q: s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))]
    return at(0.15), statistics.median(s), at(0.85)


class Eta:
    def __init__(self, db):
        self.db = db
        db.x(SCHEMA)
        db.x("CREATE INDEX IF NOT EXISTS ix_perf ON perf(kind, engine, device, at)")
        db.x(STATS)

    def add(self, kind: str, sec: float, **kw) -> None:
        self.db.insert("perf", {"at": time.time(), "kind": kind, "sec": round(sec, 3)} | kw)

    def rate(self, engine: str, device: str, steps: int) -> dict:
        """Seconds of work per second of speech. Work grows in proportion to the steps, so other step counts help when this one is rare."""
        rows = self.db.q("SELECT steps, audio, sec FROM perf WHERE kind='render' AND engine=? AND device=? AND audio>0.5 ORDER BY id DESC LIMIT 400", (engine, device))
        same = [r["sec"] / r["audio"] for r in rows if engine != "omnivoice" or r["steps"] == steps][:120]
        n, how = len(same), "measured"
        if n < NEED and engine == "omnivoice":
            same += [r["sec"] / r["audio"] * steps / r["steps"] for r in rows if r["steps"] and r["steps"] != steps][:120]
            how = "other_steps" if len(same) > n else how
        if len(same) >= NEED:
            lo, mid, hi = quantiles(same)
            return {"low": lo, "mid": mid, "high": hi, "samples": len(same), "basis": how}
        old = [r["gen_seconds"] / r["duration_s"] * (steps / max(8, int(json.loads(r["settings"] or "{}").get("num_step", 32))) if engine == "omnivoice" else 1)
               for r in self.db.q("SELECT gen_seconds, duration_s, settings FROM generations WHERE status='done' AND engine=? AND gen_seconds>0 AND duration_s>4 ORDER BY created DESC LIMIT 40", (engine,))]
        if len(old) >= NEED and device != "cpu" or engine == "vits_mn" and len(old) >= NEED:
            lo, mid, hi = quantiles(old)
            return {"low": lo * 0.9, "mid": mid, "high": hi * 1.2, "samples": len(old), "basis": "whole_jobs"}
        mid = START.get((engine, device), 3.0) * (steps / 32 if engine == "omnivoice" else 1)
        return {"low": mid * 0.6, "mid": mid, "high": mid * 2, "samples": len(same), "basis": "guess"}

    def cps(self, engine: str, voice_id: str | None, speed: float) -> tuple[float, int]:
        for w, a in ((" AND voice_id=?", (voice_id,)), ("", ())):
            r = self.db.q(f"SELECT chars, audio, speed FROM perf WHERE kind='render' AND engine=? AND audio>1 AND chars>10{w} ORDER BY id DESC LIMIT 80", (engine, *a))
            if len(r) >= NEED:
                return statistics.median(x["chars"] / x["audio"] / (x["speed"] or 1) for x in r) * speed, len(r)
        return CPS * speed / 0.9, 0

    def one(self, kind: str, engine: str, default: float, per_audio: bool = False) -> float:
        r = self.db.q("SELECT sec, audio FROM perf WHERE kind=? AND engine=? ORDER BY id DESC LIMIT 30", (kind, engine))
        v = [x["sec"] / x["audio"] if per_audio else x["sec"] for x in r if not per_audio or x["audio"]]
        return statistics.median(v) if v else default

    def work(self, parts: list[dict], *, loaded: bool, verify: bool, retakes: int = 1, every: bool = False) -> dict:
        """parts: what still has to be spoken: engine, device, steps, voice_id, speed, chars, cached (audio seconds or None)."""
        low = mid = high = audio = 0.0
        basis, samples, cached = "measured", None, 0
        order = {"guess": 0, "whole_jobs": 1, "other_steps": 2, "measured": 3}
        rates, engines = {}, set()
        for p in parts:
            if p.get("cached") is not None:
                audio += p["cached"]
                cached += 1
                continue
            k = (p["engine"], p["device"], p["steps"])
            r = rates.setdefault(k, self.rate(*k))
            c = rates.setdefault(("cps", p["engine"], p["voice_id"], p["speed"]), self.cps(p["engine"], p["voice_id"], p["speed"]))
            a = max(0.6, p["chars"] / c[0])
            audio += a
            if verify:
                ls = rates.setdefault(("listen", p["engine"]), self.one("listen", p["engine"], 0.5, True))
                again = rates.setdefault(("again", p["engine"]), float(retakes) if every else self.again(p["engine"], retakes))
                low, mid, high = low + a * (r["low"] + ls), mid + a * (r["mid"] + ls) * (1 + again), high + a * (r["high"] + ls) * (1 + retakes)
            else:
                low, mid, high = low + a * r["low"], mid + a * r["mid"], high + a * r["high"]
            engines.add(k[:2])
            basis = min(basis, r["basis"], key=order.get)
            samples = r["samples"] if samples is None else min(samples, r["samples"])
        # the first minutes stay cool, so a short job is not charged for resting
        hot = self.rest() if any(d == "cuda" for _, d in engines) else 0.0
        cool = 200.0
        rest = [max(0.0, x - cool) * hot for x in (mid, high)]
        load = 0.0 if loaded else sum(self.one("load", e, {"omnivoice": 25.0, "vits_mn": 3.0}.get(e, 10.0)) for e, _ in engines)
        fin = self.one("finish", "all", 0.01, True) * audio
        return {"low_s": round(low + load + fin, 1), "mid_s": round(mid + rest[0] + load + fin, 1), "high_s": round(high + rest[1] + load * 1.5 + fin, 1), "rest_s": round(rest[0]), "load_s": round(load, 1), "audio_s": round(audio, 1),
                "basis": basis if parts else "measured", "samples": samples or 0, "cached": cached, "parts": len(parts)}

    def rest(self) -> float:
        """Seconds of cooling per second of GPU work in recent long jobs that really became hot. A pause the user pressed is not heat."""
        r = self.db.q("SELECT hold_s, render_s FROM gen_stats WHERE device='cuda' AND render_s>200 AND finished IS NOT NULL ORDER BY finished DESC LIMIT 8")
        hot = self.db.q("SELECT hold_s, render_s FROM gen_stats WHERE device='cuda' AND render_s>200 AND finished IS NOT NULL AND max_temp_c>=80 ORDER BY finished DESC LIMIT 8")
        return min(2.0, sum(x["hold_s"] or 0 for x in hot) / sum(x["render_s"] for x in r)) if hot and r else 0.0

    def again(self, engine: str, retakes: int) -> float:
        """How many extra takes a part needed on average."""
        r = self.db.q("SELECT SUM(s.takes) t, SUM(s.chunks - s.cache_hits) c FROM gen_stats s JOIN generations g ON g.id=s.gen_id WHERE s.listen_s>0 AND g.engine=?", (engine,))[0]
        return max(0.0, min(float(retakes), r["t"] / r["c"] - 1)) if r["t"] and r["c"] else 0.5 * retakes

    # ---------------------------------------------------------------- one record per finished job
    def stats(self, gid: str) -> dict:
        r = self.db.q("SELECT * FROM gen_stats WHERE gen_id=?", (gid,))
        return r[0] if r else {}

    def grow(self, gid: str, **kw) -> None:
        """Adds to the job's sums; a paused and resumed job keeps counting."""
        self.db.x("INSERT OR IGNORE INTO gen_stats (gen_id," + ",".join(ZERO) + ") VALUES (?" + ",?" * len(ZERO) + ")", (gid, *ZERO.values()))
        self.db.x("UPDATE gen_stats SET " + ",".join(f"{k}=COALESCE({k},0)+?" for k in kw) + " WHERE gen_id=?", (*kw.values(), gid))

    def set(self, gid: str, **kw) -> None:
        self.grow(gid, takes=0)
        self.db.update("gen_stats", {"gen_id": gid}, kw)
