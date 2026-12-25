"""The selection of voices. Every candidate reads the same new text; the numbers decide who is offered for listening, only the user decides who is best.
  v24_cards.py pick  <data>              candidates from ~/.cache/mvs-v24/screen.json (previews that already exist)
  v24_cards.py speak <data> <port>       the text with every candidate through this checkout's own server (resumable, the user's studio has priority)
  v24_cards.py judge                     recognition, pitch movement, does the voice hold from beginning to end
  v24_cards.py write <data>              cards, names, descriptions and previews into that library
The limits below were set before the candidates had spoken and are not lowered to reach a number."""
import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np

from v24_common import WORK, save, score, wait_gpu

OUT = WORK / "cards"
TEXT = ("Хотын захын жижигхэн өртөөнд орой бүр нэг гэрэл асдаг байлаа. Хэн түүнийг асаадгийг хүмүүс огт мэддэггүй байв. "
        "Нэгэн шөнө би зориг гаргаад хаалгыг нь түлхэж орлоо. Та намайг хүлээж байсан юм уу? Өвгөн инээмсэглээд, халуун цай аягалж өгсөн. "
        "Тэр мөчөөс хойш энэ газар миний хувьд дахиж хэзээ ч харанхуй байгаагүй.")
LIMITS = {"cer": 0.05, "f0_sd": 2.2, "hold": 0.55, "noise_db": 38, "syl_s": (3.3, 6.0)}
MOST = 20
NAMES = {"эрэгтэй": ["Тэмүүлэн", "Батзориг", "Энхболд", "Дөлгөөн", "Ганзориг", "Билгүүн", "Мөнхбат", "Цогт", "Хүслэн", "Сүхээ", "Анар", "Наранбаатар", "Төгөлдөр", "Жавхлан", "Баясгалан", "Эрдэнэ"],
         "эмэгтэй": ["Номин", "Сарнай", "Энхжин", "Уянга", "Мишээл", "Солонго", "Нандин", "Хулан", "Анударь", "Цэлмэг", "Ариунаа", "Жаргал", "Сувд", "Маралмаа", "Тэргэл", "Гэрэлмаа"]}


def pick(data):
    r = json.loads((WORK / "screen.json").read_text(encoding="utf-8"))
    db = sqlite3.connect(f"file:{Path(data).as_posix()}/studio.db?mode=ro", uri=True)
    V = {x[0]: dict(zip(("name", "sex", "kind", "identity", "engine", "license"), x[1:])) for x in db.execute("SELECT id,name_mn,gender,kind,identity_id,engine,license FROM voices WHERE verification='verified'")}
    out = []
    for sex, n in (("эмэгтэй", 16), ("эрэгтэй", 16)):
        rows, used = [], {}
        for v, d in r.items():
            if v not in V or V[v]["sex"] != sex or not 90 <= d["f0"]["median_hz"] <= 330 and sex == "эмэгтэй" or sex == "эрэгтэй" and not 70 <= d["f0"]["median_hz"] <= 210:
                continue
            native = V[v]["engine"] == "vits_mn"
            if d["edits"] / d["letters"] > (0.05 if native else 0.03) or (d["noise_floor_db"] or -120) > -52 or not 3.3 <= d["syllables_per_s"] <= 6:
                continue
            # lively, clear and quiet first; a native accent is worth something of its own
            rows.append((d["f0"]["sd_semitones"] + (0.8 if native else 0) + min(2, d["bands_pct"]["2k-5k"] / 4) - 20 * d["edits"] / d["letters"], v))
        for s, v in sorted(rows, reverse=True):
            i = V[v]["identity"]
            if used.get(i, 0) >= 1 or sum(V[x]["engine"] == "vits_mn" for x in out if V[x]["sex"] == sex) >= 3 and V[v]["engine"] == "vits_mn":
                continue
            used[i] = used.get(i, 0) + 1
            out.append(v)
            if sum(V[x]["sex"] == sex for x in out) >= n:
                break
    save(OUT / "candidates.json", out)
    print(len(out), [(v, V[v]["sex"][:2], V[v]["kind"], r[v]["f0"]["sd_semitones"]) for v in out])


def speak(data, port):
    from v24_bench import Server
    from v24_common import ROOT
    c = json.loads((OUT / "candidates.json").read_text(encoding="utf-8"))
    todo = [v for v in c if not (OUT / f"{v}.wav").exists()]
    if not todo:
        return print("complete")
    s = Server(str(ROOT), int(port), Path(data))
    f = OUT / "made.json"
    made = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    try:
        for v in todo:
            wait_gpu()
            t = time.time()
            j = s.wait(s.call("POST", "/api/generate", {"text": TEXT, "voice_id": v, "seed": 2424, "quality": "critical", "retakes": 1, "master": "natural"})["ids"][0])
            print(v, j["status"], round(time.time() - t), "s", flush=True)
            if j["status"] != "done":
                made[v] = {"error": j["error"]}
                continue
            (OUT / f"{v}.wav").write_bytes(s.call("GET", f"/api/history/{j['id']}/audio"))
            tl = s.call("GET", f"/api/timeline/{j['id']}")
            made[v] = {"gid": j["id"], "wall_s": round(time.time() - t, 1), "parts": [{k: p[k] for k in ("start", "end", "text")} | {"flags": [x["id"] for x in (p["check"] or {}).get("flags", [])]} for p in tl["parts"]]}
            save(f, made)
    finally:
        save(f, made)
        s.close()


def judge():
    import soundfile as sf
    import audio_metrics as m
    from server.asr_mn_worker import load16, open_asr
    from server.speaker import embed_many
    made = json.loads((OUT / "made.json").read_text(encoding="utf-8"))
    ok = [v for v in made if "parts" in made[v]]
    wait_gpu()
    asr, res, pieces = open_asr(), {}, []
    (OUT / "thirds").mkdir(exist_ok=True)
    for v in ok:
        x, sr = m.load(OUT / f"{v}.wav")
        p = made[v]["parts"]
        for k, (a, b) in enumerate(((0, 2), (2, 4), (4, 6))):
            f = OUT / "thirds" / f"{v}_{k}.wav"
            sf.write(str(f), x[int(p[a]["start"] * sr): int(p[min(b, len(p)) - 1]["end"] * sr)], sr)
            pieces.append(f)
        w = load16(OUT / f"{v}.wav")
        # sentence by sentence: whole passages are longer than the recogniser likes
        s = [score(q["text"], asr(w[int(q["start"] * 16000): int(q["end"] * 16000)])) for q in p]
        d = m.measure(x, sr, TEXT)
        res[v] = {"cer": round(sum(i["edits"] for i in s) / sum(i["letters"] for i in s), 4), "n": len(s), "f0": d["f0"]["median_hz"], "f0_sd": d["f0"]["sd_semitones"], "syl_s": d["syllables_per_s"], "noise_db": d["speech_minus_floor_db"], "bright": d["bands_pct"]["2k-5k"] + d["bands_pct"]["5k-11k"],
                  "pause": d["pauses"]["median_s"], "lufs": d["lufs"], "peak": d["true_peak_db"], "flags": sorted({f for q in p for f in q["flags"]}), "wall_s": made[v]["wall_s"], "seconds": d["seconds"]}
    e = embed_many(pieces)
    for i, v in enumerate(ok):
        a, b, c = e[3 * i: 3 * i + 3]
        res[v]["hold"] = round(float(min(a @ b, a @ c, b @ c)), 3)
        res[v]["_e"] = (a + b + c) / np.linalg.norm(a + b + c)
    # how alike the candidates are; only an estimate, because the same person can differ and two people can be close
    for v in ok:
        o = sorted(((float(res[v]["_e"] @ res[u]["_e"]), u) for u in ok if u != v), reverse=True)[:1]
        res[v]["nearest"] = [o[0][1], round(o[0][0], 3)] if o else None
    for v in ok:
        res[v].pop("_e")
        r = res[v]
        r["why_not"] = [n for n, bad in (("clarity", r["cer"] > LIMITS["cer"]), ("monotone", r["f0_sd"] < LIMITS["f0_sd"]), ("drifts", r["hold"] < LIMITS["hold"]), ("noise", (r["noise_db"] or 99) < LIMITS["noise_db"]), ("tempo", not LIMITS["syl_s"][0] <= r["syl_s"] <= LIMITS["syl_s"][1])) if bad]
        print(v, "OK " if not r["why_not"] else "no ", {k: r[k] for k in ("cer", "f0", "f0_sd", "syl_s", "noise_db", "hold", "bright", "nearest", "flags", "why_not")}, flush=True)
    save(OUT / "judged.json", res)
    print(sum(not r["why_not"] for r in res.values()), "of", len(res), "passed")


def uses(r, sex):
    low, u = r["f0"] < (115 if sex == "эрэгтэй" else 190), []
    slow, live = r["syl_s"] < 4.2, r["f0_sd"] >= 3.3
    u += ["narrator"] + (["audiobook"] if slow else []) + (["documentary", "cinema"] if low else []) + (["mystery"] if low and slow else []) + (["emotional", "manhwa"] if live else []) + (["fun", "ad"] if live and not slow else [])
    u += (["news", "announcer"] if not slow and r["f0_sd"] < 3.0 else []) + (["podcast"] if 4.0 <= r["syl_s"] <= 5.4 else []) + (["lesson"] if r["cer"] <= 0.02 else [])
    return list(dict.fromkeys(u))


def about(r, sex):
    tone = ("Гүн" if r["f0"] < 105 else "Намуухан" if r["f0"] < 130 else "Дундаж өндөртэй" if r["f0"] < 165 else "Өндөр") if sex == "эрэгтэй" else ("Гүн" if r["f0"] < 180 else "Дулаан, намуухан" if r["f0"] < 215 else "Тод" if r["f0"] < 250 else "Өндөр, залуу")
    pace = "тайван" if r["syl_s"] < 3.9 else "жигд" if r["syl_s"] < 4.6 else "шаламгай"
    move = "өнгө нь амьд хувирдаг" if r["f0_sd"] >= 3.4 else "өнгө нь зөөлөн хувирдаг" if r["f0_sd"] >= 2.7 else "өнгө нь тогтуун"
    return f"{tone}, {pace} уншдаг, {move} {sex} хоолой."


def write(data):
    import shutil
    from server.db import DB, dumps, now
    from server.routes_v24 import SCHEMA
    res = json.loads((OUT / "judged.json").read_text(encoding="utf-8"))
    db = DB(Path(data) / "studio.db")
    for t in filter(str.strip, SCHEMA.split(";")):
        db.x(t)
    V = {v["id"]: v for v in db.q("SELECT id, gender, engine FROM voices")}
    good = [v for v, r in res.items() if not r["why_not"] and v in V]
    # clear and lively first
    good.sort(key=lambda v: 30 * res[v]["cer"] - res[v]["f0_sd"] - res[v]["hold"])
    good = good[:MOST]  # a small selection on purpose; fewer when fewer pass, the limits stay
    left = {k: list(n) for k, n in NAMES.items()}
    for i, v in enumerate(good):
        r, sex = res[v], V[v]["gender"]
        old = db.q("SELECT name, human, human_at FROM voice_cards WHERE voice_id=?", (v,))
        name = old[0]["name"] if old else left[sex].pop(0)
        if old and name in left[sex]:
            left[sex].remove(name)
        age = ("Залуу" if r["f0"] > 235 else "Дунд нас") if sex == "эмэгтэй" else ("Ахмад" if r["f0"] < 88 else "Залуу" if r["f0"] > 150 else "Дунд нас")
        db.x("INSERT OR REPLACE INTO voice_cards (voice_id,name,about,uses,styles,age,rank,numbers,human,human_at,made) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (v, name, about(r, sex), dumps(uses(r, sex)), "[]", age, i, dumps(r), old[0]["human"] if old else None, old[0]["human_at"] if old else None, now()))
        d = Path(data) / "voices" / v
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(OUT / f"{v}.wav", d / "card.wav")
    print(len(good), "cards:", sum(V[v]["gender"] == "эмэгтэй" for v in good), "women,", sum(V[v]["gender"] == "эрэгтэй" for v in good), "men")


if __name__ == "__main__":
    {"pick": pick, "speak": speak, "judge": judge, "write": write}[sys.argv[1]](*sys.argv[2:])
