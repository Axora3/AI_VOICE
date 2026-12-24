"""One GPU, one user at a time. Speech, training, recognition, the assistant and test renders all pass through this lane.

`hold` reasons stop new GPU work without cancelling anything: "user" (pause button), "training", "thermal", "sensor", ...
Each reason is removed only by whoever set it, so the end of a training no longer cancels a pause the user asked for."""
from __future__ import annotations

import threading
import time
from collections import deque
from contextlib import contextmanager


class Busy(RuntimeError):
    pass


NAMES = {"speech": "Яриа үүсгэж байна", "training": "Хоолой сургаж байна", "eval": "Сургалтын үр дүнг үнэлж байна", "asr": "Яриаг бичвэр болгож байна", "llm": "Туслах ажиллаж байна", "test": "Загвар туршиж байна"}
SAFETY = ("thermal", "sensor")


class GpuLane:
    def __init__(self):
        self._c = threading.Condition()
        self._line: deque = deque()
        self.owner: str | None = None
        self.since: float | None = None
        self.holds: dict[str, str] = {}

    # ---------------------------------------------------------------- turns
    def acquire(self, who: str, wait: float | None = None, gpu: bool = True) -> None:
        """First come, first served. wait=0: now or Busy. gpu=False: work on the CPU, which may go on while the GPU rests."""
        end = None if wait is None else time.monotonic() + wait
        me = object()
        with self._c:
            self._line.append(me)
            try:
                while self.owner is not None or self._line[0] is not me or gpu and self.unsafe():
                    left = None if end is None else end - time.monotonic()
                    if left is not None and left <= 0:
                        raise Busy(gpu and self.unsafe() or NAMES.get(self.owner or "", "GPU завгүй байна"))
                    self._c.wait(1.0 if left is None else min(left, 1.0))
                self.owner, self.since = who, time.time()
            finally:
                self._line.remove(me)
                self._c.notify_all()

    def release(self, who: str) -> None:
        with self._c:
            if self.owner == who:
                self.owner = self.since = None
            self._c.notify_all()

    @contextmanager
    def use(self, who: str, wait: float | None = None):
        self.acquire(who, wait)
        try:
            yield
        finally:
            self.release(who)

    # ---------------------------------------------------------------- holds
    def hold(self, why: str, text: str = "") -> None:
        with self._c:
            self.holds[why] = text
            self._c.notify_all()

    def free(self, why: str) -> None:
        with self._c:
            self.holds.pop(why, None)
            self._c.notify_all()

    def unsafe(self) -> str:
        """The GPU must rest: too hot, or its sensor went silent while protection is on."""
        return next((self.holds[k] or k for k in SAFETY if k in self.holds), "")

    def state(self) -> dict:
        return {"owner": self.owner, "owner_text": NAMES.get(self.owner or "", ""), "since": self.since, "waiting": len(self._line), "holds": dict(self.holds)}
