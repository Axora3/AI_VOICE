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

from mn_layer.chunker import chunk_text
from mn_layer.dictionary import PronunciationDictionary
from mn_layer.normalize import spell_latin
from mn_layer.tags import parse_tagged

from .db import DB, dumps, new_id, now
from . import loudness, sfx, verify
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


class JobManager:
    def __init__(self, db: DB, hub, data_dir: Path, global_dict: PronunciationDictionary):
        self.db, self.hub, self.data = db, hub, data_dir
        self.gdict = global_dict
        self.out_dir = data_dir / "outputs"
        self.cache_dir = data_dir / "cache" / "chunks"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.q: queue.Queue[str] = queue.Queue()
        self.cancel: set[str] = set()
        self.current: str | None = None
        self.started: float | None = None
        self.notice: dict | None = None  # last memory-recovery message for the UI
        self.hub.set_note(self._note)
        self.pitch = lambda y, semitones: y  # app.py: FFmpeg rubberband
        self.on_done = lambda gid, path: None
        self.checker = verify.Checker()
        self.paused = False  # batch queue pause: worker finishes the current chunk, then waits
        # crash recovery: anything left running becomes paused (resumable)
        self.db.x("UPDATE generations SET status='paused' WHERE status IN ('running','queued')")
        threading.Thread(target=self._worker, daemon=True, name="mvs-gpu-worker").start()

    # ------------------------------------------------------------- creation
    def project_dict(self, project_id: str | None) -> PronunciationDictionary | None:
        if not project_id:
            return None
        p = self.data / "projects" / project_id / "dictionary.json"
        return PronunciationDictionary(p) if p.exists() else None

    def prepare(self, text: str, project_id: str | None = None, engine: str = "omnivoice", emotions=frozenset(), language: str = "mn") -> dict:
        """Original -> normalized -> dictionary -> tag segments (no audio)."""
        from mn_layer.dictionary import apply_with_normalizer, merged
        d = merged(self.gdict, self.project_dict(project_id))
        parsed = parse_tagged(text, engine, emotions)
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
        return {"segments": segs, "normalized": normalized, "changes": changes, "warnings": warnings,
                "used_tags": parsed.used}

    def create(self, *, text: str, voice: dict, settings: dict, project_id: str | None = None,
               name: str | None = None, variant_of: str | None = None, seed: int | None = None) -> str:
        if not text.strip():
            raise ValueError("Бичвэр хоосон байна")
        if len(text) > 200_000:
            raise ValueError("Бичвэр хэт урт (200,000 тэмдэгтээс их)")
        engine = voice.get("engine") or "omnivoice"
        self.hub.get(engine)
        prep = self.prepare(text, project_id, engine, self.emotions(voice["id"]), settings.get("language") or "mn")
        gid = new_id()
        max_chars = min(int(settings.get("max_chars", 260)), MAX_CHARS.get(engine, 600))
        idx = 0
        rows = []
        for seg in prep["segments"]:
            if seg["silence_before_ms"] and rows:
                rows[-1]["pause_after_ms"] += seg["silence_before_ms"]
            if seg["sfx"]:
                rows.append(self._sfx_row(gid, idx, seg["sfx"]))
                idx += 1
                continue
            if not seg["synth"]:
                continue
            for c in chunk_text(seg["synth"], max_chars=max_chars,
                                sentence_pause_ms=int(settings.get("sentence_pause_ms", 250)),
                                paragraph_pause_ms=int(settings.get("paragraph_pause_ms", 700))):
                rows.append({"generation_id": gid, "idx": idx, "text": c.text, "synth_text": c.text,
                             "pause_after_ms": c.pause_after_ms, "speed": seg["speed"],
                             "instruct": ", ".join(seg["instruct"]) if seg["instruct"] else None,
                             "emotion": seg["emotion"] or None, "status": "pending"})
                idx += 1
            if not seg.get("ends_paragraph", True):  # a mark in the middle of a paragraph is not a paragraph break
                rows[-1]["pause_after_ms"] = int(settings.get("sentence_pause_ms", 250)) if re.search(r"[.!?…][\"')»]*$", seg["synth"]) else 80
        if not rows:
            raise ValueError("Уншиж болох бичвэр үлдсэнгүй (зөвхөн tag байсан уу?)")
        self.db.insert("generations", {
            "id": gid, "name": name or text.strip()[:40], "project_id": project_id, "voice_id": voice["id"],
            "engine": engine, "original_text": text, "normalized_text": prep["normalized"],
            "settings": dumps({**settings, "warnings": prep["warnings"]}), "status": "queued", "progress": 0,
            "license": voice.get("license") or "CC-BY-NC", "variant_of": variant_of, "seed": seed,
            "created": now(), "updated": now()})
        for r in rows:
            self.db.insert("chunks", r)
        self.q.put(gid)
        return gid

    @staticmethod
    def _sfx_row(gid: str, idx: int, name: str) -> dict:
        return {"generation_id": gid, "idx": idx, "text": f"[{name}]", "synth_text": "", "pause_after_ms": 150, "speed": None, "instruct": "sfx:" + name, "status": "pending"}

    def emotions(self, voice_id: str) -> frozenset:
        return frozenset(r["tag"] for r in self.db.q("SELECT tag FROM voice_refs WHERE voice_id=?", (voice_id,)))

    def create_dialogue(self, *, lines: list[dict], speakers: dict[str, dict], settings: dict,
                        project_id: str | None = None, name: str | None = None, seed: int | None = None) -> str:
        """lines: [{speaker, text}], speakers: {name: {voice_id, speed, volume_db, pause_ms}}.
        Each line keeps its own voice; a speaker can later be re-rendered alone."""
        if not lines:
            raise ValueError("Харилцан яриа хоосон байна")
        gid = new_id()
        rows, idx, originals, norm, used = [], 0, [], [], set()
        for ln in lines:
            sp = speakers.get(ln["speaker"])
            if not sp or not sp.get("voice_id"):
                raise ValueError(f"'{ln['speaker']}' яригчид хоолой сонгоогүй байна")
            engine = self._engine_of(sp["voice_id"])
            used.add(engine)
            tone = f"[{sp['tone']}] " if sp.get("tone") else ""  # the speaker's own default tone
            prep = self.prepare(tone + ln["text"], project_id, engine, self.emotions(sp["voice_id"]))
            originals.append(f"{ln['speaker']}: {ln['text']}")
            for seg in prep["segments"]:
                if seg["silence_before_ms"] and rows:
                    rows[-1]["pause_after_ms"] += seg["silence_before_ms"]
                if seg["sfx"]:
                    rows.append(self._sfx_row(gid, idx, seg["sfx"]) | {"voice_id": sp["voice_id"], "speaker": ln["speaker"], "gain_db": float(sp.get("volume_db", 0.0)), "line": ln.get("line")})
                    idx += 1
                    continue
                if not seg["synth"]:
                    continue
                norm.append(seg["synth"])
                for c in chunk_text(seg["synth"], max_chars=min(int(settings.get("max_chars", 260)), MAX_CHARS.get(engine, 600)),
                                    sentence_pause_ms=int(settings.get("sentence_pause_ms", 250)),
                                    paragraph_pause_ms=int(settings.get("sentence_pause_ms", 250))):
                    rows.append({"generation_id": gid, "idx": idx, "text": c.text, "synth_text": c.text,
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

    def enqueue(self, gid: str, only_failed: bool = True, chunk_idx: list[int] | None = None) -> None:
        if chunk_idx:
            # explicit regenerate = new take (new seed) so the cache does not return the old audio
            for i in chunk_idx:
                self.db.x("UPDATE chunks SET status='pending', error=NULL, take=COALESCE(take,0)+1 WHERE generation_id=? AND idx=?", (gid, int(i)))
        elif not only_failed:
            self.db.x("UPDATE chunks SET status='pending' WHERE generation_id=?", (gid,))
        else:
            self.db.x("UPDATE chunks SET status='pending', error=NULL WHERE generation_id=? AND status!='done'", (gid,))
        self.db.update("generations", {"id": gid}, {"status": "queued", "error": None, "updated": now()})
        self.cancel.discard(gid)
        self.q.put(gid)

    def _note(self, msg: str) -> None:
        self.notice = {"text": msg, "at": time.time()}

    def request_cancel(self, gid: str) -> None:
        self.cancel.add(gid)
        self.db.x("UPDATE generations SET status='cancelled', updated=? WHERE id=? AND status='queued'", (now(), gid))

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

    def _cache_key(self, text: str, vargs: dict, chunk: dict, s: dict, seed) -> str:
        blob = json.dumps([text, vargs, chunk.get("speed"), chunk.get("instruct"), chunk.get("take") or 0, s.get("speed"),
                           s.get("num_step"), s.get("guidance_scale"), s.get("pace_cps") or 0, seed] + [f"{k}={s[k]}" for k in ("language", "temperature", "verify") if s.get(k) not in (None, "", "mn", 5, 5.0, False)], ensure_ascii=False, sort_keys=True)
        return hashlib.sha1(blob.encode()).hexdigest()[:20]

    def _worker(self) -> None:
        while True:
            while self.paused:
                time.sleep(0.5)
            gid = self.q.get()
            g = self.db.q("SELECT * FROM generations WHERE id=?", (gid,))
            if not g or g[0]["status"] in ("cancelled", "done"):
                continue
            g = g[0]
            self.current = gid
            self.started = time.time()
            try:
                self._run(g)
            except Exception as e:  # keep worker alive
                log.exception("job %s failed", gid)
                self.db.update("generations", {"id": gid}, {"status": "failed", "error": str(e)[:500], "updated": now()})
            finally:
                self.current = None

    def _run(self, g: dict) -> None:
        gid = g["id"]
        s = json.loads(g["settings"] or "{}")
        seed = g["seed"]
        self.db.update("generations", {"id": gid}, {"status": "running", "updated": now()})
        voice_cache: dict[str, dict] = {}

        def vargs_for(vid: str, emotion: str) -> dict:
            k = f"{vid}|{emotion}"
            if k not in voice_cache:
                voice_cache[k] = self._voice_args(vid, emotion)
            return voice_cache[k]
        chunks = self.db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
        t0 = time.perf_counter()
        for c in chunks:
            if self.paused:
                self.db.update("generations", {"id": gid}, {"status": "paused", "updated": now()})
                self.q.put(gid)  # resumes automatically when the queue is unpaused
                return
            if gid in self.cancel:
                self.db.update("generations", {"id": gid}, {"status": "cancelled", "updated": now()})
                self.cancel.discard(gid)
                return
            if c["status"] == "done" and c["audio_path"] and (self.data / c["audio_path"]).exists():
                continue
            vid = c.get("voice_id") or g["voice_id"]
            fx = c["instruct"][4:] if (c["instruct"] or "").startswith("sfx:") else None
            vargs = {"sfx": fx} if fx else vargs_for(vid, c.get("emotion") or "")
            key = self._cache_key(c["synth_text"], vargs, c, s, seed)
            rel = f"cache/chunks/{key}.wav"
            path = self.data / rel
            try:
                if fx and not path.exists():
                    sf.write(str(path), sfx.render(fx), SR, subtype="PCM_16")
                if not path.exists():
                    speed = float(c["speed"] or s.get("speed", 0.9))
                    va = dict(vargs)
                    if c["instruct"] and "instruct" in va:
                        va["instruct"] = ", ".join(filter(None, [va["instruct"], c["instruct"]]))
                    base = (seed + c["idx"] + 104729 * int(c.get("take") or 0)) if seed is not None else None
                    def render(k: int) -> np.ndarray:
                        for attempt in range(3):  # retry degenerate output with a different seed
                            sd = None if base is None else base + attempt * 7919 + k * 15485863 % 2**30
                            wav = synth_with_recovery(self.hub.use(self._engine_of(vid)), c["synth_text"], on_note=self._note, speed=speed, num_step=int(s.get("num_step", 32)),
                                                      guidance_scale=float(s.get("guidance_scale", 2.0)), seed=sd, duration=pace_duration(c["synth_text"], s, speed),
                                                      language=s.get("language") or "mn", temperature=s.get("temperature"), **va)
                            ok, why = looks_like_speech(wav)
                            if ok:
                                return wav
                            log.warning("chunk %s/%s degenerate output (%s), attempt %d", gid, c["idx"], why, attempt + 1)
                        raise RuntimeError(f"Engine яриа үүсгэж чадсангүй: {why}. Өөр хоолой эсвэл seed туршина уу.")
                    takes = 4 if s.get("verify") and (s.get("language") or "mn") == "mn" else 1
                    wav, err, used = verify.best_take(render, lambda w: self.checker.error(w, c["synth_text"]), takes)
                    if takes > 1:
                        log.info("chunk %s/%s: %d takes, kept error %s", gid, c["idx"], used, err)
                    tmp = path.with_suffix(".tmp.wav")
                    sf.write(str(tmp), wav, SR, subtype="PCM_16")
                    tmp.replace(path)
                dur = sf.info(str(path)).duration
                self.db.update("chunks", {"generation_id": gid, "idx": c["idx"]},
                               {"status": "done", "audio_path": rel, "duration_s": round(dur, 2), "error": None})
            except Exception as e:
                msg = str(e)
                if is_oom(e):
                    msg = "Санах ой хүрэлцсэнгүй. Бэлэн болсон хэсгүүд хадгалагдсан. Бусад программаа хаагаад «Үргэлжлүүлэх» дарна уу."
                self.db.update("chunks", {"generation_id": gid, "idx": c["idx"]}, {"status": "failed", "error": msg[:500]})
                self.db.update("generations", {"id": gid}, {"status": "failed", "error": msg[:500], "updated": now()})
                return
            done = self.db.q("SELECT COUNT(*) n FROM chunks WHERE generation_id=? AND status='done'", (gid,))[0]["n"]
            self.db.update("generations", {"id": gid}, {"progress": round(done / len(chunks), 4), "updated": now()})
        self._finalize(gid, s, time.perf_counter() - t0)

    def _finalize(self, gid: str, s: dict, elapsed: float) -> None:
        chunks = self.db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (gid,))
        parts, spans = [], []
        pos = 0
        for c in chunks:
            wav, _ = sf.read(str(self.data / c["audio_path"]), dtype="float32")
            if c.get("gain_db"):
                wav = wav * (10 ** (float(c["gain_db"]) / 20))
            parts.append((wav, int(c["pause_after_ms"] or 0)))
            spans.append((c.get("speaker"), pos, wav))
            pos += len(wav) + int(SR * int(c["pause_after_ms"] or 0) / 1000)
        mix = concat(parts)
        peak = float(np.max(np.abs(mix))) or 1.0
        g_lin = (10 ** (-1.0 / 20)) / peak * (10 ** (float(s.get("volume_db", 0.0)) / 20))
        y = np.clip(mix * g_lin, -1, 1).astype(np.float32)
        if s.get("pitch"):
            y = self.pitch(y, float(s["pitch"]))
        if s.get("lufs"):
            y = loudness.to_target(y, SR, float(s["lufs"]))
        rel = f"outputs/{gid}.wav"
        sf.write(str(self.data / rel), y, SR, subtype="PCM_16")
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
        self.db.update("generations", {"id": gid}, {
            "status": "done", "progress": 1.0, "output_path": rel, "duration_s": round(len(y) / SR, 2),
            "file_size": (self.data / rel).stat().st_size, "gen_seconds": round(prev + elapsed, 1), "updated": now()})
        self.on_done(gid, self.data / rel)
