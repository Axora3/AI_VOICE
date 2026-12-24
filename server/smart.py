"""Suggests settings for a text and says why. It never changes the voice or engine, and leaves alone whatever the user has locked."""
from __future__ import annotations

import re

from mn_layer.chunker import split_sentences

PURPOSE = {"draft": "Ноорог сонсох", "recap": "Манхва тойм", "audiobook": "Аудио ном", "podcast": "Подкаст", "short": "Богино видео", "lesson": "Сургалт"}
STYLE = {"draft": {}, "recap": {"speed": 1.05, "sentence_pause_ms": 180, "paragraph_pause_ms": 700, "lufs": -14}, "audiobook": {"speed": 0.88, "sentence_pause_ms": 320, "paragraph_pause_ms": 900},
         "podcast": {"speed": 0.95, "sentence_pause_ms": 220, "paragraph_pause_ms": 700, "lufs": -16}, "short": {"speed": 1.05, "sentence_pause_ms": 150, "paragraph_pause_ms": 500, "lufs": -14},
         "lesson": {"speed": 0.9, "sentence_pause_ms": 300, "paragraph_pause_ms": 800}}
LABEL = {"speed": "Хурд", "sentence_pause_ms": "Хэсэг хоорондын завсар", "paragraph_pause_ms": "Догол мөрийн завсар", "lufs": "Чанга сул", "num_step": "Чанарын алхам", "verify": "Сонсож шалгах", "retakes": "Дахин унших оролдлого", "language": "Хэл"}


def language(text: str) -> str:
    t = re.sub(r"\[[^\]]*\]", "", text.lower())
    n = {"mn": len(re.findall(r"[а-яё]", t)) + 3 * len(re.findall(r"[өү]", t)), "en": len(re.findall(r"[a-z]", t)), "ko": 2 * len(re.findall(r"[가-힣]", t)),
         "ja": 2 * len(re.findall(r"[ぁ-ヿ]", t)), "zh": 2 * len(re.findall(r"[一-鿿]", t))}
    best = max(n, key=n.get)
    if best == "mn" and n["mn"] > 80 and not re.search(r"[өү]", t):
        return "ru"  # a long Cyrillic text without ө or ү is hardly Mongolian
    return best if n[best] else "mn"


def hard(sentence: str) -> int:
    """How much there is to say wrongly."""
    return 3 * len(re.findall(r"\d+", sentence)) + 2 * len(re.findall(r"[A-Za-z]{2,}", sentence)) + 2 * len(re.findall(r"\b[А-ЯӨҮ]{2,}\b", sentence)) + len(re.findall(r"[?!…]", sentence))


def sample(text: str, limit: int = 260) -> str:
    """A short piece that shows most: the opening and the hardest sentence."""
    s = [x for p in re.split(r"\n\s*\n", text) for x in split_sentences(" ".join(p.split()))]
    s = [x for x in s if len(x) <= limit] or [text.strip()[:limit]]
    h = max(range(len(s)), key=lambda i: (hard(s[i]), -i))
    pick = {0, h} if hard(s[h]) and len(s[0]) + len(s[h]) <= limit else {h if hard(s[h]) else 0}
    for i in range(len(s)):  # a heading alone says nothing about the voice
        if sum(len(s[k]) for k in pick) >= 60 or sum(len(s[k]) for k in pick | {i}) > limit:
            break
        pick.add(i)
    return " ".join(s[k] for k in sorted(pick))


def suggest(text: str, voice: dict, engine: dict, current: dict, purpose: str, locked: set[str], estimate) -> dict:
    """estimate(settings) -> see Eta.work. Returns only what differs from `current`."""
    out, why, notes = {}, {}, []
    steps_ok = engine["capabilities"].get("num_step") is not False
    lang = language(text)
    if lang != (current.get("language") or "mn"):
        if engine["id"] == "omnivoice":
            out["language"], why["language"] = lang, "Бичвэрийн үсгээс хэлийг таньсан"
        elif lang != "mn":
            notes.append("Энэ хоолой зөвхөн Монгол кирилл уншина. Бичвэр өөр хэлээр байх шиг байна. Хоолойгоо өөрөө солино уу.")
    for k, v in STYLE[purpose].items():
        out[k], why[k] = v, f"«{PURPOSE[purpose]}» зориулалтад тохирсон"
    points = sum(hard(x) for x in split_sentences(text))
    dense = points / max(1, len(text) / 100)
    base = {**current, **out}
    options = [{"num_step": n, "eta": estimate({**base, **({"num_step": n} if n else {}), "verify": False})} for n in ((16, 24, 32) if steps_ok else (0,))]
    if steps_ok:
        slow = options[-1]["eta"]
        if purpose == "draft":
            out["num_step"], why["num_step"] = 16, "Ноорогт хурд чухал. 16 алхам нь 32-оос хоёр дахин хурдан"
        elif slow["mid_s"] > 3 * 3600:
            out["num_step"], why["num_step"] = 24, f"32 алхмаар {slow['mid_s'] / 3600:.1f} цаг болно. 24 алхам дөрөвний нэгээр хэмнэнэ"
        else:
            out["num_step"], why["num_step"] = 32, "Эцсийн аудионд хамгийн тод сонсогдох тохиргоо"
    if (out.get("language") or current.get("language") or "mn") == "mn":
        on = purpose != "draft" and (dense > 1.5 or len(text) > 1500)
        out["verify"] = on
        why["verify"] = ("Тоо, товчлол, гадаад үг олонтой тул хэсэг бүрийг сонсож шалгана" if dense > 1.5 else "Урт бичвэрт алдаатай хэсгийг өөрөө хайхгүйн тулд") if on else "Богино эсвэл ноорог бичвэр тул өөрөө сонсоход хялбар"
        if on:
            if engine["id"] == "omnivoice":  # 80 pairs, docs/V23_PERFORMANCE.md: -0.35 points, 95 % between -1.7 and +1.1, for 47 % more time
                out["retakes"], why["retakes"] = 0, "Сэжигтэйг зөвхөн тэмдэглэнэ. Энэ загварт автоматаар дахин унших нь дунджаар тус болоогүй, хугацааг 1.5 дахин уртасгасан. Timeline дээр сонсоод хүссэнээ дахин уншуулна уу"
            else:
                out["retakes"], why["retakes"] = 1, "Зөвхөн сэжигтэй хэсгийг нэг удаа дахин уншина"
    kept = []
    for k in list(out):
        group = "quality" if k in ("num_step", "verify", "retakes") else k
        if k in locked or group in locked:
            kept.append(LABEL[k])
            out.pop(k)
        elif str(out[k]) == str(current.get(k)):
            why[k] = "Одоогийн утга тохирно. " + why[k]
    final = {**current, **out}
    if len(re.findall(r"^\s*[^\s:][^:\n]{0,40}:\s+\S", text, re.M)) >= 3 or len(re.findall(r"^\s*[—–-]\s", text, re.M)) >= 4:
        notes.append("Харилцан яриатай бичвэр байна. «Олон яригч» хуудсанд дүр бүрд өөр хоолой өгч болно.")
    if engine["id"] == "omnivoice" and options[-1]["eta"]["mid_s"] > 1800:
        notes.append("Монгол VITS хоолойнууд CPU дээр хэд дахин хурдан. Солих эсэхээ өөрөө шийднэ үү, программ хоолойг тань солихгүй.")
    return {"settings": out, "reasons": [{"key": k, "label": LABEL[k], "value": v, "why": why[k], "changed": str(v) != str(current.get(k))} for k, v in out.items()], "kept": kept, "notes": notes,
            "options": options if steps_ok else [], "eta": estimate(final), "sample": sample(text), "voice": voice["id"], "hard_points": points}
