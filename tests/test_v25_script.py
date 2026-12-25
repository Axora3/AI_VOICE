"""Film scripts: everything in the file is found again, nothing is read aloud that is not dialogue."""
import json
from pathlib import Path

import pytest

from server.cinema_script import UNKNOWN, ms, name_key, parse, read_tags, stamp

EV = Path(__file__).resolve().parents[1] / "eval" / "v25"
S = """[00:12.4 - 00:16.0] МИЛА (хөөрсөн)
Өвөө, нааш ир дээ!
Завины сэлүүр хоёулаа алга болчихож!

[00:17.2 - 00:18.6] САРА (зөөлөн)
Санаа зоволтгүй ээ.

[01:01.2 - 01:05.4] МАКС (дотоод бодол, баярласан)
Энэ гүүр хэр удаан тэсэх бол!

[01:10.0 - 01:11.0] НОРА (хүйтэн, тушаасан)
Дэнлүүг унтраа.

[01:20.2 - 01:22.6] НОРА (?) (шахсан)
Зураг энд байсан.
Хэн авсан юм бол?
"""


@pytest.mark.parametrize("t, v", [("00:25.8", 25800), ("01:02:03.25", 3723250), ("1:02:03,250", 3723250), ("75:10.0", 4510000), ("00:75.0", None), ("01:61:00", None), ("-00:01.0", -1000), ("үг", None)])
def test_times_are_exact_whole_milliseconds(t, v):
    assert ms(t) == v
    if v and v > 0:
        assert ms(stamp(v)) == v


@pytest.mark.parametrize("wrap", [lambda s: s, lambda s: "\ufeff" + s, lambda s: s.replace("\n", "\r\n"), lambda s: s.replace(" - ", " – "), lambda s: s.replace("[", "[00:").replace("- 0", "- 00:0")])
def test_the_format_of_the_task(wrap):
    r = parse(wrap(S))
    x = r["lines"]
    assert [(a["start"], a["end"], a["name"]) for a in x] == [(12400, 16000, "МИЛА"), (17200, 18600, "САРА"), (61200, 65400, "МАКС"), (70000, 71000, "НОРА"), (80200, 82600, "НОРА")] and not r["left"]
    assert x[0]["text"] == "Өвөө, нааш ир дээ!\nЗавины сэлүүр хоёулаа алга болчихож!" and x[0]["tags"]["emotions"] == ["Хөөрсөн"]
    assert x[2]["tags"]["monologue"] and x[2]["tags"]["emotions"] == ["Баярласан"] and x[3]["tags"]["emotions"] == ["Хүйтэн", "Тушаасан"]
    assert x[4]["uncertain"] and x[4]["tags"]["emotions"] == ["Амьсгаадсан"] and not x[3]["uncertain"]
    assert not any(c in a["text"] for a in x for c in "[]()0123456789")


def test_the_synthetic_film_of_102_lines_and_12_characters():
    r = parse((EV / "synthetic_film.txt").read_text(encoding="utf-8"))
    assert len(r["lines"]) == 102 and len({x["name"] for x in r["lines"]}) == 12 and r["duplicates"] == 0 and r["episode"] == "PART 00" and r["scenes"] == ["СЦЕН 1. Гал тогоо"] and not r["left"]
    assert all(x["text"] and x["end"] > x["start"] for x in r["lines"]) and any(x["tags"]["singing"] for x in r["lines"]) and any(x["tags"]["offscreen"] for x in r["lines"])


def test_the_same_lines_by_time_and_by_character_are_not_spoken_twice():
    r = parse((EV / "synthetic_film_both.txt").read_text(encoding="utf-8"))
    assert len(r["lines"]) == 204 and r["duplicates"] == 102 and len({x["name"] for x in r["lines"]}) == 12
    a = parse((EV / "synthetic_film.txt").read_text(encoding="utf-8"))["lines"]
    kept = [x for x in r["lines"] if x["dup"] is None]
    assert [(x["start"], x["name"], x["text"]) for x in kept] == [(x["start"], x["name"], x["text"]) for x in a]


def test_the_same_words_at_another_time_belong_to_the_film():
    r = parse("[00:01.0 - 00:02.0] МАКС\nЗогс!\n\n[00:03.0 - 00:04.0] МАКС\nЗогс!\n\n[00:03.0 - 00:04.0] САРА\nЗогс!")
    assert r["duplicates"] == 0 and len(r["lines"]) == 3


def test_subtitles_with_and_without_speakers():
    r = parse("1\n00:00:01,000 --> 00:00:02,500\nМИЛА: Сайн уу?\n\n2\n00:00:03,000 --> 00:00:04,000\n<i>Хэн бэ?</i>\nБи байна.\n")
    assert [(x["start"], x["end"], x["name"], x["text"]) for x in r["lines"]] == [(1000, 2500, "МИЛА", "Сайн уу?"), (3000, 4000, UNKNOWN, "Хэн бэ?\nБи байна.")] and not r["left"] and r["lines"][1]["uncertain"]
    r = parse("WEBVTT\n\nNOTE орчуулгын тайлбар\n\nint1\n00:01.000 --> 00:02.000 align:start\n<v Мила>Тийм ээ &amp; үгүй.</v>\n")
    assert [(x["name"], x["text"], x["shown_name"]) for x in r["lines"]] == [("МИЛА", "Тийм ээ & үгүй.", "Мила")] and any("тайлбар" in x["text"] for x in r["left"])
    two = parse("1\n00:00:01,000 --> 00:00:02,000\nА.\n2\n00:00:03,000 --> 00:00:04,000\nБ.\n")["lines"]  # no empty row between
    assert [x["text"] for x in two] == ["А.", "Б."]


def test_json_and_plain_dialogue_without_times():
    r = parse(json.dumps({"dialogues": [{"start": 1.5, "end": "00:03.0", "character": "Мила", "text": "Сайн уу", "emotion": "хөөрсөн"}, {"start_ms": 4000, "end_ms": 5000, "speaker": "Макс", "text": "За"}]}, ensure_ascii=False))
    assert [(x["start"], x["end"], x["name"]) for x in r["lines"]] == [(1500, 3000, "МИЛА"), (4000, 5000, "МАКС")] and r["lines"][0]["tags"]["emotions"] == ["Хөөрсөн"]
    r = parse("МИЛА: Сайн уу?\nМАКС (шивнэсэн): Чимээгүй.\n\nСАРА\nОрж ир.\n")
    assert [(x["name"], x["text"], x["start"]) for x in r["lines"]] == [("МИЛА", "Сайн уу?", None), ("МАКС", "Чимээгүй.", None), ("САРА", "Орж ир.", None)] and r["lines"][1]["tags"]["whisper"]


def test_nothing_disappears_without_a_word():
    r = parse("Энэ бол танилцуулга мөр бөгөөд яриа биш юм.\n\n[00:75.0 - 01:20.0] МАКС\nЦаг нь буруу.\n\n[00:05.0] САРА\nТөгсгөл алга.\n\n[00:09.0 - 00:08.0] САРА\nУрвуу.\n\n[00:10.0 - 00:11.0]\nЭзэнгүй.\n\n[00:12.0 - 00:13.0] МИЛА (жавхаатай)\n(инээв) Ямар гоё!\n\n[00:14.0 - 00:15.0] МИЛА\n(санаа алдав)\n")
    x = r["lines"]
    assert len(x) == 6 and any("танилцуулга" in a["text"] for a in r["left"]) and x[0]["start"] is None and x[0]["text"] == "Цаг нь буруу." and x[1]["end"] is None and x[2]["end"] < x[2]["start"]
    assert x[3]["name"] == UNKNOWN and x[3]["uncertain"] and x[4]["tags"]["other"] == ["жавхаатай"] and x[4]["text"] == "Ямар гоё!" and x[4]["cues"] == ["инээв"]
    assert x[5]["text"] == "" and x[5]["tags"]["nonverbal"] and x[5]["cues"] == ["санаа алдав"]


@pytest.mark.parametrize("t, e", [("маш ууртай", ("Ууртай", .9)), ("айсан 70%", ("Айсан", .7)), ("шийдэмгий", ("Шийдэмгий", None)), ("дуулна, гомдсон".split(", ")[1], ("Гомдсон", None)), ("санаа зовсон", ("Санаа зовсон", None)), ("тайвшруулсан", ("Тайвшруулсан", None)), ("гайхсан", ("Гайхсан", None)), ("айлгасан", (None, None)), ("амьсгаадсан", ("Амьсгаадсан", None)), ("бага зэрэг гунигтай", ("Гунигтай", .3))])
def test_emotion_and_strength(t, e):
    r = read_tags([t])
    assert ((r["emotions"] or [None])[0], r["strength"]) == e and (r["emotions"] or r["other"])


def test_an_hour_and_more_and_empty():
    n = 1500
    src = "\n\n".join(f"[{i * 4 // 3600:02}:{i * 4 // 60 % 60:02}:{i * 4 % 60:02}.0 - {i * 4 // 3600:02}:{i * 4 // 60 % 60:02}:{i * 4 % 60 + 2:02}.5] ДҮР {'АБВ'[i % 3]}\nМөр {i}." for i in range(n))
    r = parse(src)
    assert len(r["lines"]) == n and r["lines"][-1]["start"] == (n - 1) * 4000 and r["lines"][-1]["end"] - r["lines"][-1]["start"] == 2500 and name_key("  Дүр  а: ") == r["lines"][0]["name"]
    for bad in ("", "\ufeff \n", "зүгээр бичвэр байна."):
        with pytest.raises(ValueError):
            parse(bad)


def test_a_sound_on_its_own_row_is_not_read_and_not_lost():
    x = parse("[00:01.0 - 00:04.0] МАКС (уйлсан)\n[Уйлна]\nБи буцаж ирнэ ээ!\n\n[00:05.0 - 00:08.0] МАКС (дуулна, гунигтай)\nГолын цаана гэрэл асна...")["lines"]
    assert x[0]["text"] == "Би буцаж ирнэ ээ!" and x[0]["cues"] == ["Уйлна"] and x[0]["raw"].startswith("[Уйлна]") and x[1]["tags"]["singing"] and x[1]["tags"]["emotions"] == ["Гунигтай"]
