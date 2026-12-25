"""SQLite storage: projects, generation history (+ per-chunk state for resume), voices."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
  archived INTEGER DEFAULT 0, settings TEXT DEFAULT '{}', created REAL, updated REAL
);
CREATE TABLE IF NOT EXISTS voices (
  id TEXT PRIMARY KEY, name_mn TEXT NOT NULL, gender TEXT, language TEXT DEFAULT 'mn',
  description TEXT DEFAULT '', use_cases TEXT DEFAULT '[]', categories TEXT DEFAULT '[]',
  engine TEXT DEFAULT 'omnivoice', kind TEXT NOT NULL,            -- designed | cloned | design_preset
  instruct TEXT, seed INTEGER, ref_audio TEXT, ref_text TEXT, preview_audio TEXT,
  license TEXT, source TEXT, consent TEXT, commercial_use INTEGER DEFAULT 0,
  quality_score REAL, verification TEXT DEFAULT 'unverified',     -- verified | unverified | quarantined
  favorite INTEGER DEFAULT 0, created REAL
);
CREATE TABLE IF NOT EXISTS generations (
  id TEXT PRIMARY KEY, name TEXT, project_id TEXT, voice_id TEXT, engine TEXT,
  original_text TEXT, normalized_text TEXT, settings TEXT, status TEXT,
  progress REAL DEFAULT 0, error TEXT, output_path TEXT, duration_s REAL, file_size INTEGER,
  gen_seconds REAL, license TEXT, variant_of TEXT, seed INTEGER, favorite INTEGER DEFAULT 0,
  created REAL, updated REAL
);
CREATE TABLE IF NOT EXISTS chunks (
  generation_id TEXT, idx INTEGER, text TEXT, synth_text TEXT, pause_after_ms INTEGER,
  speed REAL, instruct TEXT, status TEXT, audio_path TEXT, duration_s REAL, error TEXT,
  PRIMARY KEY (generation_id, idx)
);
CREATE INDEX IF NOT EXISTS ix_gen_created ON generations(created DESC);
CREATE TABLE IF NOT EXISTS lab_ratings (
  set_name TEXT, file TEXT, voice TEXT, naturalness INTEGER, pronunciation INTEGER, rhythm INTEGER,
  emotion INTEGER, note TEXT, updated REAL, PRIMARY KEY (set_name, file)
);
CREATE TABLE IF NOT EXISTS voice_refs (
  voice_id TEXT, tag TEXT, ref_audio TEXT, ref_text TEXT, created REAL, PRIMARY KEY (voice_id, tag)
);
CREATE TABLE IF NOT EXISTS lab_ab (
  id INTEGER PRIMARY KEY AUTOINCREMENT, set_name TEXT, idx INTEGER, a_voice TEXT, b_voice TEXT,
  winner TEXT, created REAL
);
"""


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        # forward-compatible migrations
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(chunks)").fetchall()}
        for col, decl in (("voice_id", "TEXT"), ("speaker", "TEXT"), ("gain_db", "REAL"), ("take", "INTEGER DEFAULT 0"), ("line", "INTEGER"), ("emotion", "TEXT"), ("shown", "TEXT"), ("locked", "INTEGER DEFAULT 0"), ("gap_ms", "INTEGER"), ("breath", "INTEGER")):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE chunks ADD COLUMN {col} {decl}")
        vcols = {r[1] for r in self.conn.execute("PRAGMA table_info(voices)").fetchall()}
        for col, decl in (("identity_id", "TEXT"), ("voice_role", "TEXT DEFAULT 'identity'"), ("embedding_sim", "REAL"),
                          ("engine_voice", "TEXT"), ("verified_at", "REAL"), ("rights", "TEXT"), ("f0", "REAL")):
            if col not in vcols:
                self.conn.execute(f"ALTER TABLE voices ADD COLUMN {col} {decl}")
        rcols = {r[1] for r in self.conn.execute("PRAGMA table_info(lab_ratings)").fetchall()}
        for col in ("human", "reuse"):
            if col not in rcols:
                self.conn.execute(f"ALTER TABLE lab_ratings ADD COLUMN {col} INTEGER")
        self.conn.commit()
        self.lock = threading.Lock()

    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.rowcount

    @contextmanager
    def tx(self):
        """Several statements that all happen or none does."""
        with self.lock:
            try:
                yield self.conn
                self.conn.commit()
            except BaseException:
                self.conn.rollback()
                raise

    def insert(self, table: str, row: dict) -> None:
        cols = ",".join(row)
        self.x(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))

    def update(self, table: str, key: dict, row: dict) -> int:
        sets = ",".join(f"{k}=?" for k in row)
        where = " AND ".join(f"{k}=?" for k in key)
        return self.x(f"UPDATE {table} SET {sets} WHERE {where}", tuple(row.values()) + tuple(key.values()))


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> float:
    return time.time()


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False)
