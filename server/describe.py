"""Free-text voice description -> the attributes OmniVoice really understands (gender, age, pitch, whisper).
Words with no matching control are returned as `ignored`, so nobody believes that "confident" or "from the Gobi" was applied."""
from __future__ import annotations

import re

# order matters: the first match of each group wins, longer phrases first
RULES = [
    ("gender", "female", r"эмэгтэй|бүсгүй|охин|эмээ|ээж|хатан|авгай|female|woman|girl"),
    ("gender", "male", r"эрэгтэй|залуу эр|хүү\b|өвөө|өвгөн|аав|эр хүн|\bmale\b|\bman\b|\bboy\b"),
    ("age", "child", r"хүүхэд|бага насны|жаахан охин|жаахан хүү|child|kid"),
    ("age", "teenager", r"өсвөр|teen"),
    ("age", "elderly", r"хөгшин|өвгөн|өвөө|эмээ|ахмад|настай|буурал|elderly|\bold\b"),
    ("age", "middle-aged", r"дунд нас|нас бие гүйцсэн|middle"),
    ("age", "young adult", r"залуу|идэр|young"),
    ("pitch", "very low pitch", r"маш (?:гүн|бүдүүн|нам)|very (?:low|deep)"),
    ("pitch", "very high pitch", r"маш (?:өндөр|нарийн|чимэг)|very high"),
    ("pitch", "low pitch", r"гүн|бүдүүн|нам хоолой|цээжний|deep|low"),
    ("pitch", "high pitch", r"өндөр|нарийн|чимээтэй нарийн|high"),
    ("style", "whisper", r"шивн|whisper"),
]
MN = {"female": "эмэгтэй", "male": "эрэгтэй", "child": "хүүхэд", "teenager": "өсвөр нас", "elderly": "ахмад", "middle-aged": "дунд нас", "young adult": "залуу", "very low pitch": "маш гүн",
      "very high pitch": "маш өндөр", "low pitch": "гүн", "high pitch": "өндөр", "whisper": "шивнээ"}
# understood, but OmniVoice has no control for it
CANNOT = (r"итгэлтэй|тайван|уур\w*|гуниг\w*|баяр\w*|хөгжилтэй|зөөлөн|хатуу|дулаан|хүйтэн|сэрүүн|нууцлаг|эрч|тогтуун|намуухан|зэвүүн|айдас|аймшиг\w*|догдол\w*|сэтгэл|романтик|албан|найрсаг|чимээгүй|сөөнгө|архайсан|хамрын|"
          r"аялга\w*|говийн|буриад\w*|ойрд\w*|халх\w*|дархад\w*|захчин|казах\w*|хурдан|удаан|хэмнэл\w*|confident|calm|angry|sad|happy|soft|warm|mysterious|energetic|accent|raspy|fast|slow")
FILLER = r"\b(?:хоолой\w*|дуу\w*|ярь\w*|яриа\w*|хүн\w*|бай\w*|ба|болон|бөгөөд|нэг|шиг|маягийн|маш|их|бага|зэрэг|насны|нас|эр|а|the|voice|with|and|of)\b"


def understand(text: str) -> dict:
    t, found, used = text.lower(), {}, []
    for group, value, rx in RULES:
        m = re.search(rx, t)
        if m and group not in found:
            found[group] = value
            used.append(m.span())
    rest = "".join(" " if any(a <= i < b for a, b in used) else ch for i, ch in enumerate(t))
    for _, _, rx in RULES:
        rest = re.sub(rx + r"\w*", " ", rest)
    ignored = [w for w in re.findall(r"[а-яёөүa-z]{3,}", re.sub(FILLER, " ", rest))]
    ignored = list(dict.fromkeys(ignored))
    cannot = [w for w in ignored if re.fullmatch(CANNOT, w)]
    found.setdefault("gender", "male")
    order = [found[g] for g in ("gender", "age", "pitch", "style") if g in found]
    return {"instruct": ", ".join(order), "understood": [MN[x] for x in order], "ignored": ignored, "unsupported": cannot, "unknown": [w for w in ignored if w not in cannot], "guessed_gender": not re.search(RULES[0][2] + "|" + RULES[1][2], t)}
