"""Generation jobs: normalize -> tags -> chunk -> synthesize per chunk -> concat.

Chunk state lives in SQLite so a job can be paused/cancelled/crash-recovered and
only failed or selected chunks are re-rendered. Single GPU worker thread.
"""
from __future__ import annotations

import hashlib
import json
import logging
import queue
import re
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from mn_layer.chunker import chunk_text, units
from mn_layer.dictionary import PronunciationDictionary
from mn_layer.normalize import spell_latin
from mn_layer.tags import parse_tagged

from mn_layer.origins import displayed

from .db import DB, dumps, new_id, now
from . import defects, loudness, master, prosody, quality, revisions, sfx, verify
from .eta import Eta
from .gpu import Busy, GpuLane
from .recovery import is_oom, synth_with_recovery

log = logging.getLogger("mvs.jobs")
SR = 24000


def audio_stats(wav: np.ndarray) -> dict:
    a = np.abs(wav)
    return {"peak": float(a.max()) if a.size else 0.0,
            "clipped": float(np.mean(a >= 0.999)) if a.size else 0.0}


def looks_like_speech(wav: np.ndarray, sr: int = SR) -> tuple[bool, str]:
    """Detect degenerate engine output (observed on OmniVoice: low hum / DC with ~0 zero-crossings).
    Thresholds from samples/voice_pack measurements: broken clips zcr <= 0.003, speech >= 0.028."""
    if wav.size < sr * 0.2:
        return False, "хэт богино гаралт"
    if not np.isfinite(wav).all():
        return False, "NaN/Inf утга"
    zcr = float(np.mean(np.abs(np.diff(np.sign(wav))) > 0))
    if zcr < 0.01:
        return False, f"яриа биш дохио (zcr={zcr:.4f})"
    if float(np.max(np.abs(wav))) < 0.01:
        return False, "чимээгүй гаралт"
    return True, ""


def pace_duration(text: str, s: dict, speed: float) -> float | None:
    """Optional explicit duration from a target speaking rate (chars/sec), scaled by speed."""
    cps = float(s.get("pace_cps") or 0)
    if cps <= 0:
        return None
    import re as _re
    n = len(_re.sub(r"\[[a-z\-]+\]|\s+", " ", text).strip())
    return round(max(0.6, n / (cps * max(speed, 0.3))), 2)


def concat(parts: list[tuple[np.ndarray, int]], sr: int = SR, fade_ms: int = 12) -> np.ndarray:
    """Join chunks with the requested pause and a short fade to avoid clicks."""
    out: list[np.ndarray] = []
    f = int(sr * fade_ms / 1000)
    ramp_in, ramp_out = np.linspace(0, 1, f, dtype=np.float32), np.linspace(1, 0, f, dtype=np.float32)
    for wav, pause_ms in parts:
        w = wav.astype(np.float32).copy()
        if len(w) > 2 * f:
            w[:f] *= ramp_in
            w[-f:] *= ramp_out
        out.append(w)
        if pause_ms:
            out.append(np.zeros(int(sr * pause_ms / 1000), dtype=np.float32))
    if not out:
        return np.zeros(0, dtype=np.float32)
    y = np.concatenate(out)
    # trailing pause is not needed
    return np.trim_zeros(y, "b") if y.size else y


def peak_normalize(y: np.ndarray, target_db: float = -1.0, gain_db: float = 0.0) -> np.ndarray:
    if not y.size:
        return y
    peak = float(np.max(np.abs(y))) or 1.0
    g = (10 ** (target_db / 20)) / peak * (10 ** (gain_db / 20))
    return np.clip(y * g, -1.0, 1.0).astype(np.float32)

# VITS was trained on clips up to 11 s
MAX_CHARS = {"vits_mn": 150}
# OmniVoice loses short sentences when they stand alone: under 20 letters 23 % of the letters were wrong, 15 % in the company of the neighbour, and 5 of 68 readings were almost
# silent (development text, scripts/v24_short.py). The Mongolian VITS showed no such difference (scripts/v24_dash.py), so there every sentence stays a part of its own.
LEAST = {"omnivoice": 20}
# Full sentences too are read better inside their paragraph (development passages, scripts/v24_context.py: 9.4 % of the letters wrong alone, 7.5 % together). So OmniVoice speaks up to
# BREATH sentences of a paragraph at once and prosody.split cuts them apart in the silence between: every sentence is still a part that can be read again, undone and timed alone.
BREATH = 3
FAINT = -30.0  # dB, the loud part of a reading; 3122 of 3125 stored parts are above -27.4


def swap(tmp: Path, dst: Path) -> None:
    """Puts a finished file in its place. OneDrive, the antivirus or a player may hold the old one for a moment on Windows; that must not lose the work."""
    for i in range(12):
        try:
            tmp.replace(dst)
            return
        except PermissionError:
            if i == 11:
                raise
            time.sleep(0.05 * (i + 1))


def loudness_of_speech(w: np.ndarray, sr: int = SR) -> float:
    e, _ = prosody.frames(w, sr)
    return float(20 * np.log10(np.percentile(e, 95) + 1e-9)) if len(e) else -180.0


SETTLED = ("cancelled", "done", "scheduled")


def file_sha(p: Path, _memo: dict = {}) -> str:
    st = p.stat()
    k = (str(p), st.st_mtime_ns, st.st_size)
    if k not in _memo:
        _memo[k] = hashlib.sha256(p.read_bytes()).hexdigest()
    return _memo[k]


class JobManager:
    def __init__(self, db: DB, hub, data_dir: Path, global_dict: PronunciationDictionary):
        self.db, self.hub, self.data = db, hub, data_dir
        self.gdict = global_dict
        self.out_dir = data_dir / "outputs"
        self.cache_dir = data_dir / "cache" / "chunks"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.q: queue.Queue[str] = queue.Queue()
        self._breath: tuple = (None, None, None, 0.0)  # the last paragraph spoken at once: whose, its sentences, seed, seconds for each
        self.cancel: set[str] = set()
        self.current: str | None = None
        self.started: float | None = None
        self.notice: dict | None = None  # last memory-recovery message for the UI
        self.hub.set_note(self._note)
        self.pitch = lambda y, semitones: y  # app.py: FFmpeg rubberband
        self.on_done = lambda gid, path: None
        self.checker = verify.Checker()
        self.lane = GpuLane()
        self.waiting: str | None = None  # taken from the line, not started yet
        self.monitor = None  # server/thermal.py
        self.eta = Eta(db)
        self.outlook: dict[str, dict] = {}  # job -> latest estimate of what is left
        self._fin = threading.Lock()
        revisions.setup(db)
        db.x("CREATE TABLE IF NOT EXISTS gen_sound (gen_id TEXT PRIMARY KEY, info TEXT, at REAL)")
        db.x("CREATE TABLE IF NOT EXISTS cache_items (key TEXT PRIMARY KEY, sec REAL, voice_id TEXT, created REAL, hits INTEGER DEFAULT 0)")
        # crash recovery: anything left running becomes paused (resumable)
        self.db.x("UPDATE generations SET status='paused' WHERE status IN ('running','queued')")
        threading.Thread(target=self._worker, daemon=True, name="mvs-gpu-worker").start()

    # ------------------------------------------------------------- line
    @property
    def paused(self) -> bool:
        """The user's pause button. The worker finishes the current part, then waits."""
        return "user" in self.lane.holds

    @paused.setter
    def paused(self, on: bool) -> None:
        self.lane.hold("user", "Дарааллыг та түр зогсоосон") if on else self.lane.free("user")

    def busy(self) -> bool:
        return bool(self.current or self.waiting or self.q.qsize())

    def free(self, wait: float = 3.0) -> bool:
        """Nothing is being spoken and nobody has the GPU. A job says "done" a moment before it lets go, so this waits a little when nothing else is in the line."""
        end = time.monotonic() + wait
        while self.busy() or self.lane.owner is not None:
            cur = self.current
            done = cur is None or self.db.q("SELECT status FROM generations WHERE id=?", (cur,))[0]["status"] == "done"
            if self.q.qsize() or self.waiting or not done or self.lane.owner not in (None, "speech") or time.monotonic() > end:
                return False
            time.sleep(0.02)
        return True

    def idle(self) -> bool:
        return not self.busy() and self.lane.owner is None and not self.lane.holds

    def _held(self, gpu: bool) -> str:
        """Why the worker must stop at the next safe point. Heat does not stop speech that is made on the CPU."""
        return next((t or k for k, t in self.lane.holds.items() if gpu or k == "user"), "")

    # ------------------------------------------------------------- creation
    def project_dict(self, project_id: str | None) -> PronunciationDictionary | None:
        if not project_id:
            return None
        p = self.data / "projects" / project_id / "dictionary.json"
        return PronunciationDictionary(p) if p.exists() else None

    def prepare(self, text: str, project_id: str | None = None, engine: str = "omnivoice", emotions=frozenset(), language: str = "mn", recorded: bool = False) -> dict:
        """Original -> normalized -> dictionary -> tag segments (no audio)."""
        from mn_layer.dictionary import apply_with_normalizer, merged
        d = merged(self.gdict, self.project_dict(project_id))
        parsed = parse_tagged(text, engine, emotions, recorded)
        segs, changes, warnings = [], [], list(parsed.warnings)
        for s in parsed.segments:
            if s.sfx or language != "mn":  # an effect, or a language our Mongolian rules must not touch
                segs.append({"text": s.text, "synth": s.text, "speed": s.speed, "instruct": s.instruct, "silence_before_ms": s.silence_before_ms, "emotion": s.emotion, "sfx": s.sfx, "ends_paragraph": s.ends_paragraph})
                continue
            nr, synth, applied = apply_with_normalizer(d, s.text)
            changes += [c.__dict__ for c in nr.changes] + [{"rule": "dictionary", "original": a, "replacement": b} for a, b in applied]
            warnings += nr.warnings
            if engine == "vits_mn":  # knows Cyrillic only: an unknown Latin word is spelled by sound instead of being skipped
                synth = spell_latin(synth)
            segs.append({"text": s.text, "synth": synth, "speed": s.speed, "instruct": s.instruct,
                         "silence_before_ms": s.silence_before_ms, "emotion": s.emotion, "sfx": "", "ends_paragraph": s.ends_paragraph})
        normalized = " ".join(s["synth"] for s in segs if s["synth"])
        at: dict[str, int] = {}
        for c in changes:  # its place in the user's own text, None when a rule worked on what an earlier rule had written
            p = text.find(c["original"], at.get(c["original"], 0)) if c["original"].strip() else -1
            at[c["original"]] = p + len(c["original"]) if p >= 0 else at.get(c["original"], 0)
            c["at"] = p if p >= 0 else None
        return {"segments": segs, "normalized": normalized, "changes": changes, "warnings": warnings,
                "used_tags": parsed.used}

    def create(self, *, text: str, voice: dict, settings: dict, project_id: str | None = None,
               name: str | None = None, variant_of: str | None = None, seed: int | None = None, start: bool = True) -> str:
        if not text.strip():
            raise ValueError("Бичвэр хоосон байна")
        if len(text) > 200_000:
            raise ValueError("Бичвэр хэт урт (200,000 тэмдэгтээс их)")
        engine = voice.get("engine") or "omnivoice"
        self.hub.get(engine)
        settings = {"rhythm": "heard", **settings}
        prep, rows = self.plan(text, voice, settings, project_id)
        gid = new_id()
        for r in rows:
            r["generation_id"] = gid
        self.db.insert("generations", {
            "id": gid, "name": name or text.strip()[:40], "project_id": project_id, "voice_id": voice["id"],
            "engine": engine, "original_text": text, "normalized_text": prep["normalized"],
            "settings": dumps({**settings, "warnings": prep["warnings"]}), "status": "queued" if start else "scheduled", "progress": 0,
            "license": voice.get("license") or "CC-BY-NC", "variant_of": variant_of, "seed": seed,
            "created": now(), "updated": now()})
        for r in rows:
            self.db.insert("chunks", r)
        if start:
            self.q.put(gid)
        return gid

    def plan(self, text: str, voice: dict, settings: dict, project_id: str | None = None) -> tuple[dict, list[dict]]:
        """The parts a text will be spoken in. Also used for estimates, where nothing is stored."""
        engine = voice.get("engine") or "omnivoice"
        prep = self.prepare(text, project_id, engine, self.emotions(voice["id"]), settings.get("language") or "mn", bool(voice.get("ref_audio")))
        max_chars = min(int(settings.get("max_chars", 260)), MAX_CHARS.get(engine, 600))
        heard, sp, pp = settings.get("rhythm", "heard") == "heard", settings.get("sentence_pause_ms"), settings.get("paragraph_pause_ms")
        idx, rows = 0, []
        for seg in prep["segments"]:
            if seg["silence_before_ms"] and rows:  # a pause that was written into the text is that pause, not one more on top
                rows[-1]["pause_after_ms"] = seg["silence_before_ms"] if heard else rows[-1]["pause_after_ms"] + seg["silence_before_ms"]
            if seg["sfx"]:
                rows.append(self._sfx_row("", idx, seg["sfx"]))
                idx += 1
                continue
            if not seg["synth"]:
                continue
            if heard:
                rows += self._sentences(seg, max_chars, idx, sp, pp, engine)
                idx = len(rows)
                if not seg.get("ends_paragraph", True):  # a mark in the middle of a paragraph is not a paragraph break, and in the middle of a sentence hardly a pause
                    k = prosody.kind(seg["synth"])
                    rows[-1]["pause_after_ms"] = prosody.pause(k, rows[-1]["text"], *self._pauses(sp, pp)) if k in ("sentence", "question", "drama") else 100
                continue
            cs = chunk_text(seg["synth"], max_chars=max_chars, sentence_pause_ms=int(settings.get("sentence_pause_ms", 250)),
                            paragraph_pause_ms=int(settings.get("paragraph_pause_ms", 700)))
            for c, shown in zip(cs, displayed(seg["text"], [c.text for c in cs])):
                rows.append({"generation_id": "", "idx": idx, "text": c.text, "synth_text": c.text, "shown": shown,
                             "pause_after_ms": c.pause_after_ms, "speed": seg["speed"],
                             "instruct": ", ".join(seg["instruct"]) if seg["instruct"] else None,
                             "emotion": seg["emotion"] or None, "status": "pending"})
                idx += 1
            if not seg.get("ends_paragraph", True):  # a mark in the middle of a paragraph is not a paragraph break
                rows[-1]["pause_after_ms"] = int(settings.get("sentence_pause_ms", 250)) if re.search(r"[.!?…][\"')»]*$", seg["synth"]) else 80
        if not rows:
            raise ValueError("Уншиж болох бичвэр үлдсэнгүй (зөвхөн tag байсан уу?)")
        return prep, rows

    @staticmethod
    def _pauses(sp, pp) -> tuple[float, float]:
        return prosody.BASE_SENTENCE if sp is None else float(sp), prosody.BASE_PARAGRAPH if pp is None else float(pp)

    def _sentences(self, seg: dict, max_chars: int, idx: int, sp, pp, engine: str = "") -> list[dict]:
        """One row per sentence (a very short one together with its neighbour, see LEAST): the unit that is spoken, checked, read again and undone. The pause is the one that will be heard."""
        us, out = units(seg["synth"], max_chars, LEAST.get(engine, 9), engine not in LEAST), []
        first, chars, count = None, 0, 0  # sentences spoken in one breath carry the number of the first
        for u, shown in zip(us, displayed(seg["text"], [u.text for u in us])):
            k = prosody.kind(u.text, u.paragraph_end)
            ms = 60 if u.cut and k == "comma" and not re.search(r"[,;:]\W*$", u.text) else prosody.pause(k, u.text, *self._pauses(sp, pp))
            if first is None or count >= BREATH or chars + len(u.text) > max_chars:
                first, chars, count = idx + len(out), 0, 0
            chars, count = chars + len(u.text) + 1, count + 1
            out.append({"generation_id": "", "idx": idx + len(out), "text": u.text, "synth_text": u.text, "shown": shown, "pause_after_ms": ms, "speed": seg["speed"],
                        "instruct": ", ".join(seg["instruct"]) if seg["instruct"] else None, "emotion": seg["emotion"] or None, "status": "pending", "breath": first if engine in LEAST else None})
            if u.paragraph_end or u.cut:
                first = None
        return out

    @staticmethod
    def _sfx_row(gid: str, idx: int, name: str) -> dict:
        return {"generation_id": gid, "idx": idx, "text": f"[{name}]", "synth_text": "", "pause_after_ms": 150, "speed": None, "instruct": "sfx:" + name, "status": "pending"}

    def recorded(self, voice_id: str) -> bool:
        """The voice speaks from a recording, so instructions like "whisper" do not reach it."""
        r = self.db.q("SELECT ref_audio FROM voices WHERE id=?", (voice_id,))
        return bool(r and r[0]["ref_audio"])

    def emotions(self, voice_id: str) -> frozenset:
        return frozenset(r["tag"] for r in self.db.q("SELECT tag FROM voice_refs WHERE voice_id=?", (voice_id,)))

    def create_dialogue(self, *, lines: list[dict], speakers: dict[str, dict], settings: dict,
                        project_id: str | None = None, name: str | None = None, seed: int | None = None) -> str:
        """lines: [{speaker, text}], speakers: {name: {voice_id, speed, volume_db, pause_ms}}.
        Each line keeps its own voice; a speaker can later be re-rendered alone."""
        if not lines:
            raise ValueError("Харилцан яриа хоосон байна")
        settings = {"rhythm": "heard", **settings}
        heard = settings["rhythm"] == "heard"
        gid = new_id()
        rows, idx, originals, norm, used = [], 0, [], [], set()
        for ln in lines:
            sp = speakers.get(ln["speaker"])
            if not sp or not sp.get("voice_id"):
                raise ValueError(f"'{ln['speaker']}' яригчид хоолой сонгоогүй байна")
            engine = self._engine_of(sp["voice_id"])
            used.add(engine)
            tone = f"[{sp['tone']}] " if sp.get("tone") else ""  # the speaker's own default tone
            prep = self.prepare(tone + ln["text"], project_id, engine, self.emotions(sp["voice_id"]), recorded=self.recorded(sp["voice_id"]))
            originals.append(f"{ln['speaker']}: {ln['text']}")
            for seg in prep["segments"]:
                if seg["silence_before_ms"] and rows:
                    rows[-1]["pause_after_ms"] = seg["silence_before_ms"] if heard else rows[-1]["pause_after_ms"] + seg["silence_before_ms"]
                if seg["sfx"]:
                    rows.append(self._sfx_row(gid, idx, seg["sfx"]) | {"voice_id": sp["voice_id"], "speaker": ln["speaker"], "gain_db": float(sp.get("volume_db", 0.0)), "line": ln.get("line")})
                    idx += 1
                    continue
                if not seg["synth"]:
                    continue
                norm.append(seg["synth"])
                if heard:
                    sr = self._sentences(seg, min(int(settings.get("max_chars", 260)), MAX_CHARS.get(engine, 600)), idx, settings.get("sentence_pause_ms"), settings.get("sentence_pause_ms"), engine)
                    rows += [r | {"generation_id": gid, "speed": r["speed"] or ln.get("speed") or sp.get("speed"), "voice_id": sp["voice_id"], "speaker": ln["speaker"], "gain_db": float(sp.get("volume_db", 0.0)), "line": ln.get("line")} for r in sr]
                    idx = len(rows)
                    continue
                cs = chunk_text(seg["synth"], max_chars=min(int(settings.get("max_chars", 260)), MAX_CHARS.get(engine, 600)),
                                sentence_pause_ms=int(settings.get("sentence_pause_ms", 250)),
                                paragraph_pause_ms=int(settings.get("sentence_pause_ms", 250)))
                for c, shown in zip(cs, displayed(seg["text"], [c.text for c in cs])):
                    rows.append({"generation_id": gid, "idx": idx, "text": c.text, "synth_text": c.text, "shown": shown,
                                 "pause_after_ms": c.pause_after_ms, "speed": seg["speed"] or ln.get("speed") or sp.get("speed"),
                                 "instruct": ", ".join(seg["instruct"]) if seg["instruct"] else None,
                                 "emotion": seg["emotion"] or None, "status": "pending", "voice_id": sp["voice_id"], "speaker": ln["speaker"],
                                 "gain_db": float(sp.get("volume_db", 0.0)), "line": ln.get("line")})
                    idx += 1
            if rows:
                rows[-1]["pause_after_ms"] = int(ln["pause_ms"] if ln.get("pause_ms") is not None else sp.get("pause_ms", settings.get("speaker_pause_ms", 400)))
        if not rows:
            raise ValueError("Уншиж болох бичвэр үлдсэнгүй")
        first_voice, engines = speakers[lines[0]["speaker"]]["voice_id"], set(used)
        self.db.insert("generations", {
            "id": gid, "name": name or "Харилцан яриа", "project_id": project_id, "voice_id": first_voice,
            "engine": used.pop() if len(used) == 1 else "mixed", "original_text": "\n".join(originals), "normalized_text": " ".join(norm),
            "settings": dumps({**settings, "dialogue": True, "speakers": speakers}), "status": "queued", "progress": 0,
            "license": "CC-BY-NC" if "omnivoice" in engines else "Apache-2.0, CC0", "seed": seed, "created": now(), "updated": now()})
        for r in rows:
            self.db.insert("chunks", r)
        self.q.put(gid)
        return gid

    def enqueue(self, gid: str, only_failed: bool = True, chunk_idx: list[int] | None = None, label: str = "Дахин уншуулсан") -> int:
        """Returns how many parts will be spoken again. Locked parts never change. Everything else keeps its exact audio file."""
        n = 0
        if chunk_idx or not only_failed:
            revisions.begin(self.db, gid, label)
        if chunk_idx:
            # explicit regenerate = new take (new seed) so the cache does not return the old audio
            for i in chunk_idx:
                n += self.db.x("UPDATE chunks SET status='pending', error=NULL, take=COALESCE(take,0)+1 WHERE generation_id=? AND idx=? AND COALESCE(locked,0)=0", (gid, int(i)))
        elif not only_failed:
            n = self.db.x("UPDATE chunks SET status='pending', error=NULL, take=COALESCE(take,0)+1 WHERE generation_id=? AND COALESCE(locked,0)=0", (gid,))
        else:
            n = self.db.x("UPDATE chunks SET status='pending', error=NULL WHERE generation_id=? AND status!='done'", (gid,))
        self.db.update("generations", {"id": gid}, {"status": "queued", "error": None, "updated": now()})
        self.cancel.discard(gid)
        with self.q.mutex:
            twice = gid in self.q.queue
        if not twice and gid not in (self.current, self.waiting):
            self.q.put(gid)
        return n

    def _note(self, msg: str) -> None:
        self.notice = {"text": msg, "at": time.time()}

    def request_cancel(self, gid: str) -> None:
        self.cancel.add(gid)
        self.db.x("UPDATE generations SET status='cancelled', updated=? WHERE id=? AND status IN ('queued','scheduled')", (now(), gid))

    # ------------------------------------------------------------- worker
    def _engine_of(self, voice_id: str) -> str:
        v = self.db.q("SELECT engine FROM voices WHERE id=?", (voice_id,))
        return (v[0]["engine"] if v else None) or "omnivoice"

    def _voice_args(self, voice_id: str, emotion: str = "") -> dict:
        v = self.db.q("SELECT * FROM voices WHERE id=?", (voice_id,))
        if not v:
            raise RuntimeError(f"Хоолой олдсонгүй: {voice_id}")
        v = v[0]
        if v["verification"] == "quarantined":
            raise RuntimeError("Энэ хоолой quarantine-д байна")
        ev = v["engine_voice"] or ""
        e = self.db.q("SELECT * FROM voice_refs WHERE voice_id=? AND tag=?", (voice_id, emotion)) if emotion else None
        if e:
            return {"ref_audio": str((self.data / e[0]["ref_audio"]).resolve()), "ref_text": e[0]["ref_text"]} | ({"adapter": str((self.data / ev[5:]).resolve())} if ev.startswith("lora:") else {})
        if ev and not ev.startswith("lora:"):
            return {"speaker": ev}
        if v["ref_audio"]:
            ref = str((self.data / v["ref_audio"]).resolve())
            return {"ref_audio": ref, "ref_text": v["ref_text"]} | ({"adapter": str((self.data / ev[5:]).resolve())} if ev else {})
        return {"instruct": v["instruct"]}

    def _frozen(self, g: dict, s: dict, vid: str, emotion: str) -> dict:
        """The same reference, adapter and speaker from the first part to the last, also after a restart or when one part is read again months later."""
        k = f"{vid}|{emotion}"
        f = s.setdefault("frozen", {}).get(k)
        files = ("ref_audio", "adapter")
        if not f:
            a = self._voice_args(vid, emotion)
            f = {"args": {n: str(Path(v).relative_to(self.data.resolve())) if n in files else v for n, v in a.items()}, "sha": {n: file_sha(Path(a[n])) for n in files if a.get(n)}}
            s["frozen"][k] = f
            self.db.update("generations", {"id": g["id"]}, {"settings": dumps(s)})
        a = {n: str((self.data / v).resolve()) if n in files else v for n, v in f["args"].items()}
        for n, sha in f["sha"].items():
            if not Path(a[n]).exists():
                raise RuntimeError("Энэ ажлыг эхлүүлсэн хоолойн жишээ файл алга. Нөөцөөс сэргээх эсвэл шинээр үүсгэнэ үү")
            if file_sha(Path(a[n])) != sha:
                raise RuntimeError("Хоолойн жишээ файл ажил эхэлснээс хойш өөрчлөгдсөн. Дунд нь хоолой солигдохоос сэргийлж зогсоолоо. Шинээр үүсгэнэ үү")
        return a

    @staticmethod
    def _company(chunks: list[dict], c: dict) -> list[dict]:
        """The sentences spoken in one breath with this one, itself included. Alone as soon as it is read again or edited by itself."""
        if c.get("breath") is None:
            return [c]
        g = [x for x in chunks if x.get("breath") == c["breath"]]
        same = all((x.get("take") or 0) == (c.get("take") or 0) and x.get("voice_id") == c.get("voice_id") and x["speed"] == c["speed"] for x in g)
        return g if same and [x["idx"] for x in g] == list(range(g[0]["idx"], g[0]["idx"] + len(g))) else [c]

    def _cache_key(self, text: str, vid: str, vargs: dict, chunk: dict, s: dict, seed, company: list[dict] | None = None) -> str:
        """Everything that can change the sound. Files count by content, not by name. The voice id keeps people's private audio apart.
        Neighbouring parts count when they are spoken in the same breath."""
        eng = None if "sfx" in vargs else self.hub.get(self._engine_of(vid))
        d = {"v": 3, "engine": [eng.id, eng.revision] if eng else "sfx", "voice": vid, "text": text, "seed": seed, "take": int(chunk.get("take") or 0),
             "voice_args": {k: file_sha(Path(v)) if k in ("ref_audio", "adapter") and v else v for k, v in vargs.items()},
             "speed": float(chunk.get("speed") or s.get("speed", 0.9)), "instruct": chunk.get("instruct"), "pace": float(s.get("pace_cps") or 0),
             "steps": int(s.get("num_step", 32)), "guidance": float(s.get("guidance_scale", 2.0)), "temperature": s.get("temperature"), "language": s.get("language") or "mn",
             "verify": (1 + self._retakes(s)) if s.get("verify") else 0}
        if s.get("rhythm") == "heard":
            d |= {"v": 4, "edges": [prosody.HEAD, prosody.TAIL], "quality": [quality.mode(s), quality.extra(s)] if quality.mode(s) != "off" else None}
            if company and len(company) > 1:
                d |= {"breath": [x["synth_text"] for x in company], "at": chunk["idx"] - company[0]["idx"]}
        if eng and eng.id != "omnivoice":  # it has no such settings, so they cannot change its sound
            for k in ("steps", "guidance", "temperature", "pace"):
                d.pop(k)
        return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]

    @staticmethod
    def _retakes(s: dict) -> int:
        return max(0, min(2, int(1 if s.get("retakes") is None else s["retakes"])))

    def _device(self, engine: str) -> str:
        e = self.hub.get(engine)
        if not e.heavy:
            return "cpu"
        st = e.status()
        return st.device if st.loaded else getattr(e, "device_pref", None) or ("cuda" if self.monitor and self.monitor.last else "cpu")

    def _parts(self, chunks: list[dict], voice_id: str, s: dict) -> list[dict]:
        out = []
        for c in chunks:
            if (c.get("instruct") or "").startswith("sfx:"):
                continue
            vid = c.get("voice_id") or voice_id
            e = self._engine_of(vid)
            out.append({"engine": e, "device": self._device(e), "steps": int(s.get("num_step", 32)) if e == "omnivoice" else 0, "voice_id": vid,
                        "speed": float(c.get("speed") or s.get("speed", 0.9)), "chars": len(c["synth_text"] or "")})
        return out

    def estimate(self, chunks: list[dict], voice_id: str, s: dict) -> dict:
        parts = self._parts(chunks, voice_id, s)
        loaded = all(self.hub.get(e).status().loaded for e in {p["engine"] for p in parts})
        how = quality.mode(s)
        r = self.eta.work(parts, loaded=loaded, verify=how != "off", retakes=self._retakes(s) if how == "old" else quality.extra(s), every=how == "max")
        r["audio_s"] = round(r["audio_s"] + sum((c.get("pause_after_ms") or 0) for c in chunks[:-1]) / 1000, 1)
        return r

    def left(self, gid: str) -> dict | None:
        """What is still to do for a job: work, speech, and the wait before it starts."""
        g = self.db.q("SELECT id, voice_id, settings, status FROM generations WHERE id=?", (gid,))
        if not g or g[0]["status"] not in ("queued", "running", "paused", "scheduled"):
            return None
        if gid == self.current and gid in self.outlook:
            o = self.outlook[gid]
            gone = time.time() - o["at"]
            return o | {k: round(max(0.0, o[k] - gone), 1) for k in ("low_s", "mid_s", "high_s")} | {"wait_s": 0, "at": time.time()}
        ch = self.db.q("SELECT * FROM chunks WHERE generation_id=? AND status!='done' ORDER BY idx", (gid,))
        r = self.estimate(ch, g[0]["voice_id"], json.loads(g[0]["settings"] or "{}")) | {"at": time.time()}
        wait = 0.0
        if g[0]["status"] == "queued":
            with self.q.mutex:
                line = [x for x in (self.current, self.waiting, *self.q.queue) if x]
            for x in line[: line.index(gid)] if gid in line else []:
                o = self.left(x)
                wait += o["mid_s"] if o else 0
        return r | {"wait_s": round(wait, 1)}

    def _worker(self) -> None:
        while True:
            gid = self.q.get()
            self.waiting = gid
            asked = held = time.time()
            first = True
            while True:
                g = self.db.q("SELECT * FROM generations WHERE id=?", (gid,))
                if not g or g[0]["status"] in SETTLED:
                    break
                if gid in self.cancel:
                    self.cancel.discard(gid)
                    self.db.update("generations", {"id": gid}, {"status": "cancelled", "updated": now()})
                    break
                gpu = self._uses_gpu(g[0])
                if self._held(gpu):
                    time.sleep(0.2)
                    continue
                try:
                    self.lane.acquire("speech", 1.0, gpu)
                except Busy:
                    continue
                self.eta.grow(gid, **{"wait_s" if first else "hold_s": time.time() - (asked if first else held)})
                self.current, self.waiting = gid, None
                self.started = time.time()
                again = False
                try:
                    again = self._run(g[0], gpu)
                except Exception as e:  # keep worker alive
                    log.exception("job %s failed", gid)
                    self.db.update("generations", {"id": gid}, {"status": "failed", "error": str(e)[:500], "updated": now()})
                finally:
                    if self.db.q("SELECT status FROM generations WHERE id=?", (gid,))[0]["status"] != "done":
                        self.eta.grow(gid, wall_s=time.time() - self.started)
                    if again:
                        self.waiting = gid  # keeps its place at the head of the line
                    self.current = None
                    self.outlook.pop(gid, None)
                    self.lane.release("speech")
                if not again:
                    break
                held, first = time.time(), False
            self.waiting = None

    def _uses_gpu(self, g: dict) -> bool:
        vs = {r["voice_id"] or g["voice_id"] for r in self.db.q("SELECT DISTINCT voice_id FROM chunks WHERE generation_id=?", (g["id"],))}
        return any(self.hub.get(self._engine_of(v)).heavy and self._device(self._engine_of(v)) != "cpu" for v in vs)

    def _run(self, g: dict, gpu: bool = True) -> bool:
        """True: stopped at a safe point because of a hold and wants to go on later. Finished parts are already on the disk."""
        gid = g["id"]
        s = json.loads(g["settings"] or "{}")
        seed = g["seed"]
        self.db.update("generations", {"id": gid}, {"status": "running", "error": None, "updated": now()})
        voice_cache: dict[str, dict] = {}

        def vargs_for(vid: str, emotion: str) -> dict:
            k = f"{vid}|{emotion}"
            if k not in voice_cache:
                self._voice_args(vid, emotion)  # a deleted or quarantined voice is refused
                voice_cache[k] = self._frozen(g, s, vid, emotion)
            return voice_cache[k]
        chunks = self.db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
        t0 = time.perf_counter()
        todo = [c for c in chunks if not (c["status"] == "done" and c["audio_path"] and (self.data / c["audio_path"]).exists())]
        if not self.eta.stats(gid).get("started"):
            e = self.estimate(todo, g["voice_id"], s)
            self.eta.set(gid, started=time.time(), first_low=e["low_s"], first_high=e["high_s"], first_audio=e["audio_s"], chunks=len(chunks))
        for n, c in enumerate(todo):
            self.outlook[gid] = self.estimate(todo[n:], g["voice_id"], s) | {"at": time.time()}
            if gid in self.cancel:
                self.db.update("generations", {"id": gid}, {"status": "cancelled", "updated": now()})
                self.cancel.discard(gid)
                return False
            if why := self._held(gpu):
                self.db.update("generations", {"id": gid}, {"status": "paused", "error": why[:500], "updated": now()})
                self.db.x("UPDATE generations SET gen_seconds=COALESCE(gen_seconds,0)+? WHERE id=?", (round(time.perf_counter() - t0, 1), gid))
                return True
            vid = c.get("voice_id") or g["voice_id"]
            fx = c["instruct"][4:] if (c["instruct"] or "").startswith("sfx:") else None
            try:
                vargs = {"sfx": fx} if fx else vargs_for(vid, c.get("emotion") or "")
                company = self._company(chunks, c) if s.get("rhythm") == "heard" and not fx else [c]
                key = self._cache_key(c["synth_text"], vid, vargs, c, s, seed, company)
                rel = f"cache/chunks/{key}.wav"
                path = self.data / rel
                if fx and not path.exists():
                    sf.write(str(path), sfx.render(fx), SR, subtype="PCM_16")
                elif path.exists() and not fx:
                    item = self.db.q("SELECT sec FROM cache_items WHERE key=?", (key,))
                    self.db.x("UPDATE cache_items SET hits=hits+1 WHERE key=?", (key,))
                    revisions.known(self.db, gid, c["idx"], rel)
                    self.eta.grow(gid, cache_hits=1, cache_saved_s=item[0]["sec"] if item and item[0]["sec"] else 0)
                if not path.exists():
                    self._speak(g, c, s, vid, vargs, key, path, company)
                dur = sf.info(str(path)).duration
                self.db.update("chunks", {"generation_id": gid, "idx": c["idx"]},
                               {"status": "done", "audio_path": rel, "duration_s": round(dur, 3), "error": None})
                if not fx:
                    revisions.take(self.db, gid, c["idx"], rel, c)
            except Exception as e:
                msg = str(e)
                if is_oom(e):
                    msg = "Санах ой хүрэлцсэнгүй. Бэлэн болсон хэсгүүд хадгалагдсан. Бусад программаа хаагаад «Үргэлжлүүлэх» дарна уу."
                self.db.update("chunks", {"generation_id": gid, "idx": c["idx"]}, {"status": "failed", "error": msg[:500]})
                self.db.update("generations", {"id": gid}, {"status": "failed", "error": msg[:500], "updated": now()})
                return False
            done = self.db.q("SELECT COUNT(*) n FROM chunks WHERE generation_id=? AND status='done'", (gid,))[0]["n"]
            self.db.update("generations", {"id": gid}, {"progress": round(done / len(chunks), 4), "updated": now()})
        self._finalize(gid, s, time.perf_counter() - t0)
        return False

    def _speak(self, g: dict, c: dict, s: dict, vid: str, vargs: dict, key: str, path: Path, company: list[dict] = ()) -> None:
        """Renders one part. With `verify` it is listened to, and only a suspicious part is read again, at most `retakes` times."""
        gid, seed, name = g["id"], g["seed"], self._engine_of(vid)
        speed = float(c["speed"] or s.get("speed", 0.9))
        va = dict(vargs)
        if c["instruct"] and "instruct" in va:
            va["instruct"] = ", ".join(filter(None, [va["instruct"], c["instruct"]]))
        base = (seed + c["idx"] + 104729 * int(c.get("take") or 0)) if seed is not None else None
        spent, cold = [0.0], False
        eng = self.hub.use(name)
        if not eng.status().loaded:
            t = time.perf_counter()
            eng.load()
            cold = True
            self.eta.add("load", time.perf_counter() - t, gen_id=gid, engine=name, device=eng.status().device)
            self.eta.grow(gid, load_s=time.perf_counter() - t)

        how, heard, costs = quality.mode(s), s.get("rhythm") == "heard", []

        def breath() -> np.ndarray | None:
            """This sentence out of the paragraph spoken in one breath; None when it could not be cut apart with certainty. The other sentences wait for their turn in memory."""
            at, whole = (gid, company[0]["idx"], int(c.get("take") or 0), seed), " ".join(x["synth_text"] for x in company)
            if self._breath[0] != at:
                t, sd = time.perf_counter(), None if seed is None else seed + company[0]["idx"] + 104729 * at[2]
                w = synth_with_recovery(self.hub.use(name), whole, on_note=self._note, speed=speed, num_step=int(s.get("num_step", 32)), guidance_scale=float(s.get("guidance_scale", 2.0)), seed=sd,
                                        duration=pace_duration(whole, s, speed), language=s.get("language") or "mn", temperature=s.get("temperature"), **va)
                p = prosody.split(w, SR, [x["synth_text"] for x in company]) if looks_like_speech(w)[0] else None
                if p and any(loudness_of_speech(x) < FAINT for x in p):
                    p = None
                sec = time.perf_counter() - t
                self.eta.add("render", sec, gen_id=gid, engine=name, device=eng.status().device, steps=int(s.get("num_step", 32)), voice_id=vid, speed=speed, chars=len(whole), audio=len(w) / SR)
                self.eta.grow(gid, render_s=sec)
                spent[0] += sec
                self._breath = (at, p, sd, sec / len(company))
                if not p:
                    log.info("%s/%s: no certain place to cut, each sentence is read alone", gid, c["idx"])
            _, p, sd, sec = self._breath
            if not p:
                return None
            self.eta.grow(gid, takes=1)
            self.eta.set(gid, device=eng.status().device)
            costs.append((sd, round(sec, 2)))
            return prosody.tidy(p[c["idx"] - company[0]["idx"]], SR)

        def render(k: int, diff: dict | None = None) -> np.ndarray:
            if not k and len(company) > 1 and (w := breath()) is not None:
                return w
            t = time.perf_counter()
            pace = speed * (diff or {}).get("speed", 1)
            faint = []
            for attempt in range(3):  # retry degenerate output with a different seed
                sd = None if base is None else base + attempt * 7919 + k * 15485863 % 2**30
                wav = synth_with_recovery(self.hub.use(name), c["synth_text"], on_note=self._note, speed=pace, num_step=int(s.get("num_step", 32)),
                                          guidance_scale=float((diff or {}).get("guidance_scale") or s.get("guidance_scale", 2.0)), seed=sd, duration=pace_duration(c["synth_text"], s, pace),
                                          language=s.get("language") or "mn", temperature=s.get("temperature"), **va)
                ok, why = looks_like_speech(wav)
                if ok and heard and name in LEAST and "whisper" not in (va.get("instruct") or "") and (db := loudness_of_speech(wav)) < FAINT:
                    faint.append((db, attempt, wav, sd))  # almost nothing is heard; a quiet voice is still a voice, so the clearest of three stays and nothing fails
                    log.warning("chunk %s/%s is nearly silent (%.0f dB), attempt %d", gid, c["idx"], db, attempt + 1)
                    if attempt < 2:
                        continue
                if ok:
                    break
                log.warning("chunk %s/%s degenerate output (%s), attempt %d", gid, c["idx"], why, attempt + 1)
            else:
                if not faint:
                    raise RuntimeError(f"Engine яриа үүсгэж чадсангүй: {why}. Өөр хоолой эсвэл seed туршина уу.")
            if len(faint) and (not ok or loudness_of_speech(wav) < FAINT):
                _, _, wav, sd = max(faint, key=lambda x: x[0])
            sec = time.perf_counter() - t
            spent[0] += sec
            dev = eng.status().device
            if not (cold and k == 0 and name != "omnivoice"):  # VITS loads its speaker weights during the first part
                self.eta.add("render", sec, gen_id=gid, engine=name, device=dev, steps=int(s.get("num_step", 32)) if name == "omnivoice" else 0, voice_id=vid, speed=speed, chars=len(c["synth_text"]), audio=len(wav) / SR)
            self.eta.grow(gid, render_s=sec, takes=1)
            self.eta.set(gid, device=dev)
            costs.append((sd, round(sec, 2)))
            return prosody.tidy(wav, SR) if heard else wav
        listen = s.get("verify") and (s.get("language") or "mn") == "mn"
        reports: list[dict] = []

        def check(w: np.ndarray) -> float | None:
            t = time.perf_counter()
            r = self.checker.report(w, c["synth_text"])
            sec = time.perf_counter() - t
            reports.append((r or {}) | {"wav": w})
            if r:
                self.eta.add("listen", sec, gen_id=gid, engine=name, audio=len(w) / SR)
                self.eta.grow(gid, listen_s=sec)
            return r and r["score"]
        if how in ("critical", "smart", "max"):
            wav = self._readings(gid, c, s, how, render, reports, name)
        else:
            wav, err, used = verify.best_take(render, check, 1 + self._retakes(s) if listen else 1)
            if listen and not reports:
                err = check(wav)
        tmp = path.with_suffix(".tmp.wav")
        sf.write(str(tmp), wav, SR, subtype="PCM_16")
        swap(tmp, path)
        self.db.x("INSERT OR REPLACE INTO cache_items (key,sec,voice_id,created) VALUES (?,?,?,?)", (key, round(spent[0], 2), vid, now()))
        if not reports:
            revisions.take(self.db, gid, c["idx"], f"cache/chunks/{key}.wav", c, seed=costs[-1][0], sec=costs[-1][1])
        for k, r in enumerate(reports):
            chosen = r["wav"] is wav
            rel = f"cache/chunks/{key}.wav"
            if not chosen:  # the other readings stay available for comparison
                rel = f"cache/chunks/{key}-{k}.wav"
                sf.write(str(self.data / rel), r["wav"], SR, subtype="PCM_16")
            cost = costs[k] if k < len(costs) else (None, None)
            revisions.take(self.db, gid, c["idx"], rel, c, "" if chosen and not k else "auto", cost[0], cost[1], r.get("why", ""))
            if r.get("score") is not None or r.get("flags"):
                revisions.checked(self.db, gid, c["idx"], rel, r)

    def _readings(self, gid: str, c: dict, s: dict, how: str, render, reports: list[dict], engine: str) -> np.ndarray:
        """Reads the part, looks at the result, and reads again as far as the chosen way of working wants it. Every reading is kept."""
        mn = (s.get("language") or "mn") == "mn"
        for k in range(1 + quality.extra(s)):
            if k and gid in self.cancel:
                break
            last = reports[-1] if reports else None
            try:
                w = render(k, quality.change(k, last, s))
            except Exception:
                if not reports or how == "max" and len(reports) < 1:
                    raise
                log.warning("extra reading of %s/%s failed, the earlier one stays", gid, c["idx"], exc_info=True)
                break
            r = {**self.inspect(w, c["synth_text"], mn, gid, engine), "wav": w, "why": ", ".join(defects.FLAGS[x] for x in (last or {}).get("flags", []) if x in defects.FLAGS)}
            reports.append(r)
            if not quality.again(how, r):
                break
        return reports[quality.best(reports)]["wav"]

    def inspect(self, w: np.ndarray, text: str, listen: bool = True, gid: str | None = None, engine: str = "all") -> dict:
        """Sound and words together. Without the recogniser the sound is still judged, and that nobody listened is said, not counted against the audio."""
        r = defects.sound(w, SR, text)
        if not listen or len(verify.letters(text)) < 4:
            return r
        t = time.perf_counter()
        try:
            h = self.checker.report(w, text, SR) if "silent" not in r["flags"] else {"score": 1.0, "wer": 1.0, "heard": "", "asr": None}
        except Exception:
            log.warning("recognition failed", exc_info=True)
            h = None
        if gid and h:
            self.eta.add("listen", time.perf_counter() - t, gen_id=gid, engine=engine, audio=len(w) / SR)
            self.eta.grow(gid, listen_s=time.perf_counter() - t)
        if not h:
            return r | {"flags": r["flags"] + ["not_heard"]}
        ws = defects.words(text, h["heard"]) if h["heard"] else ["silent"]
        return r | {"score": h["score"], "wer": h["wer"], "heard": h["heard"], "asr": h.get("asr"), "flags": list(dict.fromkeys(r["flags"] + ws))}

    def finish(self, gid: str) -> None:
        """Joins the parts again after an edit that needs no new speech."""
        with self._fin:
            self._finalize(gid, json.loads(self.db.q("SELECT settings FROM generations WHERE id=?", (gid,))[0]["settings"] or "{}"), 0.0)

    def _finalize(self, gid: str, s: dict, elapsed: float) -> None:
        t0 = time.perf_counter()
        chunks = self.db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
        heard = s.get("rhythm") == "heard"
        parts, spans = [], []
        pos = 0
        for c in chunks:
            wav, _ = sf.read(str(self.data / c["audio_path"]), dtype="float32")
            if c.get("gain_db"):
                wav = wav * (10 ** (float(c["gain_db"]) / 20))
            parts.append((wav, int(c["pause_after_ms"] or 0)))
        if heard:  # only the silence that is missing is added
            parts = [(w, prosody.missing_gap(w, parts[i + 1][0], SR, ms) if i + 1 < len(parts) else 0) for i, (w, ms) in enumerate(parts)]
            for c, (_, ms) in zip(chunks, parts):
                if c.get("gap_ms") != ms:
                    self.db.update("chunks", {"generation_id": gid, "idx": c["idx"]}, {"gap_ms": ms})
        for c, (wav, ms) in zip(chunks, parts):
            spans.append((c.get("speaker"), pos, wav))
            pos += len(wav) + (SR * ms // 1000 if heard else int(SR * ms / 1000))
        mix = prosody.join(parts, SR) if heard else concat(parts)
        peak = float(np.max(np.abs(mix))) or 1.0
        g_lin = (10 ** (-1.0 / 20)) / peak * (10 ** (float(s.get("volume_db", 0.0)) / 20))
        y = np.clip(mix * g_lin, -1, 1).astype(np.float32)
        if s.get("pitch"):
            y = self.pitch(y, float(s["pitch"]))
        raw = self.data / f"outputs/{gid}_raw.wav"
        if s.get("master") in master.PRESETS:
            sf.write(str(raw), y, SR, subtype="PCM_16")  # what was spoken, before any filter
            y, info = master.master(y, SR, s["master"], frozenset(s.get("master_off") or ()), s.get("lufs"))
            self.db.x("INSERT OR REPLACE INTO gen_sound VALUES (?,?,?)", (gid, dumps(info), now()))
        else:
            raw.unlink(missing_ok=True)
            self.db.x("DELETE FROM gen_sound WHERE gen_id=?", (gid,))
            if s.get("lufs"):
                y = master.to_loudness(y, SR, float(s["lufs"])) if heard else loudness.to_target(y, SR, float(s["lufs"]))
            elif heard:  # the level between two samples counts too: until V2.4 it could pass full scale
                over = master.true_peak(y) + 1.0
                y = y * 10 ** (-over / 20) if over > 0 and len(y) else y
        rel = f"outputs/{gid}.wav"
        out = self.data / rel
        sf.write(str(out.with_suffix(".tmp")), y, SR, subtype="PCM_16", format="WAV")
        out.with_suffix(".tmp").replace(out)
        # separate, time-aligned track per speaker (same gain as the mix)
        speakers = sorted({sp for sp, _, _ in spans if sp})
        for si, sp in enumerate(speakers):
            tr = np.zeros(len(y), dtype=np.float32)
            for name, start, wav in spans:
                if name == sp:
                    end = min(len(tr), start + len(wav))
                    tr[start:end] = np.clip(wav[: end - start] * g_lin, -1, 1)
            sf.write(str(self.data / f"outputs/{gid}_track{si}.wav"), tr, SR, subtype="PCM_16")
        prev = self.db.q("SELECT gen_seconds FROM generations WHERE id=?", (gid,))[0]["gen_seconds"] or 0
        sec = time.perf_counter() - t0
        self.eta.add("finish", sec, gen_id=gid, engine="all", audio=len(y) / SR)
        st = self.eta.stats(gid)
        p = self.monitor.peak(st["started"]) if self.monitor and st.get("started") else {}
        self.eta.grow(gid, finish_s=sec, wall_s=time.time() - self.started if self.current == gid else 0)
        self.eta.set(gid, finished=time.time(), chunks=len(chunks), max_temp_c=p.get("max_temp_c"), peak_vram_mb=p.get("peak_vram_mb"))
        revisions.commit(self.db, gid, file_sha(self.data / rel))
        # last: whoever sees "done" also sees the numbers and the history
        self.db.update("generations", {"id": gid}, {
            "status": "done", "progress": 1.0, "output_path": rel, "duration_s": round(len(y) / SR, 2),
            "file_size": (self.data / rel).stat().st_size, "gen_seconds": round(prev + elapsed, 1), "updated": now()})
        if elapsed:
            self.on_done(gid, self.data / rel)

