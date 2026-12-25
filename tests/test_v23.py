"""Queue, cache, history, heat, schedule and estimates of V2.3, with an engine that makes speech-like noise."""
import json
import time
import types

import numpy as np
import pytest

if not hasattr(pytest.importorskip("soundfile"), "write"):  # test_v22 may have put a stand-in there
    pytest.skip("needs the server's Python: scripts/run_tests.py", allow_module_level=True)

from mn_layer.dictionary import PronunciationDictionary  # noqa: E402
from mn_layer.origins import displayed, origins  # noqa: E402
from server import consistency, revisions, smart, thermal  # noqa: E402
from server.db import DB, now  # noqa: E402
from server.gpu import Busy, GpuLane  # noqa: E402
from server.jobs import SR, JobManager  # noqa: E402
from server.scheduler import Scheduler  # noqa: E402
from server.translation_check import check, numbers  # noqa: E402
from server.verify import judge  # noqa: E402


class Engine:
    id, revision, heavy, device_pref = "omnivoice", "r1", True, "cuda"
    info = {"capabilities": {"num_step": True}, "id": "omnivoice"}

    def __init__(self):
        self.calls, self.loaded, self.wait = [], False, 0.0

    def status(self):
        return types.SimpleNamespace(loaded=self.loaded, device="cuda")

    def load(self):
        self.loaded = True

    def synthesize(self, text, seed=0, **kw):
        self.calls.append(text)
        time.sleep(self.wait)
        n = int(SR * max(0.5, len(text) / 14))
        return (0.2 * np.random.default_rng(seed).standard_normal(n)).astype(np.float32)


@pytest.fixture
def j(tmp_path):
    e = Engine()
    hub = types.SimpleNamespace(get=lambda k: e, use=lambda k: e, set_note=lambda f: None)
    x = JobManager(DB(tmp_path / "s.db"), hub, tmp_path, PronunciationDictionary(tmp_path / "d.json"))
    x.e = e
    x.on_done = lambda *a: None
    for v in ("v", "w"):
        x.db.insert("voices", {"id": v, "name_mn": v, "kind": "designed", "engine": "omnivoice", "instruct": "male", "verification": "verified", "created": now()})
    return x


V = {"id": "v", "engine": "omnivoice"}
TEXT = "Нэгдүгээр өгүүлбэр энд байна.\n\nХоёрдугаар өгүүлбэр энд байна.\n\nГуравдугаар өгүүлбэр энд байна."


def until(f, s=15):
    t = time.time()
    while not (r := f()):
        assert time.time() - t < s, "timeout"
        time.sleep(0.02)
    return r


def status(j, g):
    return j.db.q("SELECT status FROM generations WHERE id=?", (g,))[0]["status"]


def done(j, g):
    until(lambda: status(j, g) in ("done", "failed") and j.current is None)
    assert status(j, g) == "done", j.db.q("SELECT error FROM generations WHERE id=?", (g,))


def files(j, g):
    return [(c["audio_path"], (j.data / c["audio_path"]).read_bytes()) for c in j.db.q("SELECT audio_path FROM chunks WHERE generation_id=? ORDER BY idx", (g,))]


# ---------------------------------------------------------------- cache
def test_one_changed_sentence_costs_one_sentence(j):
    a = j.create(text=TEXT, voice=V, settings={}, seed=5)
    done(j, a)
    assert len(j.e.calls) == 3
    b = j.create(text=TEXT.replace("Хоёрдугаар", "Шинэ"), voice=V, settings={}, seed=5)
    done(j, b)
    assert len(j.e.calls) == 4
    st = j.eta.stats(b)
    assert st["cache_hits"] == 2 and st["cache_saved_s"] >= 0 and st["takes"] == 1


def test_key_holds_everything_that_changes_the_sound(j, tmp_path):
    c, s = {"speed": None, "take": 0}, {"num_step": 32, "speed": 0.9}
    k = lambda text="а", vid="v", va=None, c=c, s=s, seed=1: j._cache_key(text, vid, va or {"instruct": "male"}, c, s, seed)
    ref = tmp_path / "r.wav"
    ref.write_bytes(b"one")
    base, all_ = k(), {k()}
    r1 = k(va={"ref_audio": str(ref), "ref_text": "x"})
    ref.write_bytes(b"two!")
    r2 = k(va={"ref_audio": str(ref), "ref_text": "x"})
    j.e.revision = "r2"
    rev = k()
    j.e.revision = "r1"
    for x in (k(text="б"), k(vid="w"), k(c={**c, "take": 1}), k(c={**c, "speed": 1.1}), k(s={**s, "num_step": 16}), k(s={**s, "guidance_scale": 3}), k(s={**s, "temperature": 1}), k(seed=2), k(s={**s, "verify": True}),
              k(s={**s, "verify": True, "retakes": 2}), k(s={**s, "pace_cps": 9}), k(s={**s, "language": "en"}), r1, r2, rev):
        assert x not in all_
        all_.add(x)
    assert k() == base and k(s={**s, "sentence_pause_ms": 900, "volume_db": -3}) == base  # pauses and level are applied later


def test_reading_again_on_purpose_never_returns_the_old_sound(j):
    g = j.create(text=TEXT, voice=V, settings={}, seed=5)
    done(j, g)
    old = files(j, g)
    j.enqueue(g, chunk_idx=[1])
    done(j, g)
    new = files(j, g)
    assert new[0] == old[0] and new[2] == old[2] and new[1][1] != old[1][1]
    assert (j.data / old[1][0]).exists()  # the earlier reading is kept


# ---------------------------------------------------------------- history of a narration
def test_undo_and_redo_are_exact(j):
    g = j.create(text=TEXT, voice=V, settings={"rhythm": "old"}, seed=5)
    done(j, g)
    out = j.data / "outputs" / f"{g}.wav"
    v0 = out.read_bytes()
    j.enqueue(g, chunk_idx=[1])
    done(j, g)
    v1 = out.read_bytes()
    assert v1 != v0
    revisions.begin(j.db, g, "завсар")
    j.db.x("UPDATE chunks SET pause_after_ms=1500 WHERE generation_id=? AND idx=0", (g,))
    j.finish(g)
    v2 = out.read_bytes()
    assert len(v2) - len(v1) == 2 * int(SR * 0.8)
    for want in (v1, v0):
        revisions.move(j.db, g, -1)
        j.finish(g)
        assert out.read_bytes() == want
    with pytest.raises(LookupError):
        revisions.move(j.db, g, -1)
    revisions.move(j.db, g, 1)
    j.finish(g)
    assert out.read_bytes() == v1
    h = revisions.history(j.db, g)
    assert h["undo"] and h["redo"] and len(h["items"]) == 3


def test_locked_parts_do_not_change(j):
    g = j.create(text=TEXT, voice=V, settings={}, seed=5)
    done(j, g)
    old = files(j, g)
    j.db.x("UPDATE chunks SET locked=1 WHERE generation_id=? AND idx=0", (g,))
    assert j.enqueue(g, only_failed=False) == 2
    done(j, g)
    assert files(j, g)[0] == old[0] and files(j, g)[1] != old[1]


def test_right_after_done_the_gpu_is_free_for_the_next_one(j):
    for k in range(5):
        g = j.create(text=f"Богино {k}.", voice=V, settings={}, seed=k)
        until(lambda: status(j, g) == "done")
        assert j.free()
        j.lane.acquire("llm", 0)
        j.lane.release("llm")
    j.e.wait = 0.5
    j.create(text="Урт ажил явж байна.", voice=V, settings={}, seed=9)
    until(lambda: j.current)
    t = time.time()
    assert not j.free() and time.time() - t < 0.2  # a running job is refused at once


def test_the_voice_cannot_change_in_the_middle(j, tmp_path):
    d = tmp_path / "voices"
    d.mkdir()
    (d / "a.wav").write_bytes(b"first")
    j.db.x("UPDATE voices SET ref_audio='voices/a.wav', ref_text='x' WHERE id='v'")
    g = j.create(text=TEXT, voice=V, settings={}, seed=5)
    done(j, g)
    (d / "b.wav").write_bytes(b"second")
    j.db.x("UPDATE voices SET ref_audio='voices/b.wav' WHERE id='v'")
    j.enqueue(g, chunk_idx=[0])
    done(j, g)  # still the reference the job began with
    assert json.loads(j.db.q("SELECT settings FROM generations WHERE id=?", (g,))[0]["settings"])["frozen"]["v|"]["args"]["ref_audio"].endswith("a.wav")
    (d / "a.wav").write_bytes(b"changed!")
    j.enqueue(g, chunk_idx=[0])
    until(lambda: status(j, g) == "failed")


# ---------------------------------------------------------------- holds and heat
def test_heat_stops_at_a_part_and_goes_on_without_loss(j):
    j.e.wait = 0.15
    g = j.create(text=TEXT, voice=V, settings={}, seed=5)
    until(lambda: len(j.e.calls) == 1)
    j.lane.hold("thermal", "GPU 86 °C")
    until(lambda: status(j, g) == "paused")
    n = len(j.e.calls)
    other = j.create(text="Өөр ажил энд байна.", voice=V, settings={}, seed=1)
    time.sleep(0.5)
    assert len(j.e.calls) == n and j.lane.owner is None and j.waiting == g
    j.lane.free("thermal")
    done(j, g)
    done(j, other)
    assert len(j.e.calls) == 4 and j.e.calls[-1].startswith("Өөр")  # nothing twice, and the order was kept
    assert j.eta.stats(g)["hold_s"] > 0.3


CONF = {"enabled": True, "warn": 80, "pause": 86, "resume": 70, "cool_s": 60, "auto_resume": True}


def test_guard_with_simulated_telemetry():
    g = thermal.Guard(dict(CONF))
    assert not g.feed(60, 0) and not g.feed(82, 5) and g.warned
    assert "thermal" in g.feed(87, 10)
    assert g.feed(75, 20) and g.feed(69, 30) and g.feed(69, 80)     # cool, but not for long enough
    assert g.feed(72, 85) and g.feed(69, 90) and g.feed(69, 149)    # warmer again: the time starts anew
    assert not g.feed(69, 151)
    assert [e["kind"] for e in g.events] == ["warned", "paused", "resumed"]


def test_guard_never_goes_on_blindly():
    g = thermal.Guard(dict(CONF))
    g.feed(60, 0)
    assert not g.feed(None, 5) and not g.feed(None, 10) and "sensor" in g.feed(None, 15)
    assert g.ready(None)  # not even by the button
    assert "sensor" in g.feed(60, 20) and not g.feed(60, 55)
    g.feed(90, 60)
    assert "thermal" in g.feed(None, 65)  # a lost sensor does not count as cool
    never = thermal.Guard(dict(CONF))
    assert not any(never.feed(None, t) for t in range(0, 100, 5))  # a computer without an NVIDIA card is not blocked


def test_guard_waits_for_the_user_without_auto_resume():
    g = thermal.Guard(CONF | {"auto_resume": False})
    g.feed(90, 0)
    assert g.feed(50, 500) and g.feed(50, 5000)
    assert not g.ready(50) and g.ready(85)
    g.resume(50, 5001)
    assert not g.feed(50, 5002)


def test_impossible_readings_are_no_readings():
    d = thermal.parse("NVIDIA GeForce GTX 1660, 6144, 700, 5, 61, 40.5, 120.0, 254")
    assert d["fan_pct"] is None and d["temp_c"] == 61
    assert thermal.parse("x, 6144, 700, 5, 0, [N/A], 120, 886")["temp_c"] is None
    assert thermal.parse("x")["util"] is None and thermal.number("40 %", "fan_pct") == 40


def test_order_of_the_limits():
    lim = {"max_operating": 91, "target": 83}
    assert thermal.validate(thermal.suggested(lim), lim)
    for bad in ({"warn": 90}, {"resume": 85}, {"pause": 95}, {"cool_s": -1}, {"warn": 80.5}, {"pause": True}, {"resume": None}):
        with pytest.raises(ValueError):
            thermal.validate(CONF | bad, lim)


def test_monitor_holds_the_line(tmp_path):
    lane, temp = GpuLane(), [60]
    m = thermal.Monitor(DB(tmp_path / "s.db"), tmp_path, lane, sensor=lambda: temp[0] and {"temp_c": temp[0], "util": 90, "vram_used_mb": 3000, "power_w": 100, "fan_pct": None}, start=False)
    m.lim = {}
    m.configure(CONF | {"cool_s": 0})
    t = time.time()
    m.tick(t)
    temp[0] = 90
    m.tick(t + 61)
    with pytest.raises(Busy):
        lane.acquire("training", 0)
    lane.acquire("speech", 0, gpu=False)  # work on the CPU may go on
    lane.release("speech")
    temp[0] = 60
    m.tick(t + 130)
    lane.acquire("training", 0)
    assert m.peak(t, t + 200)["max_temp_c"] == 90


def test_lane_is_first_come_first_served_and_exclusive():
    import threading
    lane, order, inside = GpuLane(), [], []
    lane.acquire("a")

    def go(n):
        with lane.use(n):
            inside.append(n)
            assert len(inside) == 1
            time.sleep(0.02)
            order.append(n)
            inside.pop()
    ts = []
    for n in "bcd":
        ts.append(threading.Thread(target=go, args=(n,)))
        ts[-1].start()
        time.sleep(0.05)
    lane.release("a")
    [t.join() for t in ts]
    assert order == ["b", "c", "d"]


# ---------------------------------------------------------------- schedule
def test_schedule(j):
    s = Scheduler(j.db, j, start=False)
    t = now()
    mk = lambda kind="at", at=None, policy="ask": (g := j.create(text="Хуваарьтай ажил энд байна.", voice=V, settings={}, seed=1, start=False), s.add(g, kind, at, policy))[0]
    a = mk(at=t + 100)
    s.tick(t + 50)
    assert status(j, a) == "scheduled"
    s.tick(t + 101)
    s.tick(t + 102)
    assert not s.start(a)  # never twice
    done(j, a)
    assert j.e.calls.count("Хуваарьтай ажил энд байна.") == 1
    ask, skip, run = mk(at=t + 100), mk(at=t + 100, policy="skip"), mk(at=t + 100, policy="run")
    s.tick(t + 9000)  # the computer slept
    assert [r["state"] for r in s.rows() if r["gen_id"] == ask] == ["missed"] and status(j, skip) == "cancelled"
    done(j, run)
    s.edit(ask, "at", t + 9999, "ask")
    s.cancel(ask)
    assert status(j, ask) == "cancelled" and not s.rows()
    idle = mk("idle")
    j.paused = True
    s.tick(t)
    assert status(j, idle) == "scheduled"
    j.paused = False
    s.tick(t)
    done(j, idle)
    with pytest.raises(ValueError):
        s.add(a, "at", t - 500)


def test_schedule_survives_a_restart(j, tmp_path):
    s = Scheduler(j.db, j, start=False)
    g = j.create(text="Хуваарь үлдэнэ.", voice=V, settings={}, seed=1, start=False)
    s.add(g, "at", now() + 500)
    j2 = JobManager(DB(tmp_path / "s.db"), j.hub, tmp_path, j.gdict)
    s2 = Scheduler(j2.db, j2, start=False)
    assert status(j2, g) == "scheduled" and s2.rows()[0]["gen_id"] == g


# ---------------------------------------------------------------- estimates
def test_estimate_learns_from_this_computer(j):
    p = [{"engine": "omnivoice", "device": "cuda", "steps": 32, "voice_id": "v", "speed": 0.9, "chars": 270}]
    g = j.eta.work(p, loaded=True, verify=False)
    assert g["basis"] == "guess" and g["low_s"] < g["mid_s"] < g["high_s"]
    for k in range(20):
        j.eta.add("render", 10 + k % 3, engine="omnivoice", device="cuda", steps=32, voice_id="v", speed=0.9, chars=90, audio=5.0)
    m = j.eta.work(p, loaded=True, verify=False)
    assert m["basis"] == "measured" and 30 < m["mid_s"] < 40 and m["high_s"] - m["low_s"] < g["high_s"] - g["low_s"] and abs(m["audio_s"] - 15) < 0.5
    half = j.eta.work([p[0] | {"steps": 16}], loaded=True, verify=False)
    assert half["basis"] == "other_steps" and abs(half["mid_s"] - m["mid_s"] / 2) < 1
    assert j.eta.work(p, loaded=False, verify=False)["load_s"] > 0
    long = [p[0]] * 20
    before = j.eta.work(long, loaded=True, verify=False)
    j.eta.set("hotjob000000", device="cuda", render_s=600.0, hold_s=300.0, max_temp_c=86.0, finished=time.time())
    after = j.eta.work(long, loaded=True, verify=False)
    assert after["mid_s"] > before["mid_s"] * 1.2 and after["low_s"] == before["low_s"] and after["rest_s"] > 100  # cooling is part of the wait
    assert j.eta.work(p, loaded=True, verify=False)["rest_s"] == 0
    assert j.eta.work([p[0] | {"cached": 12.0}], loaded=True, verify=False)["mid_s"] < 1


# ---------------------------------------------------------------- what is written, what is said
def test_subtitles_keep_the_users_writing(j):
    g = j.create(text="Би 2026 онд Sung Jin-Woo-той уулзсан. Үнэ нь 15,000₮ байв.", voice=V, settings={"max_chars": 60}, seed=1)
    done(j, g)
    rows = j.db.q("SELECT shown, synth_text FROM chunks WHERE generation_id=? ORDER BY idx", (g,))
    shown = " ".join(r["shown"] for r in rows)
    assert "2026" in shown and "15,000₮" in shown and "Sung Jin-Woo" in shown and "2026" not in " ".join(r["synth_text"] for r in rows)


def test_origins_lose_no_word():
    w, s = "Тэр 30 жил амьдарсан.", "Тэр гучин жил амьдарсан."
    assert origins(w, s) == ["Тэр", "30", "жил", "амьдарсан."]
    assert " ".join(displayed("2026 оны 3-р сар", ["хоёр мянга хорин", "зургаан оны гуравдугаар сар"])).split() == "2026 оны 3-р сар".split()


def test_a_draft_that_turns_30_years_into_300():
    bad = check("He lived there for thirty years.", "Тэр тэнд гурван зуун жил амьдарсан.")
    assert [x["kind"] for x in bad] == ["number"] and "30" in bad[0]["text"] and "300" in bad[0]["text"]
    assert not check("He lived there for thirty years.", "Тэр тэнд гучин жил амьдарсан.") and not check("It took 30 years.", "30 жил болсон.")
    kinds = lambda a, b: {x["kind"] for x in check(a, b)}
    assert "negation" in kinds("He did not open the door.", "Тэр хаалгыг онгойлгосон.") and "negation" not in kinds("He did not open the door.", "Тэр хаалгыг онгойлгоогүй.")
    assert "unit" in kinds("It weighs 5 kg.", "Энэ нь 5 метр.") and "name" in kinds("I met John there.", "Би тэнд түүнтэй уулзсан.")
    from mn_layer.numbers import number_to_words
    for n in (0, 7, 10, 30, 42, 99, 100, 115, 300, 1000, 2026, 15000, 1234567):
        assert list(numbers(f"Энэ {number_to_words(n, True)} хүн байв", "mn")) == [n] and list(numbers(f"тэр {number_to_words(n)}", "mn")) == [n], n


def test_what_the_recogniser_noticed():
    t = "Өнөөдөр цаг агаар их сайхан байна."
    f = lambda heard, text=t: judge(text, heard)["flags"]
    assert f("өнөөдөр цаг агаар их сайхан байна") == [] and f("") == ["silent"]
    assert "missing" in f("өнөөдөр цаг агаар") and "repeated" in f("өнөөдөр цаг агаар их сайхан байна их сайхан байна")
    assert f("өнөөдөр цаг агаар их сайхан байна байна") != ["missing"] and f("аав ээж айлд явав үдэш гэртээ") == ["doubt"]
    assert "repeated" not in f("за за би явлаа одоо гэртээ", "За за, би явлаа одоо гэртээ.")


def test_suspicious_parts_are_read_again_at_most_as_often_as_allowed(j):
    heard = []

    def report(w, text, sr=SR):
        heard.append(text)
        bad = text.startswith("Хоёр")
        return {"score": 0.5 if bad else 0.02, "wer": 0, "heard": "", "flags": ["doubt"] if bad else [], "asr": "fake"}
    j.checker = types.SimpleNamespace(report=report)
    for n in (0, 1, 2):
        j.e.calls.clear()
        g = j.create(text=TEXT, voice=V, settings={"verify": True, "retakes": n}, seed=5 + n)
        done(j, g)
        assert [sum(c.startswith(p) for c in j.e.calls) for p in ("Нэг", "Хоёр", "Гурав")] == [1, 1 + n, 1]
        assert len(j.db.q("SELECT * FROM chunk_checks WHERE gen_id=? AND idx=1", (g,))) == 1 + n  # every reading can be compared
    j.e.calls.clear()
    g = j.create(text=TEXT, voice=V, settings={"verify": True}, seed=50)
    done(j, g)
    assert len(j.e.calls) == 4  # one retake is the default


# ---------------------------------------------------------------- suggestions, one voice
OMNI = {"id": "omnivoice", "capabilities": {"num_step": True}}


def test_suggestions_respect_locks_and_never_touch_the_voice():
    est = lambda s: {"mid_s": 60 * s.get("num_step", 32) / 32}
    r = smart.suggest("Тэр 2026 онд NVIDIA компанид 15,000₮ өгсөн. " * 3, V, OMNI, {"num_step": 32, "speed": 0.9}, "recap", set(), est)
    assert r["settings"]["num_step"] == 32 and r["settings"]["quality"] == "critical" and r["settings"]["retakes"] == 1 and r["settings"]["paragraph_pause_ms"] == 700 and all(x["why"] for x in r["reasons"]) and "voice_id" not in r["settings"]
    assert smart.suggest("Сайн уу.", V, OMNI, {}, "draft", set(), est)["settings"]["num_step"] == 16
    q = smart.suggest("Сайн уу.", V, OMNI, {"num_step": 32, "speed": 1.0}, "draft", {"quality", "speed"}, est)
    assert not {"num_step", "quality", "speed"} & set(q["settings"]) and q["kept"]
    vits = {"id": "vits_mn", "capabilities": {"num_step": False}}
    v = smart.suggest("The quick brown fox jumps over it.", V, vits, {}, "recap", set(), est)
    assert "num_step" not in v["settings"] and "language" not in v["settings"] and v["notes"]
    assert smart.language("Hello there") == "en" and smart.language("안녕하세요 여러분") == "ko" and smart.language("Өнөөдөр") == "mn"


def test_mains_hum_is_named_and_refused():
    from server.audio_check import hum
    from server.routes_train import judge as fit
    t = np.arange(3 * 48000) / 48000
    voice = 0.02 * sum(np.sin(2 * np.pi * 130 * k * t) / k for k in range(1, 9)) * (np.sin(2 * np.pi * 2 * t) > 0)
    assert hum(voice, 48000) < 0.05 < 0.6 < hum(voice + 0.1 * np.sin(2 * np.pi * 50 * t), 48000)
    rep = {"duration_s": 3.0, "clipped_ratio": 0, "peak": 0.3, "speech_s": 1.2, "snr_estimate_db": 1.6, "hum": 0.65}
    ok, notes = fit(rep, "Өнөөдөр цаг агаар их сайхан байна.")
    assert fit(rep | {"peak": 0.0002}, "Өнөөдөр.")[1][0].startswith("Микрофоноос дуу ирэхгүй")
    assert not ok and any("50 Гц" in n for n in notes) and fit(rep | {"snr_estimate_db": 40, "hum": 0.0}, "Өнөөдөр цаг агаар их сайхан байна.") == (True, [])


def test_a_part_that_sounds_different_is_marked():
    t = np.arange(3 * SR) / SR
    say = lambda f0, amp=0.2: (amp * sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 8)) * (np.sin(2 * np.pi * 2 * t) > -0.5)).astype(np.float32)
    assert abs(consistency.pitch(say(120), SR) - 120) < 3 and abs(consistency.pitch(say(230), SR) - 230) < 4
    rng = np.random.default_rng(0)
    base = rng.standard_normal(32)
    unit = lambda x: x / np.linalg.norm(x)
    parts = []
    for i in range(20):
        w = say(120 * (1.4 if i == 7 else 1), 0.2 * (0.3 if i == 12 else 1))
        parts.append({"idx": i, "voice": "v", "start": i * 3.0, "emb": unit(rng.standard_normal(32)) if i == 15 else unit(base + 0.1 * rng.standard_normal(32))} | consistency.measure(w, SR, "а" * 30))
    r = consistency.compare(parts)
    what = {i: {m["what"] for m in ms} for i, ms in r["marks"].items()}
    assert what == {7: {"pitch"}, 12: {"level"}, 15: {"timbre"}} and [x["name"] for x in r["thirds"]] == ["Эхлэл", "Дунд", "Төгсгөл"]


def test_no_request_model_is_hidden_inside_a_function():
    """FastAPI cannot see such a class when annotations are postponed: the body is then taken for a query parameter and every call fails."""
    import re
    from pathlib import Path
    for f in (Path(__file__).resolve().parents[1] / "server").glob("*.py"):
        assert not re.search(r"^[ \t]+class \w+\((?:\w+\.)?BaseModel\)", f.read_text(encoding="utf-8"), re.M), f.name
