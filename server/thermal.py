"""GPU temperature, load, memory and power as the driver reports them, and a guard that rests the GPU when it gets too hot.

It only reads. Fan, voltage, firmware and driver settings are never touched.
A value outside its possible range (fan 254 %, 0 °C) is "no information", never a number."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from pydantic import BaseModel

FIELDS = ("name", "memory.total", "memory.used", "utilization.gpu", "temperature.gpu", "power.draw", "power.limit", "fan.speed")
RANGE = {"temp_c": (1, 125), "util": (0, 100), "power_w": (0.1, 1000), "power_limit_w": (1, 1000), "fan_pct": (0, 100), "vram_total_mb": (1, 1e6), "vram_used_mb": (0, 1e6)}
LOST_AFTER = 3     # readings in a row without a temperature
EVERY = 5.0


def number(raw, key: str) -> float | None:
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(?:%|W|C|MiB)?\s*", str(raw))
    if not m:
        return None
    v, (lo, hi) = float(m[1]), RANGE[key]
    return v if lo <= v <= hi else None


def parse(line: str) -> dict:
    p = [x.strip() for x in line.split(",")]
    p += [""] * (len(FIELDS) - len(p))
    d = {"name": p[0]} | {k: number(v, k) for k, v in zip(("vram_total_mb", "vram_used_mb", "util", "temp_c", "power_w", "power_limit_w", "fan_pct"), p[1:])}
    for k in ("vram_total_mb", "vram_used_mb", "util", "temp_c"):
        d[k] = None if d[k] is None else int(d[k])
    return d


def _smi(*args: str) -> str:
    r = subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise OSError(r.stderr.strip()[:200] or "nvidia-smi failed")
    return r.stdout


def read_sensor() -> dict | None:
    """One reading, or None when there is no NVIDIA card or the driver does not answer. MVS_FAKE_GPU: a JSON file, for tests only."""
    if f := os.environ.get("MVS_FAKE_GPU"):
        try:
            return parse(json.loads(Path(f).read_text(encoding="utf-8"))["line"]) | {"simulated": True}
        except Exception:
            return None
    try:
        out = _smi("--query-gpu=" + ",".join(FIELDS), "--format=csv,noheader,nounits").strip()
        return parse(out.splitlines()[0]) if out else None
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


def limits() -> dict:
    """The card's own temperature limits, from the driver."""
    out = {"target": None, "max_operating": None, "slowdown": None, "shutdown": None}
    try:
        t = _smi("-q", "-d", "TEMPERATURE")
    except (OSError, subprocess.SubprocessError):
        return out
    for k, rx in (("target", "GPU Target Temperature"), ("max_operating", "GPU Max Operating Temp"), ("slowdown", "GPU Slowdown Temp"), ("shutdown", "GPU Shutdown Temp")):
        if m := re.search(rx + r"[^:\n]*:\s*(\d+)\s*C", t):
            out[k] = int(number(m[1], "temp_c") or 0) or None
    return out


DEFAULT = {"enabled": True, "warn": 80, "pause": 86, "resume": 76, "cool_s": 20, "auto_resume": True}  # cooling to 70 °C for 60 s cost three times as much rest per pause (docs/V23_PERFORMANCE.md)


def suggested(lim: dict) -> dict:
    """Pause a little above the temperature the card itself aims for, and always below its operating maximum."""
    if not lim.get("target"):
        return dict(DEFAULT)
    top = (lim.get("max_operating") or lim["target"] + 8) - 2
    pause = min(lim["target"] + 3, top)
    return DEFAULT | {"warn": pause - 6, "pause": pause, "resume": pause - 10}


def validate(c: dict, lim: dict) -> dict:
    out = {}
    for k, (lo, hi) in {"warn": (45, 100), "pause": (50, 100), "resume": (35, 95), "cool_s": (0, 1800)}.items():
        v = c.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not lo <= v <= hi:
            raise ValueError(f"{k}: {lo}–{hi} хооронд бүхэл тоо оруулна уу")
        out[k] = int(v)
    if not out["resume"] < out["warn"] < out["pause"]:
        raise ValueError("Дараалал буруу. Сэргээх < Анхааруулах < Түр зогсоох байх ёстой")
    if lim.get("max_operating") and out["pause"] > lim["max_operating"]:
        raise ValueError(f"Энэ картын ажиллах дээд температур {lim['max_operating']} °C. Түр зогсоох утга үүнээс ихгүй байна")
    return out | {"enabled": bool(c.get("enabled")), "auto_resume": bool(c.get("auto_resume"))}


class Guard:
    """Decides from readings alone, so it can be tested without heating anything. feed() returns the holds that should be active."""

    def __init__(self, conf: dict):
        self.conf = conf
        self.hot = self.lost = self.seen = False
        self.misses, self.cool_since, self.back_since = 0, None, None
        self.warned = False
        self.events: deque = deque(maxlen=50)

    def _event(self, t: float, kind: str, temp) -> None:
        self.events.append({"at": t, "kind": kind, "temp_c": temp})

    def feed(self, temp: float | None, t: float) -> dict[str, str]:
        c = self.conf
        if temp is None:
            self.misses += 1
            self.cool_since = self.back_since = None  # cooling must be seen without a gap
            if self.seen and self.misses >= LOST_AFTER and not self.lost and c["enabled"]:
                self.lost = True
                self._event(t, "sensor_lost", None)
        else:
            self.seen, self.misses = True, 0
            if self.lost:
                self.back_since = self.back_since if self.back_since is not None else t
                if t - self.back_since >= min(c["cool_s"], 30) and c["auto_resume"]:
                    self.lost, self.back_since = False, None
                    self._event(t, "sensor_back", temp)
            if temp >= c["pause"] and not self.hot and c["enabled"]:
                self.hot = True
                self._event(t, "paused", temp)
            if temp >= c["warn"] and not self.warned:
                self._event(t, "warned", temp)
            self.warned = temp >= c["warn"] or self.warned and temp > c["resume"]
            if self.hot:
                if temp > c["resume"]:
                    self.cool_since = None
                else:
                    self.cool_since = self.cool_since if self.cool_since is not None else t
                    if t - self.cool_since >= c["cool_s"] and c["auto_resume"]:
                        self._release(t, temp, "resumed")
        if not c["enabled"]:
            self.hot = self.lost = False
        out = {}
        if self.hot:
            out["thermal"] = f"GPU {c['pause']} °C хүрсэн тул хөрөхийг хүлээж байна. {c['resume']} °C хүртэл буувал " + ("өөрөө үргэлжилнэ" if c["auto_resume"] else "«Үргэлжлүүлэх» дарна уу")
        if self.lost:
            out["sensor"] = "GPU-ийн температур уншигдахгүй байна. Хамгаалалт асаалттай тул ажлыг түр зогсоолоо"
        return out

    def _release(self, t, temp, kind) -> None:
        self.hot, self.cool_since = False, None
        self._event(t, kind, temp)

    def ready(self, temp: float | None) -> str:
        """Why the user cannot resume yet; empty when it is safe."""
        if temp is None and self.seen and self.conf["enabled"]:
            return "Температур уншигдахгүй байна. Үргэлжлүүлэх бол хамгаалалтыг өөрөө унтраана уу"
        if self.hot and temp is not None and temp >= self.conf["warn"]:
            return f"GPU {temp:.0f} °C байна. {self.conf['warn']} °C-аас доош хөрсний дараа үргэлжлүүлнэ"
        return ""

    def resume(self, temp: float | None, t: float) -> None:
        self.lost = False
        self._release(t, temp, "resumed_by_user")


class Monitor:
    def __init__(self, db, data: Path, lane, on_note=lambda m: None, every: float | None = None, sensor=read_sensor, start: bool = True):
        self.db, self.path, self.lane, self.note, self.sensor = db, data / "thermal.json", lane, on_note, sensor
        self.every = every or float(os.environ.get("MVS_GPU_EVERY", EVERY))
        db.x("CREATE TABLE IF NOT EXISTS gpu_log (at REAL PRIMARY KEY, temp_c REAL, util REAL, vram_mb REAL, power_w REAL, fan_pct REAL, busy TEXT)")
        self.lim = limits() if not os.environ.get("MVS_FAKE_GPU") else {"target": 83, "max_operating": 91, "slowdown": 93, "shutdown": 96}
        try:
            conf = json.loads(self.path.read_text(encoding="utf-8"))
            conf = validate(conf, self.lim)
        except (OSError, ValueError):
            conf = suggested(self.lim)
        self.guard = Guard(conf)
        self.last: dict | None = None
        self.last_at: float | None = None
        self._saved, self._logged = 0.0, 0
        self._lock = threading.Lock()
        if start:
            self.tick()
            threading.Thread(target=self._run, daemon=True, name="mvs-gpu-monitor").start()

    def _run(self) -> None:
        while True:
            time.sleep(self.every)
            try:
                self.tick()
            except Exception:  # a monitor that dies would leave the GPU unwatched
                self.guard.feed(None, time.time())

    def tick(self, t: float | None = None) -> None:
        r, t = self.sensor(), t or time.time()
        with self._lock:
            self.last, self.last_at = r, t
            holds = self.guard.feed(r["temp_c"] if r else None, t)
            self._apply(holds)
        busy = self.lane.owner
        hotter = r and r["temp_c"] is not None and r["temp_c"] >= self._logged + 2  # a short peak must not fall between two entries
        if r and (hotter or t - self._saved >= (10 if busy else 60)):
            self._saved, self._logged = t, r["temp_c"] or 0
            self.db.x("INSERT OR REPLACE INTO gpu_log VALUES (?,?,?,?,?,?,?)", (t, r["temp_c"], r["util"], r["vram_used_mb"], r["power_w"], r["fan_pct"], busy))
            self.db.x("DELETE FROM gpu_log WHERE at<?", (t - 14 * 86400,))

    def _apply(self, holds: dict) -> None:
        for k in ("thermal", "sensor"):
            if k in holds and k not in self.lane.holds:
                self.note(holds[k])
            (self.lane.hold(k, holds[k]) if k in holds else self.lane.free(k))

    def configure(self, c: dict) -> dict:
        c = validate(c, self.lim)
        with self._lock:
            self.guard.conf = c
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(c), encoding="utf-8")
            tmp.replace(self.path)
            self._apply(self.guard.feed(self.last["temp_c"] if self.last else None, time.time()))
        return c

    def resume(self) -> None:
        with self._lock:
            temp = self.last["temp_c"] if self.last else None
            if why := self.guard.ready(temp):
                raise ValueError(why)
            self.guard.resume(temp, time.time())
            self._apply({})

    def peak(self, since: float, until: float | None = None) -> dict:
        r = self.db.q("SELECT MAX(temp_c) t, MAX(vram_mb) v, AVG(util) u, AVG(power_w) p, COUNT(temp_c) n FROM gpu_log WHERE at BETWEEN ? AND ?", (since - 1, until or time.time()))[0]
        return {"max_temp_c": r["t"], "peak_vram_mb": r["v"], "avg_util": r["u"] and round(r["u"]), "avg_power_w": r["p"] and round(r["p"], 1), "samples": r["n"]}

    def state(self) -> dict:
        g = self.guard
        return {"now": self.last, "at": self.last_at, "limits": self.lim, "guard": g.conf, "suggested": suggested(self.lim), "hot": g.hot, "sensor_lost": g.lost, "warned": g.warned,
                "events": list(g.events)[::-1], "lane": self.lane.state(), "every_s": self.every}

    def history(self, hours: float) -> list[dict]:
        rows = self.db.q("SELECT * FROM gpu_log WHERE at>? ORDER BY at", (time.time() - hours * 3600,))
        k = max(1, len(rows) // 600)
        return rows[::k]


class Conf(BaseModel):
    enabled: bool
    auto_resume: bool
    warn: float
    pause: float
    resume: float
    cool_s: float


def register(app, mon: Monitor) -> None:
    from fastapi import HTTPException

    @app.get("/api/gpu")
    def gpu():
        return mon.state()

    @app.get("/api/gpu/history")
    def gpu_history(hours: float = 3):
        return mon.history(max(0.1, min(hours, 24 * 14)))

    @app.put("/api/gpu/guard")
    def gpu_guard(c: Conf):
        try:
            mon.configure(c.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e))
        return mon.state()

    @app.post("/api/gpu/resume")
    def gpu_resume():
        try:
            mon.resume()
        except ValueError as e:
            raise HTTPException(409, str(e))
        return mon.state()
