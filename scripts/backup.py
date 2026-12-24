"""Makes and restores a backup of data/. Called by Backup-Studio.ps1 and Restore-Studio.ps1.

Everything under data/ goes in unless it is listed in LEFT_OUT, so a folder added by a later version is never forgotten again
(until V2.3 the folders were listed by name and the voice recordings in data/training were missing from every backup).
Each file's SHA-256 is written into the zip, and the zip is read back and compared before it gets its final name."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import time
import zipfile
from pathlib import Path

LEFT_OUT = {"cache": "дахин үүсдэг түр файл, засварын түүхийн хэсгүүд", "logs": "лог", "uploads": "түр хуулсан файл"}
AUDIO = {"outputs": "үүсгэсэн аудио", "exports": "экспорт"}
DB_FILES = {"studio.db", "studio.db-wal", "studio.db-shm", "studio.db-journal"}
MANIFEST = "backup_manifest.json"


class Bad(RuntimeError):
    pass


def sha(f) -> str:
    h = hashlib.sha256()
    while b := f.read(1 << 20):
        h.update(b)
    return h.hexdigest()


def files_of(data: Path, audio: bool) -> tuple[list[Path], dict[str, str]]:
    skip = LEFT_OUT | ({} if audio else AUDIO)
    out = []
    for p in sorted(data.rglob("*")):
        rel = p.relative_to(data)
        if p.is_file() and (rel.parts[0] not in skip or audio and rel.parts[:2] == ("cache", "chunks")) and rel.as_posix() not in DB_FILES and p.suffix != ".part":
            out.append(p)
    return out, {k: v for k, v in skip.items() if (data / k).is_dir() and any(x.is_file() for x in (data / k).rglob("*"))}


def check_db(path: Path) -> None:
    c = sqlite3.connect(str(path))
    try:
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Bad("Өгөгдлийн сан эвдэрсэн байна")
    except sqlite3.DatabaseError as e:
        raise Bad(f"Өгөгдлийн сан эвдэрсэн байна: {e}")
    finally:
        c.close()


def verify(zp: Path) -> dict | None:
    """The manifest when every file is whole. None: a backup made before V2.3, which has no manifest."""
    try:
        with zipfile.ZipFile(zp) as z:
            for n in z.namelist():
                if Path(n).is_absolute() or ".." in Path(n).parts or ":" in n:
                    raise Bad(f"Сэжигтэй файлын зам: {n}")
            if MANIFEST not in z.namelist():
                if n := z.testzip():
                    raise Bad(f"Эвдэрсэн файл: {n}")
                return None
            m = json.loads(z.read(MANIFEST))
            if set(m["files"]) != {n for n in z.namelist() if n != MANIFEST}:
                raise Bad("Нөөцийн файлын жагсаалт таарахгүй байна")
            for n, h in m["files"].items():
                with z.open(n) as f:
                    if sha(f) != h:
                        raise Bad(f"Эвдэрсэн файл: {n}")
            return m
    except zipfile.BadZipFile as e:
        raise Bad(f"Zip эвдэрсэн байна: {e}")


def make(data: Path, dest: Path, audio: bool) -> tuple[Path, dict]:
    dest.mkdir(parents=True, exist_ok=True)
    zp = dest / f"mvs-backup-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    n = 2
    while zp.exists():
        zp = zp.with_name(f"{zp.stem.split('_')[0]}_{n}.zip")
        n += 1
    part, sums = zp.with_suffix(".part"), {}
    try:
        with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            if (data / "studio.db").exists():  # first: a file saved meanwhile is found again by the recorder's check, a row without a file is not
                snap = Path(t) / "studio.db"
                s, d = sqlite3.connect((data / "studio.db").resolve().as_uri() + "?mode=ro", uri=True), sqlite3.connect(str(snap))
                s.backup(d)
                d.close()
                s.close()
                check_db(snap)
                z.write(snap, "studio.db")
                with snap.open("rb") as f:
                    sums["studio.db"] = sha(f)
            files, left = files_of(data, audio)
            for p in files:
                rel, h = p.relative_to(data).as_posix(), hashlib.sha256()
                with p.open("rb") as f, z.open(zipfile.ZipInfo.from_file(p, rel), "w", force_zip64=True) as o:
                    while b := f.read(1 << 20):
                        h.update(b)
                        o.write(b)
                sums[rel] = h.hexdigest()
            m = {"format": 2, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "left_out": left, "files": sums}
            z.writestr(MANIFEST, json.dumps(m, ensure_ascii=False, indent=1))
        verify(part)
        part.replace(zp)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return zp, m


def restore(zp: Path, data: Path) -> dict:
    """The zip is checked and unpacked beside data/ first; only then do the folders change places. The former data/ is kept whole."""
    m = verify(zp)
    new = data.with_name(data.name + ".restoring")
    if new.exists():
        raise Bad(f"Өмнөх сэргээлтийн үлдэгдэл байна, шалгаад зөөнө үү: {new}")
    new.mkdir(parents=True)
    keep, added = None, 0
    try:
        with zipfile.ZipFile(zp) as z:
            z.extractall(new, [n for n in z.namelist() if n != MANIFEST])
        if (new / "studio.db").exists():
            check_db(new / "studio.db")
        # What the zip does not hold stays: audio left out of it, and every recording made after it. Nothing in the zip is replaced.
        if data.exists():
            have = {p.relative_to(data).parts[0] for p in data.rglob("*") if p.is_file()}
            for top in sorted(have - DB_FILES):
                if top in ("logs", "uploads") or (new / top).exists() and top not in ("training", "cache") or not (data / top).is_dir():
                    continue
                for p in (data / top).rglob("*"):
                    q = new / p.relative_to(data)
                    if p.is_file() and not q.exists():
                        q.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(p, q)
                        added += 1
            keep = data.with_name(f"{data.name}.before-restore-{time.strftime('%Y%m%d-%H%M%S')}")
            data.rename(keep)
        try:
            new.rename(data)
        except OSError:
            if keep:
                keep.rename(data)
            raise
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    return {"kept": str(keep) if keep else None, "added": added, "old_format": m is None}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["make", "restore", "verify"])
    a.add_argument("--data", type=Path)
    a.add_argument("--dest", type=Path)
    a.add_argument("--zip", type=Path)
    a.add_argument("--audio", action="store_true")
    o = a.parse_args()
    try:
        if o.what == "make":
            zp, m = make(o.data, o.dest, o.audio)
            rec = sum(n.startswith("training/") and n.endswith(".wav") for n in m["files"])
            print(f"Нөөц: {zp}\n{len(m['files'])} файл, үүнээс хоолойн бичлэг {rec}. Файл бүрийг буцааж уншиж шалгалаа.")
            for k, v in m["left_out"].items():
                print(f"Ороогүй: data\\{k} ({v})" + (". Оруулах бол -IncludeAudio" if k in AUDIO else ""))
        elif o.what == "restore":
            r = restore(o.zip, o.data)
            if r["kept"]:
                print(f"Өмнөх өгөгдлийг хадгаллаа: {r['kept']}")
            if r["old_format"]:
                print("Энэ нь V2.3-аас өмнөх нөөц тул хоолойн бичлэг агуулаагүй байж болно.")
            if r["added"]:
                print(f"Нөөцөд байгаагүй {r['added']} файлыг одоогийн өгөгдлөөс авч үлдлээ.")
            print(f"Сэргээлээ: {o.data}")
        else:
            m = verify(o.zip)
            print("Бүрэн, " + (f"{len(m['files'])} файл" if m else "хуучин хэлбэр"))
    except (Bad, OSError, sqlite3.Error) as e:
        print(f"АЛДАА: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
