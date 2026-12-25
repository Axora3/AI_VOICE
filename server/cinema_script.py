"""Film scripts in, dialogue lines out. Pure functions: nothing is stored and nothing is generated here.

Every piece of the file ends up somewhere the user can see it: a line, a duplicate of a line, a scene or episode mark, or `left` with its row number and the reason.
Times are integer milliseconds from the first character on, so nothing can drift later. Formats: docs/V25_SCRIPT_FORMAT.md"""
from __future__ import annotations

import html
import json
import re
import unicodedata

UNKNOWN = "ТОДОРХОЙГҮЙ"
_T = r"(?:\d{1,3}:)?\d{1,3}:\d{1,2}(?:[.,]\d{1,3})?"
HEAD = re.compile(rf"^\s*[\[(]?\s*(?P<a>-?{_T})\s*(?:(?:-->|->|→|[-–—~])\s*(?P<b>-?{_T})?)?\s*[\])]?\s*(?P<rest>.*)$")
BRACKETED = re.compile(rf"^\s*\[\s*(?P<body>[^\]]*\d[^\]]*)\]\s*(?P<rest>.*)$")
PAREN = re.compile(r"\(([^()]*)\)")
SCENE = re.compile(r"^\s*[#=*\-–— ]*\s*((?:сцен|дүр зураг|үзэгдэл|scene|int\.|ext\.)[\s.:№#-]*.*?)\s*[=*#\-–— ]*$", re.I)
EPISODE = re.compile(r"^\s*[#=*\-–— ]*\s*((?:part|анги|хэсэг|episode|ep)[\s.:№#-]*\d+.*?|\d+\s*(?:-р|дугаар|дүгээр)\s*(?:анги|хэсэг).*?)\s*[=*#\-–— ]*$", re.I)
RULE = re.compile(r"^\s*(?:[=*_#~\-–—]\s*){3,}$")
DECOR = re.compile(r"^\s*(?:[=*#~]{2,}|#+)\s*(.+?)\s*(?:[=*#~]{2,})?\s*$")

# what a word in brackets means. A key is the beginning of a word, so every ending is covered.
FLAGS = {"monologue": ("дотоод бодол", "дотоод дуу", "бодож", "бодол", "сэтгэл дотроо", "inner", "thought", "v.o"), "offscreen": ("дэлгэцийн гадн", "дэлгэцийн ард", "гаднаас", "кадрын гадн", "off-screen", "off screen", "offscreen", "o.s"),
         "singing": ("дуулж", "дуулах", "дуулсан", "дуулна", "дуулав", "дуулан", "singing", "sings"), "whisper": ("шивнэ", "шивэр", "whisper")}
EMOTIONS = {  # script word -> the studio's name for it; the first letters are enough
    "энгийн": "Энгийн", "ердийн": "Энгийн", "хэвийн": "Энгийн", "зөөлөн": "Зөөлөн", "зөөлхөн": "Зөөлөн", "тайван": "Тайван", "тайвшр": "Тайвшруулсан", "найрсаг": "Найрсаг", "нөхөрсөг": "Найрсаг", "халамж": "Халамжилсан", "гомд": "Гомдсон", "шийдэмгий": "Шийдэмгий", "зоригтой": "Шийдэмгий", "басамж": "Басамжилсан", "бухимд": "Бухимдсан", "бахарх": "Бахархсан", "хөгжилтэй": "Хөгжилтэй", "санаа зов": "Санаа зовсон", "цөхөр": "Цөхөрсөн", "залх": "Залхсан", "ичс": "Ичсэн", "ичиж": "Ичсэн", "жүжигл": "Жүжиглэсэн", "баяр": "Баярласан", "жаргал": "Баярласан", "инээмсэгл": "Баярласан", "хөөр": "Хөөрсөн", "догдол": "Хөөрсөн", "сэтгэл хөдөл": "Хөөрсөн",
    "ай": "Айсан", "айж": "Айсан", "сандар": "Айсан", "түгш": "Айсан", "уур": "Ууртай", "хилэн": "Ууртай", "хашгир": "Хашгирсан", "хашхир": "Хашгирсан", "орил": "Хашгирсан", "хүйтэн": "Хүйтэн", "гуниг": "Гунигтай", "уйтгар": "Гунигтай", "гутар": "Гунигтай", "уйл": "Уйлсан", "нулимс": "Уйлсан",
    "мэгш": "Мэгшсэн", "гуй": "Гуйсан", "аргад": "Гуйсан", "сүрдүүл": "Сүрдүүлсэн", "заналхий": "Сүрдүүлсэн", "тушаа": "Тушаасан", "шоол": "Шоолсон", "доогл": "Шоолсон", "ёжил": "Ёжилсон", "ёжтой": "Ёжилсон", "цочи": "Цочсон", "цочс": "Цочсон", "гайх": "Гайхсан", "шахс": "Амьсгаадсан", "амьсгаад": "Амьсгаадсан",
    "хүндэт": "Хүндэтгэсэн", "ёсорх": "Хүндэтгэсэн", "сүрлэг": "Сүрлэг", "сүртэй": "Сүрлэг", "энхрий": "Энхрийлсэн", "хайр": "Энхрийлсэн", "эелдэг": "Зөөлөн", "дулаан": "Энхрийлсэн", "ууртай": "Ууртай",
    "happy": "Баярласан", "excited": "Хөөрсөн", "sad": "Гунигтай", "angry": "Ууртай", "calm": "Тайван", "soft": "Зөөлөн", "shout": "Хашгирсан", "scared": "Айсан", "cold": "Хүйтэн", "crying": "Уйлсан", "neutral": "Энгийн"}
STRENGTH = (("маш", 0.9), ("их", 0.8), ("хүчтэй", 0.8), ("бага зэрэг", 0.3), ("бага", 0.3), ("үл ялиг", 0.2), ("арай", 0.4))
SOUNDS = ("инээ", "санаа алд", "амьсгаа", "мэгш", "уйл", "ханиа", "хашгир", "орил", "шүүрс", "ёол", "хөхр", "найта", "чимээгүй", "шивэр авир", "sigh", "laugh", "cough", "gasp", "scream")


def clean(t: str) -> str:
    return unicodedata.normalize("NFC", t.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "").replace("\u200b", "").replace("\u00a0", " "))


def ms(t: str) -> int | None:
    """"01:02.5", "1:02:03,250" -> milliseconds, exactly. None when it is not a time (75 seconds in a minute, say)."""
    m = re.fullmatch(r"(-)?(?:(\d{1,3}):)?(\d{1,3}):(\d{1,2})(?:[.,](\d{1,3}))?", t.strip())
    if not m:
        return None
    neg, h, mi, s, f = m.groups()
    if int(s) > 59 or h and int(mi) > 59:
        return None
    v = (int(h or 0) * 3600 + int(mi) * 60 + int(s)) * 1000 + int((f or "0").ljust(3, "0"))
    return -v if neg else v


def stamp(v: int | None, sep: str = ".") -> str:
    v = max(0, int(v or 0))
    return f"{v // 3600000:02}:{v // 60000 % 60:02}:{v // 1000 % 60:02}{sep}{v % 1000:03}"


def name_key(n: str) -> str:
    """The same person however the name is written: case, spaces, dots, a trailing colon."""
    return re.sub(r"[\s._-]+", " ", unicodedata.normalize("NFC", n)).strip(" :.-").upper()


def text_key(t: str) -> str:
    return re.sub(r"[^\w]+", " ", t.lower()).strip()


def read_tags(tags: list[str]) -> dict:
    """Words in brackets -> emotions, strength, the way it is heard. A word nobody knows is kept as `other` and shown, never read aloud."""
    out = {"emotions": [], "strength": None, "monologue": False, "offscreen": False, "singing": False, "whisper": False, "uncertain": False, "other": [], "raw": [t.strip() for t in tags if t.strip()]}
    for t in (x.strip().lower() for g in tags for x in re.split(r"[,;/]| ба | болон ", g)):
        if not t:
            continue
        if t in "???" or t in ("тодорхойгүй", "unknown"):
            out["uncertain"] = True
            continue
        if m := re.search(r"(\d{1,3})\s*%", t):
            out["strength"], t = min(100, int(m[1])) / 100, t.replace(m[0], "").strip()
        for w, v in STRENGTH:
            if t.startswith(w + " "):
                out["strength"], t = v, t[len(w) + 1:].strip()
                break
        hit = [f for f, ks in FLAGS.items() if any(t.startswith(k) or k in t and " " in k for k in ks)]
        for f in hit:
            out[f] = True
        e = next((v for k, v in sorted(EMOTIONS.items(), key=lambda x: -len(x[0])) if t.startswith(k) and (len(k) > 2 or re.fullmatch(k + r"(?:ж|сан|н|х)?\w{0,3}", t))), None)
        if e and e not in out["emotions"]:
            out["emotions"].append(e)
        elif not e and not hit and t:
            out["other"].append(t)
    return out


def split_name(rest: str) -> tuple[str, list[str], str]:
    """"НОРА (?) (шахсан): Үг" -> name, bracket contents, words that stand on the same row."""
    tags, said = [], ""
    rest = rest.strip()
    m = re.match(r"^([^:()]{1,60}?)\s*((?:\([^()]*\)\s*)*):\s*(.*)$", rest)
    if m and not re.search(r"[.!?…]", m[1]):
        rest, said = f"{m[1]} {m[2]}", m[3]
    while m := re.search(r"\(([^()]*)\)\s*$", rest):
        tags.insert(0, m[1])
        rest = rest[:m.start()].rstrip()
    # brackets in the middle: "МАКС (баярласан) Сайн уу" on one row
    if m := re.match(r"^([^()]{1,60}?)\s*((?:\([^()]*\)\s*)+)(\S.*)$", rest):
        tags, said, rest = PAREN.findall(m[2]) + tags, f"{m[3]} {said}".strip(), m[1]
    return rest.strip(" :-–—\t"), tags, said.strip()


def is_name(t: str) -> bool:
    """A row that is only a name: short, capitals, no sentence mark."""
    t = PAREN.sub("", t).strip(" :*#=")
    w = re.findall(r"\w+", t)
    return bool(w) and len(w) <= 4 and len(t) <= 40 and t == t.upper() and any(c.isalpha() for c in t) and not re.search(r"[.!?…,«»\"]", t)


def spoken(text: str) -> tuple[str, list[str]]:
    """Dialogue without stage directions, and the directions. "(инээв) Ямар гоё!" -> "Ямар гоё!", ["инээв"]."""
    cues = [x.strip() for x in re.findall(r"\(([^()]*)\)|\*([^*]+)\*|\[([^\[\]]*)\]", text) for x in x if x.strip()]
    t = re.sub(r"\([^()]*\)|\*[^*]+\*|\[[^\[\]]*\]", " ", text)
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", t)).strip(), cues


def line(start, end, name, tags, text, row, scene="", episode="", sure=True, **more) -> dict:
    f = read_tags(tags)
    said, cues = spoken(text)
    if not said and cues:
        f["nonverbal"] = True
    else:
        f["nonverbal"] = bool(said) and len(re.findall(r"\w+", said)) <= 2 and any(said.lower().startswith(s) for s in ("ха ха", "хэ хэ", "хм", "аах", "өө өө"))
    return {"start": start, "end": end, "name": name_key(name) or UNKNOWN, "shown_name": name.strip() or UNKNOWN, "uncertain": f.pop("uncertain") or not name.strip(), "text": said, "raw": text.strip(), "cues": cues, "tags": f, "row": row, "scene": scene, "episode": episode, "auto_time": False} | more


def parse_text(src: str) -> dict:
    """The studio's own format, SRT, VTT and "МИЛА: Сайн уу" without times, told apart row by row."""
    rows, out, left, scenes, episode = clean(src).split("\n"), [], [], [], ""
    cur, scene, person, after_blank, titles = None, "", "", False, []
    vtt = rows[0].strip().startswith("WEBVTT") if rows else False
    body: list[str] = []

    def close():
        nonlocal cur, body
        if cur:
            text = "\n".join(body).strip()
            if cur["style"] == "sub":  # subtitles: the speaker, if any, stands in front of the words
                text = html.unescape(re.sub(r"</?[^v>][^>]*>|</v>", "", text))
                if m := re.match(r"^<v(?:\.\S+)?\s+([^>]+)>\s*(.*)$", text, re.S):
                    cur["name"], text = m[1], m[2]
                elif m := re.match(r"^\s*[-–—]?\s*([^\n:]{1,40}?)\s*:\s*(\S.*)$", text, re.S):
                    if is_name(m[1]) or m[1][:1].isupper() and len(m[1].split()) <= 3 and not re.search(r"\d$", m[1]):
                        n, tg, _ = split_name(m[1])
                        cur["name"], text = n, m[2]
                        cur["tags"] += tg
            out.append(line(cur["a"], cur["b"], cur["name"], cur["tags"], text, cur["row"], scene=cur["scene"], episode=episode))
        cur, body = None, []

    i = 0
    while i < len(rows):
        r, n = rows[i], i + 1
        i += 1
        s = r.strip()
        if not s:
            after_blank = True
            if cur and body:
                close()
            continue
        if vtt and (s.startswith("WEBVTT") or re.match(r"(NOTE|STYLE|REGION)\b", s)):
            close()
            while i < len(rows) and rows[i].strip():  # its whole block; a note is kept for the user
                s += " " + rows[i].strip()
                i += 1
            if s.startswith("NOTE"):
                left.append({"row": n, "text": s[:300], "why": "VTT тайлбар"})
            continue
        b = BRACKETED.match(r)
        m = HEAD.match(f"[{b['body']}] {b['rest']}") if b else HEAD.match(r) if re.match(rf"^\s*-?{_T}\s*(?:-->|->|→|[-–—~])", r) else None
        if b and not m and re.search(r"\d", b["body"]) and re.search(r"[:.\-–—]", b["body"]) and not re.search(r"[а-яөүё]{3}", b["body"].lower()):
            close()  # looks like a time and is none: the line stays, with its fault
            nm, tg, said = split_name(b["rest"])
            cur, body = {"a": None, "b": None, "name": nm or person, "tags": tg, "row": n, "scene": scene, "style": "own"}, [said] if said else []
            left.append({"row": n, "text": s[:300], "why": "Цагийг уншиж чадсангүй. Мөр хадгалагдсан, цагийг нь засна уу"})
            continue
        if m:
            prev = body[-1].strip() if cur and body else ""
            if cur and cur["style"] == "sub" and prev.isdigit():
                body.pop()   # the number of the next subtitle
            close()
            if left and left[-1].get("number") and left[-1]["row"] == n - 1:
                left.pop()
            a, z = ms(m["a"]), ms(m["b"]) if m["b"] else None
            sub = "-->" in r
            nm, tg, said = ("", [], "") if sub else split_name(m["rest"])
            cur, body, after_blank = {"a": a, "b": z, "name": nm or ("" if sub else person), "tags": tg, "row": n, "scene": scene, "style": "sub" if sub else "own"}, [said] if said else [], False
            if a is None or m["b"] and z is None:
                left.append({"row": n, "text": s[:300], "why": "Цаг буруу байна (секунд, минут 59-өөс их). Мөр хадгалагдсан"})
            continue
        if cur and not after_blank:
            if cur["a"] is None and cur["b"] is None and body:  # a script without times: every "МАКС: ..." row is the next person
                nm, tg, said = split_name(s)
                if said and is_name(nm) and ":" in s:
                    close()
                    cur, body = {"a": None, "b": None, "name": nm, "tags": tg, "row": n, "scene": scene, "style": "own"}, [said]
                    continue
            body.append(s)
            continue
        if cur and not body and not RULE.match(r):  # the words began after an empty row
            body.append(s)
            after_blank = False
            continue
        close()
        after_blank = False
        if RULE.match(r):
            continue
        if e := EPISODE.match(r):
            episode = e[1].strip()
            continue
        if e := SCENE.match(r):
            scene = e[1].strip()
            scenes.append(scene)
            continue
        if s.isdigit():
            left.append({"row": n, "text": s, "why": "Дугаар", "number": True})
            continue
        d = DECOR.match(r)
        t = d[1] if d else s
        if is_name(t) and (d or i < len(rows)):
            nm, tg, _ = split_name(t.strip(" *#="))
            nxt = next((x.strip() for x in rows[i:i + 3] if x.strip()), "")
            if BRACKETED.match(nxt) or HEAD.match(nxt) and re.match(rf"^\s*\[?-?{_T}", nxt):
                person = nm    # a list by character: the times below belong to this person until the next heading
                titles.append({"row": n, "text": s})
                continue
            if nxt and not d and not is_name(nxt):  # screenplay style: name on one row, words below, no time
                cur, body = {"a": None, "b": None, "name": nm, "tags": tg, "row": n, "scene": scene, "style": "own"}, []
                continue
        if d:
            titles.append({"row": n, "text": s})
            person = ""
            continue
        nm, tg, said = split_name(s)
        if said and nm and (is_name(nm) or nm[:1].isupper() and len(nm.split()) <= 3):
            cur, body = {"a": None, "b": None, "name": nm, "tags": tg, "row": n, "scene": scene, "style": "own"}, [said]
            continue
        left.append({"row": n, "text": s[:300], "why": "Аль ч яриад хамаарахгүй мөр. Уншихгүй"})
    close()
    return {"lines": out, "left": [{k: v for k, v in x.items() if k != "number"} for x in left if not x.get("number")], "scenes": list(dict.fromkeys(scenes)), "titles": titles, "episode": episode}


def parse_json(src: str) -> dict:
    d = json.loads(clean(src))
    items = d if isinstance(d, list) else next((d[k] for k in ("dialogues", "lines", "segments", "cues", "items") if isinstance(d.get(k), list)), None)
    if items is None:
        raise ValueError("JSON дотор dialogues, lines, segments, cues эсвэл items гэсэн жагсаалт алга")
    out, left = [], []

    def t(x, *names):
        for n in names:
            v = x.get(n)
            if v is None:
                continue
            if isinstance(v, str):
                return ms(v) if ":" in v else round(float(v) * 1000)
            return int(v) if n.endswith("_ms") else round(float(v) * 1000)
        return None
    for i, x in enumerate(items, 1):
        if not isinstance(x, dict):
            left.append({"row": i, "text": str(x)[:300], "why": "Объект биш"})
            continue
        text = str(x.get("text") or x.get("dialogue") or x.get("line") or "")
        tags = x.get("tags") if isinstance(x.get("tags"), list) else []
        tags = [str(v) for v in [*tags, x.get("emotion") or "", *("дотоод бодол" for _ in [0] if x.get("monologue")), *("дуулж" for _ in [0] if x.get("singing")), *("дэлгэцийн гаднаас" for _ in [0] if x.get("offscreen"))] if v]
        try:
            a, z = t(x, "start_ms", "start"), t(x, "end_ms", "end")
        except (ValueError, TypeError):
            a = z = None
        out.append(line(a, z, str(x.get("character") or x.get("speaker") or x.get("name") or ""), tags, text, i, scene=str(x.get("scene") or ""), episode=str(x.get("episode") or "")))
    return {"lines": out, "left": left, "scenes": list(dict.fromkeys(x["scene"] for x in out if x["scene"])), "titles": [], "episode": str(d.get("episode") or "") if isinstance(d, dict) else ""}


def duplicates(lines: list[dict]) -> int:
    """The same person, words and time twice is one line written twice (a list by time and a list by character in one file). The same words at another time are the film's own and stay."""
    seen: dict = {}
    n = 0
    for i, x in enumerate(lines):
        x["dup"] = None
        if x["start"] is None:
            continue
        k = (x["start"], x["end"], text_key(x["raw"]))
        j = seen.get(k)
        if j is not None and (lines[j]["name"] == x["name"] or UNKNOWN in (lines[j]["name"], x["name"])):
            x["dup"] = j
            n += 1
            if lines[j]["name"] == UNKNOWN and x["name"] != UNKNOWN:  # the copy knows who speaks
                lines[j]["name"], lines[j]["shown_name"], lines[j]["uncertain"] = x["name"], x["shown_name"], x["uncertain"]
        elif j is None:
            seen[k] = i
    return n


def parse(src: str, kind: str = "") -> dict:
    s = clean(src).strip()
    if not s:
        raise ValueError("Скрипт хоосон байна")
    r = parse_json(s) if kind == "json" or not kind and s[:1] in "[{" and re.match(r'^[\[{]\s*[\[{"\]]', s) else parse_text(src)
    r["duplicates"] = duplicates(r["lines"])
    if not r["lines"]:
        raise ValueError("Яриа олдсонгүй. Жишээ: [00:25.8 - 00:29.0] МИЛА (хөөрсөн) гээд дараагийн мөрөнд ярианы үг")
    return r
