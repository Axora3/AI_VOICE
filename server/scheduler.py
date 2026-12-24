"""Start speech at a time, or when the line is empty. Everything lives in the database, so a restart forgets nothing.

The studio can only start work while it runs: no Windows service and no wake timer is installed. A job whose time passed while the
computer slept or the studio was closed follows its own policy: ask, skip, or run now."""
from __future__ import annotations

import threading
import time
from datetime import datetime

from .db import now

GRACE_S = 90
POLICY = ("ask", "skip", "run")


def zone() -> dict:
    d = datetime.now().astimezone()
    m = int(d.utcoffset().total_seconds() // 60)
    return {"offset_min": m, "text": f"UTC{'+' if m >= 0 else '-'}{abs(m) // 60:02d}:{abs(m) % 60:02d}"}


class Scheduler:
    def __init__(self, db, jobs, every: float = 2.0, start: bool = True):
        self.db, self.jobs, self.every = db, jobs, every
        db.x("CREATE TABLE IF NOT EXISTS schedule (gen_id TEXT PRIMARY KEY, kind TEXT, run_at REAL, policy TEXT, state TEXT, created REAL, started REAL)")
        if start:
            threading.Thread(target=self._run, daemon=True, name="mvs-scheduler").start()

    def _run(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                pass  # next round tries again; state only changes together with the start
            time.sleep(self.every)

    def check(self, kind: str, run_at: float | None, policy: str, t: float | None = None) -> None:
        if kind not in ("at", "idle") or policy not in POLICY:
            raise ValueError("Хуваарь буруу байна")
        if kind == "at" and (run_at is None or run_at < (t or now()) - 30):
            raise ValueError("Өнгөрсөн цаг байна. Ирээдүйн цаг сонгоно уу")
        if kind == "at" and run_at > (t or now()) + 366 * 86400:
            raise ValueError("Нэг жилээс хол цаг байна")

    def add(self, gid: str, kind: str, run_at: float | None = None, policy: str = "ask") -> None:
        self.check(kind, run_at, policy)
        self.db.x("INSERT OR REPLACE INTO schedule VALUES (?,?,?,?,'waiting',?,NULL)", (gid, kind, run_at if kind == "at" else None, policy, now()))

    def edit(self, gid: str, kind: str, run_at: float | None, policy: str) -> None:
        self.check(kind, run_at, policy)
        if not self.db.x("UPDATE schedule SET kind=?, run_at=?, policy=?, state='waiting' WHERE gen_id=? AND state IN ('waiting','missed')", (kind, run_at if kind == "at" else None, policy, gid)):
            raise KeyError(gid)

    def cancel(self, gid: str) -> None:
        if not self.db.x("UPDATE schedule SET state='cancelled' WHERE gen_id=? AND state IN ('waiting','missed')", (gid,)):
            raise KeyError(gid)
        self.db.x("UPDATE generations SET status='cancelled', updated=? WHERE id=? AND status='scheduled'", (now(), gid))

    def start(self, gid: str) -> bool:
        """Only the call that changes the state starts the job, so it cannot start twice."""
        if not self.db.x("UPDATE schedule SET state='started', started=? WHERE gen_id=? AND state IN ('waiting','missed')", (now(), gid)):
            return False
        self.jobs.enqueue(gid)
        return True

    def tick(self, t: float | None = None) -> None:
        t = t or now()
        for r in self.db.q("SELECT s.*, g.status FROM schedule s LEFT JOIN generations g ON g.id=s.gen_id WHERE s.state='waiting' ORDER BY s.run_at, s.created"):
            if r["status"] != "scheduled":  # started by hand, cancelled or deleted
                self.db.x("UPDATE schedule SET state='cancelled' WHERE gen_id=? AND state='waiting'", (r["gen_id"],))
            elif r["kind"] == "idle":
                if self.jobs.idle():
                    self.start(r["gen_id"])
                    return  # one at a time: the line is no longer empty
            elif t >= r["run_at"]:
                if t - r["run_at"] <= GRACE_S or r["policy"] == "run":
                    self.start(r["gen_id"])
                elif r["policy"] == "skip":
                    self.cancel(r["gen_id"])
                else:
                    self.db.x("UPDATE schedule SET state='missed' WHERE gen_id=? AND state='waiting'", (r["gen_id"],))

    def rows(self) -> list[dict]:
        return self.db.q("SELECT s.*, g.name, g.status FROM schedule s JOIN generations g ON g.id=s.gen_id WHERE s.state IN ('waiting','missed') ORDER BY s.kind='idle', s.run_at, s.created")


def register(app, sch: Scheduler) -> None:
    from fastapi import HTTPException
    from pydantic import BaseModel, Field

    class Edit(BaseModel):
        kind: str = Field(pattern="^(at|idle)$")
        run_at: float | None = None
        policy: str = Field("ask", pattern="^(ask|skip|run)$")

    def out():
        return {"zone": zone(), "now": now(), "items": sch.rows()}

    def guard(fn):
        try:
            fn()
        except ValueError as e:
            raise HTTPException(400, str(e))
        except KeyError:
            raise HTTPException(404, "Энэ ажил хуваарьт алга эсвэл аль хэдийн эхэлсэн")
        return out()

    @app.get("/api/schedule")
    def schedule():
        return out()

    @app.put("/api/schedule/{gid}")
    def schedule_edit(gid: str, b: Edit):
        return guard(lambda: sch.edit(gid, b.kind, b.run_at, b.policy))

    @app.delete("/api/schedule/{gid}")
    def schedule_cancel(gid: str):
        return guard(lambda: sch.cancel(gid))

    @app.post("/api/schedule/{gid}/start")
    def schedule_start(gid: str):
        if not sch.start(gid):
            raise HTTPException(409, "Аль хэдийн эхэлсэн эсвэл цуцлагдсан")
        return out()
