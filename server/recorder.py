"""The voice recorder's records: profiles, the recording plan, every take, and what may be used for training.

Rules that protect the recordings
 - a take is written once under its own name and never replaced; a new reading is a new take
 - the sound reaches the disk first (written, flushed, renamed), then its row; whatever a crash leaves behind is found by `health`
 - a take belongs to the words that were read; changing a sentence makes a new sentence
 - only a chosen and approved take counts
Nothing here deletes sound."""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import statistics
import threading
import time
import wave
from pathlib import Path

from . import sentences as S
from .db import DB, dumps, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS rec_profiles (id TEXT PRIMARY KEY, name TEXT NOT NULL, consent_at REAL, plan TEXT NOT NULL, session_at REAL, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS rec_items (profile_id TEXT, sid TEXT, pos INTEGER, text TEXT NOT NULL, kind TEXT, source TEXT, skipped INTEGER DEFAULT 0, retired INTEGER DEFAULT 0, PRIMARY KEY (profile_id, sid));
CREATE TABLE IF NOT EXISTS rec_takes (id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, sid TEXT NOT NULL, text TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT, bytes INTEGER,
  ok INTEGER, notes TEXT, metrics TEXT, duration_s REAL, approved_at REAL, approved_by TEXT, selected INTEGER DEFAULT 0, read_error REAL, heard TEXT, broken TEXT, created REAL);
CREATE INDEX IF NOT EXISTS ix_takes ON rec_takes(profile_id, sid);
CREATE TABLE IF NOT EXISTS rec_plan_log (profile_id TEXT, version INTEGER, plan TEXT, sids_sha TEXT, at REAL, PRIMARY KEY (profile_id, version));
"""
PRESETS, SESSIONS = [30, 50, 100, 150, 200, 300], [5, 10, 15, 20, 30]
PLAN = {"total": 30, "session": 10, "daily": 0, "mix": "balanced", "auto_next": True, "auto_approve": True, "countdown": 0, "version": 1,
        "check": True, "offer": True, "hold_bad": True, "retry_end": True, "retry_mode": "end", "retry_limit": 3}
RETRY_MODES, RETRY_LIMITS = ("now", "end", "manual"), (0, 1, 2, 3)  # limit 0: as often as the user wants
MAX_TOTAL = 5000
TRAIN_MIN, TRAIN_MAX = 1.0, 12.0  # scripts/train_lora.py leaves other clips out
MIN_CLIPS, MIN_VAL, MIN_SECONDS = 30, 3, 60.0
READ_CPS = 13.5
MIN_SNR = 8.0  # dB between speech and background: below it the voice cannot be told from the noise


class PlanError(ValueError):
    pass


def whole(v, name: str, low: int, high: int) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise PlanError(f"{name}: бүхэл тоо оруулна уу")
    try:
        f = float(str(v).strip())
    except ValueError:
        raise PlanError(f"{name}: бүхэл тоо оруулна уу")
    if not math.isfinite(f) or f != int(f):
        raise PlanError(f"{name}: бүхэл тоо оруулна уу")
    if not low <= f <= high:
        raise PlanError(f"{name}: {low}–{high} хооронд байна")
    return int(f)


def is_val(sid: str) -> bool:
    """Decided by the sentence alone, so a clip once held out stays held out when the collection grows."""
    return int(hashlib.sha1(sid.encode()).hexdigest()[:8], 16) % 12 == 0


def split(sids: list[str]) -> dict[str, str]:
    val = {s for s in sids if is_val(s)}
    if len(sids) > MIN_VAL:
        for s in sorted(sids, key=lambda s: hashlib.sha1(s.encode()).hexdigest()):
            if len(val) >= MIN_VAL:
                break
            val.add(s)
    return {s: "val" if s in val else "train" for s in sids}


def sessions(total: int, per: int) -> list[int]:
    return [per] * (total // per) + ([total % per] if total % per else [])


def file_sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def write_durable(p: Path, raw: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".part")
    with tmp.open("wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def wav_ok(raw: bytes) -> bool:
    try:
        with wave.open(io.BytesIO(raw)) as w:
            n = w.getnframes()
            return w.getnchannels() == 1 and w.getsampwidth() == 2 and 16000 <= w.getframerate() <= 96000 and n > 0 and len(w.readframes(n)) == n * 2
    except Exception:
        return False


def fit(t: dict) -> bool:
    """Good enough for training by today's measurements; a take judged by an older version is measured again once (remeasure)."""
    return bool(t["metrics"].get("now", {}).get("ok", t["ok"]))


def problems(t: dict) -> list[str]:
    return t["metrics"].get("now", {}).get("notes", t["notes"])


class Recorder:
    def __init__(self, db: DB, data: Path):
        self.db, self.root, self.saving = db, data / "training", threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)
        with db.tx() as c:
            for x in filter(str.strip, SCHEMA.split(";")):
                c.execute(x)
        if not self.profile("default", False):
            self._add("default", "Миний хоолой")
        self.migrate_v22()
        self.missing_files()

    # ---------------------------------------------------------------- profiles
    def _add(self, pid: str, name: str) -> None:
        t = now()
        with self.db.tx() as c:
            c.execute("INSERT INTO rec_profiles (id,name,plan,created,updated) VALUES (?,?,?,?,?)", (pid, name, dumps(PLAN), t, t))
            for i, x in enumerate(S.ordered(S.bank())):
                c.execute("INSERT INTO rec_items (profile_id,sid,pos,text,kind,source) VALUES (?,?,?,?,?,'bank')", (pid, x["sid"], i, x["text"], x["kind"]))
        self._log(pid)

    def create(self, name: str) -> dict:
        name = S.clean(name)[:80]
        if not name:
            raise PlanError("Нэрээ бичнэ үү")
        if any(p["name"].lower() == name.lower() for p in self.profiles()):
            raise PlanError("Ийм нэртэй профайл байна")
        pid = "p" + hashlib.sha1(f"{name}{time.time_ns()}".encode()).hexdigest()[:10]
        self._add(pid, name)
        return self.profile(pid)

    def profiles(self) -> list[dict]:
        n = {r["profile_id"]: r["n"] for r in self.db.q("SELECT profile_id, COUNT(*) n FROM rec_takes WHERE selected=1 AND approved_at IS NOT NULL AND broken IS NULL GROUP BY profile_id")}
        return [self._out(p) | {"approved": n.get(p["id"], 0)} for p in self.db.q("SELECT * FROM rec_profiles ORDER BY created")]

    @staticmethod
    def _out(p: dict) -> dict:
        return p | {"plan": PLAN | json.loads(p["plan"]), "consent": p["consent_at"] is not None}

    def profile(self, pid: str, must: bool = True) -> dict | None:
        r = self.db.q("SELECT * FROM rec_profiles WHERE id=?", (pid,))
        if not r and must:
            raise KeyError(pid)
        return self._out(r[0]) if r else None

    def consent(self, pid: str) -> None:
        self.profile(pid)
        self.db.x("UPDATE rec_profiles SET consent_at=COALESCE(consent_at,?) WHERE id=?", (now(), pid))

    def dir(self, pid: str) -> Path:
        return self.root / pid

    # ---------------------------------------------------------------- reading the records
    def items(self, pid: str, retired: bool = False) -> list[dict]:
        return self.db.q(f"SELECT * FROM rec_items WHERE profile_id=? {'' if retired else 'AND retired=0'} ORDER BY pos, sid", (pid,))

    def takes(self, pid: str, sid: str | None = None) -> list[dict]:
        r = self.db.q("SELECT * FROM rec_takes WHERE profile_id=?" + (" AND sid=?" if sid else "") + " ORDER BY created", (pid, sid) if sid else (pid,))
        return [t | {"notes": json.loads(t["notes"] or "[]"), "metrics": json.loads(t["metrics"] or "{}"), "ok": bool(t["ok"]), "selected": bool(t["selected"])} for t in r]

    def approved(self, pid: str) -> dict[str, dict]:
        """sid -> the take that counts, in the plan's order; sentences taken out of the list keep their recordings and still count."""
        t = {t["sid"]: t for t in self.takes(pid) if t["selected"] and t["approved_at"] and not t["broken"]}
        return {x["sid"]: t[x["sid"]] for x in self.items(pid, True) if x["sid"] in t}

    def window(self, pid: str) -> dict:
        """What the plan asks for now: everything approved, and as many more as the goal needs. Skipped sentences give way to others and come back only when nothing else is left."""
        p, ok, items = self.profile(pid), self.approved(pid), self.items(pid)
        rest = [x for x in items if x["sid"] not in ok]
        if p["plan"]["mix"] == "custom":
            rest = [x for x in rest if x["source"] == "user"]
        need = max(0, p["plan"]["total"] - len(ok))
        queue = [x for x in rest if not x["skipped"]][:need]
        queue += [x for x in rest if x["skipped"]][: need - len(queue)]
        return {"need": need, "queue": queue, "missing": need - len(queue), "available": len(ok) + len(rest)}

    # ---------------------------------------------------------------- plan
    def available(self, pid: str, mix: str) -> int:
        ok = self.approved(pid)
        return len(ok) + sum(x["sid"] not in ok and (mix != "custom" or x["source"] == "user") for x in self.items(pid))

    def validate(self, pid: str, change: dict) -> dict:
        p = dict(self.profile(pid)["plan"])
        new = {k: v for k, v in change.items() if v is not None and k in PLAN and k != "version"}
        if "total" in new:
            new["total"] = whole(new["total"], "Нийт өгүүлбэр", 1, MAX_TOTAL)
        if "session" in new:
            new["session"] = whole(new["session"], "Нэг суултаар", 1, 500)
        if "daily" in new:
            new["daily"] = whole(new["daily"], "Өдрийн зорилт", 0, 2000)
        if new.get("mix", "balanced") not in S.MIXES:
            raise PlanError("Ийм сонголт алга")
        if new.get("countdown", 0) not in (0, 3, 5):
            raise PlanError("Тоолол 0, 3, 5 секунд байна")
        if new.get("retry_mode", "end") not in RETRY_MODES or new.get("retry_limit", 0) not in RETRY_LIMITS:
            raise PlanError("Дахин унших тохиргоо буруу байна")
        if "retry_mode" in new:  # the mode and "read failed ones at the end" say one thing in two places
            new["retry_end"] = {"end": True, "manual": False}.get(new["retry_mode"], new.get("retry_end", p["retry_end"]))
        elif "retry_end" in new and p["retry_mode"] != "now":
            new["retry_mode"] = "end" if new["retry_end"] else "manual"
        p |= new
        have = self.available(pid, p["mix"])
        return p | {"available": have, "missing": max(0, p["total"] - have)}

    def preview(self, pid: str, change: dict) -> dict:
        p, ok = self.validate(pid, change), self.approved(pid)
        left = max(0, p["total"] - len(ok))
        s = sessions(p["total"], p["session"])
        return p | {"approved": len(ok), "remaining": left, "sessions": len(s), "last_session": s[-1], "sessions_left": math.ceil(left / p["session"]), "days": math.ceil(left / p["daily"]) if p["daily"] else None,
                    "keeps_extra": max(0, len(ok) - p["total"]), "heldout": len(S.heldout())}

    def set_plan(self, pid: str, change: dict) -> dict:
        old, p = self.profile(pid)["plan"], self.validate(pid, change)
        have, missing = p.pop("available"), p.pop("missing")
        if missing:
            raise PlanError(f"Давхардаагүй {have} өгүүлбэр байна, {missing} дутуу. Өгүүлбэр импортлох эсвэл зорилтоо {have} болгоно уу")
        p["version"] = old["version"] + (any(p[k] != old[k] for k in ("total", "mix")))
        self.db.update("rec_profiles", {"id": pid}, {"plan": dumps(p), "updated": now()})
        if p["mix"] != old["mix"]:
            self.reorder(pid)
        if p["version"] != old["version"]:
            self._log(pid)
        return self.profile(pid)["plan"]

    def _log(self, pid: str) -> None:
        p = self.profile(pid)["plan"]
        sids = ",".join(x["sid"] for x in self.items(pid))
        self.db.x("INSERT OR REPLACE INTO rec_plan_log VALUES (?,?,?,?,?)", (pid, p["version"], dumps(p), hashlib.sha256(sids.encode()).hexdigest(), now()))

    def _bump(self, pid: str) -> None:
        p = self.profile(pid)["plan"]
        self.db.update("rec_profiles", {"id": pid}, {"plan": dumps(p | {"version": p["version"] + 1}), "updated": now()})
        self._log(pid)

    def reorder(self, pid: str) -> None:
        """Only sentences without a recording move."""
        items, seen = self.items(pid), {t["sid"] for t in self.takes(pid)}
        done, rest = [x for x in items if x["sid"] in seen], [x for x in items if x["sid"] not in seen]
        mine = [x for x in rest if x["source"] == "user"]
        new = done + mine + S.ordered([x for x in rest if x["source"] != "user"], self.profile(pid)["plan"]["mix"], done)
        with self.db.tx() as c:
            c.executemany("UPDATE rec_items SET pos=? WHERE profile_id=? AND sid=?", [(i, pid, x["sid"]) for i, x in enumerate(new)])

    # ---------------------------------------------------------------- sentences
    def keys(self, pid: str) -> dict[str, str]:
        return {S.key(x["text"]): x["sid"] for x in self.items(pid)}

    def import_check(self, pid: str, lines: list[tuple[int, str]]) -> list[dict]:
        return [r | {"status_mn": S.STATUS_MN[r["status"]]} for r in S.check(lines, self.keys(pid))]

    def add(self, pid: str, texts: list[str], at_sid: str | None = None) -> dict:
        """Everything is checked again here: the preview only advises."""
        res = self.import_check(pid, list(enumerate(texts, 1)))
        good = [r for r in res if r["ok"]]
        items = self.items(pid)
        pos = next((x["pos"] for x in items if x["sid"] == at_sid), max((x["pos"] for x in items), default=0) + 1)
        with self.db.tx() as c:
            for k, r in enumerate(good):
                c.execute("INSERT INTO rec_items (profile_id,sid,pos,text,kind,source) VALUES (?,?,?,?,'custom','user') ON CONFLICT(profile_id,sid) DO UPDATE SET retired=0, pos=excluded.pos",
                          (pid, S.custom_id(r["text"]), pos if at_sid else pos + k, r["text"]))
        if good and not at_sid:
            self.reorder(pid)
        if good:
            self._bump(pid)
        return {"added": len(good), "rejected": [r for r in res if not r["ok"] and r["status"] != "empty"]}

    def edit(self, pid: str, sid: str, text: str) -> dict:
        """New words are a new sentence with no recording. The old one leaves the list; its takes stay under the words that were read."""
        x = next((x for x in self.items(pid) if x["sid"] == sid), None)
        if not x:
            raise KeyError(sid)
        text = S.clean(text)
        if text == x["text"]:
            return {"sid": sid, "changed": False}
        keep = self.keys(pid)
        keep.pop(S.key(x["text"]), None)
        r = S.check([(1, text)], keep)[0]
        if not r["ok"]:
            raise PlanError(S.STATUS_MN[r["status"]])
        self.db.x("UPDATE rec_items SET retired=1 WHERE profile_id=? AND sid=?", (pid, sid))
        new = S.custom_id(r["text"])
        self.db.x("INSERT INTO rec_items (profile_id,sid,pos,text,kind,source) VALUES (?,?,?,?,?,'user') ON CONFLICT(profile_id,sid) DO UPDATE SET retired=0, pos=excluded.pos", (pid, new, x["pos"], r["text"], x["kind"]))
        self._bump(pid)
        return {"sid": new, "changed": True, "kept_takes": len(self.takes(pid, sid))}

    def remove(self, pid: str, sid: str) -> None:
        if not self.db.x("UPDATE rec_items SET retired=1 WHERE profile_id=? AND sid=?", (pid, sid)):
            raise KeyError(sid)
        self._bump(pid)

    def skip(self, pid: str, sid: str, on: bool = True) -> None:
        if not self.db.x("UPDATE rec_items SET skipped=? WHERE profile_id=? AND sid=?", (int(on), pid, sid)):
            raise KeyError(sid)

    # ---------------------------------------------------------------- takes
    def save(self, pid: str, sid: str, raw: bytes, text: str, take_id: str, judge, inspect, same) -> dict:
        """take_id comes from the browser: sending one recording twice (double click, lost answer) gives one take."""
        with self.saving:
            return self._save(pid, sid, raw, text, take_id, judge, inspect, same)

    def _save(self, pid, sid, raw, text, take_id, judge, inspect, same) -> dict:
        old = self.db.q("SELECT * FROM rec_takes WHERE id=?", (take_id,))
        if old:
            if old[0]["profile_id"] != pid or old[0]["sid"] != sid:
                raise PlanError("Энэ бичлэгийн дугаар ашиглагдсан байна")
            return next(t for t in self.takes(pid, sid) if t["id"] == take_id) | {"repeated": True}
        x = next((x for x in self.items(pid) if x["sid"] == sid), None)
        if not x:
            raise KeyError(sid)
        if text and S.clean(text) != x["text"]:
            raise PlanError("Өгүүлбэр энэ хооронд өөрчлөгдсөн. Хуудсаа шинэчлээд дахин уншина уу")
        rel = f"{pid}/takes/{sid}/{take_id}.wav"
        p = self.root / rel
        write_durable(p, raw)
        return self._register(pid, sid, x["text"], take_id, rel, judge, inspect, same)

    def _register(self, pid, sid, text, take_id, rel, judge, inspect, same, created: float | None = None, approve: bool | None = None) -> dict:
        p = self.root / rel
        rep = inspect(p)
        ok, notes = judge(rep, text)
        pos = {x["sid"]: i + 1 for i, x in enumerate(self.items(pid))}
        dup, sha = False, file_sha(p)
        for t in self.takes(pid):
            if t["sid"] == sid and t["sha256"] == sha:
                dup, ok, notes = True, False, ["Өмнөх уншлагатай яг ижил файл байна", *notes]
                break
            if t["sid"] != sid and not t["broken"] and t["metrics"].get("fp") and same(t["metrics"]["fp"], rep["fingerprint"]):
                dup, ok, notes = True, False, [f"{pos.get(t['sid'], '?')}-р өгүүлбэрийн бичлэгтэй яг ижил байна", *notes]
                break
        m = {"snr_db": rep["snr_estimate_db"], "peak": rep["peak"], "sample_rate": rep["sample_rate"], "speech_s": rep["speech_s"], "clipped": rep["clipped_ratio"], "hum": rep.get("hum", 0), "dup": dup, "fp": rep["fingerprint"]}
        t = created or now()
        auto = (ok and not notes and self.profile(pid)["plan"]["auto_approve"]) if approve is None else approve and ok
        with self.db.tx() as c:
            c.execute("INSERT INTO rec_takes (id,profile_id,sid,text,path,sha256,bytes,ok,notes,metrics,duration_s,created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (take_id, pid, sid, text, rel, sha, p.stat().st_size, int(ok), dumps(notes), dumps(m), rep["duration_s"], t))
            c.execute("UPDATE rec_items SET skipped=0 WHERE profile_id=? AND sid=?", (pid, sid))
            if auto:
                self._select(c, pid, sid, take_id, "auto" if approve is None else "v2.2", t)
        return next(x for x in self.takes(pid, sid) if x["id"] == take_id)

    @staticmethod
    def _select(c, pid, sid, take_id, by, t) -> None:
        c.execute("UPDATE rec_takes SET selected=0, approved_by=CASE WHEN approved_by='asr' THEN 'cancelled' ELSE approved_by END WHERE profile_id=? AND sid=?", (pid, sid))  # a doubt is settled by choosing
        c.execute("UPDATE rec_takes SET selected=1, approved_at=COALESCE(approved_at,?), approved_by=? WHERE id=?", (t, by, take_id))

    def take(self, take_id: str) -> dict:
        r = self.db.q("SELECT * FROM rec_takes WHERE id=?", (take_id,))
        if not r:
            raise KeyError(take_id)
        return r[0]

    def decide(self, take_id: str, good: bool) -> dict:
        t = self.take(take_id)
        if good and t["broken"]:
            raise PlanError("Файл нь эвдэрсэн тул батлах боломжгүй")
        full = next(x for x in self.takes(t["profile_id"], t["sid"]) if x["id"] == take_id)
        if good and not fit(full) and self.profile(t["profile_id"])["plan"]["hold_bad"]:
            raise PlanError("Энэ бичлэг сургалтад тохирохгүй: " + ". ".join(problems(full)))
        with self.db.tx() as c:
            if good:
                self._select(c, t["profile_id"], t["sid"], take_id, "user", now())
            else:
                c.execute("UPDATE rec_takes SET selected=0, approved_at=NULL, approved_by='rejected' WHERE id=?", (take_id,))
        return next(x for x in self.takes(t["profile_id"], t["sid"]) if x["id"] == take_id)

    @staticmethod
    def _back(c, t: dict, to: str | None = None) -> None:
        """The reading that counted before `t` counts again, if there is one."""
        c.execute("UPDATE rec_takes SET selected=1 WHERE id=(SELECT id FROM rec_takes WHERE profile_id=? AND sid=? AND id!=? AND approved_at IS NOT NULL AND broken IS NULL AND (? IS NULL OR id=?) ORDER BY created DESC LIMIT 1)",
                  (t["profile_id"], t["sid"], t["id"], to, to))

    def withdraw(self, take_id: str, back: str | None = None) -> dict:
        """The user cancelled a retake: its sound stays in the history, and what counted before it counts again."""
        t = self.take(take_id)
        if back and not self.db.q("SELECT 1 FROM rec_takes WHERE id=? AND id!=? AND profile_id=? AND sid=? AND approved_at IS NOT NULL AND broken IS NULL", (back, take_id, t["profile_id"], t["sid"])):
            raise PlanError("Буцаах бичлэг энэ өгүүлбэрийнх биш")
        with self.db.tx() as c:
            c.execute("UPDATE rec_takes SET selected=0, approved_at=NULL, approved_by='cancelled' WHERE id=?", (take_id,))
            if back:
                c.execute("UPDATE rec_takes SET selected=0 WHERE profile_id=? AND sid=?", (t["profile_id"], t["sid"]))
                self._back(c, t, back)
        return next(x for x in self.takes(t["profile_id"], t["sid"]) if x["id"] == take_id)

    def remeasure(self, judge, inspect) -> int:
        """Takes from before V2.3.1 are measured once with today's checks. The user's decision and the file stay as they are; the result only says whether the take is fit for training."""
        n = 0
        for r in self.db.q("SELECT id, text, path, metrics FROM rec_takes WHERE broken IS NULL"):
            m = json.loads(r["metrics"] or "{}")
            if "hum" in m or "now" in m:
                continue
            try:
                rep = inspect(self.root / r["path"])
            except Exception:
                continue  # an unreadable file is the health check's business
            ok, notes = judge(rep, r["text"])
            m["now"] = {"ok": ok, "notes": notes, "snr_db": rep["snr_estimate_db"], "peak": rep["peak"], "speech_s": rep["speech_s"], "clipped": rep["clipped_ratio"], "hum": rep.get("hum", 0)}
            n += self.db.x("UPDATE rec_takes SET metrics=? WHERE id=?", (dumps(m), r["id"]))
        return n

    def heard(self, take_id: str, error: float, text: str, limit: float, missing: list[str] | None = None) -> bool:
        """Recognition only asks a question. A clear mismatch or a missing word takes the approval back until the user has listened; an earlier approved reading counts meanwhile."""
        t = self.take(take_id)
        far = error > limit or bool(missing)
        ask = far and t["approved_by"] not in ("user", "rejected", "cancelled")
        m = json.loads(t["metrics"] or "{}") | {"missing": missing or []}
        with self.db.tx() as c:
            c.execute("UPDATE rec_takes SET read_error=?, heard=?, metrics=?" + (", approved_at=NULL, selected=0, approved_by='asr'" if ask else "") + " WHERE id=?", (round(error, 3), text, dumps(m), take_id))
            if ask and t["selected"]:
                self._back(c, t)
        return ask

    def path(self, take_id: str) -> Path:
        return self.root / self.take(take_id)["path"]

    # ---------------------------------------------------------------- progress
    def attention(self, pid: str) -> list[str]:
        """Sentences to read again or decide on: recorded without an approved take, approved with a take that fails the measurements,
        or with a newer reading that recognition doubts."""
        ok, takes = self.approved(pid), self.takes(pid)
        had, doubt = {t["sid"] for t in takes}, {t["sid"] for t in takes if t["approved_by"] == "asr"}
        return [x["sid"] for x in self.items(pid) if x["sid"] in had and not x["skipped"] and (x["sid"] not in ok or x["sid"] in doubt or not fit(ok[x["sid"]]))]

    def counts(self, pid: str) -> dict:
        """Every take is in exactly one of four groups, so they add up to `attempts`. Sentences are counted apart from takes."""
        n = {"used": 0, "older": 0, "rejected": 0, "pending": 0}
        for t in self.takes(pid):
            k = "used" if t["selected"] and t["approved_at"] and not t["broken"] else "rejected" if t["broken"] or not fit(t) or t["approved_by"] in ("rejected", "cancelled") else "older" if t["approved_at"] else "pending"
            n[k] += 1
        return {"attempts": sum(n.values()), "takes_used": n["used"], "takes_older": n["older"], "takes_rejected": n["rejected"], "takes_pending": n["pending"]}

    def status(self, pid: str) -> dict:
        p, plan = self.profile(pid), self.profile(pid)["plan"]
        ok, w, takes = self.approved(pid), self.window(pid), [t for t in self.takes(pid) if not t["broken"]]
        midnight = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
        hold = p["plan"]["hold_bad"]
        ready = [t for t in ok.values() if (fit(t) or not hold) and TRAIN_MIN <= t["duration_s"] <= TRAIN_MAX]
        today, sess = sum(t["approved_at"] >= midnight for t in ok.values()), sum(t["approved_at"] >= (p["session_at"] or midnight) for t in ok.values())
        return {"approved": len(ok), "extra": max(0, len(ok) - plan["total"]), "held": sum(not fit(t) for t in ok.values()) if hold else 0, **self.counts(pid), "total": plan["total"], "remaining": w["need"], "missing": w["missing"], "available": w["available"], "today": today, "daily": plan["daily"],
                "session_done": sess, "session": min(plan["session"], sess + w["need"]) or plan["session"], "sessions_left": math.ceil(w["need"] / plan["session"]), "sessions": len(sessions(plan["total"], plan["session"])),
                "retake": len(self.attention(pid)), "skipped": sum(x["skipped"] and x["sid"] not in ok for x in self.items(pid)), "minutes": round(sum(t["duration_s"] for t in takes) / 60, 2),
                "ready": len(ready), "ready_minutes": round(sum(t["duration_s"] for t in ready) / 60, 2), "next": w["queue"][0]["sid"] if w["queue"] else None, "time": self.pace(pid, w["queue"], takes)}

    def pace(self, pid: str, queue: list[dict], takes: list[dict]) -> dict:
        """Reading, recording and listening apart. Guessed from the length until five takes of this person exist."""
        chars = sum(len(x["text"]) for x in queue)
        fresh = [t for t in takes if t["approved_by"] != "v2.2"][-60:]
        gaps = [b["created"] - a["created"] for a, b in zip(fresh, fresh[1:]) if 0 < b["created"] - a["created"] < 120]
        cps = [len(t["text"]) / t["duration_s"] for t in fresh if t["duration_s"] > 0.7]
        real = len(gaps) >= 5 and len(cps) >= 5
        speed = statistics.median(cps) if real else READ_CPS
        read = chars / speed
        per = statistics.median(gaps) if real else None
        return {"read_s": round(read), "record_s": round(per * len(queue) if real else read + 5 * len(queue)), "listen_s": round(read + 2 * len(queue)), "measured": real, "samples": len(gaps)}

    def session_start(self, pid: str) -> None:
        self.profile(pid)
        self.db.x("UPDATE rec_profiles SET session_at=? WHERE id=?", (now(), pid))

    # ---------------------------------------------------------------- training
    def selection(self, pid: str, count: int | None = None, sids: list[str] | None = None) -> dict:
        """The clips of one training: the plan's order, so any size is balanced. Nothing is removed from the collection."""
        ok, hold = self.approved(pid), self.profile(pid)["plan"]["hold_bad"]
        good = {s: t for s, t in ok.items() if fit(t) or not hold}
        use = {s: t for s, t in good.items() if TRAIN_MIN <= t["duration_s"] <= TRAIN_MAX}
        want = [s for s in dict.fromkeys(sids) if s in use] if sids is not None else list(use)[: count or None]
        sp = split(want)
        rows = [{"sid": s, "take": use[s]["id"], "text": use[s]["text"], "duration": use[s]["duration_s"], "sha256": use[s]["sha256"], "path": use[s]["path"], "split": sp[s]} for s in want]
        sec, val = sum(r["duration"] for r in rows), sum(r["split"] == "val" for r in rows)
        why = []
        if len(rows) < MIN_CLIPS:
            why.append(f"Сургагчид дор хаяж {MIN_CLIPS} тэнцсэн бичлэг хэрэгтэй. Одоо {len(rows)}")
        if val < MIN_VAL:
            why.append(f"Шалгах бичлэг {val}, дор хаяж {MIN_VAL} хэрэгтэй")
        if sec < MIN_SECONDS:
            why.append(f"Нийт яриа {sec:.0f} секунд, дор хаяж {MIN_SECONDS:.0f} хэрэгтэй")
        return {"clips": rows, "seconds": round(sec, 1), "train": len(rows) - val, "val": val, "approved": len(ok), "unfit": len(good) - len(use), "held": len(ok) - len(good), "can_train": not why, "why": why, "profile": pid, "plan_version": self.profile(pid)["plan"]["version"]}

    # ---------------------------------------------------------------- after a crash
    def missing_files(self) -> int:
        n = 0
        for t in self.db.q("SELECT id, path, bytes, broken FROM rec_takes"):
            p = self.root / t["path"]
            why = "Файл алга" if not p.exists() else "Файлын хэмжээ өөрчлөгдсөн" if p.stat().st_size != t["bytes"] else None
            if why != t["broken"] and not (t["broken"] == "Агуулга өөрчлөгдсөн" and why is None):
                self.db.x("UPDATE rec_takes SET broken=? WHERE id=?", (why, t["id"]))
            n += why is not None
        return n

    def health(self, pid: str, deep: bool = False) -> dict:
        self.missing_files()
        if deep:
            for t in self.db.q("SELECT id, path, sha256 FROM rec_takes WHERE profile_id=? AND (broken IS NULL OR broken='Агуулга өөрчлөгдсөн')", (pid,)):
                self.db.x("UPDATE rec_takes SET broken=? WHERE id=?", (None if file_sha(self.root / t["path"]) == t["sha256"] else "Агуулга өөрчлөгдсөн", t["id"]))
        known = {t["path"] for t in self.db.q("SELECT path FROM rec_takes WHERE profile_id=?", (pid,))}
        base = self.dir(pid) / "takes"
        loose, cut = [], []
        for f in sorted(base.rglob("*")) if base.exists() else []:
            rel = f.relative_to(self.root).as_posix()
            if f.suffix == ".part":
                cut.append(rel)
            elif f.suffix == ".wav" and rel not in known:
                (loose if wav_ok(f.read_bytes()) else cut).append(rel)
        bad = [{"id": t["id"], "sid": t["sid"], "text": t["text"], "why": t["broken"]} for t in self.takes(pid) if t["broken"]]
        return {"recoverable": loose, "unfinished": cut, "broken": bad, "ok": not (loose or cut or bad)}

    def recover(self, pid: str, judge, inspect, same) -> int:
        """Whole recordings that reached the disk but not the list. They come back unapproved: the user listens first."""
        n, texts = 0, {x["sid"]: x["text"] for x in self.items(pid, True)}
        for rel in self.health(pid)["recoverable"]:
            sid, tid = Path(rel).parent.name, Path(rel).stem
            if sid in texts:
                self._register(pid, sid, texts[sid], tid, rel, judge, inspect, same, (self.root / rel).stat().st_mtime, False)
                n += 1
        return n

    # ---------------------------------------------------------------- V2.2 recordings
    def migrate_v22(self) -> int:
        """Copies recordings made before V2.3 (state.json + wavs) into takes. The old files stay as they are, so the old version still opens them.
        Runs at every start: something recorded with the old version afterwards is added too."""
        f = self.dir("default") / "state.json"
        if not f.exists():
            return 0
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            return 0
        if s.get("consent"):
            self.db.x("UPDATE rec_profiles SET consent_at=COALESCE(consent_at,?) WHERE id='default'", (s.get("consent_at") or now(),))
        texts, n = {x["idx"]: x for x in S.bank()}, 0
        for k, c in s.get("clips", {}).items():
            src, x = self.dir("default") / "wavs" / f"{int(k):04d}.wav", texts.get(int(k))
            tid = f"v22-{int(k):04d}-{int(c.get('at') or 0)}"
            if not x or not src.exists() or self.db.q("SELECT 1 FROM rec_takes WHERE id=?", (tid,)):
                continue
            rel = f"default/takes/{x['sid']}/{tid}.wav"
            write_durable(self.root / rel, src.read_bytes())
            p, t = self.root / rel, c.get("at") or now()
            m = {"snr_db": c.get("snr_db"), "peak": c.get("peak"), "sample_rate": c.get("sample_rate"), "speech_s": c.get("speech_s"), "fp": c.get("fp")}
            with self.db.tx() as con:
                con.execute("INSERT INTO rec_takes (id,profile_id,sid,text,path,sha256,bytes,ok,notes,metrics,duration_s,read_error,heard,created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (tid, "default", x["sid"], x["text"], rel, file_sha(p), p.stat().st_size, int(bool(c.get("ok"))), dumps(c.get("notes") or []), dumps(m), c.get("duration_s") or 0, c.get("read_error"), c.get("heard"), t))
                newer = con.execute("SELECT 1 FROM rec_takes WHERE profile_id='default' AND sid=? AND selected=1 AND created>?", (x["sid"], t)).fetchone()
                if c.get("ok") and not newer and (c.get("snr_db") is None or c["snr_db"] >= MIN_SNR):  # V2.2 accepted recordings with almost only noise: kept, but the user listens first
                    self._select(con, "default", x["sid"], tid, "v2.2", t)
            n += 1
        with self.db.tx() as con:
            con.executemany("UPDATE rec_items SET skipped=1 WHERE profile_id='default' AND sid=? AND NOT EXISTS (SELECT 1 FROM rec_takes t WHERE t.profile_id='default' AND t.sid=rec_items.sid)",
                            [(texts[i]["sid"],) for i in s.get("skipped", []) if i in texts] if n else [])
        return n
