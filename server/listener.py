"""Mongolian speech recognition kept warm between two readings. Loading the model takes about ten seconds and listening to a sentence one, so a retake would
otherwise be mostly waiting. The process runs on the CPU, ends by itself after a quiet while, and dies with the studio because its input closes."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Listener:
    def __init__(self, idle_s: float = 120, cmd: list[str] | None = None):
        self.idle_s, self.cmd = idle_s, cmd or [sys.executable, "-m", "server.align_worker", "serve"]
        self.lock, self.p, self.timer = threading.RLock(), None, None

    def __call__(self, paths: list[str]) -> list[dict]:
        with self.lock:
            if self.timer:
                self.timer.cancel()
            try:
                return self._ask(paths)
            except (OSError, ValueError):  # it was closed or fell over in between: once more with a new one
                self.close()
                try:
                    return self._ask(paths)
                except (OSError, ValueError) as e:
                    self.close()
                    raise RuntimeError("Яриа таних загвар ажиллахгүй байна") from e
            finally:
                self.timer = threading.Timer(self.idle_s, self.close)
                self.timer.daemon = True
                self.timer.start()

    def _ask(self, paths: list[str]) -> list[dict]:
        if self.p is None or self.p.poll() is not None:
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
            self.p = subprocess.Popen(self.cmd, cwd=str(ROOT), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.p.stdin.write(json.dumps([{"audio": x, "text": "", "transcribe": True} for x in paths], ensure_ascii=False).encode("utf-8") + b"\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline().decode("utf-8"))

    def close(self) -> None:
        with self.lock:
            if self.p:
                self.p.kill()
                self.p.wait()
                self.p.stdin.close()
                self.p.stdout.close()
            self.p = None
