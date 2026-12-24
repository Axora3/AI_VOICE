"""Offline assistant: Qwen3.5-4B in llama.cpp on this computer (scripts/fetch_llm.py, optional).

It shares the GPU with the speech model, so it starts on demand, pushes the speech model out and stops after a few idle minutes.
Tone and reading modes never let the model write the text: it only picks sentence numbers, the server inserts the marks. Words cannot change.
Only story mode returns new text, and the interface shows every changed word for approval.
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .engine_base import EngineStatus
from .textools import dialogue, keeps, split_long, undo_misspellings

log = logging.getLogger("mvs.assistant")
HOME = Path.home() / ".cache" / "mongol-voice-studio"
MODEL_NAME = "Qwen3.5-4B"
PAUSES = ["богино завсарлага", "завсарлах", "урт завсарлага"]
STYLES = ["Түүх өгүүлэх", "Мэдээ, тайлбар", "Хүүхдийн үлгэр", "Товч, цэгцтэй"]


def sentences(text: str) -> list[tuple[int, int]]:
    """Spans of sentences; the text outside and inside them is never rewritten."""
    return [(m.start(), m.end()) for m in re.finditer(r"[^\s.!?…][^.!?…\n]*[.!?…]*[»\"”)]*", text)]


def insert_marks(text: str, marks: list[tuple[int, str, bool]]) -> str:
    """marks: (sentence index, tag, before the sentence?)"""
    sp = sentences(text)
    ins = sorted({((sp[i][0] if before else sp[i][1]), f"[{tag}] " if before else f" [{tag}]") for i, tag, before in marks if 0 <= i < len(sp)}, reverse=True)
    for pos, s in ins:
        text = text[:pos] + s + text[pos:]
    return text


class Assistant:
    heavy = True

    def __init__(self, home: Path = HOME, idle_s: int = 180):
        self.home, self.idle_s = home, idle_s
        self._p: subprocess.Popen | None = None
        self._lock, self._used = threading.Lock(), 0.0
        self._key = self._port = None
        atexit.register(self.unload)
        self._stop_stale()

    @property
    def exe(self) -> Path | None:
        return next(iter(sorted((self.home / "llama.cpp").glob("*/llama-server.exe"), reverse=True)), None)

    @property
    def model(self) -> Path | None:
        return next(iter((self.home / "llm").glob("*.gguf")), None)

    @property
    def installed(self) -> bool:
        return bool(self.exe and self.model)

    def status(self) -> EngineStatus:
        return EngineStatus(self._p is not None and self._p.poll() is None, "gpu", "q4", None, self._used or None)

    def _pidfile(self) -> Path:
        return self.home / "llm" / f"server-{os.environ.get('MVS_PORT', 'main')}.pid"

    def _stop_stale(self) -> None:
        """After a hard kill of the studio its own llama-server may still hold the GPU: stop exactly that process."""
        try:
            pid, exe = self._pidfile().read_text(encoding="utf-8").split("|")
            import psutil
            p = psutil.Process(int(pid))
            if Path(p.exe()) == Path(exe):
                p.kill()
        except Exception:
            pass

    def _start(self) -> None:
        if self.status().loaded:
            return
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self._port = s.getsockname()[1]
        self._key = secrets.token_hex(16)
        self._p = subprocess.Popen([str(self.exe), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(self._port), "--api-key", self._key, "-c", "8192", "-np", "1",
                                    "-ngl", "99", "--offline", "--reasoning-budget", "0", "--chat-template-kwargs", '{"enable_thinking":false}'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._pidfile().write_text(f"{self._p.pid}|{self.exe}", encoding="utf-8")
        end = time.time() + 120
        while time.time() < end:
            if self._p.poll() is not None:
                raise RuntimeError("Туслах загвар эхэлсэнгүй. GPU-ийн санах ой хүрэлцээгүй байж магадгүй.")
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self._port}/health", timeout=2).read()
                break
            except OSError:
                time.sleep(0.4)
        else:
            self.unload()
            raise RuntimeError("Туслах загвар хугацаандаа ачаалагдсангүй.")
        threading.Thread(target=self._watch, args=(self._p,), daemon=True).start()

    def _watch(self, p) -> None:
        while p.poll() is None:
            time.sleep(5)
            if time.time() - self._used > self.idle_s and self._lock.acquire(blocking=False):
                try:
                    if self._p is p:
                        self.unload()
                finally:
                    self._lock.release()

    def unload(self) -> None:
        p, self._p = self._p, None
        if p and p.poll() is None:
            p.kill()
            p.wait(10)
        try:
            self._pidfile().unlink(missing_ok=True)
        except OSError:
            pass

    def ask(self, system: str, user: str, schema: dict | None = None, max_tokens: int = 2048, temperature: float = 0.4) -> str:
        with self._lock:
            self._used = time.time()
            self._start()
            body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "temperature": temperature, "max_tokens": max_tokens, "seed": 7,
                    "chat_template_kwargs": {"enable_thinking": False}}
            if schema:
                body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}}
            r = urllib.request.Request(f"http://127.0.0.1:{self._port}/v1/chat/completions", data=json.dumps(body).encode(),
                                       headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"})
            with urllib.request.urlopen(r, timeout=300) as x:
                c = json.loads(x.read())["choices"][0]
            self._used = time.time()
            if c.get("finish_reason") == "length":
                raise RuntimeError("Бичвэр хэт урт байна. Хэсэгчлэн өгнө үү.")
            return re.sub(r"<think>.*?</think>", "", c["message"]["content"], flags=re.S).strip()

    # ------------------------------------------------------------- modes
    def tone(self, text: str, tags: list[str], level: str) -> str:
        sp = sentences(text)
        limit = max(1, round(len(sp) * {"Байгалийн": 0.15, "Илэрхий": 0.3}.get(level, 0.5)))
        schema = {"type": "object", "properties": {"marks": {"type": "array", "maxItems": limit, "items": {"type": "object", "properties": {
            "sentence": {"type": "integer", "minimum": 1, "maximum": len(sp)}, "tag": {"type": "string", "enum": tags}}, "required": ["sentence", "tag"]}}}, "required": ["marks"]}
        out = self.ask("You direct Mongolian narration. You receive numbered Mongolian sentences and pick the few sentences where a delivery mark really fits the meaning. "
                       "A mark goes before its sentence. Whisper only for secrets or quiet speech, laughter only when somebody laughs or jokes, a sigh only for sadness or tiredness, pauses before a turn in the story. If nothing fits, return an empty list.",
                       f"Allowed marks: {', '.join(tags)}\nAt most {limit} marks.\n\n" + "\n".join(f"{i + 1}. {text[a:b]}" for i, (a, b) in enumerate(sp)), schema, 60 * limit + 60)
        return insert_marks(text, [(m["sentence"] - 1, m["tag"], True) for m in json.loads(out)["marks"]])

    def reading(self, text: str) -> str:
        sp = sentences(text)
        limit = max(1, len(sp) // 4)
        schema = {"type": "object", "properties": {"pauses": {"type": "array", "maxItems": limit, "items": {"type": "object", "properties": {
            "after_sentence": {"type": "integer", "minimum": 1, "maximum": len(sp)}, "pause": {"type": "string", "enum": PAUSES}}, "required": ["after_sentence", "pause"]}}}, "required": ["pauses"]}
        out = self.ask("You prepare Mongolian text for reading aloud. You receive numbered sentences and choose after which ones a listener needs a pause: a change of scene, a surprise, before an answer. "
                       "Most sentences need none.", f"At most {limit} pauses.\n\n" + "\n".join(f"{i + 1}. {text[a:b]}" for i, (a, b) in enumerate(sp)), schema, 60 * limit + 60, 0.2)
        return insert_marks(text, [(m["after_sentence"] - 1, m["pause"], False) for m in json.loads(out)["pauses"]])

    def _rewrite(self, text: str, system: str, head: str, slips: bool) -> tuple[str, int]:
        """Rewrite in small pieces. A piece that loses a name, number, date, link or tag is tried again, then left as it was."""
        out, kept = [], 0
        pieces = [q for para in re.split(r"(\n+)", text) for q in ([para] if not para.strip() else self._group(para))]
        for p in pieces:
            if len(p.strip()) < 12:
                out.append(p)
                continue
            lead, tail = p[: len(p) - len(p.lstrip())], p[len(p.rstrip()):]
            src, got = p.strip(), None
            for t in (0.2, 0.0):
                r = self.ask(system, f"{head}{src}", None, min(4096, len(src) + 300), t).strip().strip('"«»').strip()
                r = re.sub(r"\s*\n\s*", " ", r)
                if slips:
                    r = undo_misspellings(src, r)
                if keeps(src, r) and 0.6 <= len(r) / len(src) <= 1.45 and not re.search(r"[\u4e00-\u9fff]", r):
                    got = r
                    break
            kept += got is None
            out.append(lead + (got or src) + tail)
        return "".join(out), kept

    @staticmethod
    def _group(para: str, size: int = 320) -> list[str]:
        out = [""]
        for s in re.split(r"(?<=[.!?…])(?=\s)", para):
            if out[-1] and len(out[-1]) + len(s) > size:
                out.append("")
            out[-1] += s
        return out

    def story(self, text: str, style: str) -> tuple[str, int]:
        return self._rewrite(text, "Чи Монгол хэлний туршлагатай редактор. Өгсөн хэсгийг чангаар уншихад жигд, ойлгомжтой болгож бага зэрэг засна. Утга, дараалал, хүний нэр, тоо, огноо, дөрвөлжин хаалттай тэмдэглэгээг яг хэвээр бичнэ. "
                             "Шинэ баримт нэмэхгүй. Үгийн зөв бичлэгийг бүү өөрчил. Зөвхөн зассан хэсгээ, тайлбаргүй бичнэ.", f"Хэв маяг: {style}\n\nХэсэг:\n", True)

    def spelling(self, text: str) -> tuple[str, int]:
        return self._rewrite(text, "Чи Монгол кирилл бичгийн зөв бичих дүрмийн хянагч. Зөвхөн үсгийн алдаа, цэг таслал, зайг засна. Үг солихгүй, нэмэхгүй, хасахгүй, найруулгыг өөрчлөхгүй. Алдаагүй бол яг хэвээр нь буцаана. "
                             "Нэр, тоо, дөрвөлжин хаалттай тэмдэглэгээг хөндөхгүй. Зөвхөн бичвэрээ буцаана.", "", False)


class AssistIn(BaseModel):
    mode: str = Field(pattern="^(emo|read|story|spell|split|dialog)$")
    text: str = Field(min_length=1, max_length=6000)
    tags: list[str] = Field(default_factory=list, max_length=200)
    level: str = Field("Байгалийн", max_length=20)
    style: str = Field(STYLES[0], max_length=40)


def register(app: FastAPI, hub, jobs) -> Assistant:
    a = Assistant()
    hub.guests.append(a)

    @app.get("/api/assist")
    def info():
        return {"installed": a.installed, "loaded": a.status().loaded, "model": MODEL_NAME, "license": "Apache-2.0"}

    @app.post("/api/assist")
    def assist(b: AssistIn):
        if b.mode == "split":  # plain rules: no model, no waiting
            return {"text": split_long(b.text), "seconds": 0, "model": "rules", "kept": 0}
        if b.mode == "dialog":
            return dialogue(b.text) | {"seconds": 0, "model": "rules", "kept": 0}
        if a.model and not a.exe:
            raise HTTPException(409, "Туслахын ажиллуулах файл (llama-server.exe) алга болсон байна. Антивирус хассан байж магадгүй. Антивирусынхаа «Quarantine» жагсаалтыг шалгаж, сэргээх эсэхээ өөрөө шийднэ үү")
        if not a.installed:
            raise HTTPException(409, "Локал туслах суугаагүй байна. scripts/fetch_llm.py ажиллуулбал 2.8 GB татна.")
        from .gpu import Busy
        if not jobs.free():
            raise HTTPException(409, "Яриа үүсгэж байна. GPU-г хоёулаа зэрэг ашиглах боломжгүй тул дууссаны дараа дахин оролдоно уу.")
        try:
            jobs.lane.acquire("llm", 0)
        except Busy as e:
            raise HTTPException(409, f"GPU завгүй байна: {e}")
        try:
            return answer(b)
        finally:
            jobs.lane.release("llm")

    def answer(b: AssistIn):
        from mn_layer.tags import CATALOG
        tags = [t for t in b.tags if t in CATALOG][:60]
        t0 = time.time()
        for e in hub.engines.values():
            if e.heavy and e.status().loaded:
                e.unload()
        try:
            if not sentences(b.text):
                raise RuntimeError("Өгүүлбэр олдсонгүй.")
            kept = 0
            if b.mode == "emo":
                text = a.tone(b.text, tags or PAUSES, b.level)
            elif b.mode == "read":
                text = a.reading(b.text)
            elif b.mode == "spell":
                text, kept = a.spelling(b.text)
            else:
                text, kept = a.story(b.text, b.style if b.style in STYLES else STYLES[0])
        except (RuntimeError, OSError, ValueError, KeyError) as e:
            log.exception("assistant failed")
            raise HTTPException(503, str(e) if isinstance(e, RuntimeError) else "Туслах загвар хариулсангүй. Дахин оролдоно уу.")
        return {"text": text, "seconds": round(time.time() - t0, 1), "model": MODEL_NAME, "kept": kept}

    @app.post("/api/pronunciation")
    def pronunciation(b: AssistIn):
        """Words the reader may say wrongly: foreign words and acronyms, with how they are read now and what the user can change."""
        from mn_layer.normalize import normalize, spell_latin
        r = normalize(b.text)
        out = [{"word": c.original, "reads": c.replacement, "sure": True} for c in r.changes if c.rule in ("foreign_word", "abbreviation")]
        done = {x["word"] for x in out}
        out += [{"word": w, "reads": spell_latin(w), "sure": False} for w in dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z'-]+", r.text)) if w not in done]
        return {"words": list({x["word"]: x for x in out}.values())[:200]}
    return a
