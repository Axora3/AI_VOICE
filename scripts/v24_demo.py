"""Builds what the user listens to, from audio that was really made: exports/V24_DEMO, and the blind set of the studio page «Өмнөх ба шинэ». Local only; no private recordings, no third-party reference.
  v24_demo.py speak <port>         the demo pieces through this checkout's server
  v24_demo.py pack <library> ...   before/after pairs (equally loud), page, and the blind set into the given libraries
A piece that could not be made is left out and named; nothing is filled with silence or copies."""
import html
import json
import shutil
import sys
from pathlib import Path

import numpy as np

from v24_common import ROOT, WORK, save, wait_gpu

DEMO, RAW = ROOT / "exports" / "V24_DEMO", WORK / "demo"
STORY = (ROOT / "eval/v24_story.tsv").read_text(encoding="utf-8").strip().split("\t")[1].replace("¶", "\n\n")
P = {
    "male_narrator": {"text": STORY, "sex": "эрэгтэй", "use": "narrator", "master": "natural"},
    "female_narrator": {"text": STORY, "sex": "эмэгтэй", "use": "narrator", "master": "natural"},
    "cinematic": {"text": "Энэ хотод шөнө хэзээ ч бүрэн харанхуй болдоггүй. Гэрэл бүрийн цаана хэн нэгний нууц нуугдаж байдаг.\n\nТэр шөнө нэг гэрэл унтарлаа… Тэгээд бүх зүйл өөрчлөгдсөн.", "use": "cinema", "master": "cinematic", "speed": 0.86, "sentence_pause_ms": 560, "paragraph_pause_ms": 1100},
    "audiobook": {"text": "Нэгдүгээр бүлэг.\n\nГолын эрэг дээрх жижигхэн байшинд Дулмаа гэдэг эмэгтэй ганцаараа амьдардаг байлаа. Өглөө бүр нар мандахаас өмнө босож, цонхоо нээгээд, усны чимээг удаан чагнана.\n\nНэг өдөр голын ус өөр чимээ гаргав. Яг л хэн нэгэн түүнийг нэрээр нь дуудаж байгаа мэт.", "use": "audiobook", "master": "audiobook", "speed": 0.88, "sentence_pause_ms": 500, "paragraph_pause_ms": 950},
    "podcast": {"text": "Сайн байцгаана уу? Өнөөдөр нойрны тухай ярья. Бид амьдралынхаа гуравны нэгийг унтаж өнгөрөөдөг мөртлөө энэ тухай бараг боддоггүй. Тэгвэл сайн унтахын тулд юу хийх ёстой юм бэ? Эхний алхам их энгийн: унтахаасаа нэг цагийн өмнө утсаа холдуул.", "use": "podcast", "master": "podcast", "speed": 0.95, "sentence_pause_ms": 400},
    "manhwa": {"text": "Хаалга нээгдэхэд хар манан танхимыг бүрхэв. Анчид нэг алхам ч урагшилж чадсангүй.\n\nГанцхан тэр л инээмсэглэж байлаа. «Энэ үү? Энэ чинь миний хүлээж байсан мөч.»\n\nДараагийн агшинд мангасын нүд улаанаар гялалзав!", "use": "manhwa", "master": "manhwa", "speed": 1.0, "sentence_pause_ms": 360, "paragraph_pause_ms": 650},
}
TALK = [("Э", "Чи энд юу хийж байгаа юм бэ?"), ("О", "Би чамайг хүлээж байсан. Нэг зүйл хэлэх ёстой."), ("Э", "Одоо юу? Орой болчихсон шүү дээ."), ("О", "Тийм ээ. Гэхдээ маргааш оройтно.")]


def cards(s):
    c = s.call("GET", "/api/cards")
    if not c:
        raise SystemExit("write the cards first")
    return c


def speak(port):
    from v24_bench import Server
    s = Server(str(ROOT), int(port), WORK / "data_v24")
    RAW.mkdir(exist_ok=True)
    f = RAW / "made.json"
    made = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    try:
        c, used = cards(s), []
        for name, d in P.items():
            if name in made and (RAW / f"{name}.wav").exists():
                used.append(made[name]["voice_id"])
                continue
            fit = [x for x in c if ("sex" not in d or x["gender"] == d["sex"]) and x["engine"] == "omnivoice"]
            v = next((x for x in fit if d["use"] in x["uses"] and x["voice_id"] not in used), fit[0])
            used.append(v["voice_id"])
            wait_gpu()
            j = s.wait(s.call("POST", "/api/generate", {"text": d["text"], "voice_id": v["voice_id"], "seed": 2025, "quality": "critical", "retakes": 2, "name": name, **{k: d[k] for k in ("master", "speed", "sentence_pause_ms", "paragraph_pause_ms") if k in d}})["ids"][0])
            print(name, v["name"], j["status"], j.get("error") or "", flush=True)
            if j["status"] == "done":
                (RAW / f"{name}.wav").write_bytes(s.call("GET", f"/api/history/{j['id']}/audio"))
                made[name] = {"voice": v["name"], "voice_id": v["voice_id"], "text": d["text"], "license": v["license"], "master": d["master"]}
                save(f, made)
        if "dialogue" not in made:
            w, m = next(x for x in c if x["gender"] == "эмэгтэй" and x["engine"] == "omnivoice"), next(x for x in c if x["gender"] == "эрэгтэй" and x["engine"] == "omnivoice")
            wait_gpu()
            j = s.wait(s.call("POST", "/api/dialogue", {"lines": [{"speaker": a, "text": t} for a, t in TALK], "speakers": {"Э": {"voice_id": w["voice_id"], "pause_ms": 380}, "О": {"voice_id": m["voice_id"], "pause_ms": 420}}, "seed": 2025, "quality": "critical", "retakes": 2, "master": "cinematic", "name": "dialogue"})["id"])
            print("dialogue", j["status"], j.get("error") or "")
            if j["status"] == "done":
                (RAW / "dialogue.wav").write_bytes(s.call("GET", f"/api/history/{j['id']}/audio"))
                made["dialogue"] = {"voice": f"{w['name']}, {m['name']}", "voice_id": w["voice_id"], "text": "\n".join(f"— {t}" for _, t in TALK), "license": m["license"], "master": "cinematic"}
        save(f, made)
    finally:
        s.close()


def pack(*libs):
    import soundfile as sf
    from server import loudness, master
    DEMO.mkdir(parents=True, exist_ok=True)
    made = json.loads((RAW / "made.json").read_text(encoding="utf-8"))
    missing = [n for n in [*P, "dialogue"] if n not in made]
    for n in made:
        shutil.copy2(RAW / f"{n}.wav", DEMO / f"{n}.wav")
    pairs = json.loads((WORK / "pairs.json").read_text(encoding="utf-8"))  # chosen by scripts/v24_report.py before listening, by rule
    ba = DEMO / "before_after"
    ba.mkdir(exist_ok=True)
    items = []
    for p in pairs:
        x, sr = sf.read(p["before"], dtype="float32")
        y, _ = sf.read(p["after"], dtype="float32")
        t = -20.0  # both at one loudness, low enough that neither needs limiting
        for k, w in (("before", x), ("after", y)):
            g = 10 ** ((t - loudness.lufs(w, sr)) / 20)
            sf.write(str(ba / f"{p['id']}_{k}.wav"), w * min(g, 0.97 / float(np.abs(w).max())), sr, subtype="PCM_16")
        items.append({"id": p["id"], "text": p["text"], "kind": p["kind"], "voice": p["voice"], "before": f"{p['id']}_before.wav", "after": f"{p['id']}_after.wav"})
    for lib in libs:
        d = Path(lib) / "ab" / "v24"
        d.mkdir(parents=True, exist_ok=True)
        for i in items:
            for k in ("before", "after"):
                shutil.copy2(ba / i[k], d / i[k])
        save(d / "pairs.json", {"name": "V2.3.1 ба V2.4", "about": "Ижил бичвэр, хоолой, seed", "items": items})
    e, a = html.escape, lambda f: f'<audio controls preload="metadata" src="{f}"></audio>'
    title = {"male_narrator": "Эрэгтэй өгүүлэгч", "female_narrator": "Эмэгтэй өгүүлэгч", "cinematic": "Кино өгүүлэмж", "audiobook": "Аудио ном", "podcast": "Подкаст", "manhwa": "Манхва", "dialogue": "Харилцан яриа"}
    (DEMO / "listening_comparison.html").write_text(f"""<!doctype html><html lang="mn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>V2.4 сонсох хуудас</title>
<style>:root{{color-scheme:dark light;--bg:#101317;--tx:#f0f1f3;--t2:#a0a8b4;--bd:#2a3038;--ac:#f2b880}}@media(prefers-color-scheme:light){{:root{{--bg:#fbfaf8;--tx:#17191c;--t2:#565d66;--bd:#dcd9d3;--ac:#9a5a1c}}}}*{{box-sizing:border-box}}body{{font:16px/1.55 system-ui,"Segoe UI",sans-serif;max-width:860px;margin:0 auto;padding:32px 20px 80px;background:var(--bg);color:var(--tx)}}h1{{font-size:26px;margin:0 0 6px}}h2{{font-size:19px;margin:44px 0 6px}}p{{margin:0 0 12px;max-width:68ch}}.m{{color:var(--t2);font-size:14px}}article{{padding:18px 0;border-top:1px solid var(--bd)}}article p{{white-space:pre-line}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}audio{{width:100%;margin-top:4px}}b{{font-weight:600}}.n{{color:var(--ac)}}@media(max-width:620px){{.two{{grid-template-columns:1fr}}}}</style>
<h1>V2.4 сонсох хуудас</h1><p class="m">Бүгд энэ компьютер дээр үүссэн. Хувийн бичлэг, гуравдагч талын хоолой ороогүй. Арилжааны бус хэрэглээнд.</p>
<h2>Өмнөх ба шинэ</h2><p class="m">Ижил бичвэр, ижил хоолой, ижил seed. Чанга сулыг тэнцүүлсэн. Нэр нуусан хувилбар нь студийн «Өмнөх ба шинэ» хуудсанд бий.</p>
{"".join(f'<article><p>{e(i["text"])}</p><div class="two"><div><b>Өмнөх, V2.3.1</b>{a("before_after/" + i["before"])}</div><div><b class="n">Шинэ, V2.4</b>{a("before_after/" + i["after"])}</div></div></article>' for i in items)}
<h2>V2.4 жишээ</h2>{"".join(f'<article><b>{title[n]}</b> <span class="m">{e(m["voice"])}</span><p class="m">{e(m["text"])}</p>{a(n + ".wav")}</article>' for n, m in made.items())}</html>""", encoding="utf-8")
    print(len(items), "pairs,", len(made), "pieces", ("missing: " + ", ".join(missing)) if missing else "")
    for f in sorted(DEMO.rglob("*.wav")):
        w, sr = sf.read(str(f), dtype="float32")
        print(f.relative_to(DEMO), round(len(w) / sr, 1), "s", round(loudness.lufs(w, sr), 1), "LUFS", round(master.true_peak(w), 2), "dBTP", "" if np.abs(w).max() > 0.02 else "SILENT")


if __name__ == "__main__":
    speak(sys.argv[2]) if sys.argv[1] == "speak" else pack(*sys.argv[2:])
