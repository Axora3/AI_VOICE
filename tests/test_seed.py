import json

from server.db import DB
from server.seed import seed_donated


def bank(root, n):
    d = root / "samples" / "voice_bank"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n):
        (d / f"v{i}.wav").write_bytes(b"x")
        rows.append({"id": f"vd_{i}", "role": "identity", "identity": f"vd_{i}", "f0": 150 - i, "cer2_norm": 0.05, "mn_file": f"v{i}.wav", "source_file": "a.wav"})
    (d / "bank.json").write_text(json.dumps(rows), encoding="utf-8")


def test_growing_bank_keeps_known_names_and_numbers_stay_unique(tmp_path):
    db = DB(tmp_path / "s.db")
    bank(tmp_path, 3)
    assert seed_donated(db, tmp_path / "data", tmp_path) == 3
    before = {v["id"]: v["name_mn"] for v in db.q("SELECT id, name_mn FROM voices")}
    bank(tmp_path, 6)  # lower pitch sorts first, which used to shift every number
    assert seed_donated(db, tmp_path / "data", tmp_path) == 3
    after = {v["id"]: v["name_mn"] for v in db.q("SELECT id, name_mn FROM voices")}
    assert all(after[k] == n for k, n in before.items())
    assert len({n.split(" (")[0] for n in after.values()}) == 6
