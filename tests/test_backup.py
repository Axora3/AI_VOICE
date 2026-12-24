"""Backups hold everything of the user's. Before V2.3 the voice recordings were missing from them."""
import importlib.util
import sqlite3
import zipfile
from pathlib import Path

import pytest

_s = importlib.util.spec_from_file_location("mvs_backup", Path(__file__).resolve().parents[1] / "scripts" / "backup.py")
B = importlib.util.module_from_spec(_s)
_s.loader.exec_module(B)


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    for rel in ("training/default/wavs/0000.wav", "training/default/takes/b0001/abc.wav", "training/p0/imports/x.wav", "training/default/state.json", "voices/v/reference.wav",
                "projects/p.json", "a_folder_of_a_later_version/x.bin", "outputs/o.wav", "cache/chunks/c.wav", "logs/l.txt", "dictionary.json"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(rel.encode() * 50)
    c = sqlite3.connect(d / "studio.db")
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE t (x)")
    c.execute("INSERT INTO t VALUES (7)")
    c.commit()
    yield d
    c.close()


def names(z):
    return set(zipfile.ZipFile(z).namelist())


def test_recordings_and_unknown_folders_are_in(data, tmp_path):
    z, m = B.make(data, tmp_path / "b", False)
    n = names(z)
    assert {"training/default/wavs/0000.wav", "training/default/takes/b0001/abc.wav", "training/p0/imports/x.wav", "training/default/state.json", "a_folder_of_a_later_version/x.bin", "studio.db", "dictionary.json"} <= n
    assert not any(x.startswith(("cache/", "logs/", "outputs/")) for x in n)
    assert "outputs" in m["left_out"]  # said aloud, not silently
    assert "outputs/o.wav" in names(B.make(data, tmp_path / "b", True)[0])


def test_round_trip_keeps_newer_recordings_and_the_former_folder(data, tmp_path):
    z, _ = B.make(data, tmp_path / "b", False)
    first = (data / "training/default/wavs/0000.wav").read_bytes()
    (data / "training/default/wavs/0000.wav").write_bytes(b"changed")
    (data / "training/default/takes/b0002").mkdir()
    (data / "training/default/takes/b0002/new.wav").write_bytes(b"made after the backup")
    live = tmp_path / "live"
    B.shutil.copytree(data, live)
    r = B.restore(z, live)
    assert (live / "training/default/wavs/0000.wav").read_bytes() == first
    assert (live / "training/default/takes/b0002/new.wav").read_bytes() == b"made after the backup"
    assert (live / "outputs/o.wav").exists()
    assert (Path(r["kept"]) / "training/default/wavs/0000.wav").read_bytes() == b"changed"
    c = sqlite3.connect(live / "studio.db")
    assert c.execute("SELECT x FROM t").fetchone()[0] == 7
    c.close()


def test_an_old_backup_without_recordings_does_not_take_them_away(data, tmp_path):
    z = tmp_path / "old.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("dictionary.json", "{}")
    live = tmp_path / "live"
    B.shutil.copytree(data, live)
    assert B.restore(z, live)["old_format"]
    assert (live / "training/default/wavs/0000.wav").exists()


def test_a_damaged_zip_changes_nothing(data, tmp_path):
    z, _ = B.make(data, tmp_path / "b", False)
    raw = bytearray(z.read_bytes())
    raw[len(raw) // 3] ^= 0xFF
    z.write_bytes(raw)
    live = tmp_path / "live"
    B.shutil.copytree(data, live)
    before = {p.relative_to(live): p.read_bytes() for p in live.rglob("*") if p.is_file()}
    with pytest.raises(Exception):
        B.restore(z, live)
    assert before == {p.relative_to(live): p.read_bytes() for p in live.rglob("*") if p.is_file()}
    assert not (tmp_path / "live.restoring").exists()


def test_a_path_out_of_the_folder_is_refused(tmp_path):
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil.txt", "x")
    with pytest.raises(B.Bad):
        B.restore(z, tmp_path / "data")
    assert not (tmp_path / "evil.txt").exists()


def test_a_failed_backup_leaves_no_zip(data, tmp_path, monkeypatch):
    def boom(_):
        raise B.Bad("x")
    monkeypatch.setattr(B, "verify", boom)
    with pytest.raises(B.Bad):
        B.make(data, tmp_path / "b", False)
    assert not list((tmp_path / "b").iterdir())
