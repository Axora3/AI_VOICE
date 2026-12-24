"""The recording plan and the takes: numbers, growth, shrinking, crashes, two people, double clicks. No sound model needed."""
import io
import json
import wave

import pytest

from server import sentences as S
from server.db import DB
from server.recorder import MIN_CLIPS, PlanError, Recorder, is_val, sessions, split, wav_ok


def wav(n=48000, v=1000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes(int(v).to_bytes(2, "little", signed=True) * n)
    return b.getvalue()


class Fake:
    """Stands in for the sound checks: the quality is what the test says."""
    ok, notes, dur, k = True, [], 3.0, 0

    def judge(self, rep, text):
        return self.ok, list(self.notes)

    def inspect(self, p):
        Fake.k += 1
        return {"duration_s": self.dur, "snr_estimate_db": 30, "peak": 0.5, "sample_rate": 48000, "speech_s": 2.5, "clipped_ratio": 0, "fingerprint": [Fake.k]}

    def same(self, a, b):
        return a == b


@pytest.fixture
def r(tmp_path):
    x = Recorder(DB(tmp_path / "s.db"), tmp_path)
    x.f = Fake()
    return x


def rec(r, n, pid="default"):
    """Reads the next n sentences the plan asks for."""
    for _ in range(n):
        x = r.window(pid)["queue"][0]
        t = r.save(pid, x["sid"], wav(), x["text"], f"{r.db.q('SELECT COUNT(*) n FROM rec_takes')[0]['n']:012x}", r.f.judge, r.f.inspect, r.f.same)
        assert t["approved_at"]


def test_presets_and_free_numbers(r):
    for n in (1, 30, 75, 100, 120, 250, 300):
        assert r.set_plan("default", {"total": n})["total"] == n
        assert r.status("default")["remaining"] == n
    assert r.set_plan("default", {"total": "75"})["total"] == 75
    for bad in (0, -5, "", "abc", 30.5, "12a", 10**9, True, float("nan"), float("inf"), "１２"*5):
        with pytest.raises(PlanError):
            r.set_plan("default", {"total": bad})
    assert r.profile("default")["plan"]["total"] == 75  # a refused value changes nothing


def test_301_needs_a_new_sentence_and_nothing_is_repeated(r):
    with pytest.raises(PlanError, match="1 дутуу"):
        r.set_plan("default", {"total": 301})
    p = r.preview("default", {"total": 301})
    assert p["missing"] == 1 and p["available"] == 300
    assert r.add("default", ["Манай хөрш өглөө бүр цэцгээ усалж, шувуудад будаа цацдаг."])["added"] == 1
    assert r.set_plan("default", {"total": 301})["total"] == 301
    q = r.window("default")["queue"]
    assert len(q) == 301 and len({S.key(x["text"]) for x in q}) == 301


def test_sessions():
    assert sessions(300, 10) == [10] * 30 and sessions(75, 10) == [10] * 7 + [5] and sum(sessions(301, 30)) == 301


def test_growing_keeps_what_is_done(r):
    rec(r, 30)
    before = set(r.approved("default"))
    assert r.status("default")["remaining"] == 0
    r.set_plan("default", {"total": 100})
    assert r.status("default")["remaining"] == 70
    r.set_plan("default", {"total": 300})
    s = r.status("default")
    assert s["remaining"] == 270 and s["approved"] == 30 and set(r.approved("default")) == before


def test_shrinking_removes_nothing_and_only_chooses(r):
    r.set_plan("default", {"total": 120})
    rec(r, 120)
    p = r.preview("default", {"total": 50})
    assert p["keeps_extra"] == 70 and p["remaining"] == 0
    r.set_plan("default", {"total": 50})
    assert len(r.approved("default")) == 120
    sel = r.selection("default", 50)
    assert len(sel["clips"]) == 50 and sel["can_train"] and sel["approved"] == 120
    r.set_plan("default", {"total": 300})
    assert r.status("default")["remaining"] == 180


def test_selection_is_stable_when_the_collection_grows(r):
    r.set_plan("default", {"total": 100})
    rec(r, 40)
    a = {c["sid"]: c["split"] for c in r.selection("default", 40)["clips"]}
    rec(r, 60)
    b = {c["sid"]: c["split"] for c in r.selection("default", 100)["clips"]}
    assert set(a) <= set(b)
    assert all(b[s] == "val" for s in a if is_val(s))  # held out once, held out always


def test_only_one_chosen_approved_take_counts(r):
    x = r.window("default")["queue"][0]
    args = (r.f.judge, r.f.inspect, r.f.same)
    a = r.save("default", x["sid"], wav(v=1), x["text"], "aaaaaaaaaaaa", *args)
    b = r.save("default", x["sid"], wav(v=2), x["text"], "bbbbbbbbbbbb", *args)
    assert r.path(a["id"]).read_bytes() != r.path(b["id"]).read_bytes()  # the earlier reading is still there
    assert r.status("default")["approved"] == 1 and r.approved("default")[x["sid"]]["id"] == b["id"]
    r.decide(a["id"], True)
    assert r.approved("default")[x["sid"]]["id"] == a["id"] and r.status("default")["approved"] == 1
    r.decide(a["id"], False)
    s = r.status("default")
    assert s["approved"] == 0 and s["retake"] == 1


def test_double_click_gives_one_take(r):
    x = r.window("default")["queue"][0]
    args = (r.f.judge, r.f.inspect, r.f.same)
    r.save("default", x["sid"], wav(), x["text"], "aaaaaaaaaaaa", *args)
    assert r.save("default", x["sid"], wav(), x["text"], "aaaaaaaaaaaa", *args)["repeated"]
    assert len(r.takes("default")) == 1


def test_skipped_and_bad_takes_do_not_count(r):
    r.set_plan("default", {"total": 5})
    q = r.window("default")["queue"]
    r.skip("default", q[0]["sid"])
    r.f.ok, r.f.notes = False, ["Хэт богино"]
    r.save("default", q[1]["sid"], wav(), q[1]["text"], "aaaaaaaaaaaa", r.f.judge, r.f.inspect, r.f.same)
    s = r.status("default")
    assert s["approved"] == 0 and s["skipped"] == 1 and s["retake"] == 1 and s["remaining"] == 5
    with pytest.raises(PlanError):
        r.decide("aaaaaaaaaaaa", True)


def test_a_noisy_take_waits_for_the_user(r):
    r.f.notes = ["Орчны чимээ ихтэй"]
    x = r.window("default")["queue"][0]
    t = r.save("default", x["sid"], wav(), x["text"], "aaaaaaaaaaaa", r.f.judge, r.f.inspect, r.f.same)
    assert t["ok"] and not t["approved_at"] and r.status("default")["approved"] == 0
    assert r.decide(t["id"], True)["approved_by"] == "user" and r.status("default")["approved"] == 1


def test_recognition_only_asks_and_the_user_decides(r):
    rec(r, 1)
    t = r.takes("default")[0]
    assert r.heard(t["id"], 0.9, "өөр үг", 0.45) and r.status("default")["approved"] == 0
    r.decide(t["id"], True)
    assert not r.heard(t["id"], 0.9, "өөр үг", 0.45) and r.status("default")["approved"] == 1


def test_changed_words_never_inherit_the_old_sound(r):
    rec(r, 1)
    sid = r.takes("default")[0]["sid"]
    e = r.edit("default", sid, "Энэ бол огт өөр шинэ өгүүлбэр юм.")
    assert e["changed"] and e["sid"] != sid and e["kept_takes"] == 1 and not r.takes("default", e["sid"])
    assert r.takes("default", sid)[0]["text"] != "Энэ бол огт өөр шинэ өгүүлбэр юм."


def test_two_people_do_not_mix(r):
    p = r.create("Ээж")
    with pytest.raises(PlanError):
        r.create("ээж")
    rec(r, 3)
    rec(r, 2, p["id"])
    r.set_plan(p["id"], {"total": 150})
    assert r.status("default")["approved"] == 3 and r.status(p["id"])["approved"] == 2 and r.profile("default")["plan"]["total"] == 30
    assert all(c["path"].startswith(p["id"] + "/") for c in r.selection(p["id"])["clips"])


def test_a_restart_goes_on_at_the_same_sentence(r, tmp_path):
    rec(r, 7)
    nxt = r.status("default")["next"]
    again = Recorder(r.db, tmp_path)
    assert again.status("default")["next"] == nxt and again.status("default")["approved"] == 7


def test_after_a_crash(r, tmp_path):
    rec(r, 2)
    x = r.window("default")["queue"][0]
    d = tmp_path / "training/default/takes" / x["sid"]
    d.mkdir(parents=True)
    (d / "cccccccccccc.wav").write_bytes(wav())       # the sound was saved, the row was not
    (d / "dddddddddddd.part").write_bytes(wav()[:500])  # cut while writing
    bad = r.takes("default")[0]
    r.path(bad["id"]).write_bytes(b"x")
    h = r.health("default")
    assert len(h["recoverable"]) == 1 and len(h["unfinished"]) == 1 and [b["id"] for b in h["broken"]] == [bad["id"]]
    assert r.status("default")["approved"] == 1  # a damaged file is not counted
    assert r.recover("default", r.f.judge, r.f.inspect, r.f.same) == 1
    assert not r.takes("default", x["sid"])[0]["approved_at"]  # it comes back for listening first
    assert (d / "dddddddddddd.part").exists()  # nothing is deleted


def test_changed_content_is_found(r):
    rec(r, 1)
    t = r.takes("default")[0]
    raw = bytearray(r.path(t["id"]).read_bytes())
    raw[-1] ^= 1
    r.path(t["id"]).write_bytes(raw)
    assert r.health("default")["ok"] and not r.health("default", deep=True)["ok"] and not r.health("default")["ok"]


def test_recordings_of_v22_are_copied_not_moved(tmp_path):
    d = tmp_path / "training/default"
    (d / "wavs").mkdir(parents=True)
    raw = [wav(v=k + 1) for k in range(3)]
    for k, w in enumerate(raw):
        (d / "wavs" / f"{k:04d}.wav").write_bytes(w)
    state = {"clips": {str(k): {"ok": True, "notes": ["Орчны чимээ ихтэй"], "duration_s": 2.9, "at": 1798120688.0 + k} for k in range(3)}, "skipped": [5], "consent": True, "consent_at": 1.0}
    (d / "state.json").write_text(json.dumps(state), encoding="utf-8")
    db = DB(tmp_path / "s.db")
    for _ in range(3):  # every start; nothing doubles
        r = Recorder(db, tmp_path)
    assert r.status("default")["approved"] == 3 and len(r.takes("default")) == 3 and r.profile("default")["consent"]
    assert [r.path(t["id"]).read_bytes() for t in r.takes("default")] == raw
    assert [(d / "wavs" / f"{k:04d}.wav").read_bytes() for k in range(3)] == raw and json.loads((d / "state.json").read_text(encoding="utf-8")) == state


def test_old_recordings_drowned_in_noise_are_kept_but_wait_for_the_user(tmp_path):
    d = tmp_path / "training/default"
    (d / "wavs").mkdir(parents=True)
    (d / "wavs" / "0000.wav").write_bytes(wav())
    (d / "state.json").write_text(json.dumps({"clips": {"0": {"ok": True, "notes": [], "duration_s": 2.9, "snr_db": 1.6, "at": 5.0}}}), encoding="utf-8")
    r = Recorder(DB(tmp_path / "s.db"), tmp_path)
    t = r.takes("default")[0]
    assert r.path(t["id"]).read_bytes() == wav() and not t["approved_at"] and r.status("default")["approved"] == 0 and r.status("default")["retake"] == 1
    r.decide(t["id"], True)
    assert r.status("default")["approved"] == 1  # the user may still say yes


def test_every_short_plan_is_balanced():
    for n in (30, 50, 100):
        kinds = {}
        for x in S.ordered(S.bank())[:n]:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        assert len(kinds) >= 9 and max(kinds.values()) - min(kinds.values()) <= max(2, n // 20), (n, kinds)
    narr = [x["kind"] for x in S.ordered(S.bank(), "narrator")[:40]]
    assert sum(k in ("narration", "toon") for k in narr) > 18


def test_the_check_sentences_are_apart_from_everything():
    held = {S.key(t) for t in S.heldout()}
    assert len(held) == 20 and not held & {S.key(x["text"]) for x in S.bank()} and len(S.bank()) == 300
    assert S.check([(1, S.heldout()[0].upper())], {})[0]["status"] == "heldout"


def test_import(r):
    text = "﻿Өнөөдөр үүлэрхэг байна.\r\nӨнөөдөр үүлэрхэг байна!\r\n\r\nHello world\nЄнөөдөр їнэхээр сайхан байна.\r" + S.bank()[0]["text"] + "\nЭвдэрсэн \ufffd мөр байна."
    rows = r.import_check("default", S.rows_of(text, "txt"))
    assert [x["status"] for x in rows] == ["ok", "repeated", "empty", "not_mongolian", "ok", "in_list", "damaged"]
    assert rows[4]["text"].startswith("Өнөөдөр үнэхээр")
    csv = "id;өгүүлбэр\n1;\"Нэг, хоёр гэж тоолов.\"\n2;Дараагийн мөр энэ байна.\n"
    assert [x["text"] for x in r.import_check("default", S.rows_of(csv, "csv"))] == ["Нэг, хоёр гэж тоолов.", "Дараагийн мөр энэ байна."]
    assert S.decode("Өглөө".encode("utf-16"))[0] == "Өглөө" and S.decode("Сайн".encode("cp1251"))[1]
    nfd = "Йогийн дасгал өглөө хийдэг."
    import unicodedata
    assert r.import_check("default", [(1, unicodedata.normalize("NFD", nfd))])[0]["text"] == nfd


def test_training_needs_enough_not_just_the_goal(r):
    rec(r, 10)
    s = r.selection("default")
    assert not s["can_train"] and str(MIN_CLIPS) in s["why"][0]
    r.f.dur = 0.8  # approved, but the trainer would leave it out
    rec(r, 1)
    assert r.selection("default")["unfit"] == 1


def test_split_never_leaves_validation_empty():
    s = split([f"b{i:04d}" for i in range(30)])
    assert sum(v == "val" for v in s.values()) >= 3


def test_only_whole_wavs_are_accepted():
    assert wav_ok(wav()) and not wav_ok(wav()[:-100]) and not wav_ok(b"") and not wav_ok(b"RIFF")
