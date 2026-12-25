"""Dubbing a film from its script: characters keep their voices through a whole series, every line is its own narration, and one runner speaks them in turn.

A line never touches another one: its readings are separate narrations of the studio (so the checks, retakes and history of V2.4 work unchanged), and what is placed
on the film is a small file made from the chosen reading. All positions are whole milliseconds; samples are counted from zero for every line, so nothing adds up to a drift."""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from . import cinema_script, defects, loudness, master, prosody, quality
from .cinema_script import UNKNOWN, name_key
from .db import dumps, new_id, now

log = logging.getLogger("mvs.cinema")
SR = 24000
SCHEMA = """
CREATE TABLE IF NOT EXISTS cinema_series (id TEXT PRIMARY KEY, name TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS cinema_chars (id TEXT PRIMARY KEY, series_id TEXT, name TEXT, aliases TEXT, gender TEXT, age TEXT, trait TEXT, voice_id TEXT, engine TEXT, revision TEXT, identity_id TEXT, ref_sha TEXT,
  speed REAL DEFAULT 1.0, volume_db REAL DEFAULT 0, tone TEXT DEFAULT '', emotion_scale REAL DEFAULT 1.0, pron TEXT DEFAULT '{}', locked INTEGER DEFAULT 0, approved INTEGER DEFAULT 0, guess INTEGER DEFAULT 1, past TEXT DEFAULT '[]', created REAL);
CREATE TABLE IF NOT EXISTS cinema_eps (id TEXT PRIMARY KEY, series_id TEXT, name TEXT, source_name TEXT, source_sha TEXT, source TEXT, notes TEXT, duration_ms INTEGER, settings TEXT, video TEXT, run TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS cinema_lines (id TEXT PRIMARY KEY, ep_id TEXT, n INTEGER, row INTEGER, start_ms INTEGER, end_ms INTEGER, char_id TEXT, original TEXT, text TEXT, tags TEXT, cues TEXT, scene TEXT, episode TEXT, uncertain INTEGER, dup_of TEXT,
  status TEXT DEFAULT 'none', error TEXT, takes TEXT DEFAULT '[]', cur INTEGER DEFAULT -1, approved INTEGER DEFAULT 0, volume_db REAL DEFAULT 0, trim_in INTEGER DEFAULT 0, trim_out INTEGER DEFAULT 0, locked INTEGER DEFAULT 0, auto_time INTEGER DEFAULT 0, suggest TEXT, fit TEXT);
CREATE INDEX IF NOT EXISTS cinema_lines_ep ON cinema_lines (ep_id, n);
CREATE TABLE IF NOT EXISTS cinema_undo (ep_id TEXT, n INTEGER, label TEXT, before TEXT, after TEXT, at REAL, PRIMARY KEY (ep_id, n));
CREATE TABLE IF NOT EXISTS cinema_heads (ep_id TEXT PRIMARY KEY, n INTEGER)
"""
SETTINGS = {"cast": "auto", "quality": "critical", "retakes": 1, "refit": 1, "max_tempo": 1.12, "slack_ms": 150, "num_step": 32, "fx": True, "lufs": -19.0}
SPEED = (0.8, 1.25)              # native speed is never pushed further: beyond it speech sounds hurried
RATE = {"omnivoice": 14.4, "vits_mn": 14.0}   # letters a second at speed 1.0 until the voice itself has been heard; docs/V25_PERFORMANCE.md
SHORT_MS, MAX_CPS = 1000, 20.0
EDIT = ("start_ms", "end_ms", "char_id", "text", "tags", "volume_db", "trim_in", "trim_out", "locked", "approved", "cur", "dup_of", "suggest")

# emotion -> (tags of the studio that would really do it, speed, gain dB when only tempo and level can be offered)
EMOTION = {"Энгийн": ((), 1.0, 0.0), "Зөөлөн": (("зөөлөн ярих", "эелдэг", "нам дуугаар"), .96, -2.0), "Тайван": (("тайван",), .94, -1.0), "Баярласан": (("баяртай",), 1.03, .5), "Хөөрсөн": (("догдолсон", "баяртай"), 1.06, 1.5), "Айсан": (("айсан", "түгшсэн"), 1.05, -1.0),
           "Ууртай": (("ууртай",), 1.04, 2.0), "Хашгирсан": (("хашхирах", "ууртай"), 1.03, 4.0), "Хүйтэн": (("хүйтэн",), .97, -.5), "Гунигтай": (("гунигтай",), .92, -1.5), "Уйлсан": (("гунигтай",), .92, -1.0), "Мэгшсэн": (("гунигтай",), .92, -1.0), "Гуйсан": (("ятгах",), .97, -.5),
           "Сүрдүүлсэн": (("хатуу", "хүйтэн"), .94, 1.0), "Тушаасан": (("тушаал өгөх", "хатуу"), 1.0, 1.5), "Шоолсон": (("ёжтой",), 1.0, 0.0), "Ёжилсон": (("ёжтой",), .98, 0.0), "Цочсон": (("гайхсан",), 1.06, 1.5), "Шивнэсэн": (("шивнэх",), .97, -5.0), "Хүндэтгэсэн": (("албан ёсны",), .97, -1.0),
           "Сүрлэг": (("албан ёсны",), .92, 1.0), "Энхрийлсэн": (("дулаан", "хайртай"), .95, -1.5), "Амьсгаадсан": ((), 1.06, 0.0), "Найрсаг": (("нөхөрсөг", "эелдэг", "дулаан"), 1.0, 0.0), "Халамжилсан": (("дулаан", "өрөвдсөн"), .96, -1.0), "Тайвшруулсан": (("дулаан", "тайван"), .94, -1.5), "Гомдсон": (("гомдсон",), .97, -1.0), "Шийдэмгий": (("итгэлтэй", "хатуу"), 1.0, 1.0),
           "Басамжилсан": (("ёжтой", "хүйтэн"), .97, .5), "Бухимдсан": (("ууртай", "тэвчээргүй"), 1.04, 1.0), "Бахархсан": (("бахархсан",), .99, 1.0), "Хөгжилтэй": (("хөгжилтэй", "баяртай"), 1.04, .5), "Санаа зовсон": (("түгшсэн",), 1.02, -.5), "Цөхөрсөн": (("цөхөрсөн", "гунигтай"), .97, .5),
           "Залхсан": (("залхсан",), .95, -1.0), "Ичсэн": (("ичсэн",), .94, -2.0), "Жүжиглэсэн": ((), .97, 1.0), "Гайхсан": (("гайхсан",), 1.03, 1.0)}
STATE_MN = {"native": "Загвар өөрөө чаддаг", "reference": "Энэ хоолойн ийм өнгөөр ярьсан бичлэгээр", "approx": "Зөвхөн хэмнэл, чангаар ойролцоолно", "unsupported": "Дэмжихгүй, энгийнээр уншина", "plain": ""}
FEMALE = ("ээж", "эмээ", "эмгэн", "охин", "эгч", "хатан", "эмэгтэй", "авгай", "бүсгүй", "хүүхэн", "гүнж", "шивэгчин", "queen", "mother", "girl", "woman")
MALE = ("аав", "өвөө", "өвгөн", "ах", "ахлагч", "хаан", "эр", "эрэгтэй", "ноён", "хүү", "лам", "тахилч", "жанжин", "цэрэг", "бичиг", "king", "father", "boy", "man")
OLD, YOUNG, CHILD = ("эмээ", "эмгэн", "өвөө", "өвгөн", "хөгшин", "ахмад"), ("залуу", "охин", "хүү", "гүнж"), ("хүүхэд", "бяцхан", "жаал")
FEMALE_NAMES = ("МИЛА", "ЭМИЛИ", "ЭЛИЗАБЕТ", "МЭРИ", "ЖЕЙН", "АЛИС", "ХЛОЕ", "ГРЕЙС", "РУБИ", "НОМИН", "САРНАЙ", "УЯНГА", "ХУЛАН", "БОЛОРМАА", "СОФИ", "ЗОЕ")
MALE_NAMES = ("АДАМ", "АЛЕКС", "АНТОН", "АРТУР", "БЕН", "ВИКТОР", "ГЭВИН", "ДАВИД", "ДЭВИД", "ЖОН", "ЖЕЙМС", "ИЛЬЯ", "КАРЛ", "КЕВИН", "ЛЕО", "ЛУКА", "ЛУКАС", "МАЙКЛ", "МАКС", "МАРК", "МАРКУС", "НИКИТА", "ОСКАР", "ПОЛ", "РОБЕРТ", "САМ", "ТОМ", "ТОМАС", "УИЛЬЯМ", "БАТ", "БОЛД", "ТЕМҮҮЖИН", "ДОРЖ", "ГАНБОЛД")


def words_in(name: str, keys) -> bool:
    w = re.findall(r"\w+", name.lower())
    return any(x == k or len(k) > 3 and x.startswith(k) for x in w for k in keys)


def guess_person(name: str) -> dict:
    """Sex and age from the name alone: a guess, shown as one."""
    g = "эмэгтэй" if words_in(name, FEMALE) else "эрэгтэй" if words_in(name, MALE) else ""
    n = name_key(name)
    if not g and len(n.split()) == 1:
        g = "эрэгтэй" if n in MALE_NAMES else "эмэгтэй" if n in FEMALE_NAMES or n.endswith(("ИЯ", "ЛА", "НА", "РА", "СА", "ТА", "МАА", "ЦЭЦЭГ")) else ""
    return {"gender": g, "age": "Хүүхэд" if words_in(name, CHILD) else "Ахмад" if words_in(name, OLD) else "Залуу" if words_in(name, YOUNG) else ""}


def letters(t: str) -> int:
    return len(re.findall(r"\w", t))


def resolve(emotions: list[str], whisper: bool, strength: float | None, scale: float, has: frozenset, recorded: bool, engine: str) -> dict:
    """What will really be done for these emotions with this voice, in words that promise nothing more."""
    k = (0.5 if strength is None else strength) * 2 * scale
    out = {"tag": "", "speed": 1.0, "gain": 0.0, "states": []}
    for e in ([*emotions, "Шивнэсэн"] if whisper and "Шивнэсэн" not in emotions else emotions) or ["Энгийн"]:
        tags, sp, g = EMOTION.get(e, ((), 1.0, 0.0))
        hit = next((t for t in tags if t in has), None)
        if e == "Энгийн":
            st = "plain"
        elif hit and not out["tag"]:
            st, out["tag"] = "reference", hit
        elif e == "Шивнэсэн" and engine == "omnivoice" and not recorded:
            st, out["tag"] = "native", out["tag"] or "шивнэх"
        elif sp != 1.0 or g:
            st = "approx"
            out["speed"] *= 1 + (sp - 1) * min(1.6, k)
            out["gain"] += g * min(1.6, k)
        else:
            st = "unsupported"
        out["states"].append({"name": e, "state": st, "mn": STATE_MN[st]})
    out["speed"], out["gain"] = round(min(1.12, max(.88, out["speed"])), 3), round(min(5.0, max(-6.0, out["gain"])), 1)
    return out


# ---------------------------------------------------------------- the sound of one line
def squeeze(w: np.ndarray, sr: int, need: int, floor_ms: int = 130) -> np.ndarray:
    """Takes up to `need` samples out of the silences inside, never below floor_ms and never out of speech."""
    e, n = prosody.frames(w, sr)
    if len(e) < 10 or need <= 0:
        return w
    a, b = prosody.speech_bounds(w, sr)
    quiet, a, b, runs, i = e <= prosody.threshold(e), a // n, b // n, [], a // n
    while i < b:
        j = i
        while j < b and quiet[j]:
            j += 1
        if j > i and (j - i) * n > floor_ms * sr // 1000:
            runs.append((i * n, j * n))
        i = max(j, i + 1)
    spare = [y - x - floor_ms * sr // 1000 for x, y in runs]
    if not sum(spare):
        return w
    part, out, at = min(1.0, need / sum(spare)), [], 0
    for (x, y), s in zip(runs, spare):
        cut = int(s * part)
        m = (x + y - cut) // 2
        out += [w[at:m]]
        at = m + cut
    return np.concatenate([*out, w[at:]])


def stretch(w: np.ndarray, sr: int, tempo: float, ffmpeg: str) -> np.ndarray:
    """Faster at the same pitch."""
    r = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0", "-af", f"atempo={tempo:.4f}", "-f", "f32le", "pipe:1"], input=w.astype(np.float32).tobytes(), capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError("FFmpeg: " + r.stderr.decode("utf-8", "replace")[-200:])
    return np.frombuffer(r.stdout, np.float32).copy()


def fit(w: np.ndarray, sr: int, slot_ms: int | None, max_tempo: float, slack_ms: int, ffmpeg: str | None) -> tuple[np.ndarray, dict]:
    """Speech into its place in the film: first pauses, then a little tempo. What still does not fit is said, not cut."""
    a, b = prosody.speech_bounds(w, sr)
    w = w[max(0, a - int(.02 * sr)): min(len(w), b + int(.06 * sr))]
    was = len(w)
    info = {"natural_ms": round(was * 1000 / sr), "slot_ms": slot_ms, "tempo": 1.0, "pauses_ms": 0, "over_ms": 0}
    if slot_ms and slot_ms > 0:
        room = (slot_ms + slack_ms) * sr // 1000
        if len(w) > room:
            w = squeeze(w, sr, len(w) - room)
            info["pauses_ms"] = round((was - len(w)) * 1000 / sr)
        if len(w) > room and ffmpeg and max_tempo > 1:
            info["tempo"] = round(min(max_tempo, len(w) / room + .002), 4)
            w = stretch(w, sr, info["tempo"], ffmpeg)
        info["over_ms"] = max(0, round((len(w) - room) * 1000 / sr))
    info["ms"] = round(len(w) * 1000 / sr)
    return w, info


def dress(w: np.ndarray, sr: int, how: str) -> np.ndarray:
    """Inner thoughts and voices from outside the picture. A quiet room, no words changed."""
    if how not in ("monologue", "offscreen"):
        return w
    from scipy.signal import butter, fftconvolve, sosfilt
    wet, cut, rt = (.17, 7500, .45) if how == "monologue" else (.24, 3400, .30)
    n = int(rt * sr)
    ir = np.random.default_rng(7).normal(size=n) * np.exp(-6.9 * np.arange(n) / n)
    ir[: int(.012 * sr)] = 0
    ir /= np.sqrt((ir ** 2).sum())
    y = np.concatenate([w, np.zeros(int(.25 * sr), np.float32)])
    y = sosfilt(butter(2, cut, "low", fs=sr, output="sos"), y + wet * fftconvolve(y, ir)[: len(y)]).astype(np.float32)
    f = int(.12 * sr)
    y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return y


def load(path: Path, sr: int = SR) -> np.ndarray:
    import soundfile as sf
    w, r = sf.read(str(path), dtype="float32", always_2d=True)
    w = w.mean(1)
    if r != sr:
        import torch
        import torchaudio
        w = torchaudio.functional.resample(torch.from_numpy(w.copy()), r, sr).numpy()
    return w


class Cinema:
    def __init__(self, db, jobs, data: Path, ffmpeg, run: bool = True):
        self.db, self.jobs, self.data, self.ffmpeg, self.base = db, jobs, data, ffmpeg, data / "cinema"
        self.base.mkdir(parents=True, exist_ok=True)
        for t in filter(str.strip, SCHEMA.split(";")):
            db.x(t)
        self.lock, self.wake, self.clip_lock = threading.RLock(), threading.Event(), threading.Lock()
        db.x("UPDATE cinema_lines SET status='queued' WHERE status='running'")
        if run:
            threading.Thread(target=self._loop, daemon=True, name="cinema").start()

    # ------------------------------------------------------------ reading
    def ep(self, eid: str) -> dict | None:
        r = self.db.q("SELECT * FROM cinema_eps WHERE id=?", (eid,))
        if not r:
            return None
        e = r[0]
        for k, d in (("notes", "{}"), ("settings", "{}"), ("video", "null"), ("run", "null")):
            e[k] = json.loads(e[k] or d)
        e["settings"] = SETTINGS | e["settings"]
        return e

    @staticmethod
    def _line(r: dict) -> dict:
        for k, d in (("tags", "{}"), ("cues", "[]"), ("takes", "[]"), ("suggest", "null"), ("fit", "null")):
            r[k] = json.loads(r[k] or d)
        return r

    def lines(self, eid: str) -> list[dict]:
        return [self._line(r) for r in self.db.q("SELECT * FROM cinema_lines WHERE ep_id=? ORDER BY COALESCE(start_ms, 1<<60), n", (eid,))]

    def line(self, lid: str) -> dict | None:
        r = self.db.q("SELECT * FROM cinema_lines WHERE id=?", (lid,))
        return self._line(r[0]) if r else None

    def chars(self, sid: str) -> list[dict]:
        out = self.db.q("SELECT * FROM cinema_chars WHERE series_id=? ORDER BY created, name", (sid,))
        for c in out:
            for k, d in (("aliases", "[]"), ("pron", "{}"), ("past", "[]")):
                c[k] = json.loads(c[k] or d)
        return out

    def char(self, cid: str) -> dict | None:
        r = self.db.q("SELECT series_id FROM cinema_chars WHERE id=?", (cid,))
        return next((c for c in self.chars(r[0]["series_id"]) if c["id"] == cid), None) if r else None

    def save_ep(self, eid: str, **k) -> None:
        self.db.update("cinema_eps", {"id": eid}, {a: dumps(b) if a in ("notes", "settings", "video", "run") else b for a, b in k.items()} | {"updated": now()})

    def put(self, lid: str, **k) -> None:
        self.db.update("cinema_lines", {"id": lid}, {a: dumps(b) if a in ("tags", "cues", "takes", "suggest", "fit") else b for a, b in k.items()})

    # ------------------------------------------------------------ import
    def add(self, parsed: dict, *, source: str, source_name: str, series_id: str | None, series: str, name: str) -> str:
        """A new part. Characters the series already knows keep their voice; new ones are added to it. Another series is never looked at."""
        t, eid = now(), new_id()
        with self.lock:
            if not series_id:
                series_id = new_id()
                self.db.insert("cinema_series", {"id": series_id, "name": series.strip()[:120] or "Кино", "created": t, "updated": t})
            known = {k: c["id"] for c in self.chars(series_id) for k in (name_key(c["name"]), *map(name_key, c["aliases"]))}
            L, ids, at = parsed["lines"], [], 0
            for x in L:
                if x["name"] not in known:
                    known[x["name"]] = cid = new_id()
                    g = guess_person(x["name"]) if x["name"] != UNKNOWN else {"gender": "", "age": ""}
                    self.db.insert("cinema_chars", {"id": cid, "series_id": series_id, "name": x["shown_name"], "aliases": "[]", "trait": "", **g, "created": now()})
            for i, x in enumerate(L):
                ids.append(new_id())
                a, b, auto = x["start"], x["end"], 0
                if a is None and b is None and all(y["start"] is None for y in L):  # no times in the whole script: one after another, marked as our own guess
                    est = max(700, round(letters(x["text"]) / 13 * 1000) + 250)
                    a, b, auto = at, at + est, 1
                    at = b + 400
                self.db.insert("cinema_lines", {"id": ids[-1], "ep_id": eid, "n": i, "row": x["row"], "start_ms": a, "end_ms": b, "char_id": known[x["name"]], "original": x["raw"], "text": x["text"], "tags": dumps(x["tags"]), "cues": dumps(x["cues"]), "scene": x["scene"],
                                                "episode": x["episode"], "uncertain": int(x["uncertain"]), "dup_of": ids[x["dup"]] if x.get("dup") is not None else None, "auto_time": auto,
                                                "status": "review" if x.get("dup") is None and (x["uncertain"] or x["tags"]["singing"] or x["tags"]["nonverbal"] and not x["text"]) else "none"})
            end = max([v for r in self.db.q("SELECT start_ms, end_ms FROM cinema_lines WHERE ep_id=?", (eid,)) for v in r.values() if v is not None] or [0])
            self.db.insert("cinema_eps", {"id": eid, "series_id": series_id, "name": name.strip()[:120] or parsed["episode"] or "PART 00", "source_name": source_name[:200], "source_sha": hashlib.sha256(cinema_script.clean(source).strip().encode()).hexdigest(), "source": source,
                                          "notes": dumps({k: parsed[k] for k in ("left", "scenes", "titles", "duplicates")}), "duration_ms": end, "settings": "{}", "created": t, "updated": t})
            self.db.x("UPDATE cinema_series SET updated=? WHERE id=?", (t, series_id))
        return eid

    # ------------------------------------------------------------ edits that can be taken back
    def change(self, eid: str, label: str, new: dict[str, dict], keep: bool = True) -> int:
        """{line id: {column: value}}. One step of undo, however many lines it touches."""
        with self.lock:
            before, after = {}, {}
            for lid, k in new.items():
                x = self.line(lid)
                if not x or x["ep_id"] != eid:
                    raise ValueError("Мөр олдсонгүй")
                if bad := set(k) - set(EDIT):
                    raise ValueError(f"Засах боломжгүй: {bad}")
                if x["locked"] and set(k) - {"locked", "approved"}:
                    raise ValueError("Түгжээтэй мөрийг засахгүй. Эхлээд түгжээг нь тайлна уу")
                if x["approved"] == 1 and {"text", "char_id", "tags", "cur"} & set(k):  # approved was the sound of other words
                    k = {"approved": 0} | k
                d = {a: b for a, b in k.items() if x[a] != b}
                if d:
                    before[lid], after[lid] = {a: x[a] for a in d}, d
            if not after:
                return 0
            for lid, d in after.items():
                self.put(lid, **d)
            if keep:
                h = (self.db.q("SELECT n FROM cinema_heads WHERE ep_id=?", (eid,)) or [{"n": 0}])[0]["n"]
                self.db.x("DELETE FROM cinema_undo WHERE ep_id=? AND n>?", (eid, h))
                self.db.x("INSERT INTO cinema_undo VALUES (?,?,?,?,?,?)", (eid, h + 1, label[:120], dumps(before), dumps(after), now()))
                self.db.x("DELETE FROM cinema_undo WHERE ep_id=? AND n<=?", (eid, h - 200))
                self.db.x("INSERT OR REPLACE INTO cinema_heads VALUES (?,?)", (eid, h + 1))
            for lid in after:
                self.judge(lid)
            return len(after)

    def undo(self, eid: str, step: int) -> str | None:
        with self.lock:
            h = (self.db.q("SELECT n FROM cinema_heads WHERE ep_id=?", (eid,)) or [{"n": 0}])[0]["n"]
            r = self.db.q("SELECT * FROM cinema_undo WHERE ep_id=? AND n=?", (eid, h if step < 0 else h + 1))
            if not r:
                return None
            for lid, d in json.loads(r[0]["before" if step < 0 else "after"]).items():
                if self.line(lid):
                    self.put(lid, **d)
                    self.judge(lid)
            self.db.x("INSERT OR REPLACE INTO cinema_heads VALUES (?,?)", (eid, h + step))
            return r[0]["label"]

    def steps(self, eid: str) -> dict:
        h = (self.db.q("SELECT n FROM cinema_heads WHERE ep_id=?", (eid,)) or [{"n": 0}])[0]["n"]
        r = {x["n"]: x["label"] for x in self.db.q("SELECT n, label FROM cinema_undo WHERE ep_id=? AND n IN (?,?)", (eid, h, h + 1))}
        return {"undo": r.get(h), "redo": r.get(h + 1)}

    # ------------------------------------------------------------ voices
    def voice(self, vid: str | None) -> dict | None:
        r = self.db.q("SELECT * FROM voices WHERE id=? AND verification!='quarantined'", (vid,)) if vid else []
        return r[0] if r else None

    def give(self, cid: str, vid: str | None, approved: bool = False) -> None:
        """A voice for a character, with everything needed to know later that it is still the same one."""
        c, v = self.char(cid), self.voice(vid)
        if vid and not v:
            raise ValueError("Ийм хоолой сангаас олдсонгүй")
        past = c["past"]
        if c["voice_id"] and c["voice_id"] != vid:
            past = ([{"voice_id": c["voice_id"], "speed": c["speed"], "volume_db": c["volume_db"], "at": now()}] + past)[:10]
        from .jobs import file_sha
        ref = self.data / v["ref_audio"] if v and v.get("ref_audio") else None
        e = self.jobs.hub.get(v["engine"]) if v else None
        self.db.update("cinema_chars", {"id": cid}, {"voice_id": vid, "engine": v and v["engine"], "revision": str(getattr(e, "revision", "") or ""), "identity_id": v and (v.get("identity_id") or v["id"]), "ref_sha": file_sha(ref) if ref and ref.exists() else None, "approved": int(approved), "past": dumps(past)})

    def pool(self) -> list[dict]:
        """Voices to propose from: the selected ones first, in their order, then what the user likes or made, then the rest that passed the checks."""
        cards = {}
        if self.db.q("SELECT 1 FROM sqlite_master WHERE name='voice_cards'"):
            cards = {r["voice_id"]: r for r in self.db.q("SELECT * FROM voice_cards")}
        out = []
        for v in self.db.q("SELECT id, name_mn, gender, engine, kind, identity_id, favorite, f0, quality_score, use_cases FROM voices WHERE verification='verified' OR kind IN ('cloned','trained')"):
            c = cards.get(v["id"])
            if c and c["human"] == "no":
                continue
            v["age"] = (c or {}).get("age") or next((a for k, a in (("Хүүхэд", "Хүүхэд"), ("хүү", "Хүүхэд"), ("Өсвөр", "Хүүхэд"), ("Ахмад", "Ахмад"), ("Залуу", "Залуу"), ("Дунд нас", "Дунд нас")) if re.search(rf"\b{k}", v["name_mn"] or "")), "")
            v["tier"] = 0 if c and c["human"] == "best" else 1 if v["kind"] in ("cloned", "trained") or v["favorite"] else 2 if c else 3 if v["engine"] == "omnivoice" else 4
            v["rank"] = c["rank"] if c else 999
            v["who"] = v["identity_id"] or v["id"]
            out.append(v)
        return sorted(out, key=lambda v: (v["tier"], v["rank"], v["id"]))

    def cast(self, eid: str, again: bool = False) -> dict:
        """One voice for every character that has none. Nobody gets a voice, or a voice much like it, that another character of the series has. No fit: said, not filled in."""
        e = self.ep(eid)
        C = self.chars(e["series_id"])
        here = {x["char_id"]: 0 for x in self.lines(eid)}
        for x in self.lines(eid):
            here[x["char_id"]] += letters(x["text"])
        pool = self.pool()
        who = {v["id"]: v["who"] for v in pool}
        todo = [c for c in C if c["id"] in here and not c["locked"] and (again and not c["approved"] or not self.voice(c["voice_id"])) and name_key(c["name"]) != UNKNOWN]
        taken = {c["identity_id"] or who.get(c["voice_id"], c["voice_id"]) for c in C if c["voice_id"] and c not in todo}
        given, missing = {}, []
        for c in sorted(todo, key=lambda c: -here[c["id"]]):  # who speaks most chooses first
            fit = [v for v in pool if v["who"] not in taken and (not c["gender"] or v["gender"] == c["gender"])]
            if not fit:
                missing.append(c["name"])
                continue
            f0 = lambda v: v["f0"] or (270 if v["age"] == "Хүүхэд" else 120 if v["gender"] == "эрэгтэй" else 210)
            want = {"Хүүхэд": 290, "Залуу": 245, "Ахмад": 175}.get(c["age"], 0) if (c["gender"] or "эмэгтэй") == "эмэгтэй" else {"Хүүхэд": 260, "Залуу": 150, "Ахмад": 95}.get(c["age"], 0)
            best = min(fit, key=lambda v: v["tier"] * 10 + min(v["rank"], 40) * .15 + (abs(np.log2(f0(v) / want)) * 12 if want else 0) + ((3 if v["age"] in ("Хүүхэд", "Ахмад") else 0) if not c["age"] else 0 if v["age"] == c["age"] else 12 if "Хүүхэд" in (v["age"], c["age"]) else 1.5))  # nobody of unknown age is given a child's or an old voice
            taken.add(best["who"])
            self.give(c["id"], best["id"], approved=False)
            given[c["name"]] = best["id"]
        return {"given": given, "missing": missing}

    # ------------------------------------------------------------ what a line needs
    def pace(self, vid: str, engine: str) -> float:
        """Letters a second at speed 1.0, from this voice's own finished lines when there are any."""
        r = self.db.q("SELECT l, ms, speed FROM cinema_pace WHERE voice_id=? ORDER BY at DESC LIMIT 12", (vid,)) if self.db.q("SELECT 1 FROM sqlite_master WHERE name='cinema_pace'") else []
        v = [x["l"] / (x["ms"] / 1000) / x["speed"] for x in r if x["ms"] > 500]
        return float(np.median(v)) if len(v) >= 2 else RATE.get(engine, 14.0)

    def tone(self, x: dict, c: dict) -> dict:
        t, v = x["tags"], self.voice(c["voice_id"])
        em = t.get("emotions") or ([c["tone"]] if c["tone"] else [])
        return resolve(em, bool(t.get("whisper")), t.get("strength"), c["emotion_scale"] if c["emotion_scale"] is not None else 1.0, self.jobs.emotions(v["id"]) if v else frozenset(), bool(v and v.get("ref_audio")), v["engine"] if v else "")

    def plan(self, x: dict, c: dict, s: dict) -> dict:
        """Words, tone and native speed for the next reading of this line."""
        tone, v = self.tone(x, c), self.voice(c["voice_id"])
        text = " ".join(x["text"].split())
        for a, b in (c["pron"] or {}).items():  # this character's own way of saying a word; the dialogue text keeps its spelling
            text = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", b, text)
        base = max(SPEED[0], min(SPEED[1], (c["speed"] or 1.0) * tone["speed"]))
        slot = x["end_ms"] - x["start_ms"] if x["start_ms"] is not None and x["end_ms"] is not None and x["end_ms"] > x["start_ms"] else None
        est = letters(text) / self.pace(v["id"], v["engine"]) + .12 * max(0, len(re.findall(r"[.!?…]+", text)) - 1) if v else None
        speed = base
        if slot and est:
            need = est * 1000 / base / (slot + s["slack_ms"] * .6)
            speed = min(SPEED[1], max(base, base * need)) if need > 1 else max(SPEED[0], base * max(.94, need ** .5)) if need < .7 else base
        return {"text": (f"[{tone['tag']}] " if tone["tag"] else "") + text, "speed": round(speed, 3), "base": round(base, 3), "est_ms": round(est * 1000 / base) if est else None, "slot_ms": slot, "tone": tone}

    def key(self, x: dict, c: dict) -> str:
        """Changes when the line has to be spoken again. Level, effects and place in the film do not count: they only move the finished sound."""
        t = x["tags"]
        return hashlib.sha1(json.dumps([" ".join(x["text"].split()), c["voice_id"], c["speed"], c["tone"], c["emotion_scale"], c["pron"], t.get("emotions"), t.get("strength"), bool(t.get("whisper"))], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]

    @staticmethod
    def silent(x: dict) -> str:
        """Why a line is not for the speech engine ("" when it is)."""
        t = x["tags"]
        return "dup" if x["dup_of"] else "song" if t.get("singing") else "sound" if t.get("nonverbal") and not x["text"].strip() else "empty" if not x["text"].strip() else ""

    def wanted(self, eid: str, what: str, ids: list[str]) -> list[str]:
        """Which lines "make" means. A line that is right already is left alone, except when the user points at it."""
        C = {c["id"]: c for c in self.chars(self.ep(eid)["series_id"])}
        out = []
        for x in self.lines(eid):
            c = C.get(x["char_id"])
            if self.silent(x) or x["locked"] or not c or not self.voice(c["voice_id"]):
                continue
            cur = x["takes"][x["cur"]] if 0 <= x["cur"] < len(x["takes"]) else None
            fresh, changed = cur is None, bool(cur and cur["kind"] == "tts" and cur.get("key") != self.key(x, c))
            bad = x["status"] == "failed" or x["status"] == "review" and bool((x["fit"] or {}).get("bad")) and not x["approved"]
            if {"all": fresh or changed or bad, "missing": fresh, "failed": bad, "changed": changed, "char": x["char_id"] in ids and (fresh or changed or bad), "scene": x["scene"] in ids and (fresh or changed or bad), "lines": x["id"] in ids}[what]:
                out.append(x["id"])
        return out

    # ------------------------------------------------------------ the finished sound of a line
    def clip(self, x: dict, c: dict | None, s: dict, take: int | None = None) -> tuple[Path, dict] | None:
        """The chosen reading, fitted and dressed. Made once and kept under the hash of everything that shapes it."""
        k = x["cur"] if take is None else take
        if not 0 <= k < len(x["takes"]):
            return None
        t = x["takes"][k]
        src = self.data / t["path"]
        if not src.exists():
            return None
        slot = x["end_ms"] - x["start_ms"] if x["start_ms"] is not None and x["end_ms"] is not None and x["end_ms"] > x["start_ms"] else None
        how = "monologue" if x["tags"].get("monologue") else "offscreen" if x["tags"].get("offscreen") else ""
        gain = (x["volume_db"] or 0) + ((c or {}).get("volume_db") or 0) + (t.get("gain") or 0) + ({"monologue": -2.0, "offscreen": -4.0}.get(how, 0) if s["fx"] else 0)
        song, whole = t["kind"] in ("import", "finished"), t["kind"] == "finished"  # "finished": out of an exported project, already fitted and at its level
        d = [t["path"], src.stat().st_size, None if song else slot, s["max_tempo"], s["slack_ms"], how if s["fx"] and not song else "", round(gain, 2), s["lufs"], x["trim_in"], x["trim_out"], whole, 4]
        f = self.base / x["ep_id"] / "clips" / f"{x['id']}_{hashlib.sha1(json.dumps(d).encode()).hexdigest()[:12]}.wav"
        j = f.with_suffix(".json")
        with self.clip_lock:
            if f.exists() and j.exists():
                return f, json.loads(j.read_text(encoding="utf-8"))
            import soundfile as sf
            from .jobs import swap
            w = load(src)
            if song:
                info = {"natural_ms": round(len(w) * 1000 / SR), "slot_ms": slot, "tempo": 1.0, "pauses_ms": 0, "over_ms": max(0, round(len(w) * 1000 / SR) - (slot or 1 << 40) - s["slack_ms"]), "ms": round(len(w) * 1000 / SR)}
            else:
                w, info = fit(w, SR, slot, s["max_tempo"], s["slack_ms"], self.ffmpeg())
            a, b = x["trim_in"] * SR // 1000, len(w) - x["trim_out"] * SR // 1000
            w = w[min(a, max(0, b - SR // 20)): max(b, SR // 20)] if x["trim_in"] or x["trim_out"] else w
            if s["fx"] and not song:
                w = dress(w, SR, how)
            level = loudness.lufs(w, SR)
            w = w * 10 ** (gain / 20) if whole else w * 10 ** ((s["lufs"] + gain - level) / 20) if level > -65 else w
            over = master.true_peak(w) + 1.0
            w = (w * 10 ** (-over / 20) if over > 0 else w).astype(np.float32)
            for y, ramp in ((w[: SR // 250], np.linspace(0, 1, SR // 250, dtype=np.float32)), (w[-SR // 125:], np.linspace(1, 0, SR // 125, dtype=np.float32))):
                if len(y) == len(ramp):
                    y *= ramp
            info |= {"file_ms": round(len(w) * 1000 / SR), "how": how}
            f.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(f.with_suffix(".tmp")), w, SR, subtype="PCM_16", format="WAV")
            swap(f.with_suffix(".tmp"), f)
            j.write_text(json.dumps(info), encoding="utf-8")
            return f, info

    def judge(self, lid: str) -> dict:
        """State of a line from what is really there."""
        x = self.line(lid)
        e = self.ep(x["ep_id"])
        c = self.char(x["char_id"])
        if x["status"] in ("queued", "running"):
            return x
        r = None
        try:
            r = self.clip(x, c, e["settings"])
        except Exception as ex:
            log.exception("clip of %s", lid)
            self.put(lid, status="failed", error=str(ex)[:300])
            return self.line(lid)
        if not r:
            self.put(lid, fit=None, status="failed" if x["status"] == "failed" else "review" if self.silent(x) in ("song", "sound") or x["uncertain"] and not x["dup_of"] else "none")
            return self.line(lid)
        t, why = x["takes"][x["cur"]], []
        if r[1]["over_ms"]:
            why.append(f"Хугацаанаас {r[1]['over_ms'] / 1000:.1f} с урт")
        why += [defects.FLAGS.get(f, f) for f in t.get("flags", []) if f in defects.SERIOUS or f == "doubt"]
        bad = bool(why)
        if x["uncertain"]:
            why.append("Хэн ярьж байгааг та шийднэ")
        self.put(lid, fit=r[1] | {"why": why, "bad": bad}, status="review" if why and x["approved"] != 1 else "done", error=None)  # the user's yes is the last word
        return self.line(lid)

    def after_char(self, cid: str) -> None:
        """Level or voice of a character changed: its finished lines are fitted again, nobody else's."""
        for r in self.db.q("SELECT id FROM cinema_lines WHERE char_id=? AND cur>=0", (cid,)):
            self.judge(r["id"])

    # ------------------------------------------------------------ the runner
    def start(self, eid: str, what: str, ids: list[str]) -> dict:
        e = self.ep(eid)
        if e["run"] and e["run"]["state"] in ("running", "paused"):
            raise ValueError("Энэ хэсэг аль хэдийн үүсэж байна")
        todo = self.wanted(eid, what, ids)
        if not todo:
            return {"lines": 0}
        for lid in todo:
            self.put(lid, status="queued", error=None)
        self.save_ep(eid, run={"state": "running", "what": what, "todo": todo, "all": len(todo), "done": 0, "failed": 0, "review": 0, "started": now(), "spent": 0.0, "line": None, "gid": None})
        self.wake.set()
        return {"lines": len(todo)}

    def steer(self, eid: str, to: str) -> dict:
        """pause | resume | cancel. A pause lets the line that is being spoken finish."""
        with self.lock:
            r = self.ep(eid)["run"]
            if not r or r["state"] not in ("running", "paused"):
                raise ValueError("Явагдаж байгаа ажил алга")
            r["state"] = {"pause": "paused", "resume": "running", "cancel": "cancelled"}[to]
            self.save_ep(eid, run=r)
            if to == "cancel":
                if r["gid"]:
                    self.jobs.request_cancel(r["gid"])
                for lid in r["todo"]:
                    self.db.x("UPDATE cinema_lines SET status='none' WHERE id=? AND status IN ('queued','running')", (lid,))
                    self.judge(lid)
        self.wake.set()
        return r

    def _loop(self) -> None:
        while True:
            try:
                e = next((e for e in (self.ep(r["id"]) for r in self.db.q("SELECT id FROM cinema_eps WHERE run LIKE '%\"running\"%' ORDER BY updated")) if e["run"]["state"] == "running"), None)
                if not e:
                    self.wake.wait(5)
                    self.wake.clear()
                    continue
                self.step(e["id"])
            except Exception:
                log.exception("runner")
                time.sleep(2)

    def step(self, eid: str) -> None:
        """One line from the queue, start to end."""
        r = self.ep(eid)["run"]
        if not r["todo"]:
            r |= {"state": "done", "line": None, "gid": None, "finished": now()}
            return self.save_ep(eid, run=r)
        lid, t0 = r["todo"][0], time.time()
        r["line"] = lid
        self.save_ep(eid, run=r)
        self.put(lid, status="running")
        try:
            ok = self.speak(eid, lid)
        except Exception as ex:
            log.warning("line %s: %s", lid, ex)
            self.put(lid, status="failed", error=str(ex)[:300])
            ok = True
        with self.lock:
            r = self.ep(eid)["run"]
            if not ok or r["state"] == "cancelled":
                return
            x = self.line(lid)
            if x["status"] == "running":
                self.put(lid, status="none")
                x = self.judge(lid)
            r["todo"] = [i for i in r["todo"] if i != lid]
            r["done"] += 1
            r["spent"] = round(r["spent"] + time.time() - t0, 1)
            for k in ("failed", "review"):
                r[k] += x["status"] == k
            r |= {"line": None, "gid": None}
            if not r["todo"] and r["state"] == "running":
                r |= {"state": "done", "finished": now()}
            self.save_ep(eid, run=r)

    def _wait(self, eid: str, gid: str) -> dict | None:
        while True:
            g = self.db.q("SELECT status, error, output_path FROM generations WHERE id=?", (gid,))
            if not g:
                return {"status": "failed", "error": "Үүсгэлт устсан байна"}
            if g[0]["status"] in ("done", "failed", "cancelled"):
                return g[0]
            if self.ep(eid)["run"]["state"] == "cancelled":
                return None
            time.sleep(.1)

    def speak(self, eid: str, lid: str) -> bool:
        """Reads a line, fits it, and once more a little faster when it does not fit. False when the user cancelled."""
        e, x = self.ep(eid), self.line(lid)
        c, s, r = self.char(x["char_id"]), e["settings"], e["run"]
        v = self.voice(c["voice_id"])
        if not v:
            raise RuntimeError(f"{c['name']}: хоолой сонгоогүй эсвэл сангаас устсан. Өөр хоолойгоор солиогүй")
        p, speed, tried = self.plan(x, c, s), None, []
        speed = p["speed"]
        for k in range(1 + max(0, min(2, int(s["refit"])))):
            gid = r.get("gid") if not k else None
            g = self.db.q("SELECT status FROM generations WHERE id=?", (gid,)) if gid else []
            if g and g[0]["status"] in ("paused", "queued", "running", "cancelled"):  # the studio was closed in the middle of this line: it goes on, finished sentences stay
                if g[0]["status"] in ("paused", "cancelled"):
                    self.jobs.enqueue(gid)
            elif not (g and g[0]["status"] == "done"):
                gid = self.jobs.create(text=p["text"], voice=v, seed=random.randint(0, 2**31 - 1), name=f"{c['name']}: {x['text'][:50]}",
                                       settings={"hidden": True, "cinema": eid, "line": lid, "speed": speed, "num_step": int(s["num_step"]), "quality": s["quality"], "retakes": int(s["retakes"]), "sentence_pause_ms": 260, "paragraph_pause_ms": 400})
                with self.lock:
                    r = self.ep(eid)["run"]
                    if r["state"] == "cancelled":
                        self.jobs.request_cancel(gid)
                        return False
                    r["gid"] = gid
                    self.save_ep(eid, run=r)
            g = self._wait(eid, gid)
            if g is None or g["status"] == "cancelled":
                return False
            if g["status"] == "failed":
                raise RuntimeError(g["error"] or "Үүсгэж чадсангүй")
            took = json.loads(self.db.q("SELECT settings FROM generations WHERE id=?", (gid,))[0]["settings"])["speed"]
            ck = self.db.q("SELECT k.flags FROM chunks c JOIN chunk_checks k ON k.gen_id=c.generation_id AND k.idx=c.idx AND k.audio_path=c.audio_path WHERE c.generation_id=?", (gid,))
            x = self.line(lid)
            take = {"kind": "tts", "gid": gid, "path": g["output_path"], "voice_id": v["id"], "speed": took, "text": x["text"], "said": self.db.q("SELECT normalized_text t FROM generations WHERE id=?", (gid,))[0]["t"], "gain": p["tone"]["gain"], "tag": p["tone"]["tag"], "key": self.key(x, c), "at": now(),
                    "flags": sorted({f for q in ck for f in json.loads(q["flags"] or "[]")}), "heard": bool(ck)}
            takes = x["takes"] + [take]
            self.put(lid, takes=takes, cur=len(takes) - 1, approved=0)
            _, info = self.clip(self.line(lid), c, s)
            tried.append((info["over_ms"] > 0, sum(f in defects.SERIOUS for f in take["flags"]), info["over_ms"], info["tempo"], len(takes) - 1))
            self._pace(v["id"], x["text"], info["natural_ms"], took)
            if not info["over_ms"] or took >= SPEED[1] - .01:
                break
            speed = round(min(SPEED[1], took * (info["natural_ms"] / max(300, info["slot_ms"] + s["slack_ms"])) * 1.02), 3)
        if len(tried) > 1:
            self.put(lid, cur=min(tried)[-1])
        return True

    def _pace(self, vid: str, text: str, ms: int, speed: float) -> None:
        self.db.x("CREATE TABLE IF NOT EXISTS cinema_pace (voice_id TEXT, l INTEGER, ms INTEGER, speed REAL, at REAL)")
        if letters(text) >= 12:
            self.db.x("INSERT INTO cinema_pace VALUES (?,?,?,?,?)", (vid, letters(text), ms, speed, now()))

    def import_audio(self, lid: str, path: str, name: str) -> None:
        """A recording the user has the rights to: a song, a breath, a sound."""
        x = self.line(lid)
        takes = x["takes"] + [{"kind": "import", "path": path, "name": name[:120], "text": x["text"], "at": now(), "flags": []}]
        self.put(lid, takes=takes, status="none")
        self.change(x["ep_id"], "Аудио оруулсан", {lid: {"cur": len(takes) - 1}})

    # ------------------------------------------------------------ control before speaking
    def check(self, eid: str) -> dict:
        """Everything worth knowing before an hour of work, line by line. `stop` keeps a line from being spoken, `warn` does not."""
        e = self.ep(eid)
        C, s, L, out = {c["id"]: c for c in self.chars(e["series_id"])}, e["settings"], self.lines(eid), {}
        flow = [x for x in L if not x["dup_of"] and x["start_ms"] is not None and x["end_ms"] is not None]
        lap = {}
        for i, x in enumerate(flow):
            for y in flow[i + 1: i + 12]:
                if y["start_ms"] >= x["end_ms"]:
                    break
                lap.setdefault(y["id"], x)
        for x in L:
            c, w = C.get(x["char_id"]), []
            add = lambda k, t, lv="warn": w.append({"id": k, "text": t, "level": lv})
            why = self.silent(x)
            if why == "dup":
                out[x["id"]] = {"issues": [{"id": "dup", "text": "Давхардсан мөр, нэг л удаа уншина", "level": "info"}], "cps": None, "est_ms": None}
                continue
            a, b = x["start_ms"], x["end_ms"]
            if a is None:
                add("no_time", "Эхлэх цаг алга", "stop")
            elif a < 0:
                add("bad_time", "Цаг сөрөг байна", "stop")
            if b is None:
                add("no_end", "Төгсгөлийн цаг алга", "warn" if a is not None else "stop")
            elif a is not None and b <= a:
                add("negative", "Төгсгөл нь эхлэлээс өмнө байна", "stop")
            if x["auto_time"]:
                add("auto_time", "Скриптэд цаг байгаагүй, дарааллаар нь байрлууллаа")
            if x["uncertain"]:
                add("unknown", "Хэн ярьж байгаа нь тодорхойгүй" if not c or name_key(c["name"]) == UNKNOWN else f"{c['name']} мөн эсэх нь эргэлзээтэй гэж тэмдэглэсэн")
            if why == "song":
                add("song", "Дуулах хэсэг. Бэлэн аудио оруулна, загвар дуулж чадахгүй")
            elif why == "sound":
                add("sound", f"Үг биш авиа ({', '.join(x['cues']) or 'тэмдэглэгээ'}). Аудио оруулж болно")
            elif why == "empty":
                add("empty", "Ярианы үг алга", "stop")
            v, p = self.voice(c["voice_id"]) if c else None, None
            if not why:
                if not v:
                    add("no_voice", "Хоолой сонгоогүй" if not (c and c["voice_id"]) else "Сонгосон хоолой сангаас олдсонгүй", "stop")
                elif s["cast"] == "manual" and not c["approved"]:
                    add("not_approved", f"{c['name']}: хоолойг та баталгаажуулаагүй", "stop")
                if not x["tags"].get("emotions") and not any(x["tags"].get(k) for k in ("monologue", "whisper", "offscreen")):
                    add("no_emotion", "Өнгө аяс заагаагүй, энгийнээр уншина", "info")
                if x["tags"].get("other"):
                    add("tag", f"Ойлгоогүй тэмдэглэгээ: {', '.join(x['tags']['other'])}")
                if v:
                    p = self.plan(x, c, s)
                    for t in p["tone"]["states"]:
                        if t["state"] in ("approx", "unsupported"):
                            add("emotion_" + t["state"], f"{t['name']}: {t['mn'].lower()}", "info" if t["state"] == "approx" else "warn")
                if re.search(r"[A-Za-z]{2,}", x["text"]):
                    add("latin", "Латин үсэгтэй үг бий, дуудлагыг нь сонсож шалгана уу")
                elif re.search(r"\d", x["text"]):
                    add("digits", "Тоо бий, уншлагыг нь шалгана уу", "info")
            dur = b - a if a is not None and b is not None and b > a else None
            cps = round(letters(x["text"]) * 1000 / dur, 1) if dur and not why else None
            if dur and not why:
                if dur < SHORT_MS:
                    add("short", f"Маш богино зай, {dur / 1000:.1f} с")
                if cps > MAX_CPS or p and p["est_ms"] and p["est_ms"] / SPEED[1] * p["base"] / s["max_tempo"] > dur + s["slack_ms"]:
                    add("fast", f"{cps} үсэг/с. Хэвийн хурдаар {p['est_ms'] / 1000:.1f} с болно, багтахгүй байж магадгүй" if p and p["est_ms"] else f"{cps} үсэг/с, хэт хурдан")
            if x["id"] in lap:
                o = lap[x["id"]]
                add("overlap", f"{C[o['char_id']]['name']}-ийн яриатай {(o['end_ms'] - a) / 1000:.1f} с давхцана")
            out[x["id"]] = {"issues": w, "cps": cps, "est_ms": p and p["est_ms"], "speed": p and p["speed"], "tone": p and p["tone"]}
        n: dict = {}
        for r in out.values():
            for i in r["issues"]:
                n.setdefault(i["id"], {"n": 0, "level": i["level"]})["n"] += 1
        return {"lines": out, "count": n, "stops": sum(any(i["level"] == "stop" for i in r["issues"]) for r in out.values())}

    def shorter(self, lid: str) -> dict | None:
        """A shorter wording to consider, only by leaving out words that carry no meaning. Never applied by itself."""
        x = self.line(lid)
        t, gone = x["text"], []
        for w in ("ёстой", "үнэхээр", "ер нь", "яг", "бол", "л дээ", "шүү дээ", "юм аа", "даа", "дээ", "нэг л", "маш их", "тэгээд", "одоо", "за тэгээд", "мэдээж", "чинь", "ч гэсэн"):
            n = re.sub(rf"(?<!\w){w}(?!\w)[ ,]*", "", t, flags=re.I)
            if n != t and letters(n) >= letters(t) * .6 and re.search(r"\w", n):
                t = n
                gone.append(w)
        t = re.sub(r"\s+([,.!?…])", r"\1", re.sub(r"[ \t]+", " ", t)).strip(" ,")
        t = t[:1].upper() + t[1:]
        return {"text": t, "without": gone, "saves": letters(x["text"]) - letters(t)} if gone else None
