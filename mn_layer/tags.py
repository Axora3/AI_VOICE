"""Emotion / expression tag catalog + per-engine capability matrix + parser.

Capability states (never upgrade a state without evidence):
  native              engine has a real control for it (token, instruct, parameter)
  reference           only works by cloning from a reference clip that already has that emotion
  post_processing     implemented by audio processing (silence, gain) — real but not prosody
  separate_sfx        needs a separately licensed sound effect file
  experimental        wired, unverified by listening
  unsupported         no real mechanism -> tag is stripped and a warning is shown

OmniVoice evidence: omnivoice/models/omnivoice.py `_NONVERBAL_PATTERN`
(laughter, sigh, question-*, surprise-*, dissatisfaction-hnn), `_resolve_instruct`
(whisper style), `generate(speed=...)`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NATIVE, REF, POST, SFX, EXP, UNSUP = "native", "reference", "post_processing", "separate_sfx", "experimental", "unsupported"

STATUS_MN = {
    NATIVE: "Engine-д бодит дэмжлэгтэй",
    REF: "Тухайн өнгө аястай reference хоолой шаардлагатай",
    POST: "Аудио боловсруулалтаар (prosody биш)",
    SFX: "Тусдаа лицензтэй дууны эффект шаардлагатай",
    EXP: "Туршилтын — сонсож баталгаажаагүй",
    UNSUP: "Дэмжигдээгүй — tag хасагдана",
}

CATEGORIES = {
    "emotion": "Сэтгэл хөдлөл",
    "tone": "Ярих өнгө",
    "tempo": "Хэмнэл",
    "pause": "Завсарлага",
    "nonverbal": "Инээд, амьсгал, үйлдэл",
    "character": "Дүр, аялга",
    "sfx": "Дууны эффект",
    "combo": "Хосолсон өнгө",
    "narration": "Narration style",
    "cinematic": "Cinematic storytelling",
}

# tag -> (category, description, omnivoice status, omnivoice mapping)
_C: dict[str, tuple[str, str, str, dict]] = {}


def _add(cat: str, status: str, tags: list[tuple[str, str]] | list[str], mapping: dict | None = None):
    for t in tags:
        name, desc = (t, t) if isinstance(t, str) else t
        _C[name] = (cat, desc, status, mapping or {})


# --- emotion (prosody) — OmniVoice has no emotion control; only via emotional reference
_add("emotion", REF, ["тайван", "догдолсон", "гунигтай", "ууртай", "айсан", "сониуч", "бахархсан", "эргэлзсэн",
                      "гайхсан", "түгшсэн", "хөгжилтэй", "баяртай", "уйтгартай", "ичсэн", "атаархсан", "сэтгэл дундуур",
                      "найдвартай", "итгэлтэй", "хайртай", "харамссан", "цөхөрсөн", "тэвчээргүй", "залхсан",
                      "өрөвдсөн", "эелдэг", "хүйтэн", "дулаан", "сэтгэл хангалуун", "гомдсон", "сандарсан"])
# --- tone
_add("tone", NATIVE, [("шивнэх", "Шивнэж ярих")], {"instruct": "whisper"})
_add("emotion", POST, [("хэвийн өнгө", "Хоолойн ердийн өнгө рүү буцах")], {"emotion": ""})
_add("tone", REF, ["зөөлөн ярих", "чанга ярих", "хашхирах", "нам дуугаар", "албан ёсны", "нөхөрсөг", "ёжтой",
                   "хатуу", "тушаал өгөх", "ятгах", "тайлбарлах", "асуух өнгө", "эргэцүүлэх", "нууцлаг",
                   "ноомгой", "эрч хүчтэй"])
# --- tempo (real `speed` parameter, applied per segment)
_add("tempo", NATIVE, [("удаан ярих", "Хурд 0.85×")], {"speed": 0.85})
_add("tempo", NATIVE, [("хурдан ярих", "Хурд 1.15×")], {"speed": 1.15})
_add("tempo", NATIVE, [("маш удаан", "Хурд 0.75×")], {"speed": 0.75})
_add("tempo", NATIVE, [("маш хурдан", "Хурд 1.3×")], {"speed": 1.3})
_add("tempo", NATIVE, [("хэвийн хурд", "Хурд 1.0×")], {"speed": 1.0})
_add("tempo", REF, ["хэмнэлтэй", "тасалдсан", "урсгалтай", "яаравчилсан"])
# --- pause (inserted silence between segments)
_add("pause", POST, [("завсарлах", "0.6 сек чимээгүй")], {"silence_ms": 600})
_add("pause", POST, [("богино завсарлага", "0.3 сек")], {"silence_ms": 300})
_add("pause", POST, [("урт завсарлага", "1.2 сек")], {"silence_ms": 1200})
_add("pause", POST, [("драмын завсарлага", "2 сек")], {"silence_ms": 2000})
_add("pause", POST, [("амьсгаа авах завсар", "0.45 сек")], {"silence_ms": 450})
# --- nonverbal: native OmniVoice tokens
_add("nonverbal", NATIVE, [("инээх", "[laughter] token")], {"token": "[laughter]"})
_add("nonverbal", NATIVE, [("санаа алдах", "[sigh] token")], {"token": "[sigh]"})
_add("nonverbal", EXP, [("гайхах ах", "[surprise-ah] — зөвхөн интержекц")], {"token": "[surprise-ah]"})
_add("nonverbal", EXP, [("гайхах ох", "[surprise-oh] — зөвхөн интержекц")], {"token": "[surprise-oh]"})
_add("nonverbal", EXP, [("дургүйцэх хм", "[dissatisfaction-hnn]")], {"token": "[dissatisfaction-hnn]"})
_add("nonverbal", EXP, [("асуух аа", "[question-ah]")], {"token": "[question-ah]"})
_add("nonverbal", UNSUP, ["амьсгаадах", "ханиах", "уйлах", "мэгшэх", "хөхрөх", "инээмсэглэх", "залгих",
                          "тамшаах", "исгэрэх", "найтаах", "эвшээх", "хурхирах", "ёолох", "чичрэх"])
# --- character / accent
_add("character", NATIVE, [("эрэгтэй", "instruct: male")], {"instruct": "male"})
_add("character", NATIVE, [("эмэгтэй", "instruct: female")], {"instruct": "female"})
_add("character", NATIVE, [("хүүхэд", "instruct: child")], {"instruct": "child"})
_add("character", NATIVE, [("өсвөр нас", "instruct: teenager")], {"instruct": "teenager"})
_add("character", NATIVE, [("ахмад", "instruct: elderly")], {"instruct": "elderly"})
_add("character", NATIVE, [("бүдүүн хоолой", "instruct: low pitch")], {"instruct": "low pitch"})
_add("character", NATIVE, [("нарийн хоолой", "instruct: high pitch")], {"instruct": "high pitch"})
_add("character", UNSUP, ["робот", "мангас", "шулам", "баатар", "хаан", "өвгөн шидтэн", "баруун аялга",
                          "буриад аялга", "ойрд аялга", "хятад аялга", "англи аялга"])
# --- sfx (need licensed files; none bundled)
for _n in ("хаалга хаагдах", "алхаа", "бороо", "салхи", "аянга", "зүрхний цохилт", "цаг", "утасны дуу", "морины төвөргөөн", "гал шатах", "дэлбэрэлт"):
    _add("sfx", POST, [(_n, "Программ өөрөө үүсгэсэн эффект")], {"sfx": _n})  # server/sfx.py, no recording involved
_add("sfx", SFX, ["шувуу", "сэлэм", "машин", "олон хүний шуугиан"])
# --- combos (reference only)
_add("combo", REF, ["гунигтай шивнэх", "ууртай хашхирах", "айсан шивнэх", "хөгжилтэй инээх", "тайван дулаан",
                    "нууцлаг удаан", "догдолсон хурдан", "эргэлзсэн зөөлөн"])
# --- narration presets (map to speed/pause only; prosody via voice choice)
_add("narration", EXP, [("аудио ном", "Хурд 0.95×, өгүүлбэр хооронд 300мс")], {"speed": 0.95})
_add("narration", EXP, [("мэдээ уншлага", "Хурд 1.05×")], {"speed": 1.05})
_add("narration", EXP, [("үлгэр", "Хурд 0.9×")], {"speed": 0.9})
_add("narration", EXP, [("сургалт", "Хурд 0.95×")], {"speed": 0.95})
_add("narration", EXP, [("зар сурталчилгаа", "Хурд 1.1×")], {"speed": 1.1})
_add("narration", REF, ["подкаст", "баримтат кино", "яруу найраг"])
# V2.4: styles people ask for. A real change of feeling needs a recording with that feeling; only tempo can be offered without one, and it says so
_add("emotion", REF, ["сэтгэл хөдөлгөм", "айдастай"])
_add("narration", EXP, [("мэргэжлийн", "Хэмнэлээр ойролцоо: хурд 1.0×, жигд"), ("киноны", "Хэмнэлээр ойролцоо: хурд 0.86×")])
_C["мэргэжлийн"] = (*_C["мэргэжлийн"][:3], {"speed": 1.0})
_C["киноны"] = (*_C["киноны"][:3], {"speed": 0.86})
# --- cinematic
_add("cinematic", EXP, [("hook", "Хурд 0.95× + 0.8с завсар")], {"speed": 0.95, "silence_ms": 800})
_add("cinematic", EXP, [("manhwa recap", "Хурд 1.1×")], {"speed": 1.1})
_add("cinematic", REF, ["түгшүүртэй өгүүлэмж", "эпик", "аймшгийн", "эмгэнэлт", "тулааны", "оргил үе",
                        "дурсамж", "төгсгөлийн үг", "нууц илчлэх", "сэжиг"])

CATALOG = {name: {"category": c, "description": d, "omnivoice": s, "mapping": m} for name, (c, d, s, m) in _C.items()}

# Mongolian VITS has a speed control and we can insert silence. It has no laugh, sigh or style control.
for _t in CATALOG.values():
    _m = _t["mapping"]
    _t["vits_mn"] = _t["omnivoice"] if _m and not {"token", "instruct", "emotion"} & set(_m) else UNSUP if _t["omnivoice"] == NATIVE else _t["omnivoice"] if _t["omnivoice"] in (REF, SFX) else UNSUP
    if _t["vits_mn"] == REF:
        _t["vits_mn"] = UNSUP  # a fixed speaker table cannot copy a reference

TAG_RE = re.compile(r"\[([^\[\]\n]{1,40})\]")


@dataclass
class Segment:
    text: str
    speed: float | None = None
    instruct: list[str] = field(default_factory=list)
    silence_before_ms: int = 0
    emotion: str = ""  # tag whose reference clip speaks this segment
    sfx: str = ""
    ends_paragraph: bool = True  # False: the next segment goes on in the same paragraph


@dataclass
class ParseResult:
    segments: list[Segment]
    warnings: list[str]
    used: list[str]


def parse_tagged(text: str, engine: str = "omnivoice", emotions: frozenset[str] | set[str] = frozenset(), recorded: bool = False) -> ParseResult:
    """emotions: tags this voice has its own reference recording for.
    Split tagged text into segments. Tags are NEVER left in the spoken text:
    native tokens are passed through in engine syntax, everything else is
    mapped to parameters or stripped with a warning."""
    segments: list[Segment] = [Segment("")]
    warnings: list[str] = []
    used: list[str] = []
    pos = 0
    for m in TAG_RE.finditer(text):
        segments[-1].text += text[pos:m.start()]
        pos = m.end()
        raw = m.group(1).strip()
        # pass through tokens already written in engine syntax
        if engine == "omnivoice" and re.fullmatch(r"laughter|sigh|(question|surprise|confirmation)-\w+|dissatisfaction-hnn", raw):
            segments[-1].text += f"[{raw}]"
            used.append(raw)
            continue
        entry = CATALOG.get(raw.lower())
        if entry is None:
            warnings.append(f"Үл мэдэгдэх tag хасагдлаа: [{raw}]")
            continue
        status, mp = entry[engine], entry["mapping"]
        if raw.lower() in emotions:
            used.append(raw)
            segments.append(Segment("", speed=segments[-1].speed, instruct=list(segments[-1].instruct), emotion=raw.lower()))
            continue
        if recorded and "instruct" in mp:  # measured: a voice made from a recording does not follow it
            warnings.append(f"[{raw}] — жишээ бичлэгтэй хоолойд нөлөөлдөггүй тул хасагдлаа. Энэ аясаар ярьсан бичлэг нэмбэл ажиллана.")
            continue
        if status in (UNSUP, SFX, REF):
            warnings.append(f"[{raw}] — {STATUS_MN[status]}; энэ engine дээр хасагдлаа.")
            continue
        used.append(raw)
        if "token" in mp:
            segments[-1].text += mp["token"]
        if "sfx" in mp:
            last = segments[-1]
            segments += [Segment("", sfx=mp["sfx"]), Segment("", speed=last.speed, instruct=list(last.instruct), emotion=last.emotion)]
        if "emotion" in mp:
            segments.append(Segment("", speed=segments[-1].speed, instruct=list(segments[-1].instruct), emotion=mp["emotion"]))
        if "silence_ms" in mp or "speed" in mp or "instruct" in mp:
            seg = Segment("", speed=mp.get("speed", segments[-1].speed),
                          instruct=list(segments[-1].instruct), silence_before_ms=mp.get("silence_ms", 0), emotion=segments[-1].emotion)
            if "instruct" in mp and mp["instruct"] not in seg.instruct:
                seg.instruct.append(mp["instruct"])
            segments.append(seg)
    segments[-1].text += text[pos:]
    gap = re.compile(r"\n[^\S\n]*\n\s*")
    for s, nxt in zip(segments, segments[1:]):
        s.ends_paragraph = bool(re.search(gap.pattern + r"$", s.text) or gap.match(nxt.text.lstrip(" \t\r")))
    for s in segments:  # an empty line is a paragraph break and must reach the chunker
        s.text = "\n\n".join(re.sub(r"\s+", " ", p).strip() for p in gap.split(s.text) if p.strip())
    segments = [s for s in segments if s.text or s.silence_before_ms or s.sfx]
    return ParseResult(segments, warnings, used)


def capability_matrix(engine: str = "omnivoice") -> dict[str, int]:
    out: dict[str, int] = {}
    for e in CATALOG.values():
        out[e[engine]] = out.get(e[engine], 0) + 1
    return out
