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


# ---------------------------------------------------------------- V2.3.1: reading again
def one(r, x, tid, ok=True, notes=(), v=1000):
    r.f.ok, r.f.notes = ok, list(notes)
    return r.save("default", x["sid"], wav(v=v), x["text"], tid, r.f.judge, r.f.inspect, r.f.same)


def groups(r):
    s = r.status("default")
    assert s["takes_used"] + s["takes_older"] + s["takes_rejected"] + s["takes_pending"] == s["attempts"] == len(r.takes("default"))
    return s


def test_goal_extra_and_attempts_are_counted_apart(r):
    r.set_plan("default", {"total": 5})
    rec(r, 5)
    r.set_plan("default", {"total": 3})
    x = next(i for i in r.items("default") if i["sid"] == r.takes("default")[0]["sid"])
    one(r, x, "aaaaaaaaaaaa", v=5)                                        # read again and good
    one(r, x, "bbbbbbbbbbbb", ok=False, notes=["Чимээ яриаг дарж байна"], v=6)  # read again and bad
    s = groups(r)
    assert (s["approved"], s["extra"], s["attempts"], s["takes_older"], s["takes_rejected"], s["ready"]) == (5, 2, 7, 1, 1, 5)
    assert r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa" and s["retake"] == 0  # a failed retake does not take the good one away
    assert r.profiles()[0]["approved"] == 5


def test_a_good_retake_leaves_the_list_and_the_old_file_stays(r):
    x = r.window("default")["queue"][0]
    one(r, x, "aaaaaaaaaaaa", ok=False, notes=["Яриа сонсогдсонгүй"], v=1)
    old = r.path("aaaaaaaaaaaa").read_bytes()
    assert r.attention("default") == [x["sid"]]
    one(r, x, "bbbbbbbbbbbb", v=2)
    assert r.attention("default") == [] and r.path("aaaaaaaaaaaa").read_bytes() == old and len(r.takes("default", x["sid"])) == 2


def test_cancelling_a_retake_gives_the_previous_one_back(r):
    x = r.window("default")["queue"][0]
    one(r, x, "aaaaaaaaaaaa", v=1)
    one(r, x, "bbbbbbbbbbbb", v=2)
    r.withdraw("bbbbbbbbbbbb", "aaaaaaaaaaaa")
    assert r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa" and r.path("bbbbbbbbbbbb").exists() and groups(r)["takes_rejected"] == 1
    assert not r.heard("bbbbbbbbbbbb", 0.9, "өөр", 0.45)  # recognition that ends later does not bring a cancelled one back
    y = r.window("default")["queue"][0]
    one(r, y, "cccccccccccc", v=3)
    r.withdraw("cccccccccccc")
    assert y["sid"] not in r.approved("default") and y["sid"] in r.attention("default")
    with pytest.raises(PlanError):  # a take of another sentence can never be put in its place
        r.withdraw("bbbbbbbbbbbb", "cccccccccccc")
    assert r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa"


def test_a_doubtful_retake_waits_while_the_old_one_counts(r):
    x = r.window("default")["queue"][0]
    one(r, x, "aaaaaaaaaaaa", v=1)
    one(r, x, "bbbbbbbbbbbb", v=2)
    assert r.heard("bbbbbbbbbbbb", 0.1, "дутуу", 0.45, ["нар"])  # few wrong letters, but a word is missing
    s = groups(r)
    assert r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa" and r.attention("default") == [x["sid"]] and s["takes_pending"] == 1 and s["approved"] == 1
    r.decide("bbbbbbbbbbbb", True)
    assert r.approved("default")[x["sid"]]["id"] == "bbbbbbbbbbbb" and r.attention("default") == []
    r.decide("aaaaaaaaaaaa", True)  # an earlier version can be chosen again
    assert r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa" and r.status("default")["approved"] == 1


def test_choosing_another_version_settles_the_doubt(r):
    x = r.window("default")["queue"][0]
    one(r, x, "aaaaaaaaaaaa", v=1)
    r.heard("aaaaaaaaaaaa", 0.9, "өөр", 0.45)
    one(r, x, "bbbbbbbbbbbb", v=2)
    assert r.attention("default") == [] and groups(r)["takes_pending"] == 0


def test_the_same_file_twice_is_a_duplicate(r):
    x = r.window("default")["queue"][0]
    one(r, x, "aaaaaaaaaaaa", v=1)
    t = one(r, x, "bbbbbbbbbbbb", v=1)
    assert not t["ok"] and t["metrics"]["dup"] and r.approved("default")[x["sid"]]["id"] == "aaaaaaaaaaaa"


def test_a_poor_recording_approved_long_ago_stays_approved_but_out_of_training(r):
    rec(r, 4)
    t = r.takes("default")[0]
    m = {k: v for k, v in t["metrics"].items() if k not in ("hum", "dup")}
    r.db.x("UPDATE rec_takes SET metrics=?, approved_by='user' WHERE id=?", (json.dumps(m), t["id"]))
    r.f.ok, r.f.notes, before = False, ["50 Гц"], r.path(t["id"]).read_bytes()
    assert r.remeasure(r.f.judge, r.f.inspect) == 1 and r.remeasure(r.f.judge, r.f.inspect) == 0
    s = r.status("default")
    assert (s["approved"], s["held"], s["ready"], s["retake"]) == (4, 1, 3, 1) and r.path(t["id"]).read_bytes() == before
    sel = r.selection("default")
    assert sel["held"] == 1 and t["id"] not in {c["take"] for c in sel["clips"]}
    r.set_plan("default", {"hold_bad": False})  # the user may still insist
    assert r.selection("default")["held"] == 0 and len(r.selection("default")["clips"]) == 4


def test_retake_settings(r):
    p = r.set_plan("default", {"retry_mode": "manual"})
    assert not p["retry_end"] and p["version"] == 1
    assert r.set_plan("default", {"retry_end": True})["retry_mode"] == "end"
    assert r.set_plan("default", {"retry_end": False})["retry_mode"] == "manual"
    p = r.set_plan("default", {"retry_mode": "now", "retry_limit": 0})
    assert r.set_plan("default", {"retry_end": False})["retry_mode"] == "now"
    for bad in ({"retry_limit": 4}, {"retry_limit": -1}, {"retry_mode": "secretly"}):
        with pytest.raises(PlanError):
            r.set_plan("default", bad)
    assert Recorder(r.db, r.root.parent).profile("default")["plan"]["retry_limit"] == 0  # kept after a restart
    q = r.create("Ээж")
    assert q["plan"]["retry_mode"] == "end"  # and another person has their own


def test_missing_words():
    pytest.importorskip("fastapi")
    from server.routes_train import missing_words
    assert missing_words("Тэр үргэлж цагтаа ирдэг хүн.", "тэр үргэлж цагтаа ирдэг хүн") == []
    assert missing_words("Тэр үргэлж цагтаа ирдэг хүн.", "тэр үргэлж ирдэг хүн") == ["цагтаа"]
    assert missing_words("Хөрш айлын нохой шөнөжин хуцлаа.", "хөршээлийн нохой шөнжин хуцлаа") == []   # joined and misspelt by recognition
    assert len(missing_words("Гал тогоонд боорцог үнэртэж байна.", "")) == 5


def test_every_check_says_what_it_measured():
    pytest.importorskip("fastapi")
    from server.routes_train import checks
    t = {"text": "Тэр үргэлж цагтаа ирдэг хүн.", "duration_s": 3.0, "read_error": None, "metrics": {"peak": 0.4, "snr_db": 30, "speech_s": 2, "hum": 0.01, "clipped": 0, "dup": False}}
    st = lambda **m: {c["id"]: c["state"] for c in checks(t | {"metrics": t["metrics"] | m})}
    good = st()
    assert len(good) == 9 and good["words"] == good["sentence"] == "none" and {v for k, v in good.items() if k not in ("words", "sentence")} == {"ok"}
    assert st(speech_s=0)["speech"] == "err" and st(hum=0.7, snr_db=1)["hum"] == "err" and st(hum=0.7)["hum"] == "warn" and st(snr_db=1)["noise"] == "err"
    assert st(clipped=0.01)["clipping"] == "err" and st(peak=0.02)["volume"] == "err" and st(peak=0.05)["volume"] == "warn" and st(dup=True)["duplicate"] == "err"
    assert st(peak=0.0002)["speech"] == "err" and st(peak=0.0002)["noise"] == "none"
    heard = {c["id"]: c for c in checks(t | {"read_error": 0.6, "metrics": t["metrics"] | {"missing": ["хүн"]}})}
    assert heard["words"]["state"] == heard["sentence"]["state"] == "warn" and heard["words"]["words"] == ["хүн"]


def test_the_listener_stays_warm_and_comes_back(tmp_path):
    import sys
    from server.listener import Listener
    w = tmp_path / "w.py"
    w.write_text("import sys,json,os\nfor l in sys.stdin: print(json.dumps([{'heard': str(os.getpid())} for _ in json.loads(l)]), flush=True)\n")
    x = Listener(60, [sys.executable, str(w)])
    a = x(["a", "b"])
    assert len(a) == 2 and x(["c"])[0] == a[0]
    x.p.kill()
    x.p.wait()
    assert x(["d"])[0] != a[0]
    x.timer.cancel()
    x.close()
    y = Listener(60, [sys.executable, "-c", "pass"])
    with pytest.raises(RuntimeError):
        y(["a"])
    y.timer.cancel()
