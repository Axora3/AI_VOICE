"""V2.3 over HTTP with real Mongolian speech (VITS, CPU): recorder, plan, timeline, retakes, schedule, comparison, pronunciation, quality.
Three independent parts run at once against one server; each has its own texts and people.
Usage: v23_api_e2e.py <isolated server url> [recorder|timeline|rest]"""
import concurrent.futures as cf
import csv
import hashlib
import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import zipfile

if len(sys.argv) < 3:
    ps = [subprocess.Popen([sys.executable, __file__, sys.argv[1], x], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for x in ("recorder", "timeline", "rest")]
    for p in ps:
        print(p.communicate()[0].decode("utf-8", "replace").strip(), flush=True)
    sys.exit(any(p.returncode for p in ps))
B, PART, fails = sys.argv[1].rstrip("/"), sys.argv[2], []
assert not B.endswith(":3910"), "use an isolated server"


def call(m, p, b=None, raw=None, ct="application/octet-stream"):
    r = urllib.request.Request(B + p, method=m, data=raw if raw is not None else json.dumps(b).encode() if b is not None else None, headers={"Content-Type": ct if raw is not None else "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            d = x.read()
            return x.status, json.loads(d) if "json" in x.headers.get("content-type", "") else d
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        return e.code, json.loads(t).get("detail") if t.startswith("{") else t


def check(n, ok, d=""):
    print("PASS" if ok else "FAIL", n, "" if ok else str(d)[:500], flush=True)
    if not ok:
        fails.append(n)


def done(g, s=120):
    t = time.time()
    while (j := call("GET", f"/api/jobs/{g}")[1])["status"] in ("queued", "running", "paused") and time.time() - t < s:
        time.sleep(0.15)
    return j


V = [v for v in call("GET", "/api/voices")[1] if v["engine"] == "vits_mn"]
vid, vid2, vid3 = (v["id"] for v in V[:3])


def say(text, voice=vid, **kw):
    s, r = call("POST", "/api/generate", {"text": text, "voice_id": voice, "speed": 1.0, "seed": 5, **kw})
    assert s == 200, r
    return r["ids"][0]


def audio(g):
    return call("GET", f"/api/history/{g}/audio")[1]


if PART == "recorder":
    # ---------------------------------------------------------------- recorder with a new person
    s, p = call("POST", "/api/train/profiles", {"name": "Тест " + uuid.uuid4().hex[:6]})
    P = p["id"]
    q = f"profile={P}"
    base0 = call("GET", "/api/train/plan")[1]["status"]
    plan = lambda **k: call("PUT", f"/api/train/plan?{q}", k)
    check("30, 75, 100, 300 are accepted, 301 names what is missing", all(plan(total=n)[0] == 200 for n in (30, 75, 100, 300)) and plan(total=301)[0] == 409 and "1 дутуу" in plan(total=301)[1])
    check("impossible numbers are refused", all(plan(total=x)[0] == 409 for x in (0, -1, "abc", 2.5, "")) and plan(session=0)[0] == 409)
    s, pv = call("POST", f"/api/train/plan/preview?{q}", {"total": 300, "session": 10})
    check("300 by 10 is 30 sessions", pv["sessions"] == 30 and pv["heldout"] == 20, pv)
    raw = "Манай хөрш өглөө бүр цэцгээ усалдаг.\nманай хөрш өглөө бүр цэцгээ усалдаг\n\nHello there\n".encode()
    s, im = call("POST", f"/api/train/import-sentences/preview?{q}", raw=raw)
    check("import shows every line before anything is added", [r["status"] for r in im["rows"]] == ["ok", "repeated", "empty", "not_mongolian", "empty"] and call("GET", f"/api/train/items?{q}&all=true")[1].__len__() == 300, im)
    call("POST", f"/api/train/items?{q}", {"texts": [r["text"] for r in im["rows"] if r["ok"]]})
    check("one more sentence makes 301 possible", plan(total=301)[0] == 200)
    plan(total=5, session=2)
    items = call("GET", f"/api/train/items?{q}")[1]
    silence = wave.open(w := io.BytesIO(), "wb")
    silence.setnchannels(1), silence.setsampwidth(2), silence.setframerate(48000), silence.writeframes(b"\0\0" * 96000), silence.close()
    put = lambda x, wav, tid=None: call("PUT", f"/api/train/takes/{tid or uuid.uuid4().hex}?{q}&sid={x['sid']}&text={urllib.parse.quote(x['text'])}", raw=wav, ct="audio/wav")
    check("nothing is recorded without consent", put(items[0], w.getvalue())[0] == 403)
    call("POST", f"/api/train/consent?{q}")
    s, r = put(items[0], w.getvalue())
    check("silence is kept but does not count", s == 200 and not r["ok"] and not r["approved_at"] and r["status"]["approved"] == 0 and r["status"]["retake"] == 1, r)
    gs = [say(x["text"]) for x in items]
    wavs = [(done(g), audio(g))[1] for g in gs]
    tid = uuid.uuid4().hex
    with cf.ThreadPoolExecutor(4) as ex:  # a double click, four times
        rs = list(ex.map(lambda _: put(items[0], wavs[0], tid), range(4)))
    one = [x for x in call("GET", f"/api/train/items?{q}")[1] if x["sid"] == items[0]["sid"]][0]
    check("the same recording sent four times is one take", all(x[0] == 200 for x in rs) and len(one["takes"]) == 2, (rs, one))
    take = one["takes"][-1]
    if not take["approved_at"]:
        call("POST", f"/api/train/takes/{take['id']}/decide?good=true")
    check("the saved file is the sent file", call("GET", take["url"])[1] == wavs[0])
    s, r = put(items[1], wavs[0])
    check("the same sound for another sentence is refused", s == 200 and not r["ok"] and "ижил" in r["notes"][0], r)
    check("a cut file is refused", put(items[1], wavs[1][:-1000])[0] == 400)
    check("old words are refused after an edit", call("PUT", f"/api/train/takes/{uuid.uuid4().hex}?{q}&sid={items[1]['sid']}&text=xyz", raw=wavs[1], ct="audio/wav")[0] == 409)
    for x, wv in zip(items[1:], wavs[1:]):
        s, r = put(x, wv)
        if r["ok"] and not r["approved_at"]:
            call("POST", f"/api/train/takes/{r['id']}/decide?good=true")
    st = call("GET", f"/api/train/plan?{q}")[1]["status"]
    check("five of five", st["approved"] == 5 and st["remaining"] == 0, st)
    plan(total=100)
    check("a bigger goal keeps them", call("GET", f"/api/train/plan?{q}")[1]["status"]["remaining"] == 95)
    check("another person's recordings are untouched", call("GET", "/api/train/plan")[1]["status"]["approved"] == base0["approved"])
    s, sel = call("GET", f"/api/train/selection?{q}")
    check("training says what is still missing", not sel["can_train"] and "30" in sel["why"][0] and call("POST", f"/api/train/run?{q}", {})[0] == 409, sel["why"])
    z = zipfile.ZipFile(io.BytesIO(call("GET", f"/api/train/export?{q}")[1]))
    check("export holds the approved clips and the 20 check sentences", sum(n.endswith(".wav") for n in z.namelist()) == 5 and len(z.read("test_texts.txt").decode().split("\n")) == 21)


T1 = "Бүлэг 1. Эхлэл.\n\nТэр 2026 онд 15,000₮-өөр ном авсан.\n\nБороо орж, гудамж хоосорлоо.\n\nТэгээд түүх эндээс эхэлнэ."

if PART == "timeline":
    # ---------------------------------------------------------------- timeline
    g = say(T1, seed=uuid.uuid4().int % 10**8)
    j = done(g)
    tl = lambda: call("GET", f"/api/timeline/{g}")[1]
    t = tl()
    check("every paragraph is a part with its own writing and a paragraph pause (V2.4 varies it: 600-1000 ms)", j["status"] == "done" and any("2026" in x["text"] and "15,000₮" in x["text"] for x in t["parts"]) and all(600 <= x["pause_ms"] <= 1000 for x in t["parts"][:-1]) and "2026" not in t["parts"][1]["spoken"], t["parts"])
    srt = call("GET", f"/api/history/{g}/subtitles?fmt=srt")[1].decode()
    check("subtitles keep the writing", "2026" in srt and "15,000₮" in srt, srt)
    n0, first = len(t["parts"]), audio(g)
    sha = lambda: [hashlib.sha256(call("GET", f"/api/timeline/{g}/takes/{x['idx']}/{next(k['n'] for k in call('GET', f'/api/timeline/{g}/takes/' + str(x['idx']))[1] if k['current'])}/audio")[1]).hexdigest() for x in tl()["parts"]]
    h0 = sha()
    s, r = call("POST", f"/api/timeline/{g}/edit", {"idx": 2, "text": "Цас орж, хот 3 хоног цагаарлаа."})
    done(g)
    h1, t1 = sha(), tl()
    check("editing one part leaves the other files identical", s == 200 and [a == b for a, b in zip(h0, h1)] == [i != 2 for i in range(n0)] and "3 хоног" in t1["parts"][2]["text"], (r if s != 200 else "", h0, h1))
    srt = call("GET", f"/api/history/{g}/subtitles?fmt=srt")[1].decode()
    check("subtitles follow the edit", "Цас орж, хот 3 хоног" in srt and "Бороо" not in srt)
    s, r = call("POST", f"/api/timeline/{g}/edit", {"idx": 0, "pause_ms": 2000})
    moved = [b["start"] - a["start"] for a, b in zip(t1["parts"], r["parts"])]
    check("a longer pause moves everything after it", s == 200 and moved[0] == 0 and all(abs(m - 1.3) < 0.002 for m in moved[1:]) and abs(r["duration_s"] - t1["duration_s"] - 1.3) < 0.02, moved)
    b = zipfile.ZipFile(io.BytesIO(call("GET", f"/api/history/{g}/bundle")[1]))
    sc = json.loads(b.read("scenes.json"))["scenes"]
    master = wave.open(io.BytesIO(b.read("master.wav")))
    check("scene JSON, subtitles and master agree", abs(sc[1]["start"] - r["parts"][1]["start"]) < 0.01 and abs(master.getnframes() / 24000 - r["duration_s"]) < 0.02 and b.read("subtitles.srt").decode().count("-->") == n0, sc[:2])
    call("POST", f"/api/timeline/{g}/undo")
    call("POST", f"/api/timeline/{g}/undo")
    check("two undos give the first audio back, byte for byte", audio(g) == first)
    call("POST", f"/api/timeline/{g}/redo")
    check("redo brings the new words", "3 хоног" in tl()["parts"][2]["text"] and tl()["revisions"]["redo"])
    check("the first version is kept as a file", call("GET", f"/api/timeline/{g}/original")[1] == first)
    call("POST", f"/api/timeline/{g}/lock", {"chunks": [1]})
    check("a locked part cannot be changed or read again", call("POST", f"/api/timeline/{g}/edit", {"idx": 1, "text": "Өөр."})[0] == 409 and call("POST", f"/api/timeline/{g}/again", {"chunks": [1]})[0] == 409)
    h2 = sha()
    s, r = call("POST", f"/api/timeline/{g}/again", {"chunks": [1, 3]})
    done(g)
    h3 = sha()
    check("reading again changes only the chosen unlocked part", r == {"parts": 1, "locked": 1} and [a == b for a, b in zip(h2, h3)] == [True, True, True, False], (r, h2, h3))
    tk = call("GET", f"/api/timeline/{g}/takes/3")[1]
    s, r = call("POST", f"/api/timeline/{g}/pick", {"idx": 3, "n": tk[0]["n"]})
    check("an earlier reading can be chosen again", s == 200 and sha() == h2)
    s, r = call("POST", f"/api/timeline/{g}/listen")
    w0 = time.time()
    while (tl()["task"] or {}).get("status") == "running" and time.time() - w0 < 200:
        time.sleep(0.5)
    t = tl()
    check("recognition listens to every part and shows what it heard", t["task"]["status"] == "done" and all(x["check"] and x["check"]["heard"] for x in t["parts"]), t["task"])
    print("    flags:", [[f["id"] for f in x["check"]["flags"]] for x in t["parts"]], "scores:", [x["check"]["score"] for x in t["parts"]])
    call("POST", f"/api/timeline/{g}/human", {"idx": 0, "verdict": "bad"})
    a1 = tl()["parts"][0]
    call("POST", f"/api/timeline/{g}/human", {"idx": 0, "verdict": "ok"})
    check("the user's ear wins over the recogniser", a1["suspicious"] and not tl()["parts"][0]["suspicious"])
    call("POST", f"/api/timeline/{g}/consistency")
    while (tl()["task"] or {}).get("status") == "running":
        time.sleep(0.5)
    c = tl()["consistency"]
    check("beginning, middle and end are compared", c and len(c["thirds"]) == 3 and c["thirds"][0]["level"] is not None, (c, tl()["task"]))
    print("    ", c and c["thirds"])
    s, ss = call("GET", f"/api/timeline/{g}/peaks?start=0&end=2&n=100")
    check("real peaks of a stretch", s == 200 and len(ss) == 100 and max(ss) > 5)
    m = say("Тэр [инээх] гарч ирэв. [завсарлах] Дараа нь суув.")
    done(m)
    check("a mark inside a paragraph adds no paragraph pause", 700 not in [x["pause_ms"] for x in call("GET", f"/api/timeline/{m}")[1]["parts"][:-1]], [x["pause_ms"] for x in call("GET", f"/api/timeline/{m}")[1]["parts"]])


if PART == "rest":
    # ---------------------------------------------------------------- cache
    SEED = uuid.uuid4().int % 10**8  # this run's own: an earlier run must not fill the cache
    long = " ".join(f"Энэ бол {i}-р өгүүлбэр, дэлгүүрт {i * 3} хүн байв." for i in range(1, 9))
    a = say(long, max_chars=60, seed=SEED)
    ja = done(a)
    s, r = call("POST", "/api/generate", {"text": long.replace("дэлгүүрт 12 хүн", "талбайд 12 хүн"), "voice_id": vid, "speed": 1.0, "max_chars": 60, "reuse_from": a})
    jb = done(r["ids"][0])
    check("one changed sentence is the only new work", jb["stats"]["takes"] == 1 and jb["stats"]["cache_hits"] == len(jb["chunks"]) - 1 and jb["stats"]["cache_saved_s"] > 0, jb["stats"])
    jc = done(say(long, vid2, max_chars=60, seed=SEED))
    check("another voice never gets this voice's audio", jc["stats"]["cache_hits"] == 0, jc["stats"])
    check("the estimate and the real time are both stored", jb["stats"]["first_low"] is not None and jb["stats"]["wall_s"] > 0)

    # ---------------------------------------------------------------- schedule
    now = time.time()
    s, r = call("POST", "/api/generate", {"text": "Хуваарьтай ажил.", "voice_id": vid, "start": "at", "run_at": now + 4})
    gid = r["ids"][0]
    check("a scheduled job waits", s == 200 and call("GET", f"/api/jobs/{gid}")[1]["status"] == "scheduled" and call("GET", "/api/schedule")[1]["zone"]["text"].startswith("UTC"))
    while call("GET", f"/api/jobs/{gid}")[1]["status"] == "scheduled" and time.time() < now + 20:
        time.sleep(0.2)
    at = time.time() - now
    check(f"and starts at its time ({at:.1f} s, asked for 4)", 3.5 < at < 8 and done(gid)["status"] == "done", at)
    check("a time in the past is refused", call("POST", "/api/generate", {"text": "а бэ", "voice_id": vid, "start": "at", "run_at": now - 999})[0] == 400)
    gid = call("POST", "/api/generate", {"text": "Маргааш.", "voice_id": vid, "start": "at", "run_at": now + 9999})[1]["ids"][0]
    call("PUT", f"/api/schedule/{gid}", {"kind": "at", "run_at": now + 20000, "policy": "skip"})
    row = [x for x in call("GET", "/api/schedule")[1]["items"] if x["gen_id"] == gid][0]
    call("DELETE", f"/api/schedule/{gid}")
    check("it can be edited and cancelled", row["policy"] == "skip" and abs(row["run_at"] - now - 20000) < 1 and call("GET", f"/api/jobs/{gid}")[1]["status"] == "cancelled", (row, now, call("GET", f"/api/jobs/{gid}")[1]["status"]))

    # ---------------------------------------------------------------- blind comparison
    s, c = call("POST", "/api/compare", {"text": "Өнөөдөр цаг агаар их сайхан байна.", "entries": [{"voice_id": x} for x in (vid, vid2, vid3)]})
    cid = c["id"]
    t0 = time.time()
    while time.time() - t0 < 60:
        c = call("GET", f"/api/compare/{cid}")[1]
        if all(e["status"] not in ("queued", "running") for e in c["entries"]):
            break
        time.sleep(0.3)
    flat = json.dumps(c, ensure_ascii=False)
    check("no name leaks before the choice", all(e["url"] for e in c["entries"]) and not any(x in flat for v in V[:3] for x in (v["id"], v["name_mn"])), flat)
    import array  # noqa: E402


    def rms(b):
        x = array.array("h", b[44:])
        return (sum(v * v for v in x[::7]) / len(x[::7])) ** 0.5


    lv = [rms(call("GET", e["url"])[1]) for e in c["entries"]]
    check("equal loudness", max(lv) / min(lv) < 1.35, lv)
    call("POST", f"/api/compare/{cid}/rate", {"pos": 1, "score": 4, "note": "тест"})
    s, c = call("POST", f"/api/compare/{cid}/confirm", {"picked": 1})
    c2 = call("GET", f"/api/compare/{cid}")[1]
    check("the choice reveals the names and is stored", c2["picked"] == 1 and c2["confirmed"] and all(e["name"] for e in c2["entries"]) and c2["entries"][1]["rating"]["score"] == 4 and call("POST", f"/api/compare/{cid}/confirm", {"picked": 0})[0] == 409)
    check("comparison clips stay out of the history", not any(x["name"] == "Харьцуулалт" for x in call("GET", "/api/history?limit=50")[1]))

    # ---------------------------------------------------------------- pronunciation
    txt = "Zorblatt компани 2026-13-45-нд 5-ийн 100 кг ачаа НҮБ-д өгсөн."
    s, r = call("POST", "/api/pronunciation/review", {"text": txt, "engine": "vits_mn"})
    W = {i["word"]: i for i in r["items"]}
    check("guesses, impossible dates and doubtful endings are shown with a reason", "Zorblatt" in W and not W["Zorblatt"]["sure"] and any("огноо" in i["why"].lower() for i in r["items"]) and any(i["word"] == "5-ийн" and i["why"] for i in r["items"]), r["items"])
    call("POST", "/api/pronunciation/decide", {"word": "Zorblatt", "say": "Зорблат", "decision": "apply"})
    n1 = call("POST", "/api/text/prepare", {"text": txt, "engine": "vits_mn"})[1]["normalized"]
    call("POST", "/api/pronunciation/decide", {"word": "Zorblatt", "decision": "undo"})
    n2 = [x for x in call("GET", "/api/dictionary")[1] if x["word"] == "Zorblatt"]
    check("apply goes to the dictionary, undo takes it out", "Зорблат" in n1 and not n2, (n1, n2))
    call("POST", "/api/pronunciation/decide", {"word": "Zorblatt", "decision": "reject"})
    check("a rejected suggestion is remembered", {i["word"]: i for i in call("POST", "/api/pronunciation/review", {"text": txt, "engine": "vits_mn"})[1]["items"]}["Zorblatt"]["decision"] == "reject")
    call("POST", "/api/pronunciation/decide", {"word": "Zorblatt", "decision": "undo"})

    # ---------------------------------------------------------------- suggestions, quality, checks
    s, r = call("POST", "/api/smart", {"text": T1, "voice_id": vid, "purpose": "recap", "locked": ["speed"], "settings": {"speed": 0.77}})
    check("suggestions give reasons and leave locked settings alone", s == 200 and "speed" not in r["settings"] and all(x["why"] for x in r["reasons"]) and r["sample"] and r["eta"]["audio_s"] > 3, r)
    g = say("Чанарын хуудасны ажил.", verify=True, seed=SEED)
    done(g)
    call("PUT", f"/api/history/{g}/vote", {"score": 4, "note": "ХУВИЙН ТЭМДЭГЛЭЛ"})
    s, r = call("GET", "/api/quality?engine=vits_mn")
    me = [x for x in r["rows"] if x["id"] == g][0]
    check("quality shows measured numbers and the human score apart", me["human"] == 4 and me["cer"] is not None and me["asr"] and me["rtf"] and r["summary"]["human_n"] >= 1, me)
    s, x = call("GET", "/api/quality/export?fmt=csv")
    rows = list(csv.DictReader(io.StringIO(x.decode("utf-8-sig"))))
    names = {y["name"] for y in r["rows"]}
    check("export holds no text, names, notes or ids", rows and "N/A" in x.decode() and "ХУВИЙН" not in x.decode() and g not in x.decode() and not any(n and n in x.decode() for n in names), list(rows[0]))
    s, c = call("GET", "/api/checks")
    call("PUT", "/api/checks/mic", {"data": {"ok": True, "device": "Fake Default Audio Input", "floor": -60, "peak": 0.5}})
    check("a simulated microphone proves nothing", len(c) == 5 and not [y for y in call("GET", "/api/checks")[1] if y["id"] == "mic"][0]["done"])
    s, d = call("GET", "/api/gpu")
    check("GPU numbers are possible ones or absent", d["now"] is None or (d["now"]["temp_c"] is None or 1 <= d["now"]["temp_c"] <= 125) and (d["now"]["fan_pct"] is None or 0 <= d["now"]["fan_pct"] <= 100), d["now"])
    G = d["guard"]
    check("limits in the wrong order are refused", call("PUT", "/api/gpu/guard", G | {"warn": 60, "resume": 70})[0] == 400 and call("PUT", "/api/gpu/guard", G)[0] == 200)
    call("POST", "/api/history/delete", {"ids": [g, a]})

print(f"{PART}: all passed" if not fails else f"FAILED {len(fails)}: {fails}")
sys.exit(bool(fails))
