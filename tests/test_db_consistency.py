import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from db_check import check  # noqa: E402

from server.db import DB  # noqa: E402


def make(tmp_path, rows):
    db = DB(tmp_path / "s.db")
    for i, r in enumerate(rows):
        db.insert("voices", {"id": f"v{i}", "name_mn": f"Хоолой {i}", "engine": "omnivoice", "kind": "donated", "verification": "verified", "voice_role": "identity", "identity_id": f"id_{i}", "commercial_use": 0} | r)
    return tmp_path / "s.db"


def test_a_clean_library_adds_up(tmp_path):
    r = check(make(tmp_path, [{}, {"voice_role": "style_preset", "identity_id": "id_0"}, {"kind": "native", "engine": "vits_mn", "engine_voice": "base/spk_1", "commercial_use": 1, "rights": "review_required"},
                              {"verification": "quarantined", "voice_role": "style_preset"}]))
    assert not r["problems"] and r["profiles"] == r["passed"] + r["quarantined"] == 4 and r["passed"] == r["identities"] + r["style_presets"] == 3


@pytest.mark.parametrize("bad", [{"identity_id": "id_0"}, {"verification": "quarantined"}, {"commercial_use": 1}, {"engine": "vits_mn"}, {"engine": "x"}, {"name_mn": "Хоолой 0"}, {"ref_audio": "voices/none.wav"},
                                 {"voice_role": "style_preset", "identity_id": "id_9"}])
def test_every_broken_rule_is_reported(tmp_path, bad):
    assert check(make(tmp_path, [{}, bad]))["problems"]


REAL = Path(__file__).resolve().parents[1] / "data" / "studio.db"


@pytest.mark.skipif(not REAL.exists(), reason="no library on this computer")
def test_the_library_on_this_computer():
    r = check(REAL)
    if "review_required" not in r["rights"]:  # an empty value means non-commercial; the new version marks the Mongolian voices
        pytest.skip("the studio has not been started on this version yet")
    assert not r["problems"], r["problems"][:5]
