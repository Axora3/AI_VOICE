"""V2.4 without a real model: sentences as units, heard pauses in a finished narration, reading again, mastering, old jobs unchanged."""
import json
import re
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mn_layer.chunker import sentences, units  # noqa: E402
from mn_layer.dictionary import PronunciationDictionary  # noqa: E402
from mn_layer.normalize import normalize  # noqa: E402
from server import defects, prosody, quality, revisions  # noqa: E402
from server.db import DB, now  # noqa: E402
from server.jobs import SR, JobManager  # noqa: E402


def tone(n, seed, lead=0.2, tail=0.2):
    t = np.arange(n) / SR
    f = 190 + seed % 97
    y = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9)) * 0.15
    k = min(n // 3, int(.1 * SR))
    y[-k:] *= np.linspace(1, 0, k) ** 2
    y[: k // 3] *= np.linspace(0, 1, k // 3)
    return np.concatenate([np.zeros(int(lead * SR)), y, np.zeros(int(tail * SR))]).astype(np.float32)


class Engine:
    id, heavy, revision, info = "omnivoice", False, "r1", {"id": "omnivoice"}

    def __init__(self):
        self.calls, self.loaded, self.fail = [], False, 0

    def status(self):
        return types.SimpleNamespace(loaded=self.loaded, device="cpu")

    def load(self):
        self.loaded = True

    def synthesize(self, text, seed=0, **kw):
        self.calls.append((text, seed, kw))
        if self.fail and len(self.calls) > self.fail:
            raise RuntimeError("engine broke")
        return tone(int(SR * max(0.6, len(text) / 14)), seed or 0)


class Ear:
    """Hears what the test wants: a list of answers per call, then the text itself."""
    def __init__(self):
        self.say, self.broken = [], False

    def available(self):
        return not self.broken

    def report(self, w, text, sr=SR):
        if self.broken:
            return None
        from server.verify import judge
        h = self.say.pop(0) if self.say else None
        return judge(text, text if h is None else h) | {"asr": "test"}


@pytest.fixture
def j(tmp_path):
    e = Engine()
    hub = types.SimpleNamespace(get=lambda k: e, use=lambda k: e, set_note=lambda f: None)
    x = JobManager(DB(tmp_path / "s.db"), hub, tmp_path, PronunciationDictionary(tmp_path / "d.json"))
    x.e, x.checker = e, Ear()
    for v in ("v", "w"):
        x.db.insert("voices", {"id": v, "name_mn": v, "kind": "designed", "engine": "omnivoice", "instruct": "male", "verification": "verified", "created": now()})
    return x


V = {"id": "v", "engine": "omnivoice"}
STORY = "Хаалга аяархан онгойход хүү номоо хаалаа. Хонгилоос хэн нэгэн түүний нэрийг дуудав.\n\n— Ээж ээ, та ирчихсэн юм уу?\n\nХариу сонсогдсонгүй. Харин ширээн дээр өглөө байгаагүй жижигхэн захиа хэвтэж байлаа."


def done(j, g, want="done"):
    t = time.time()
    while not (j.db.q("SELECT status FROM generations WHERE id=?", (g,))[0]["status"] in ("done", "failed", "cancelled") and j.current is None):
        assert time.time() - t < 20
        time.sleep(0.01)
    r = j.db.q("SELECT * FROM generations WHERE id=?", (g,))[0]
    assert r["status"] == want, r["error"]
    return r


def parts(j, g):
    return j.db.q("SELECT * FROM chunks WHERE generation_id=? ORDER BY idx", (g,))


def wav(j, rel):
    import soundfile as sf
    return sf.read(str(j.data / rel), dtype="float32")[0]


# ---------------------------------------------------------------- units
@pytest.mark.parametrize("t,n", [
    ('"Хэн байна?" гэж тэр хаалганы цаанаас асуулаа. Хариу байсангүй.', 2), ("Д. Батболд ирлээ. Тэр суув.", 2), ("Би хүлээсээр... гэвч тэр ирээгүй.", 1), ("Юу? Яагаад? Хэзээ?", 3),
    ('Тэр "Яв!" гэв. Би явсан.', 2), ("Цаг арван хоёр болжээ", 1), ('"Битгий ай," гэж эмээ хэлэв.', 1), ("Тэр ирэв! Бүгд баярлав…  Дараа нь нам гүм.", 3)])
def test_sentences(t, n):
    s = sentences(t)
    assert len(s) == n and " ".join(s).split() == t.split()  # nothing lost, nothing added


def test_units_keep_meaning_and_speakers_together():
    u = units(STORY)
    assert [x.paragraph_end for x in u] == [False, True, True, False, True]
    assert " ".join(x.text for x in u).split() == STORY.split()
    u = units("— Баярлалаа. — Зүгээр дээ, дараа уулзъя.")
    assert len(u) == 2  # two speakers are never one part
    assert [x.text for x in units("Тийм. Би тэнд байсан юм.")] == ["Тийм. Би тэнд байсан юм."]
    assert [x.paragraph_end for x in units("Нэгдүгээр мөр энд байна.\n— Хоёрдугаар мөр энэ байна.")] == [True, True]
    long = units("Нэг хоёр гурав дөрөв, " * 20 + "төгсөв.", max_chars=100)
    assert all(len(x.text) <= 100 for x in long) and [x.cut for x in long] == [True] * (len(long) - 1) + [False]


# ---------------------------------------------------------------- a whole narration
def test_pauses_in_the_finished_sound(j):
    g = j.create(text=STORY, voice=V, settings={}, seed=3)
    r = done(j, g)
    c = parts(j, g)
    want = [prosody.pause(k, x["text"]) for k, x in zip(("sentence", "paragraph", "paragraph", "paragraph"), c)]
    assert len(c) == 4 and c[3]["text"].startswith("Хариу сонсогдсонгүй. Харин")  # 19 letters are read with the next sentence
    assert [x["pause_after_ms"] for x in c] == want
    y, at = wav(j, r["output_path"]), 0.0
    e, n = prosody.frames(y, SR)
    q = e <= prosody.threshold(e)
    for x, w in list(zip(c, want))[:-1]:
        at += x["duration_s"]
        k = int((at + revisions.gap(x) / 2000) * SR / n)
        a = b = k
        while q[a]:
            a -= 1
        while q[b]:
            b += 1
        assert abs((b - a - 1) * n / SR * 1000 - w) <= 30  # what is heard, not what was typed
        at += revisions.gap(x) / 1000
    assert abs(at + c[-1]["duration_s"] - r["duration_s"]) < 0.02  # the clock of subtitles and timeline ends where the sound ends


def test_written_pause_replaces_the_natural_one_and_a_tag_makes_no_paragraph(j):
    p = lambda t: [x["pause_after_ms"] for x in j.plan(t, V, {"rhythm": "heard"})[1]]
    assert p("Тэр ирэв. [урт завсарлага] Бүгд босов.")[0] == 1200
    assert p("Тэр чимээгүйхэн [удаан ярих] орж ирэв. Бүгд босов.")[0] == 100
    old = [x["pause_after_ms"] for x in j.plan("Тэр ирэв. [урт завсарлага] Бүгд босов.", V, {"rhythm": "old", "sentence_pause_ms": 250})[1]]
    assert old[0] == 1450


def test_old_jobs_are_joined_exactly_as_before(j):
    from server.jobs import concat
    g = j.create(text=STORY, voice=V, settings={"rhythm": "old", "sentence_pause_ms": 250, "paragraph_pause_ms": 700}, seed=3)
    j.db.x("UPDATE generations SET settings=json_remove(settings,'$.rhythm') WHERE id=?", (g,))  # as V2.3 stored it
    r = done(j, g)
    c = parts(j, g)
    assert len(c) == 3 and [x["pause_after_ms"] for x in c] == [700, 700, 700] and all(x["gap_ms"] is None for x in c)
    before = (j.data / r["output_path"]).read_bytes()
    j.db.x("UPDATE generations SET settings=json_remove(settings,'$.rhythm') WHERE id=?", (g,))
    j.finish(g)
    assert (j.data / r["output_path"]).read_bytes() == before
    mix = concat([(wav(j, x["audio_path"]), x["pause_after_ms"]) for x in c])
    assert len(mix) == len(wav(j, r["output_path"]))


def test_only_the_middle_sentence_is_spoken_again(j):
    g = j.create(text="Нэгдүгээр өгүүлбэр энд байна. Хоёрдугаар өгүүлбэр энд байна. Гуравдугаар өгүүлбэр энд байна.", voice=V, settings={}, seed=5)
    r = done(j, g)
    a, master0 = parts(j, g), (j.data / r["output_path"]).read_bytes()
    raw = [(j.data / x["audio_path"]).read_bytes() for x in a]
    n = len(j.e.calls)
    j.enqueue(g, chunk_idx=[1])
    done(j, g)
    b = parts(j, g)
    assert len(j.e.calls) == n + 1 and b[1]["audio_path"] != a[1]["audio_path"]
    assert [(j.data / b[i]["audio_path"]).read_bytes() for i in (0, 2)] == [raw[0], raw[2]] and (j.data / a[1]["audio_path"]).read_bytes() == raw[1]
    revisions.move(j.db, g, -1)
    j.finish(g)
    assert (j.data / r["output_path"]).read_bytes() == master0
    revisions.move(j.db, g, 1)
    j.finish(g)
    assert parts(j, g)[1]["audio_path"] == b[1]["audio_path"]


# ---------------------------------------------------------------- reading again
TEXT = "Тэр өглөө эрт босоод голын эрэг дээр ганцаараа алхав."


def run(j, how, say, extra=3, **kw):
    j.checker.say = list(say)
    n = len(j.e.calls)
    g = j.create(text=TEXT, voice=V, settings={"quality": how, "retakes": extra, **kw}, seed=int(time.time() * 1e6) % 10**6)
    done(j, g)
    ck = [r | {"flags": json.loads(r["flags"])} for r in j.db.q("SELECT * FROM chunk_checks WHERE gen_id=?", (g,))]
    cur = next(iter([r for r in ck if r["audio_path"] == parts(j, g)[0]["audio_path"]]), None)
    return len(j.e.calls) - n, cur, j.db.q("SELECT t.*, o.seed, o.sec, o.why FROM chunk_takes t LEFT JOIN take_notes o USING (gen_id, idx, audio_path) WHERE t.gen_id=? ORDER BY t.n", (g,)), g


LOST = "тэр өглөө эрт дээр ганцаараа алхав"          # words missing
ODD = "тээр оглоо эрд босоот гулын ирэг тээр ганцара алкав"   # doubtful


def test_the_four_ways(j):
    assert run(j, "off", [LOST])[0] == 1 and run(j, "off", [LOST])[1] is None
    n, cur, takes, _ = run(j, "critical", [LOST])
    assert n == 2 and cur["flags"] == [] and len(takes) == 2 and takes[1]["why"] and takes[0]["seed"] != takes[1]["seed"] and takes[0]["sec"] is not None
    n, cur, *_ = run(j, "critical", [ODD])
    assert n == 1 and "doubt" in cur["flags"]      # only marked, the user decides
    assert run(j, "smart", [ODD])[0] == 2 and run(j, "smart", [None])[0] == 1
    assert run(j, "max", [None, None, None, None], 3)[0] == 4
    for k in quality.EXTRA:                        # every attempt fails: it stops at the limit and keeps the best
        n, cur, takes, _ = run(j, "critical", [LOST] * 9, k)
        assert n == k + 1 == len(takes) and "missing" in cur["flags"]


def test_a_worse_or_unclear_new_reading_does_not_win(j):
    _, cur, takes, g = run(j, "smart", [ODD, LOST, ""], 2)
    assert cur["heard"] == ODD and parts(j, g)[0]["audio_path"] in {t["audio_path"] for t in takes} and len(takes) == 3
    assert quality.best([{"flags": ["doubt"], "score": .25}, {"flags": ["doubt"], "score": .22}]) == 0
    assert quality.best([{"flags": ["doubt"], "score": .25}, {"flags": [], "score": .02}]) == 1
    assert quality.best([{"flags": ["missing"], "score": .1}, {"flags": ["doubt"], "score": .3}]) == 1


def test_a_silent_recogniser_does_not_condemn_the_audio(j):
    j.checker.broken = True
    n, cur, *_ = run(j, "smart", [])
    assert n == 1 and cur["flags"] == ["not_heard"] and cur["score"] is None


def test_a_failing_extra_reading_keeps_the_first(j):
    j.checker.say = [LOST] * 5
    j.e.fail = 1
    g = j.create(text=TEXT, voice=V, settings={"quality": "critical", "retakes": 3}, seed=1)
    done(j, g)
    assert len(j.db.q("SELECT * FROM chunk_takes WHERE gen_id=?", (g,))) == 1


def test_cancel_between_readings(j):
    j.checker.say = [LOST] * 50
    real, hit = j.e.synthesize, threading.Event()

    def slow(text, **kw):
        hit.set()
        time.sleep(.15)
        return real(text, **kw)
    j.e.synthesize = slow
    g = j.create(text=TEXT + " " + TEXT, voice=V, settings={"quality": "max", "retakes": 5}, seed=1)
    hit.wait(5)
    j.request_cancel(g)
    done(j, g, "cancelled")
    assert len(j.e.calls) <= 3


def test_what_a_retry_changes():
    assert quality.change(0, None, {}) == {} and quality.change(1, {"flags": ["missing"]}, {})["speed"] < 1
    assert quality.change(2, {"flags": ["repeated"]}, {"guidance_scale": 2.0})["guidance_scale"] == 2.5 and quality.change(1, {"flags": ["doubt"]}, {}) == {}
    assert quality.mode({"verify": True}) == "old" and quality.mode({}) == "off" and quality.mode({"quality": "max", "verify": False}) == "max"


def test_cache_never_gives_back_the_rejected_reading(j):
    g = j.create(text=TEXT, voice=V, settings={}, seed=5)
    done(j, g)
    seen = {parts(j, g)[0]["audio_path"]}
    for _ in range(3):
        j.enqueue(g, chunk_idx=[0])
        done(j, g)
        p = parts(j, g)[0]["audio_path"]
        assert p not in seen
        seen.add(p)
    assert len({c[1] for c in j.e.calls}) == 4


# ---------------------------------------------------------------- finishing
def test_mastering_can_change_later_without_speaking(j):
    g = j.create(text=STORY, voice=V, settings={"master": "podcast"}, seed=3)
    r = done(j, g)
    info = json.loads(j.db.q("SELECT info FROM gen_sound WHERE gen_id=?", (g,))[0]["info"])
    raw = j.data / f"outputs/{g}_raw.wav"
    assert abs(info["lufs"] + 16) < .6 and info["true_peak"] <= -.95 and raw.exists() and len(wav(j, r["output_path"])) == len(wav(j, f"outputs/{g}_raw.wav"))
    n, chunks = len(j.e.calls), [(j.data / c["audio_path"]).read_bytes() for c in parts(j, g)]
    s = json.loads(r["settings"]) | {"master": ""}
    j.db.update("generations", {"id": g}, {"settings": json.dumps(s)})
    j.finish(g)
    assert len(j.e.calls) == n and not raw.exists() and [(j.data / c["audio_path"]).read_bytes() for c in parts(j, g)] == chunks


def test_dialogue_pauses_and_tracks(j):
    g = j.create_dialogue(lines=[{"speaker": "А", "text": "Чи өнөөдөр хаана байсан юм бэ? Би чамайг маш удаан хүлээсэн."}, {"speaker": "Б", "text": "Номын санд сууж байлаа.", "pause_ms": 900}, {"speaker": "А", "text": "За ойлголоо, одоо явъя."}],
                          speakers={"А": {"voice_id": "v", "pause_ms": 400}, "Б": {"voice_id": "w", "pause_ms": 400}}, settings={}, seed=2)
    r = done(j, g)
    c = parts(j, g)
    assert [x["speaker"] for x in c] == ["А", "А", "Б", "А"] and c[1]["pause_after_ms"] == 400 and c[2]["pause_after_ms"] == 900 and 350 <= c[0]["pause_after_ms"] <= 700
    y = wav(j, r["output_path"])
    t = [wav(j, f"outputs/{g}_track{i}.wav") for i in (0, 1)]
    assert len(t[0]) == len(t[1]) == len(y) and np.abs(t[0] + t[1] - y).max() < 0.02


READ = """Би 5-р ангийн 25 сурагчтай.|Би тавдугаар ангийн хорин таван сурагчтай.
Үнэ 1,250,000₮-өөс эхэлнэ.|Үнэ нэг сая хоёр зуун тавин мянган төгрөгөөс эхэлнэ.
$49.99 төлнө.|дөчин есөн бүхэл зууны ерэн есөн доллар төлнө.
Өнөөдөр -5°C, маргааш +12°C.|Өнөөдөр хасах таван градус, маргааш нэмэх арван хоёр градус.
2026.12.25-ны өдөр|хоёр мянга хорин зургаан оны арван хоёр сарын хорин тавны өдөр
10-ны өдөр|арваны өдөр
Уулзалт 15-нд болно.|Уулзалт арван таванд болно.
3-нд|гурванд
1-нд|нэгэнд
20-нд|хоринд
2026-д|хоёр мянга хорин зургаад
37 нь|гучин долоо нь
4 дэх өдөр|дөрөв дэх өдөр
1/2 аяга ус|хоёрны нэг аяга ус
Ажлын 3/4 нь|Ажлын дөрөвний гурав нь
№5 өрөө|дугаар таван өрөө
18+ насны|арван найм ба түүнээс дээш насны
3D зураг|гурван ди зураг
5G сүлжээ|таван жи сүлжээ
USB-C кабель|ю эс би си кабель
B зэрэглэлийн анчин|би зэрэглэлийн анчин
Бүлэг IV|Бүлэг дөрөв
XXI зуунд|хорин нэгдүгээр зуунд
УБ хотод|Улаанбаатар хотод
НҮБ-ын хурал|Нэгдсэн Үндэстний Байгууллагын хурал
АНУ-д амьдардаг|Америкийн Нэгдсэн Улсад амьдардаг
Beijing хотоос Seoul руу|Бээжин хотоос Сөүл рүү
Tokyo-д очсон|Токиод очсон
Netflix-ээс үзсэн|Нетфликсээс үзсэн
iPhone 17 Pro худалдаж авлаа.|Айфон арван долоо про худалдаж авлаа.
Naruto Узумаки|Нарүто Узумаки
Сон Жин Ү, Ким Мин Жү, Ван Ли, Накамура Харуто|Сон Жин Ү, Ким Мин Жү, Ван Ли, Накамура Харуто
Мөнх-Эрдэнэ, Батцэцэг хоёр|Мөнх-Эрдэнэ, Батцэцэг хоёр
12/25/2026|12/25/2026"""


@pytest.mark.parametrize("a,b", [x.split("|") for x in READ.splitlines()][:-1])
def test_reading_rules(a, b):
    assert normalize(a).text == b


def test_dictionary_goes_back_step_by_step(tmp_path):
    d = PronunciationDictionary(tmp_path / "d.json")
    d.set("Sung", "Сон", cat="name")
    d.save("а")
    d.load_csv("word,say,cat\nZX,зи экс,brand\nQQ,кью кью,bad\n")
    d.save("импорт")
    d.delete("ZX")
    d.save("хассан")
    d = PronunciationDictionary(tmp_path / "d.json")       # also after a restart
    assert d.undo() == "хассан" and "zx" in d.entries and d.entries["zx"].cat == "brand" and d.entries["qq"].cat == ""
    assert d.undo() == "импорт" and list(d.entries) == ["sung"] and d.undo() == "а" and not d.entries
    with pytest.raises(LookupError):
        d.undo()


def test_changes_know_their_place(j):
    t = "Хурал 15-нд, дараа нь 15-нд болно. НҮБ-ын байр."
    c = {(x["original"], x["at"]) for x in j.prepare(t)["changes"] if x["at"] is not None}
    assert {t[a: a + len(o)] == o for o, a in c} == {True} and ("НҮБ", t.index("НҮБ")) in c and len({a for o, a in c if o == "15-нд"}) == 2


def test_a_whisper_is_not_promised_to_a_voice_from_a_recording(j):
    p = j.prepare("Тэр ингэж хэлэв. [шивнэх] Чимээгүй бай.", recorded=True)
    assert not any(s["instruct"] for s in p["segments"]) and any("шивнэх" in w for w in p["warnings"]) and "шивнэх" not in p["normalized"]
    assert any(s["instruct"] == ["whisper"] for s in j.prepare("Тэр хэлэв. [шивнэх] Чимээгүй.")["segments"])


def test_long_speech_is_never_cut_into_a_crumb(monkeypatch):
    """0.06 s left over after 9.0 s made the recogniser invent a sentence (found while measuring V2.4)."""
    import sys
    import types

    from server.asr_mn_worker import SR, spans
    m = types.ModuleType("faster_whisper.vad")
    m.VadOptions = lambda **k: None
    monkeypatch.setitem(sys.modules, "faster_whisper", types.ModuleType("faster_whisper"))
    monkeypatch.setitem(sys.modules, "faster_whisper.vad", m)
    for sec in (8.9, 9.06, 13.4, 13.6, 27.1, 40.0):
        m.get_speech_timestamps = lambda w, o, sec=sec: [{"start": 100, "end": 100 + int(sec * SR)}]
        p = spans(None, 9.0)
        assert p[0][0] == 100 and p[-1][1] == 100 + int(sec * SR) and all(a[1] == b[0] for a, b in zip(p, p[1:]))
        assert all(4 * SR <= e - s <= 9 * SR + 1 for s, e in p), (sec, p)


def test_short_sentences_keep_company_where_the_engine_needs_it():
    t = "— Хоолоо идсэн үү? — Идсэн, цай л ууя."
    assert len(units(t)) == 2 and [x.text for x in units(t, least=20, turns=False)] == [t]
    t = "Хаалга хаагдав. Одоо түүнд буцах зам огт байхгүй болсон байлаа. Тэр инээв."
    u = units(t, least=20, turns=False)
    assert " ".join(x.text for x in u) == t and all(len(re.findall(r"\w", x.text)) >= 20 for x in u) and u[-1].paragraph_end
    assert len(units("Гэрэл унтарлаа.\n\nХэн ч дуугарсангүй.", least=20, turns=False)) == 2  # a paragraph stays a paragraph


@pytest.mark.parametrize("levels, calls, used", [([.004, .2], 2, .2), ([.004, .006, .005], 3, .006), ([.2], 1, .2)])
def test_a_nearly_silent_reading_is_read_again_also_without_checking(j, monkeypatch, levels, calls, used):
    import soundfile as sf

    from server import jobs as J
    monkeypatch.setitem(J.LEAST, "omnivoice", 9)
    seen, tone = [], np.sin(np.arange(SR * 2) * 2 * np.pi * 200 / SR).astype(np.float32)
    tone[: SR // 5] = tone[-SR // 5:] = 0

    def synth(*a, seed=None, **k):
        seen.append(seed)
        return tone * levels[min(len(seen), len(levels)) - 1] * 5
    monkeypatch.setattr(J, "synth_with_recovery", synth)
    g = j.create(text="Гэрэл унтарч, гудамж харанхуй боллоо.", voice=V, settings={"quality": "off"}, seed=77)
    assert done(j, g)["status"] == "done" and len(seen) == calls == len(set(seen))
    w, _ = sf.read(str(j.data / parts(j, g)[0]["audio_path"]), dtype="float32")
    assert abs(float(np.abs(w).max()) - used * 5) < 0.02


def test_v231_can_still_write_after_a_rollback(tmp_path):
    """V2.3.1 fills these tables by position. An added column would leave it unable to speak: found by opening a V2.4 library with the old version."""
    db = DB(tmp_path / "a.db")
    db.x("CREATE TABLE chunk_takes (gen_id TEXT, idx INTEGER, n INTEGER, audio_path TEXT, source TEXT, text TEXT, shown TEXT, synth_text TEXT, take INTEGER, created REAL, seed INTEGER, sec REAL, why TEXT, PRIMARY KEY (gen_id, idx, n))")
    db.x("INSERT INTO chunk_takes VALUES ('g',0,1,'a.wav','first','т','т','т',0,1.0,42,3.5,'Үг дутуу')")  # as an earlier test version of V2.4 left it
    revisions.setup(db)
    revisions.setup(db)
    assert revisions.notes(db, "g", 0)["a.wav"]["seed"] == 42 and revisions.notes(db, "g", 0)["a.wav"]["why"] == "Үг дутуу"
    db.x("INSERT INTO chunk_takes VALUES (?,?,?,?,?,?,?,?,?,?)", ("g", 0, 2, "b.wav", "user", "т", "т", "т", 1, 2.0))
    db.x("INSERT OR IGNORE INTO chunk_checks SELECT ?,?,audio_path,score,wer,heard,flags,asr,NULL,at FROM chunk_checks WHERE audio_path=? AND score IS NOT NULL LIMIT 1", ("g", 0, "b.wav"))
    assert [r["seed"] for r in (revisions.notes(db, "g", 0).get(p) or {"seed": None} for p in ("a.wav", "b.wav"))] == [42, None]


class Breath(Engine):
    """Like the real one: several sentences in one go, with silence between them."""
    gap = 0.45

    def synthesize(self, text, seed=0, **kw):
        self.calls.append((text, seed, kw))
        out = []
        for i, x in enumerate(sentences(text)):
            out += [np.zeros(int(self.gap * SR) if i else 0, np.float32), tone(int(SR * max(0.6, len(x) / 14)), (seed or 0) + i, 0, 0)]
        return np.concatenate([np.zeros(SR // 10, np.float32), *out, np.zeros(SR // 10, np.float32)])


THREE = "Өглөөний нар уулын цаанаас аажмаар мандлаа. Тосгоны ард хонь бэлчиж, нохой хуцаж байв. Хүүхдүүд гол руу гүйлдэн очиж ус асгалцана."


@pytest.fixture
def b(j):
    e = Breath()
    j.e = e
    j.hub.get = j.hub.use = lambda *a, **k: e
    return j


def test_a_paragraph_is_spoken_in_one_breath_and_every_sentence_is_still_its_own_part(b):
    other = THREE.replace("Өглөөний", "Үдшийн")
    g = b.create(text=THREE + "\n\n" + other, voice=V, settings={}, seed=9)
    assert done(b, g)["status"] == "done"
    c = parts(b, g)
    assert len(c) == 6 and [x[0] for x in b.e.calls] == [THREE, other]  # a breath never crosses a paragraph
    assert [x["breath"] for x in c] == [0, 0, 0, 3, 3, 3] and all(a["duration_s"] > 1.5 for a in c)
    before = [(b.data / x["audio_path"]).read_bytes() for x in c]
    b.enqueue(g, chunk_idx=[1])
    done(b, g)
    after = [(b.data / x["audio_path"]).read_bytes() for x in parts(b, g)]
    assert b.e.calls[2][0] == sentences(THREE)[1] and len(b.e.calls) == 3  # only the sentence itself
    assert [x == y for x, y in zip(before, after)] == [True, False, True, True, True, True]


def test_the_same_sound_after_stopping_in_the_middle_of_a_breath(b):
    g = b.create(text=THREE, voice=V, settings={}, seed=9)
    done(b, g)
    c = parts(b, g)
    want = [(b.data / x["audio_path"]).read_bytes() for x in c]
    for x in c[1:]:
        (b.data / x["audio_path"]).unlink()
    b._breath = (None, None, None, 0.0)  # a new process remembers nothing
    b.enqueue(g)
    b.db.x("UPDATE chunks SET status='pending' WHERE generation_id=? AND idx>0", (g,))
    done(b, g)
    assert [(b.data / x["audio_path"]).read_bytes() for x in parts(b, g)] == want


def test_when_the_cut_is_not_certain_each_sentence_is_read_alone(b):
    b.e.gap = 0.02
    g = b.create(text=THREE, voice=V, settings={}, seed=9)
    assert done(b, g)["status"] == "done"
    assert [x[0] for x in b.e.calls] == [THREE, *sentences(THREE)] and len(parts(b, g)) == 3  # tried once, not once per sentence


def test_split_leaves_no_doubt():
    from server.prosody import split
    z = lambda s: np.zeros(int(s * SR), np.float32)
    say = lambda n, seed: tone(n, seed, 0, 0)
    a, c = "Өглөөний нар уулын цаанаас мандлаа.", "Тосгоны ард хонь бэлчиж байв."
    w = np.concatenate([z(.1), say(SR * 2, 1), z(.4), say(SR * 2, 2), z(.1)])
    x, y = split(w, SR, [a, c])
    assert abs(len(x) / SR - 2.3) < .03 and len(x) + len(y) == len(w)
    assert split(np.concatenate([say(SR * 2, 1), z(.1), say(SR * 2, 2)]), SR, [a, c]) is None            # too short a silence
    assert split(np.concatenate([say(SR * 17 // 10, 1), z(.3), say(SR // 2, 3), z(.32), say(SR * 17 // 10, 2)]), SR, [a, a]) is None  # two that could be it, both as far away
    assert len(split(np.concatenate([say(SR, 1), z(.32), say(SR, 3), z(.3), say(SR * 2, 2)]), SR, [a, a])) == 2  # as long, but only one is where the sentence ends
    assert split(np.concatenate([say(SR // 2, 1), z(.5), say(SR * 4, 2)]), SR, [a, c]) is None            # far from where the letters say


def test_a_file_held_for_a_moment_does_not_lose_the_work(tmp_path, monkeypatch):
    from server import jobs as J
    a, d, n, real = tmp_path / "a.tmp", tmp_path / "d.wav", [], Path.replace
    a.write_bytes(b"new")

    def held(self, to):
        n.append(1)
        if len(n) < 4:
            raise PermissionError(5, "Access is denied")
        return real(self, to)
    monkeypatch.setattr(Path, "replace", held)
    J.swap(a, d)
    assert d.read_bytes() == b"new" and len(n) == 4
