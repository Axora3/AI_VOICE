"""One ZIP with everything: each line as a file, the whole film as one timed track, a track for every character, subtitles, the project and a quality report.

Long films are written block by block: nothing longer than BLOCK seconds is ever in memory, and the ZIP takes its files from the disk (ZIP64). A sample's place is counted from the
start of the film for every line, never from the line before. What is missing is named, and then the result is not called complete."""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

from .cinema_script import name_key, stamp

VERSION = 1            # MVS_PROJECT_VERSION
BLOCK = 20             # seconds
LATIN = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "ө": "u", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ү": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "y", "ь": "i", "э": "e", "ю": "yu", "я": "ya"}
OPTIONS = {"format": "wav", "rate": 48000, "stereo": False, "clips": True, "stems": True, "master": True, "mp3": True, "subtitles": True, "metadata": True, "quality": True, "otio": True, "duration_ms": 0}


def slug(name: str, used: set | None = None) -> str:
    s = re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", "".join(LATIN.get(c, c) for c in name.lower()))).strip("_").upper()[:32] or "CHARACTER"
    k, base = 2, s
    while used is not None and s in used:
        s, k = f"{base}_{k}", k + 1
    if used is not None:
        used.add(s)
    return s


def at(ms: int, rate: int) -> int:
    return (ms * rate + 500) // 1000


def clip_name(n: int, start_ms: int, who: str) -> str:
    return f"{n:03}_{stamp(start_ms).replace(':', '-').replace('.', '-')}_{who}"


def resampled(src: Path, dst: Path, rate: int) -> None:
    """The clip at the rate of the film track, mono, 16 bit. Kept beside the clip, so a second export is quick."""
    if dst.exists():
        return
    w, sr = sf.read(str(src), dtype="float32")
    if sr != rate:
        import torch
        import torchaudio
        w = torchaudio.functional.resample(torch.from_numpy(w.copy()), sr, rate).numpy()
    tmp = dst.with_suffix(".part")
    sf.write(str(tmp), np.clip(w, -1, 1), rate, subtype="PCM_16", format="WAV")
    tmp.replace(dst)


def track(dst: Path, items: list[tuple[int, Path]], total_ms: int, rate: int, stereo: bool = False, gain: float = 1.0, stop=lambda: False) -> float:
    """Writes silence and clips from the first to the last sample of the film. Returns the highest peak before `gain`."""
    n, size, top, files = at(total_ms, rate), BLOCK * rate, 0.0, []
    for s, f in items:
        files.append((at(s, rate), at(s, rate) + sf.info(str(f)).frames, f))
    files.sort(key=lambda x: x[0])
    with sf.SoundFile(str(dst), "w", rate, 2 if stereo else 1, "PCM_16", format="FLAC" if dst.suffix == ".flac" else "RF64" if n * 2 * (2 if stereo else 1) > 4_000_000_000 else "WAV") as out:
        for a in range(0, n, size):
            if stop():
                raise InterruptedError
            b = min(n, a + size)
            y = np.zeros(b - a, np.float32)
            for s, e, f in files:
                if s >= b:
                    break
                if e > a:
                    lo, hi = max(a, s), min(b, e)
                    w, _ = sf.read(str(f), start=lo - s, stop=hi - s, dtype="float32")
                    y[lo - a: lo - a + len(w)] += w
            top = max(top, float(np.abs(y).max()) if len(y) else 0.0)
            y = np.clip(y * gain, -1, 1)
            out.write(np.stack([y, y], 1) if stereo else y)
    return top


def ff(exe: str, *args: str) -> None:
    r = subprocess.run([exe, "-nostdin", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError("FFmpeg: " + r.stderr.decode("utf-8", "replace")[-300:])


def cues(L: list[dict], C: dict, names: bool = False) -> list[tuple[int, int, str]]:
    out = []
    for x in sorted((x for x in L if x["text"].strip() and x["start_ms"] is not None), key=lambda x: x["start_ms"]):
        b = x["end_ms"] if x["end_ms"] and x["end_ms"] > x["start_ms"] else x["start_ms"] + max(700, (x["fit"] or {}).get("ms", 1500))
        out.append((x["start_ms"], b, (f"{C[x['char_id']]['name']}: " if names and x["char_id"] in C else "") + x["text"].strip()))
    return out


def srt(q) -> str:
    return "\n".join(f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{t}\n" for i, (a, b, t) in enumerate(q, 1))


def vtt(q) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{stamp(a)} --> {stamp(b)}\n{t.replace('&', '&amp;').replace('<', '&lt;')}\n" for a, b, t in q)


def otio(name: str, tracks: dict[str, list], rate: int) -> dict:
    """OpenTimelineIO 0.17 JSON written by hand. The file is well formed; no editing program has opened it yet (docs/V25_EXPORT_GUIDE.md)."""
    t = lambda ms: {"OTIO_SCHEMA": "RationalTime.1", "rate": 1000.0, "value": float(ms)}
    span = lambda a, d: {"OTIO_SCHEMA": "TimeRange.1", "start_time": t(a), "duration": t(d)}
    kids = []
    for who, items in tracks.items():
        row, pos = [], 0
        for s, ms, rel, text in sorted(items):
            if s > pos:
                row.append({"OTIO_SCHEMA": "Gap.1", "name": "", "metadata": {}, "source_range": span(0, s - pos), "effects": [], "markers": []})
            elif s < pos:   # two lines of one person on top of each other cannot stand in one row
                continue
            row.append({"OTIO_SCHEMA": "Clip.2", "name": Path(rel).stem, "metadata": {"text": text}, "source_range": span(0, ms), "effects": [], "markers": [], "active_media_reference_key": "DEFAULT_MEDIA",
                        "media_references": {"DEFAULT_MEDIA": {"OTIO_SCHEMA": "ExternalReference.1", "name": "", "metadata": {}, "available_range": span(0, ms), "target_url": rel}}})
            pos = s + ms
        kids.append({"OTIO_SCHEMA": "Track.1", "name": who, "kind": "Audio", "metadata": {}, "children": row, "source_range": None, "effects": [], "markers": []})
    return {"OTIO_SCHEMA": "Timeline.1", "name": name, "metadata": {"mongol_voice_studio": VERSION}, "global_start_time": None, "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "tracks", "children": kids, "metadata": {}, "source_range": None, "effects": [], "markers": []}}


def need(L: list[dict], people: int, total_ms: int, o: dict) -> int:
    """Bytes that writing may take, on the high side: work files and the ZIP stand on the disk at the same time."""
    b = o["rate"] * 2 * (2 if o["stereo"] else 1)
    speech = sum((x["fit"] or {}).get("file_ms", 0) for x in L) / 1000 * o["rate"] * 2
    full = total_ms / 1000 * b
    return int(2.2 * (speech + (full * 1.15 if o["master"] else 0) + (full * people if o["stems"] else 0) * (.6 if o["format"] == "flac" else 1)) + 20_000_000)


def total(e: dict, L: list[dict], o: dict) -> int:
    """Length of the film: the video, what the user said, or the last end in the script. Never shorter than the last spoken word."""
    last = max([v for x in L if not x["dup_of"] for v in (x["end_ms"], (x["start_ms"] or 0) + ((x["fit"] or {}).get("file_ms") or 0) if x["cur"] >= 0 else 0) if v] or [0])
    if e["video"] and e["video"].get("duration_ms"):
        return int(e["video"]["duration_ms"])
    return max(int(o.get("duration_ms") or 0), 0) or max(e["duration_ms"] or 0, last)


def build(cin, eid: str, opts: dict, work: Path, say=lambda p, t: None, stop=lambda: False) -> dict:
    """-> {"file", "complete", "missing", ...}. Everything is made in `work`, checked, and only then given its name."""
    from . import master
    o = OPTIONS | {k: v for k, v in opts.items() if k in OPTIONS}
    e, exe = cin.ep(eid), cin.ffmpeg()
    if o["mp3"] or o["format"] == "mp3":
        if not exe:
            raise RuntimeError("FFmpeg олдсонгүй. MP3-ийг унтраагаад дахин оролдоно уу")
    series = cin.db.q("SELECT name FROM cinema_series WHERE id=?", (e["series_id"],))[0]["name"]
    L = [x for x in cin.lines(eid)]
    live = [x for x in L if not x["dup_of"]]
    C = {c["id"]: c for c in cin.chars(e["series_id"]) if any(x["char_id"] == c["id"] for x in L)}
    length, rate, ext = total(e, live, o), int(o["rate"]), o["format"]
    if length <= 0:
        raise ValueError("Киноны урт тодорхойгүй: цагтай мөр алга")
    free, want = shutil.disk_usage(work.parent).free, need(live, len(C), length, o)
    if free < want + 1_000_000_000:
        raise OSError(f"Дискний зай хүрэлцэхгүй. {want / 1e9:.1f} GB хэрэгтэй, {free / 1e9:.1f} GB сул байна")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    used, tag = set(), {}
    for c in C.values():
        tag[c["id"]] = slug(c["name"], used)
    say(2, "Яриануудыг бэлдэж байна")
    placed, missing, rows = [], [], []
    order = sorted(live, key=lambda x: (x["start_ms"] is None, x["start_ms"] or 0, x["n"]))
    for n, x in enumerate(order, 1):
        x["no"] = n
        r = cin.clip(x, C.get(x["char_id"]), e["settings"])
        why = cin.silent(x)
        if not r or x["start_ms"] is None:
            missing.append({"no": n, "id": x["id"], "start": stamp(x["start_ms"]) if x["start_ms"] is not None else "", "character": C[x["char_id"]]["name"], "text": x["text"] or x["original"], "why": {"song": "Дуулах хэсэг, аудио оруулаагүй", "sound": "Үг биш авиа, аудио оруулаагүй", "empty": "Ярианы үг алга"}.get(why, "Цаг алга" if r else "Аудио үүсээгүй")})
            continue
        f48 = r[0].with_name(f"{r[0].stem}_{rate}.wav")
        resampled(r[0], f48, rate)
        placed.append({"x": x, "wav": f48, "name": clip_name(n, x["start_ms"], tag[x["char_id"]]), "ms": sf.info(str(f48)).frames * 1000 // rate, "end": at(x["start_ms"], rate) + sf.info(str(f48)).frames})
        if stop():
            raise InterruptedError
    cut = [p["x"]["no"] for p in placed if p["end"] > at(length, rate)]
    root = re.sub(r"[^\w-]+", "_", f"{slug(series)}_{slug(e['name'])}").strip("_")[:80]
    files: list[tuple[str, Path | bytes]] = []
    coded = lambda src, dst: (shutil.copyfile(src, dst) if ext == "wav" and not o["stereo"] else ff(exe, "-i", str(src), *(["-ac", "2"] if o["stereo"] else []), *(["-b:a", "192k"] if ext == "mp3" else []), str(dst))) and None
    if o["clips"]:
        (work / "c").mkdir()
        for k, p in enumerate(placed):
            if ext == "wav" and not o["stereo"]:
                files.append((f"01_DIALOGUES/{p['name']}.wav", p["wav"]))
            else:
                d = work / "c" / f"{p['name']}.{ext}"
                coded(p["wav"], d)
                files.append((f"01_DIALOGUES/{d.name}", d))
            if k % 25 == 0:
                say(5 + 25 * k // max(1, len(placed)), f"Яриа {k + 1}/{len(placed)}")
            if stop():
                raise InterruptedError
    P = [(p["x"]["start_ms"], p["wav"]) for p in placed]
    raw, gain, mfile = work / "master_timed.wav", 1.0, None
    if o["master"] or o["mp3"]:
        say(32, "Нэгдсэн аудио")
        top = track(raw, P, length, rate, o["stereo"], 1.0, stop)
        if top > .89:   # several people at once: the whole film a little lower, nobody squeezed
            gain = .89 / top
            track(raw, P, length, rate, o["stereo"], gain, stop)
        mfile = "master_timed.wav"
        if o["master"]:
            files.append((f"03_MASTER/{mfile}", raw))
            if ext == "flac":
                ff(exe, "-i", str(raw), str(work / "master_timed.flac"))
                files.append(("03_MASTER/master_timed.flac", work / "master_timed.flac"))
        if o["mp3"]:
            ff(exe, "-i", str(raw), "-b:a", "192k", str(work / "master_timed.mp3"))
            files.append(("03_MASTER/master_timed.mp3", work / "master_timed.mp3"))
    if o["stems"]:
        for k, c in enumerate(C.values()):
            say(50 + 25 * k // max(1, len(C)), f"{c['name']}: бүтэн зам")
            mine = [(p["x"]["start_ms"], p["wav"]) for p in placed if p["x"]["char_id"] == c["id"]]
            f = work / f"{tag[c['id']]}_FULL.{'flac' if ext == 'flac' else 'wav'}"
            track(f, mine, length, rate, o["stereo"], gain, stop)
            if ext == "mp3":
                ff(exe, "-i", str(f), "-b:a", "192k", str(f.with_suffix(".mp3")))
                f = f.with_suffix(".mp3")
            files.append((f"02_CHARACTERS/{f.name}", f))
    say(76, "Хадмал, төсөл, чанарын тайлан")
    q, rel = cues(live, C), {p["x"]["id"]: f"01_DIALOGUES/{p['name']}.{ext}" for p in placed} if o["clips"] else {}
    if o["subtitles"]:
        files += [("04_SUBTITLES/mongolian.srt", srt(q).encode("utf-8")), ("04_SUBTITLES/mongolian.vtt", vtt(q).encode("utf-8"))]
    J = lambda d: json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")
    ppl = [{"id": c["id"], "name": c["name"], "slug": tag[c["id"]], "aliases": c["aliases"], "gender": c["gender"], "age": c["age"], "trait": c["trait"], "voice_id": c["voice_id"], "engine": c["engine"], "model_revision": c["revision"], "reference_sha256": c["ref_sha"], "speed": c["speed"], "volume_db": c["volume_db"], "tone": c["tone"],
            "emotion_scale": c["emotion_scale"], "pronunciation": c["pron"], "stem": next((n for n, _ in files if n.startswith(f"02_CHARACTERS/{tag[c['id']]}_FULL.")), None)} for c in C.values()]
    by = {p["x"]["id"]: p for p in placed}
    dlg = []
    for x in order + [y for y in L if y["dup_of"]]:
        p, t = by.get(x["id"]), x["takes"][x["cur"]] if 0 <= x["cur"] < len(x["takes"]) else {}
        dlg.append({"id": x["id"], "no": x.get("no"), "character_id": x["char_id"], "character": C[x["char_id"]]["name"], "start_ms": x["start_ms"], "end_ms": x["end_ms"], "original_text": x["original"], "text": x["text"], "synthesis_text": t.get("said"), "emotions": x["tags"].get("emotions", []), "emotion_strength": x["tags"].get("strength"),
                    **{k: bool(x["tags"].get(k)) for k in ("monologue", "singing", "whisper", "offscreen", "nonverbal")}, "sounds": x["cues"], "scene": x["scene"], "episode": x["episode"], "speaker_uncertain": bool(x["uncertain"]), "duplicate_of": x["dup_of"], "status": x["status"], "approved": bool(x["approved"]), "audio": rel.get(x["id"]), "source": t.get("kind"),
                    "clip": {"start_ms": x["start_ms"], "duration_ms": p["ms"], "volume_db": x["volume_db"], "trim_in_ms": x["trim_in"], "trim_out_ms": x["trim_out"], "tempo": (x["fit"] or {}).get("tempo"), "effect": (x["fit"] or {}).get("how") or None} if p else None})
    head = {"MVS_PROJECT_VERSION": VERSION, "app": "Mongol Voice Studio", "series": series, "name": e["name"], "duration_ms": length, "sample_rate": rate, "channels": 2 if o["stereo"] else 1, "language": "mn"}
    tl = head | {"time_unit": "ms", "master": f"03_MASTER/{mfile}" if o["master"] else None, "tracks": [{"character_id": c["id"], "name": c["name"], "clips": [{"dialogue_id": p["x"]["id"], "audio": rel.get(p["x"]["id"]), "start_ms": p["x"]["start_ms"], "start_sample": at(p["x"]["start_ms"], rate), "duration_ms": p["ms"], "volume_db": 0.0} for p in placed if p["x"]["char_id"] == c["id"]]} for c in C.values()]}
    done = not missing and not cut
    if o["metadata"]:
        files += [("05_PROJECT/timeline.json", J(tl)), ("05_PROJECT/characters.json", J(ppl)), ("05_PROJECT/dialogues.json", J(dlg)), ("05_PROJECT/project.json", J(head | {"complete": done, "settings": e["settings"], "characters": ppl, "dialogues": dlg, "missing": missing}))]
        if o["otio"] and o["clips"]:
            files.append(("05_PROJECT/timeline.otio", J(otio(e["name"], {c["name"]: [(p["x"]["start_ms"], p["ms"], f"../{rel[p['x']['id']]}", p["x"]["text"]) for p in placed if p["x"]["char_id"] == c["id"]] for c in C.values()}, rate))))
    if o["quality"]:
        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(["no", "start", "end", "character", "text", "status", "approved", "slot_ms", "speech_ms", "tempo", "over_ms", "readings", "voice_id", "native_speed", "problems"])
        for x in order:
            f, t = x["fit"] or {}, x["takes"][x["cur"]] if 0 <= x["cur"] < len(x["takes"]) else {}
            miss = next((m["why"] for m in missing if m["id"] == x["id"]), "")
            cell = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v  # a spreadsheet must not run a line of dialogue
            w.writerow([x["no"], stamp(x["start_ms"]) if x["start_ms"] is not None else "", stamp(x["end_ms"]) if x["end_ms"] is not None else "", cell(C[x["char_id"]]["name"]), cell(x["text"].replace("\n", " ")), x["status"], "yes" if x["approved"] else "no", f.get("slot_ms", ""), f.get("ms", ""), f.get("tempo", ""), f.get("over_ms", ""), len(x["takes"]), t.get("voice_id", ""), t.get("speed", ""), "; ".join([*f.get("why", []), miss]).strip("; ")])
        files.append(("06_QUALITY_REPORT/quality_report.csv", ("\ufeff" + s.getvalue()).encode("utf-8")))
    note = [f"{series}, {e['name']}", f"Урт: {stamp(length)}", f"Яриа: {len(placed)} / {len(order)}", "", "БҮРЭН" if done else "ДУТУУ. Доорх мөрүүд аудиогүй, нэгдсэн аудиод чимээгүй байна:"] + [f"  {m['no']:03} {m['start']} {m['character']}: {m['why']}" for m in missing] + ([f"Киноны төгсгөлөөс хэтэрсэн мөр: {', '.join(map(str, cut))}"] if cut else []) + ["", "OmniVoice хоолойтой аудио арилжааны бус хэрэглээнд."]
    files.append(("README.txt", "\r\n".join(note).encode("utf-8-sig")))
    say(80, "ZIP")
    z = work / f"{root}{'' if done else '_DUTUU'}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED, allowZip64=True) as out:
        for k, (n, src) in enumerate(files):
            how = zipfile.ZIP_DEFLATED if n.startswith(("02_", "03_")) and n.endswith(".wav") or isinstance(src, bytes) else zipfile.ZIP_STORED  # hours of silence pack to nothing
            if isinstance(src, bytes):
                out.writestr(n, src, how)
            else:
                out.write(src, n, how, compresslevel=1 if how else None)
            if stop():
                raise InterruptedError
            say(80 + 14 * k // len(files), "ZIP")
    say(95, "Шалгаж байна")
    seen = verify(z, length, rate, len(placed) if o["clips"] else 0, len(C) if o["stems"] else 0, o)
    return {"file": z, "complete": done, "missing": missing, "beyond_end": cut, "lines": len(order), "with_audio": len(placed), "duration_ms": length, "size": z.stat().st_size, "checked": seen}


def verify(z: Path, length: int, rate: int, clips: int, stems: int, o: dict) -> dict:
    """The ZIP is read back: every byte against its checksum, and the length of every track to the sample."""
    with zipfile.ZipFile(z) as f:
        if bad := f.testzip():
            raise RuntimeError(f"ZIP шалгалт: {bad} гэмтсэн")
        names = f.namelist()
        n1, n2 = sum(n.startswith("01_") for n in names), sum(n.startswith("02_") for n in names)
        if (n1, n2) != (clips, stems):
            raise RuntimeError(f"ZIP шалгалт: яриа {n1}/{clips}, дүр {n2}/{stems}")
        full = 0
        for n in names:
            if n.startswith(("02_", "03_")) and n.endswith((".wav", ".flac")):
                with f.open(n) as h:  # the header alone; an hour of sound is not unpacked into memory
                    with sf.SoundFile(io.BytesIO(h.read(1 << 16))) if n.endswith(".flac") else sf.SoundFile(io.BytesIO(h.read(1 << 12))) as w:
                        sr, declared = w.samplerate, w.frames
                    bytes_ = f.getinfo(n).file_size
                if sr != rate or n.endswith(".flac") and declared != at(length, rate) or n.endswith(".wav") and abs((bytes_ - 44) // (2 * (2 if o["stereo"] else 1)) - at(length, rate)) > 64:
                    raise RuntimeError(f"ZIP шалгалт: {n} урт буруу")
                full += 1
        if any(re.search(r"(?i)[a-z]:[\\/]|users[\\/]", f.read(n).decode("utf-8", "replace")) for n in names if n.endswith((".json", ".otio", ".csv", ".txt"))):
            raise RuntimeError("ZIP шалгалт: энэ компьютерын зам орсон байна")
    return {"files": len(names), "clips": n1, "stems": n2, "full_length_tracks": full}


def read_project(z: zipfile.ZipFile) -> dict:
    """project.json of an exported ZIP, checked before anything is stored."""
    try:
        d = json.loads(z.read("05_PROJECT/project.json").decode("utf-8"))
    except KeyError:
        raise ValueError("Энэ ZIP дотор 05_PROJECT/project.json алга")
    if not isinstance(d, dict) or d.get("MVS_PROJECT_VERSION") != VERSION:
        raise ValueError(f"Төслийн хувилбар {d.get('MVS_PROJECT_VERSION') if isinstance(d, dict) else '?'}. Энэ студи {VERSION}-г уншина")
    ids = {c["id"] for c in d["characters"]}
    if any(x["character_id"] not in ids for x in d["dialogues"]):
        raise ValueError("Төслийн файлд байхгүй дүртэй мөр байна")
    for x in d["dialogues"]:
        if x.get("audio") and (not re.fullmatch(r"01_DIALOGUES/[\w.-]+", x["audio"]) or x["audio"] not in z.namelist()):
            raise ValueError(f"Аудио алга: {str(x['audio'])[:80]}")
    return d


def key_of(name: str) -> str:
    return name_key(name)
