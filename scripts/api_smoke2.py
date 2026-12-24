"""Smoke test for editor / merge / TOON bundle / queue / lab endpoints (no GPU needed:
uses already generated history items). PASS/FAIL per check."""
import io
import json
import sys
import zipfile

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from api_smoke import check, req, results  # noqa: E402  (re-runs base smoke checks first)

base_n = len(results)
s, hist = req("GET", "/api/history?status=done&limit=50")
check("history has done items", s == 200 and len(hist) >= 2)
src = next(g for g in hist if g["engine"] == "omnivoice" and (g["duration_s"] or 0) > 3)

s, e = req("POST", "/api/edit", {"source_id": src["id"], "trim_start": 0.5, "trim_end": 3.0, "fade_in": 0.2, "fade_out": 0.3,
                                  "gain_db": -2, "tempo": 1.25, "loudnorm": True})
check("edit creates new item", s == 200 and e["id"] != src["id"], e)
check("edit duration ~ (3.0-0.5)/1.25", s == 200 and abs(e["duration_s"] - 2.0) < 0.15, e.get("duration_s") if s == 200 else e)
s2, again = req("GET", f"/api/jobs/{src['id']}")
check("edit is non-destructive (source unchanged)", again["duration_s"] == src["duration_s"] and again["output_path"] == src["output_path"])
s, bad = req("POST", "/api/edit", {"source_id": src["id"], "trim_start": 2.0, "trim_end": 2.05})
check("edit rejects too-short region", s == 400)

ids = [g["id"] for g in hist if g["engine"] == "omnivoice"][:3]
s, m = req("POST", "/api/merge", {"ids": ids, "gap_ms": 400})
want = sum(next(g["duration_s"] for g in hist if g["id"] == i) for i in ids) + 0.4 * (len(ids) - 1)
check("merge with gaps", s == 200 and abs(m["duration_s"] - want) < 0.2, (m.get("duration_s") if s == 200 else m, want))
s, mx = req("POST", "/api/merge", {"ids": ids[:2], "crossfade": 0.5})
want2 = sum(next(g["duration_s"] for g in hist if g["id"] == i) for i in ids[:2]) - 0.5
check("merge with crossfade", s == 200 and abs(mx["duration_s"] - want2) < 0.2, (mx.get("duration_s") if s == 200 else mx, want2))

s, z = req("GET", f"/api/history/{src['id']}/bundle")
ok = False
if s == 200:
    zf = zipfile.ZipFile(io.BytesIO(z))
    names = zf.namelist()
    meta = json.loads(zf.read("scenes.json"))
    ok = {"master.wav", "master.mp3", "subtitles.srt", "subtitles.vtt", "scenes.json", "LICENSE.txt"} <= set(names) \
        and len(meta["scenes"]) >= 1 and meta["license"]["commercial_use"] is False \
        and all(n in names for n in (sc["audio"] for sc in meta["scenes"]))
check("TOON bundle contents + scene timing", ok)
s, r = req("GET", f"/api/history/{src['id']}/bundle?commercial=true")
check("TOON commercial export blocked", s == 403)

s, q = req("POST", "/api/queue", {"paused": True})
check("queue pause", s == 200 and q["paused"] is True)
s, q = req("POST", "/api/queue", {"paused": False})
check("queue resume", s == 200 and q["paused"] is False)

s, sets = req("GET", "/api/lab/sets")
check("lab sets", s == 200 and any(x["id"] == "eval20" and x["count"] == 100 for x in sets), sets)
s, items = req("GET", "/api/lab/items?set=eval20")
check("lab items 100 with audio url", s == 200 and len(items) == 100 and items[0]["url"])
s, a = req("GET", items[0]["url"])
check("lab audio served", s == 200 and a[:4] == b"RIFF")
s, _ = req("GET", "/api/lab/audio/eval20/..%5C..%5Cdata%5Cstudio.db")
check("lab audio traversal blocked", s in (400, 404))

# clean up the items this test created (keeps the user's history tidy)
s, d = req("POST", "/api/history/delete", {"ids": [e["id"], m["id"], mx["id"]]})
check("cleanup test items", s == 200 and d["deleted"] == 3)

ok = sum(1 for _, c in results[base_n:] if c)
print(f"\nextended: {ok}/{len(results) - base_n} passed")
sys.exit(0 if all(c for _, c in results) else 1)
