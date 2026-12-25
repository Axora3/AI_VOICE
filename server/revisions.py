"""History of one narration: every reading of every part, what the recogniser said about it, and undo/redo.

Audio of a part is a file that never changes (its name is its cache key). A revision is therefore only a list: which file, which words,
which pause. Undo joins the earlier files again and gives the same sound, byte for byte."""
from __future__ import annotations

import json

from .db import dumps, now

TABLES = (
    """CREATE TABLE IF NOT EXISTS chunk_takes (gen_id TEXT, idx INTEGER, n INTEGER, audio_path TEXT, source TEXT, text TEXT, shown TEXT, synth_text TEXT, take INTEGER, created REAL, PRIMARY KEY (gen_id, idx, n))""",
    """CREATE TABLE IF NOT EXISTS chunk_checks (gen_id TEXT, idx INTEGER, audio_path TEXT, score REAL, wer REAL, heard TEXT, flags TEXT, asr TEXT, human TEXT, at REAL, PRIMARY KEY (gen_id, idx, audio_path))""",
    """CREATE TABLE IF NOT EXISTS gen_revisions (gen_id TEXT, n INTEGER, label TEXT, state TEXT, sha256 TEXT, at REAL, PRIMARY KEY (gen_id, n))""",
    """CREATE TABLE IF NOT EXISTS gen_heads (gen_id TEXT PRIMARY KEY, n INTEGER, pending TEXT)""",
    # Beside the tables of V2.3.1, never inside them: it writes chunk_takes and chunk_checks by position, and one more column would leave it unable to speak after a rollback
    """CREATE TABLE IF NOT EXISTS take_notes (gen_id TEXT, idx INTEGER, audio_path TEXT, seed INTEGER, sec REAL, why TEXT, numbers TEXT, PRIMARY KEY (gen_id, idx, audio_path))""",
)
KEEP = ("text", "shown", "synth_text", "pause_after_ms", "audio_path", "duration_s", "locked", "take", "voice_id", "speed", "instruct", "emotion", "status")


def setup(db) -> None:
    for t in TABLES:
        db.x(t)
    for table, cols in (("chunk_takes", ("seed", "sec", "why")), ("chunk_checks", ("numbers",))):  # only libraries that a test version of V2.4 has opened
        have = {r["name"] for r in db.q(f"PRAGMA table_info({table})")} & set(cols)
        if have:
            c = [x for x in cols if x in have]
            db.x(f"INSERT INTO take_notes (gen_id,idx,audio_path,{','.join(c)}) SELECT gen_id,idx,audio_path,{','.join(c)} FROM {table} WHERE true "
                 f"ON CONFLICT(gen_id,idx,audio_path) DO UPDATE SET {', '.join(f'{x}=excluded.{x}' for x in c)}")
            for x in c:
                db.x(f"ALTER TABLE {table} DROP COLUMN {x}")


def notes(db, gid: str, idx: int) -> dict[str, dict]:
    """Seed, seconds and reason of every reading. Empty for speech made before V2.4."""
    return {r["audio_path"]: r for r in db.q("SELECT * FROM take_notes WHERE gen_id=? AND idx=?", (gid, idx))}


def gap(c: dict) -> int:
    """Silence that was really put after a part, in ms. Parts joined since V2.4 have it measured; before that it was the pause itself."""
    return int(c["gap_ms"] if c.get("gap_ms") is not None else c.get("pause_after_ms") or 0)


def state(db, gid: str) -> list[dict]:
    return db.q(f"SELECT idx, {','.join(KEEP)} FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))


def head(db, gid: str) -> dict | None:
    r = db.q("SELECT * FROM gen_heads WHERE gen_id=?", (gid,))
    return r[0] if r else None


def begin(db, gid: str, label: str) -> None:
    """Called before a finished narration changes. The first time it stores what there was."""
    h = head(db, gid)
    if h is None:
        g = db.q("SELECT status, output_path FROM generations WHERE id=?", (gid,))
        st = state(db, gid)
        if not g or g[0]["status"] != "done" or not st or any(c["status"] != "done" for c in st):
            return
        db.x("INSERT OR REPLACE INTO gen_revisions VALUES (?,0,'Анхны хувилбар',?,NULL,?)", (gid, dumps(st), now()))
        db.x("INSERT OR REPLACE INTO gen_heads VALUES (?,0,?)", (gid, label))
    else:
        db.x("UPDATE gen_heads SET pending=? WHERE gen_id=?", (label, gid))


def commit(db, gid: str, sha: str) -> None:
    """Called when the audio is joined. Without a begun change only the checksum of the current revision is filled in."""
    h = head(db, gid)
    if not h:
        return
    if h["pending"] is None:
        db.x("UPDATE gen_revisions SET sha256=? WHERE gen_id=? AND n=?", (sha, gid, h["n"]))
        return
    with db.tx() as c:
        c.execute("DELETE FROM gen_revisions WHERE gen_id=? AND n>?", (gid, h["n"]))
        rows = [dict(r) for r in c.execute(f"SELECT idx, {','.join(KEEP)} FROM chunks WHERE generation_id=? ORDER BY idx", (gid,)).fetchall()]
        c.execute("INSERT INTO gen_revisions VALUES (?,?,?,?,?,?)", (gid, h["n"] + 1, h["pending"], dumps(rows), sha, now()))
        c.execute("UPDATE gen_heads SET n=n+1, pending=NULL WHERE gen_id=?", (gid,))


def move(db, gid: str, step: int) -> dict:
    """step -1: undo, +1: redo. An unfinished change is dropped first."""
    h = head(db, gid)
    n = None if not h else h["n"] if step < 0 and h["pending"] is not None else h["n"] + step
    r = db.q("SELECT * FROM gen_revisions WHERE gen_id=? AND n=?", (gid, n)) if n is not None else None
    if not r:
        raise LookupError("Буцаах засвар алга" if step < 0 else "Дахин хийх засвар алга")
    with db.tx() as c:
        for x in json.loads(r[0]["state"]):
            c.execute(f"UPDATE chunks SET {','.join(k + '=?' for k in KEEP)}, error=NULL WHERE generation_id=? AND idx=?", (*[x[k] for k in KEEP], gid, x["idx"]))
        c.execute("UPDATE gen_heads SET n=?, pending=NULL WHERE gen_id=?", (n, gid))
    return r[0]


def history(db, gid: str) -> dict:
    h = head(db, gid)
    rows = db.q("SELECT n, label, sha256, at FROM gen_revisions WHERE gen_id=? ORDER BY n", (gid,))
    return {"at": h["n"] if h else 0, "pending": h["pending"] if h else None, "items": rows, "undo": bool(h and (h["n"] > 0 or h["pending"] is not None)), "redo": bool(h and h["pending"] is None and rows and rows[-1]["n"] > h["n"])}


def take(db, gid: str, idx: int, rel: str, c: dict, source: str = "", seed: int | None = None, sec: float | None = None, why: str = "") -> None:
    if db.q("SELECT 1 FROM chunk_takes WHERE gen_id=? AND idx=? AND audio_path=?", (gid, idx, rel)):
        return
    n = db.q("SELECT COALESCE(MAX(n),0)+1 n FROM chunk_takes WHERE gen_id=? AND idx=?", (gid, idx))[0]["n"]
    db.x("INSERT INTO chunk_takes (gen_id,idx,n,audio_path,source,text,shown,synth_text,take,created) VALUES (?,?,?,?,?,?,?,?,?,?)",
         (gid, idx, n, rel, source or ("user" if c.get("take") else "first"), c["text"], c.get("shown"), c["synth_text"], c.get("take") or 0, now()))
    db.x("INSERT INTO take_notes (gen_id,idx,audio_path,seed,sec,why) VALUES (?,?,?,?,?,?) ON CONFLICT(gen_id,idx,audio_path) DO UPDATE SET seed=excluded.seed, sec=excluded.sec, why=excluded.why", (gid, idx, rel, seed, sec, why))


def known(db, gid: str, idx: int, rel: str) -> None:
    """The recogniser has already heard this very file in another narration. The user's own verdict stays with the narration it was given for."""
    db.x("INSERT OR IGNORE INTO chunk_checks (gen_id,idx,audio_path,score,wer,heard,flags,asr,human,at) SELECT ?,?,audio_path,score,wer,heard,flags,asr,NULL,at FROM chunk_checks WHERE audio_path=? AND score IS NOT NULL LIMIT 1", (gid, idx, rel))


def checked(db, gid: str, idx: int, rel: str, r: dict) -> None:
    db.x("INSERT INTO chunk_checks (gen_id,idx,audio_path,score,wer,heard,flags,asr,at) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(gen_id,idx,audio_path) DO UPDATE SET score=excluded.score, wer=excluded.wer, heard=excluded.heard, flags=excluded.flags, asr=excluded.asr, at=excluded.at",
         (gid, idx, rel, r.get("score"), r.get("wer"), r.get("heard"), dumps(r["flags"]), r.get("asr"), now()))
    db.x("INSERT INTO take_notes (gen_id,idx,audio_path,numbers) VALUES (?,?,?,?) ON CONFLICT(gen_id,idx,audio_path) DO UPDATE SET numbers=excluded.numbers", (gid, idx, rel, dumps(r.get("numbers") or {})))
