"""TEST DATA for ui_v24_e2e.mjs, only for a throwaway library: cards for some voices with invented numbers and a blind set of two clips. Usage: v24_ui_fixture.py <data folder>"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.db import DB, dumps, now  # noqa: E402
from server.routes_v24 import SCHEMA  # noqa: E402

D = Path(sys.argv[1])
assert "AI_VOICE" not in str(D.resolve()) or "scratch" in str(D), "never the user's library"
db = DB(D / "studio.db")
for t in filter(str.strip, SCHEMA.split(";")):
    db.x(t)
V = db.q("SELECT id, gender FROM voices WHERE verification='verified' AND preview_audio IS NOT NULL AND gender='эмэгтэй' LIMIT 6") + db.q("SELECT id, gender FROM voices WHERE verification='verified' AND preview_audio IS NOT NULL AND gender='эрэгтэй' LIMIT 6")
for i, v in enumerate(V):
    db.x("INSERT OR REPLACE INTO voice_cards VALUES (?,?,?,?,?,?,?,?,?,?,?)", (v["id"], f"Тест {i + 1}", "Гүн, тайван уншдаг, өнгө нь амьд хувирдаг хоолой.", dumps(["audiobook", "podcast"][i % 2:]), "[]", "Дунд нас", i, dumps({"cer": .01, "n": 6, "f0_sd": 3.1, "f0": 180, "syl_s": 4.1, "hold": .7}), None, None, now()))
p = D / "ab" / "test"
p.mkdir(parents=True, exist_ok=True)
w = [D / r["preview_audio"] for r in db.q("SELECT preview_audio FROM voices WHERE preview_audio IS NOT NULL LIMIT 2")]
shutil.copy2(w[0], p / "x.wav")
shutil.copy2(w[1], p / "y.wav")
(p / "pairs.json").write_text(json.dumps({"name": "Тест", "items": [{"id": f"p{i}", "text": "Туршилтын өгүүлбэр.", "before": "x.wav", "after": "y.wav"} for i in (1, 2)]}, ensure_ascii=False), encoding="utf-8")
