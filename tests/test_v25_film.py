"""The film dubbing from script to ZIP, with a stand-in engine that beeps: what is tested is that every line goes where it belongs and nothing else moves."""
import io
import json
import shutil
import sys
import time
import types
import zipfile
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
import soundfile as sf  # noqa: E402

if not hasattr(sf, "SoundFile"):
    pytest.skip("needs the real audio library", allow_module_level=True)
fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from mn_layer.dictionary import PronunciationDictionary  # noqa: E402
from server import cinema, cinema_export, routes_cinema  # noqa: E402
from server.cinema import fit, resolve, squeeze  # noqa: E402
from server.db import DB, now  # noqa: E402
from server.jobs import SR, JobManager  # noqa: E402

EV = Path(__file__).resolve().parents[1] / "eval" / "v25"
from server.config import load_config  # noqa: E402

FF = shutil.which("ffmpeg") or load_config().get("ffmpeg")


def tone(sec, f=200):
    t = np.arange(int(sec * SR)) / SR
    y = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 7)) * .15
    k = int(.03 * SR)
    y[:k] *= np.linspace(0, 1, k)
    y[-k:] *= np.linspace(1, 0, k)
    return y.astype(np.float32)


class Engine:
    id, heavy, revision, info = "vits_mn", False, "r1", {"id": "vits_mn", "commercial_use": True}

    def __init__(self):
        self.calls, self.loaded, self.broken, self.rate, self.slow = [], False, set(), 14.0, 0.0

    def status(self):
        return types.SimpleNamespace(loaded=self.loaded, device="cpu")

    def load(self):
        self.loaded = True

    def synthesize(self, text, seed=0, speed=1.0, speaker="", **kw):
        self.calls.append((text, speed, speaker))
        time.sleep(self.slow)
        if any(b in text for b in self.broken):
            raise RuntimeError("engine broke")
        n = sum(c.isalpha() for c in text)
        return np.concatenate([np.zeros(SR // 10, np.float32), tone(max(.25, n / self.rate / speed), 300 + 9 * int(speaker[3:] or 0)), np.zeros(SR // 10, np.float32)])


def studio(tmp, e=None, run=True):
    e = e or Engine()
    hub = types.SimpleNamespace(get=lambda k: e, use=lambda k: e, set_note=lambda f: None)
    db = DB(tmp / "s.db")
    j = JobManager(db, hub, tmp, PronunciationDictionary(tmp / "d.json"))
    j.checker = types.SimpleNamespace(available=lambda: False, report=lambda *a, **k: None)
    for i in range(16):
        if not db.q("SELECT 1 FROM voices WHERE id=?", (f"v{i}",)):
            db.insert("voices", {"id": f"v{i}", "name_mn": f"Хоолой {i}", "kind": "native", "engine": "vits_mn", "engine_voice": f"spk{i}", "gender": "эмэгтэй" if i % 2 else "эрэгтэй", "identity_id": f"p{i // 2 if i > 13 else i}", "verification": "verified", "f0": 200 if i % 2 else 110, "created": now()})
    app = fastapi.FastAPI()
    c = routes_cinema.register(app, db, j, tmp, lambda: FF, lambda n: n)
    return types.SimpleNamespace(db=db, j=j, e=e, c=c, tmp=tmp, http=TestClient(app))


@pytest.fixture
def s(tmp_path):
    return studio(tmp_path)


def add(s, text, **k):
    r = s.http.post("/api/cinema/import", json={"text": text, "series": "Туршилт", **k})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def get(s, eid):
    r = s.http.get(f"/api/cinema/{eid}")
    assert r.status_code == 200, r.text
    return r.json()


def make(s, eid, what="all", ids=(), wait=60):
    r = s.http.post(f"/api/cinema/{eid}/run/start", json={"what": what, "ids": list(ids)})
    assert r.status_code == 200, r.text
    t = time.time()
    while r.json()["lines"] and s.http.get(f"/api/cinema/{eid}/progress").json()["run"]["state"] == "running":
        assert time.time() - t < wait
        time.sleep(.03)
    return r.json()


def export(s, eid, **o):
    r = s.http.post(f"/api/cinema/{eid}/export/start", json={"mp3": False} | o)
    assert r.status_code == 200, r.text
    t = time.time()
    while (q := s.http.get(f"/api/cinema/{eid}/export/state").json())["state"] == "running":
        assert time.time() - t < 90
        time.sleep(.05)
    return q


FOUR = """[00:01.0 - 00:03.0] МИЛА (хөөрсөн)
Өвөө, нааш ир дээ!

[00:03.4 - 00:05.0] МАКС (дотоод бодол)
Энэ гүүр тэсэх болов уу.

[00:06.0 - 00:08.0] МИЛА
Явцгаая, орой болчихлоо.

[00:09.0 - 00:10.0] НОРА (шивнэсэн)
Чимээгүй.
"""


# ---------------------------------------------------------------- the sound of one line
def test_speech_is_fitted_without_losing_any_of_it():
    w = np.concatenate([tone(1.0), np.zeros(int(.5 * SR), np.float32), tone(1.0, 260)])
    y, i = fit(w, SR, 2200, 1.12, 0, FF)
    assert i["over_ms"] == 0 and i["pauses_ms"] > 200 and i["tempo"] == 1.0 and abs(len(y) / SR - 2.2) < .03
    loud = lambda x: float((x.astype(np.float64) ** 2).sum())
    assert abs(loud(y) / loud(w) - 1) < .01                         # only silence went
    y, i = fit(w, SR, 2000, 1.12, 0, FF)
    assert 1 < i["tempo"] <= 1.12 and i["over_ms"] == 0
    y, i = fit(w, SR, 900, 1.12, 0, FF)
    assert i["tempo"] == 1.12 and i["over_ms"] > 700 and len(y) / SR > 1.7   # said, not cut
    assert len(squeeze(w, SR, SR, 130)) >= len(w) - int(.38 * SR)


@pytest.mark.parametrize("e, whisper, has, recorded, engine, state, tag", [(["Гунигтай"], False, {"гунигтай"}, True, "omnivoice", "reference", "гунигтай"), (["Гунигтай"], False, set(), True, "omnivoice", "approx", ""), ([], True, set(), False, "omnivoice", "native", "шивнэх"), ([], True, set(), True, "omnivoice", "approx", ""), ([], False, set(), True, "omnivoice", "plain", ""), (["Юу ч биш"], False, set(), True, "omnivoice", "unsupported", "")])
def test_an_emotion_is_never_promised_more_than_the_voice_can(e, whisper, has, recorded, engine, state, tag):
    r = resolve(e, whisper, None, 1.0, frozenset(has), recorded, engine)
    assert r["states"][0]["state"] == state and r["tag"] == tag and .88 <= r["speed"] <= 1.12 and -6 <= r["gain"] <= 5


# ---------------------------------------------------------------- characters
def test_every_character_gets_a_voice_of_its_own(s):
    eid = add(s, (EV / "synthetic_film.txt").read_text(encoding="utf-8"))
    r = s.http.post(f"/api/cinema/{eid}/people/cast").json()
    p = [c for c in get(s, eid)["characters"]]
    assert len(p) == 12 and not r["missing"] and len({c["identity_id"] for c in p}) == 12 and all(not c["approved"] for c in p)
    v = {x["id"]: x["gender"] for x in s.db.q("SELECT id, gender FROM voices")}
    assert all(v[c["voice_id"]] == c["gender"] for c in p if c["gender"]) and sum(c["lines"] for c in p) == 102


def test_without_a_fitting_voice_it_is_said_and_nothing_is_put_in_its_place(s):
    s.db.x("UPDATE voices SET verification='quarantined' WHERE gender='эмэгтэй'")
    eid = add(s, FOUR)
    r = s.http.post(f"/api/cinema/{eid}/people/cast").json()
    assert set(r["missing"]) == {"МИЛА", "НОРА"} and set(r["given"]) == {"МАКС"}
    q = make(s, eid)
    d = get(s, eid)
    assert q == {"lines": 1, "held": 0, "no_voice": 3} and [x["status"] for x in d["lines"]] == ["none", "done", "none", "none"] and d["count"]["no_voice"]["level"] == "stop"


def test_the_next_part_remembers_and_another_film_does_not(s):
    a = add(s, FOUR, name="PART 00")
    make(s, a)
    d = get(s, a)
    m = next(c for c in d["characters"] if c["name"] == "МИЛА")
    assert s.http.put(f"/api/cinema/char/{m['id']}", json={"voice_id": "v11", "speed": 1.05, "volume_db": 2, "name": "Мила охин"}).status_code == 200
    b = add(s, FOUR.replace("орой", "үдэш").replace("НОРА", "ОСКАР"), name="PART 01", series_id=d["series"]["id"])
    p = {c["name"]: c for c in get(s, b)["characters"]}
    assert p["Мила охин"]["id"] == m["id"] and p["Мила охин"]["voice_id"] == "v11" and p["Мила охин"]["speed"] == 1.05 and p["Мила охин"]["lines"] == 2 and p["Мила охин"]["past"][0]["voice_id"] == m["voice_id"]  # the old name is an alias
    assert p["НОРА"]["here"] is False and p["ОСКАР"]["voice_id"] is None
    c = get(s, add(s, FOUR, series="Өөр кино", again=True))
    assert all(x["voice_id"] is None for x in c["characters"])


def test_two_spellings_become_one_person(s):
    eid = add(s, FOUR + "\n[00:11.0 - 00:12.0] МИЛАА\nСайн уу.\n")
    p = {c["name"]: c for c in get(s, eid)["characters"]}
    assert s.http.put(f"/api/cinema/char/{p['МИЛАА']['id']}", json={"name": "мила"}).status_code == 409
    r = s.http.post(f"/api/cinema/char/{p['МИЛАА']['id']}/merge", params={"into": p["МИЛА"]["id"]}).json()
    q = {c["name"]: c["lines"] for c in get(s, eid)["characters"]}
    assert r["aliases"] == ["МИЛАА"] and q == {"МИЛА": 3, "МАКС": 1, "НОРА": 1}


def test_the_same_script_again_is_noticed(s):
    add(s, FOUR)
    r = s.http.post("/api/cinema/import", json={"text": "\ufeff" + FOUR.replace("\n", "\r\n"), "series": "б"})
    assert r.status_code == 409 and "аль хэдийн" in r.json()["detail"]


# ---------------------------------------------------------------- checks before speaking
def test_problems_are_named_line_by_line(s):
    eid = add(s, "[00:05.0 - 00:04.0] А Б\nУрвуу.\n\n[00:06.0] МАКС\nТөгсгөлгүй.\n\n[00:10.0 - 00:10.4] МАКС\nЭнэ бол дөрөвхөн аравны нэг секундэд багтах боломжгүй урт өгүүлбэр.\n\n[00:12.0 - 00:15.0] НОРА\nНэг.\n\n[00:14.0 - 00:16.0] МАКС (?)\nWindows 10.\n\n[00:20.0 - 00:22.0] НОРА (дуулна)\nЛа ла.\n\n[00:23.0 - 00:24.0]\nХэн бэ.\n\n[00:25.0 - 00:26.0] НОРА\n(инээв)\n")
    s.http.post(f"/api/cinema/{eid}/people/cast")
    d = get(s, eid)
    k = {x["original"][:6]: {i["id"] for i in x["issues"]} for x in d["lines"]}
    assert "negative" in k["Урвуу."] and "no_end" in k["Төгсгө"] and {"short", "fast"} <= k["Энэ бо"] and {"overlap", "unknown", "latin"} <= k["Window"] and "song" in k["Ла ла."] and {"unknown", "no_voice"} <= k["Хэн бэ"] and d["lines"][-2]["status"] == "review" and "sound" in k["(инээв"]
    assert next(x for x in d["lines"] if x["original"] == "Нэг.")["cps"] == 1.0 and d["stops"] == 2
    make(s, eid)
    d = get(s, eid)
    assert not [x["error"] for x in d["lines"] if x["error"]]
    st = {x["original"][:6]: x["status"] for x in d["lines"]}
    assert st["Урвуу."] == "none" and st["Энэ бо"] == "review" and st["Window"] == "review" and st["Нэг."] == "done" and st["Ла ла."] == "review" and st["(инээв"] == "review"
    long = next(x for x in d["lines"] if x["original"].startswith("Энэ бо"))
    assert long["fit"]["over_ms"] > 1000 and len(long["takes"]) == 1 or long["takes"][-1]["speed"] <= 1.25  # never pushed past the limit
    assert long["text"] == long["original"]                                        # and never shortened by itself


def test_a_shorter_wording_is_only_a_proposal(s):
    eid = add(s, "[00:01.0 - 00:01.8] МАКС\nЭнэ үнэхээр маш их сайхан өдөр байлаа шүү дээ.\n")
    x = get(s, eid)["lines"][0]
    r = s.http.get(f"/api/cinema/{eid}/lines/{x['id']}/shorter").json()
    assert "үнэхээр" in r["without"] and r["text"].startswith("Энэ") and get(s, eid)["lines"][0]["text"] == x["text"]


# ---------------------------------------------------------------- speaking
def test_one_changed_line_is_the_only_one_spoken_again(s):
    eid = add(s, FOUR)
    assert make(s, eid)["lines"] == 4
    a, n = get(s, eid)["lines"], len(s.e.calls)
    files = {x["id"]: s.http.get(f"/api/cinema/{eid}/lines/{x['id']}/clip.wav").content for x in a}
    assert all(x["status"] == "done" for x in a) and make(s, eid)["lines"] == 0 and len(s.e.calls) == n
    s.http.put(f"/api/cinema/{eid}/lines", json={"label": "Үг", "lines": {a[2]["id"]: {"text": "Явцгаая, шөнө болчихлоо шүү."}}})
    assert make(s, eid, "changed")["lines"] == 1 and "шөнө" in s.e.calls[-1][0]
    b = get(s, eid)["lines"]
    same = {x["id"]: s.http.get(f"/api/cinema/{eid}/lines/{x['id']}/clip.wav").content == files[x["id"]] for x in b}
    assert list(same.values()).count(False) == 1 and not same[a[2]["id"]] and len(b[2]["takes"]) >= 2 and b[2]["original"] == a[2]["original"]
    # the earlier reading comes back whole
    s.http.put(f"/api/cinema/{eid}/lines", json={"lines": {a[2]["id"]: {"cur": 0}}})
    assert s.http.get(f"/api/cinema/{eid}/lines/{a[2]['id']}/clip.wav").content == files[a[2]["id"]]


def test_only_the_lines_that_failed_are_tried_again(s):
    eid = add(s, FOUR)
    s.e.broken = {"Явцгаая"}
    make(s, eid)
    d = get(s, eid)
    assert [x["status"] for x in d["lines"]] == ["done", "done", "failed", "done"] and d["lines"][2]["error"]
    s.e.broken, n = set(), len(s.e.calls)
    assert make(s, eid, "failed")["lines"] == 1 and len(s.e.calls) == n + 1 and get(s, eid)["lines"][2]["status"] == "done"


def test_tone_name_and_time_are_never_read_aloud(s):
    make(s, add(s, FOUR))
    said = " ".join(c[0] for c in s.e.calls).lower()
    assert not any(w in said for w in ("мила", "хөөрсөн", "дотоод", "шивнэ", "00", "[", "(")) and len({c[2] for c in s.e.calls}) == 3


def test_pause_resume_cancel(s):
    eid = add(s, (EV / "synthetic_film.txt").read_text(encoding="utf-8"))
    s.e.slow = .05
    s.http.post(f"/api/cinema/{eid}/run/start", json={"what": "all"})
    q = lambda: s.http.get(f"/api/cinema/{eid}/progress").json()["run"]
    while q()["done"] < 3:
        time.sleep(.02)
    assert s.http.post(f"/api/cinema/{eid}/pause").json()["state"] == "paused"
    time.sleep(.6)
    a = q()["done"]
    time.sleep(.6)
    assert q()["done"] == a and s.http.delete(f"/api/cinema/{eid}").status_code == 409
    s.http.post(f"/api/cinema/{eid}/resume")
    while q()["done"] < a + 2:
        time.sleep(.02)
    assert s.http.post(f"/api/cinema/{eid}/cancel").json()["state"] == "cancelled"
    time.sleep(.8)
    d = get(s, eid)
    made = [x for x in d["lines"] if x["cur"] >= 0]
    assert a + 2 <= len(made) < 102 and not [x for x in d["lines"] if x["status"] in ("queued", "running")]
    s.e.slow = 0
    assert make(s, eid, "missing")["lines"] == 99 - len(made)  # three of the 102 are songs


def test_it_goes_on_after_the_studio_was_closed(tmp_path):
    s = studio(tmp_path)
    eid = add(s, FOUR)
    s.e.slow = .4
    s.http.post(f"/api/cinema/{eid}/run/start", json={"what": "all"})
    while get(s, eid)["run"]["done"] < 1:
        time.sleep(.02)
    # the process dies: its threads must not touch the library any more
    s.c.speak = s.c.step = lambda *a: time.sleep(60)
    time.sleep(1.2)
    run = s.c.ep(eid)["run"]
    done = run["done"]
    s.db.x("UPDATE cinema_eps SET run=? WHERE id=?", (json.dumps(run | {"state": "running", "line": run["todo"][0] if run["todo"] else None}), eid))
    n = studio(tmp_path)
    t = time.time()
    while get(n, eid)["run"]["state"] == "running":
        assert time.time() - t < 30
        time.sleep(.05)
    d = get(n, eid)
    assert all(x["status"] == "done" for x in d["lines"]) and d["run"]["done"] >= 4 and done >= 1


# ---------------------------------------------------------------- timeline
def test_edits_can_be_taken_back_and_a_locked_line_holds(s):
    eid = add(s, FOUR)
    make(s, eid)
    a = get(s, eid)["lines"]
    put = lambda k, label="Зөөсөн": s.http.put(f"/api/cinema/{eid}/lines", json={"label": label, "lines": k})
    assert put({a[0]["id"]: {"start_ms": 1500, "end_ms": 3500}, a[1]["id"]: {"volume_db": -3}}).json()["steps"] == {"undo": "Зөөсөн", "redo": None}
    assert s.http.post(f"/api/cinema/{eid}/undo").json()["steps"]["redo"] == "Зөөсөн" and [(x["start_ms"], x["volume_db"]) for x in get(s, eid)["lines"][:2]] == [(1000, 0), (3400, 0)]
    s.http.post(f"/api/cinema/{eid}/redo")
    assert get(s, eid)["lines"][0]["start_ms"] == 1500 and s.http.post(f"/api/cinema/{eid}/redo").status_code == 409
    put({a[0]["id"]: {"locked": 1}}, "Түгжсэн")
    assert put({a[0]["id"]: {"text": "Өөр"}}).status_code == 409 and put({a[0]["id"]: {"start_ms": -5}}).status_code == 400 and put({a[0]["id"]: {"original": "x"}}).status_code == 400
    assert put({"0" * 12: {"text": "x"}}).status_code == 404


# ---------------------------------------------------------------- export
def test_the_zip_holds_every_line_in_its_place(s):
    eid = add(s, (EV / "synthetic_film.txt").read_text(encoding="utf-8"), name="PART 00")
    make(s, eid)
    q = export(s, eid)
    d = get(s, eid)
    assert q["state"] == "done" and not q["complete"] and [m["why"][:6] for m in q["missing"]] == ["Дуулах"] * 3 and q["with_audio"] == 99 and "DUTUU" in q["name"]
    z = zipfile.ZipFile(io.BytesIO(s.http.get(f"/api/cinema/{eid}/export/file").content))
    n = z.namelist()
    assert sum(x.startswith("01_DIALOGUES/") for x in n) == 99 and sum(x.startswith("02_CHARACTERS/") for x in n) == 12 and {"03_MASTER/master_timed.wav", "04_SUBTITLES/mongolian.srt", "04_SUBTITLES/mongolian.vtt", "05_PROJECT/timeline.json", "05_PROJECT/characters.json", "05_PROJECT/dialogues.json", "05_PROJECT/project.json", "06_QUALITY_REPORT/quality_report.csv"} <= set(n)
    assert "01_DIALOGUES/001_00-00-12-400_MILA.wav" in n
    rd = lambda k: sf.read(io.BytesIO(z.read(k)), dtype="float32")
    m, sr = rd("03_MASTER/master_timed.wav")
    total = d["lines"][-1]["end_ms"]
    assert sr == 48000 and abs(len(m) - total * 48) <= 48 and abs(m[: 12400 * 48 - 10]).max() == 0
    tl, over = json.loads(z.read("05_PROJECT/timeline.json")), 0
    spans = sorted((c["start_sample"], c["start_sample"] + c["duration_ms"] * 48, c["audio"]) for t in tl["tracks"] for c in t["clips"])
    for i, (a, b, f) in enumerate(spans):  # every clip is found in the film at its own sample, also the last one
        w, _ = rd(f)
        if (i and spans[i - 1][1] > a) or i + 1 < len(spans) and spans[i + 1][0] < a + len(w):
            over += 1
            continue
        k = min(len(w), len(m) - a)
        assert np.abs(m[a: a + k] - w[:k]).max() < 2e-4, f
    assert over < 30
    stems = sum(rd(x)[0] for x in n if x.startswith("02_"))
    assert len(stems) == len(m) and np.abs(stems - m).max() < 1e-3      # the characters together are the film
    assert z.read("04_SUBTITLES/mongolian.srt").decode().startswith("1\n00:00:12,400 --> 00:00:16,000\n")
    assert not any(w in z.read(x).decode("utf-8") for x in n if x.endswith((".json", ".csv", ".txt", ".otio")) for w in ("C:\\", "C:/", str(s.tmp)))


def test_a_film_without_a_gap_is_called_complete_and_opens_again(s):
    eid = add(s, FOUR, name="PART 00")
    make(s, eid)
    s.http.put(f"/api/cinema/{eid}", json={"duration_ms": 12000})
    q = export(s, eid, stereo=True)
    assert q["complete"] and "DUTUU" not in q["name"] and q["duration_ms"] == 12000
    raw = s.http.get(f"/api/cinema/{eid}/export/file").content
    z = zipfile.ZipFile(io.BytesIO(raw))
    m, sr = sf.read(io.BytesIO(z.read("03_MASTER/master_timed.wav")))
    assert m.shape == (12000 * 48, 2)
    r = s.http.post("/api/cinema/open", content=raw)
    assert r.status_code == 200, r.text
    a, b = get(s, eid), get(s, r.json()["id"])
    f = lambda d: [(x["start_ms"], x["end_ms"], x["text"], x["tags"]["emotions"], bool(x["tags"]["monologue"])) for x in d["lines"]]
    assert f(a) == f(b) and [c["voice_id"] for c in a["characters"]] == [c["voice_id"] for c in b["characters"]] and all(x["cur"] == 0 for x in b["lines"])
    q2 = export(s, r.json()["id"], stereo=True)
    m2, _ = sf.read(io.BytesIO(zipfile.ZipFile(io.BytesIO(s.http.get(f"/api/cinema/{r.json()['id']}/export/file").content)).read("03_MASTER/master_timed.wav")))
    assert q2["complete"] and m2.shape == m.shape and np.corrcoef(m[:, 0], m2[:, 0])[0, 1] > .995
    assert s.http.post("/api/cinema/open", content=b"no zip").status_code == 400


def test_a_bad_project_is_refused_before_anything_is_stored(s):
    def pack(d):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("05_PROJECT/project.json", json.dumps(d))
        return b.getvalue()
    base = {"MVS_PROJECT_VERSION": 1, "series": "а", "name": "б", "duration_ms": 1, "characters": [{"id": "c", "name": "М"}], "dialogues": [{"id": "d", "character_id": "c", "start_ms": 0, "end_ms": 1, "text": "т", "audio": "../../s.db"}]}
    for d in (base | {"MVS_PROJECT_VERSION": 2}, base, base | {"dialogues": [base["dialogues"][0] | {"character_id": "x"}]}, []):
        assert s.http.post("/api/cinema/open", content=pack(d)).status_code == 400
    assert s.http.get("/api/cinema").json() == []


def test_a_long_film_has_no_drift(tmp_path):
    """The last of 1500 lines over 100 minutes stands at its own sample, and the track is written in blocks."""
    f = tmp_path / "c.wav"
    sf.write(str(f), tone(.5), SR, subtype="PCM_16")
    g = tmp_path / "c48.wav"
    cinema_export.resampled(f, g, 48000)
    at = [i * 4000 + i % 7 for i in range(1500)]
    out = tmp_path / "m.wav"
    cinema_export.track(out, [(a, g) for a in at], 6_000_000, 48000)
    i = sf.info(str(out))
    w, _ = sf.read(str(g), dtype="float32")
    assert i.frames == 6_000_000 * 48
    for a in (at[0], at[777], at[-1]):
        y, _ = sf.read(str(out), start=a * 48, stop=a * 48 + len(w), dtype="float32")
        assert np.abs(y - w).max() < 1e-4
    out.unlink()


def test_a_song_comes_from_the_user_with_their_word_for_it(s):
    eid = add(s, "[00:01.0 - 00:04.0] МИЛА (дуулна)\nГолын цаана гэрэл асна.\n")
    x = get(s, eid)["lines"][0]
    assert x["status"] in ("none", "review") and make(s, eid)["lines"] == 0 and not s.e.calls
    b = io.BytesIO()
    sf.write(b, tone(2.0, 300), 44100, format="WAV")
    u = f"/api/cinema/{eid}/lines/{x['id']}/audio?filename=duu.wav"
    assert s.http.post(u, content=b.getvalue()).status_code == 400 and s.http.post(u.replace(".wav", ".exe") + "&mine=true", content=b"MZ").status_code == 400 and s.http.post(u + "&mine=true", content=b"nothing").status_code == 400
    assert s.http.post(u + "&mine=true", content=b.getvalue()).status_code == 200
    x = get(s, eid)["lines"][0]
    assert x["status"] == "done" and x["takes"][0]["name"] == "duu.wav" and x["fit"]["tempo"] == 1.0 and export(s, eid)["complete"]


@pytest.mark.skipif(not FF, reason="needs FFmpeg")
@pytest.mark.parametrize("fmt, rate", [("mp3", 48000), ("flac", 44100), ("flac", 48000), ("wav", 24000)])
def test_other_formats_have_the_same_length(s, tmp_path, fmt, rate):
    import subprocess
    eid = add(s, FOUR)
    make(s, eid)
    q = export(s, eid, format=fmt, rate=rate, mp3=fmt == "mp3")
    assert q["state"] == "done", q["text"]
    z = zipfile.ZipFile(io.BytesIO(s.http.get(f"/api/cinema/{eid}/export/file").content))
    n = z.namelist()
    assert sum(x.endswith("." + fmt) and x.startswith("01_") for x in n) == 4 and sum(x.endswith("." + fmt) and x.startswith("02_") for x in n) == 3 and f"03_MASTER/master_timed.{fmt}" in n
    probe = Path(FF).with_name("ffprobe" + Path(FF).suffix)
    for x in [x for x in n if x.startswith(("02_", "03_"))]:
        f = tmp_path / Path(x).name
        f.write_bytes(z.read(x))
        r = subprocess.run([str(probe), "-v", "error", "-show_entries", "stream=sample_rate,duration", "-of", "json", str(f)], capture_output=True).stdout
        i = json.loads(r)["streams"][0]
        assert int(i["sample_rate"]) == rate and abs(float(i["duration"]) - 10.0) < (.08 if x.endswith(".mp3") else .001), (x, i)


def test_the_export_stops_when_the_disk_is_too_small(s, monkeypatch):
    eid = add(s, FOUR)
    make(s, eid)
    monkeypatch.setattr(cinema_export.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=1_000_000))
    q = export(s, eid)
    assert q["state"] == "failed" and "Дискний" in q["text"] and not list((s.tmp / "exports").rglob("*.zip"))


def test_age_decides_and_an_unknown_age_never_gets_a_child(s):
    s.db.x("UPDATE voices SET name_mn='Өсвөр насны охин А', f0=290 WHERE id='v1'")
    s.db.x("UPDATE voices SET name_mn='Хүүхэд, хүү Б', f0=270 WHERE id='v0'")
    eid = add(s, FOUR)
    c = {x["name"]: x for x in get(s, eid)["characters"]}
    s.http.put(f"/api/cinema/char/{c['МАКС']['id']}", json={"age": "Хүүхэд"})
    s.http.post(f"/api/cinema/{eid}/people/cast")
    c = {x["name"]: x["voice_id"] for x in get(s, eid)["characters"]}
    assert c["МАКС"] == "v0" and "v1" not in (c["МИЛА"], c["НОРА"])
