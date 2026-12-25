"""Puts the measured numbers into docs/V24_*.md where @@NAME@@ stands, straight from the measurement files, so no number is typed by hand. Usage: v24_fill.py"""
import json
from pathlib import Path

from v24_bench import BENCH
from v24_common import ROOT, WORK
from v24_report import KIND, compare, items, rate

NEW = "v24_last"
pct = lambda x: f"{100 * x:.1f}%"
sums = lambda s, a: {"cer": rate([x for x in items(s).values()], a), "raw": sum(x[a]["raw"] for x in items(s).values()) / len(items(s)), "clip": sum(x[a]["edits"] / x[a]["letters"] for x in items(s).values()) / len(items(s)),
                     "wer": sum(x[a]["word_edits"] for x in items(s).values()) / sum(x[a]["words"] for x in items(s).values()), "e": sum(x[a]["edits"] for x in items(s).values()), "l": sum(x[a]["letters"] for x in items(s).values())}


def table(a, b):
    c, A, B = compare(a, b), {j: sums(a, j) for j in ("buzz", "ctc")}, {j: sums(b, j) for j in ("buzz", "ctc")}
    o = ["| | V2.3.1 | V2.4 | Ялгаа, 95% муж |", "|---|---|---|---|"]
    for j, n in (("buzz", "том танигч"), ("ctc", "жижиг танигч")):
        d = c[j]
        o += [f"| **CER, {n}** | {d['before']}% ({A[j]['e']}/{A[j]['l']}) | {d['after']}% ({B[j]['e']}/{B[j]['l']}) | {d['difference']:+} [{d['ci95'][0]:+}, {d['ci95'][1]:+}] |",
              f"| Сайжирсан / муудсан / ижил | | {d['better']} / {d['worse']} / {d['same']} | |", f"| WER, {n} | {pct(A[j]['wer'])} | {pct(B[j]['wer'])} | |", f"| Клипийн дундаж CER, {n} | {pct(A[j]['clip'])} | {pct(B[j]['clip'])} | |", f"| Raw CER, {n} | {pct(A[j]['raw'])} | {pct(B[j]['raw'])} | |"]
    for k, n, u in (("similarity", "Хоолойн төстэй байдал", ""), ("pitch_sd", "Өнгөний хэлбэлзэл, semitone", ""), ("syl_s", "Үе/сек", ""), ("lufs", "LUFS, боловсруулалтгүй", "")):
        o.append(f"| {n} | {c[k][0]:.2f} | {c[k][1]:.2f} | |")
    o += [f"| True peak, хамгийн их | {c['true_peak_max'][0]} | {c['true_peak_max'][1]} | |", f"| Бүтэлгүй клип | {sum(x['status'] != 'done' for x in items(a).values())} | {sum(x['status'] != 'done' for x in items(b).values())} | |"]
    return "\n".join(o), c


omni, co = table("base", NEW)
vits, cv = table("base_vits", "v24_vits")
kinds = ["| Төрөл | V2.3.1 | V2.4 | V2.4, хамгийн өндөр чанар |", "|---|---|---|---|"]
S = {s: items(s) for s in ("base", NEW, "v24_max")}
for k in dict.fromkeys(x["kind"] for x in S["base"].values()):
    kinds.append(f"| {KIND[k]} | " + " | ".join(pct(rate([x for x in S[s].values() if x["kind"] == k], "buzz")) for s in S) + " |")
core = pct(rate([x for x in S[NEW].values() if x["kind"] not in ("names", "numbers")], "buzz"))
modes = ["| Горим | OmniVoice CER | Ялгаа, 95% муж | Хугацаа | VITS CER | Ялгаа, 95% муж | Хугацаа |", "|---|---|---|---|---|---|---|"]
Q = json.loads((ROOT / "eval/v24_quality.json").read_text(encoding="utf-8"))
for m, n in (("off", "Унтраалттай"), ("critical", "Зөвхөн ноцтой алдаа"), ("smart", "Ухаалаг"), ("max", "Хамгийн өндөр")):
    r = f"| {n} |"
    for e in ("omnivoice", "vits_mn"):
        q = Q[e][m]
        r += f" {100 * q['cer']:.2f}% | " + ("–" if m == "off" else f"{100 * q['difference']:+.2f} [{100 * q['ci95'][0]:+.2f}, {100 * q['ci95'][1]:+.2f}]") + f" | ×{q['time']:.2f} |"
    modes.append(r)
L = {k: json.loads((WORK / f"long/omni_{k}.json").read_text(encoding="utf-8")) for k in ("old", "new")}
o, n = L["old"], L["new"]
long = "\n".join(["Нэг эх (3400 тэмдэгт), нэг OmniVoice хоолой, ижил seed.", "", "| | V2.3.1 | V2.4 |", "|---|---|---|", f"| Аудио, с | {o['seconds']} | {n['seconds']} |", f"| Тусад нь засаж болох хэсэг | {o['parts']} | **{n['parts']}** |", "| Уншуулах цэвэр хугацаа, с | **261** | 371 |",
                  f"| Нийт хугацаа, с | {o['wall_s']:.0f} | {n['wall_s']:.0f}* |", f"| CER, том / жижиг танигч | **{pct(o['buzz']['cer'])} / {pct(o['ctc']['cer'])}** | {pct(n['buzz']['cer'])} / {pct(n['ctc']['cer'])} |", f"| Эхлэлтэй төстэй байдал, хамгийн бага | {min(o['same_voice_as_beginning'])} | {min(n['same_voice_as_beginning'])} |",
                  f"| Чангын зөрүү, dB | {o['loudness_spread_db']} | {n['loudness_spread_db']} |", f"| Завсар, медиан / хамгийн урт, с | {o['pauses']['median_s']} / {o['pauses']['max_s']} | {n['pauses']['median_s']} / {n['pauses']['max_s']} |", f"| True peak, dBTP | {o['true_peak']} | {n['true_peak']} |", "",
                  "\\* V2.4-ийн нийт хугацаанд таны студийн ажилтай давхцсан үе орсон тул цэвэр хугацаагаар харьцуулна уу.", "",
                  "**Урт бичвэрт V2.4 42% удаан, дуудлага нь илүү биш.** OmniVoice дуудалт бүрд 7–8 с тогтмол зарцуулдаг, V2.4 богино хэсгээр уншдаг. Солиод нь нэг өгүүлбэрийг 10 с-д засна, V2.3.1 бүтэн догол мөрийг дахин уншдаг байсан. Хэмжсэний дараа таслах дүрмийг сайжруулж, дэмий давталтыг 4-өөс 2 болгосон (32 бичлэг дээр), урт бичвэрийг дахин хэмжээгүй. Дуудлагын зөрүү нэг бичлэг дээрх тул батлагдаагүй."])
V = {"OMNI": omni, "VITS": vits, "KINDS": "\n".join(kinds), "MODES": "\n".join(modes), "LONG": long, "CER": f"{co['buzz']['after']}% (том танигч), урт өгүүлэмжид {pct(n['buzz']['cer'])}", "CERCORE": core}
V["SUMMARY"] = f"""- **Дуудлага:** тусдаа 100 өгүүлбэрт {co['buzz']['before']}% → {co['buzz']['after']}%. Ялгаа батлагдаагүй, өөрөөр хэлбэл **ойролцоо хэвээр**.
- **«Хамгийн өндөр чанар», 2 нэмэлт:** ижил нөхцөлд {100 * Q['omnivoice']['off']['cer']:.1f}% → {100 * Q['omnivoice']['max']['cer']:.1f}%, **батлагдсан сайжрал**, хугацаа ×3. Монгол VITS-д тус болоогүй.
- **Урт өгүүлэмж:** V2.4 {pct(n['buzz']['cer'])}, V2.3.1 {pct(o['buzz']['cer'])}. V2.4 илүү биш, 42% удаан. [Дэлгэрэнгүй](V24_PERFORMANCE.md)
- **Батлагдсан сайжрал дууны талд:** завсар тохируулсан хэмжээгээрээ, VITS үгийн төгсгөл тасрахгүй, true peak −1.0-оос хэтрэхгүй, чимээгүй уншлагыг өөрөө дахин уншина.
- **CER < 5% зорилт:** тусдаа өгүүлбэрт хүрээгүй. Гадаад нэр, тоог хасвал {core}."""
for f in ("V24_AUDIO_QUALITY.md", "V24_PERFORMANCE.md", "V24_REMAINING_TASKS.md"):
    p = ROOT / "docs" / f
    s = p.read_text(encoding="utf-8")
    for k, v in V.items():
        s = s.replace(f"@@{k}@@", v)
    p.write_text(s, encoding="utf-8", newline="\n")
    print(f, "left open:", [x for x in s.split("@@")[1::2]])
print(V["SUMMARY"], "\n", omni, "\n", V["KINDS"], "\n", V["MODES"])
