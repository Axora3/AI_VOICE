"""Pure-logic tests for subtitles, dubbing fit and training split (no model, no server)."""
import pytest

from server.routes_dub import MAX_TEMPO, fit, parse_srt
from server.routes_subs import build_cues, to_srt, ts
from server.routes_train import judge, sentences, split_of


def w(t, s, e):
    return {"w": t, "s": s, "e": e}


def test_cues_break_on_sentence_pause_and_length():
    c = build_cues([w("Сайн", 0, .3), w("уу.", .3, .6), w("Би", .7, .9), w("ирлээ", 2.0, 2.5)])
    assert [x["text"] for x in c] == ["Сайн уу.", "Би", "ирлээ"]
    long = build_cues([w("үгүүд", i * .3, i * .3 + .25) for i in range(40)], max_chars=30)
    assert all(len(x["text"]) <= 30 for x in long)
    assert all(a["end"] <= b["start"] for a, b in zip(long, long[1:]))


def test_unaligned_word_is_kept_in_text_but_never_invents_a_time():
    c = build_cues([w("А", 1.0, 1.2), w("???", None, None), w("Б", 1.3, 1.5)])
    assert c[0]["text"].startswith("А") and c[0]["start"] == 1.0


def test_srt_round_trip():
    assert ts(3661.0415, ",") == "01:01:01,042"
    src = [{"start": 1.0, "end": 2.5, "text": "Нэг"}, {"start": 3.0, "end": 4.0, "text": "Хоёр"}]
    assert parse_srt(to_srt(src)) == src
    assert parse_srt("\ufeff1\r\n00:00:01.5 --> 00:00:02,000\r\n<i>а</i>\r\nб\r\n")[0]["text"] == "а б"


def test_dub_fit_never_hides_overflow():
    assert fit(2, 3) == (1.0, 0.0)
    tempo, over = fit(3.3, 3)
    assert tempo == pytest.approx(1.1) and over == 0
    tempo, over = fit(6, 3)
    assert tempo == MAX_TEMPO and over == pytest.approx(6 / MAX_TEMPO - 3, abs=.01)


def test_training_sentences_and_split():
    s = sentences()
    assert len(s) == 300 and len({x["text"] for x in s}) == 300
    ev = open("tests/fixtures/eval_sentences_mn.txt", encoding="utf-8").read()
    assert not [x for x in s if x["text"] in ev], "train/test leak"
    sp = split_of(list(range(300)))
    assert sp == split_of(list(range(300))) and set(sp) == set(range(300))
    assert [list(sp.values()).count(k) for k in ("train", "validation", "test")] == [270, 15, 15]


def test_clip_judge():
    good = {"duration_s": 3, "clipped_ratio": 0, "peak": .5, "snr_estimate_db": 35}
    t = "Өнөөдөр гадаа нар гарч байна."
    assert judge(good, t) == (True, [])
    assert not judge({**good, "clipped_ratio": .01}, t)[0]
    assert not judge({**good, "duration_s": .4}, t)[0]
    ok, notes = judge({**good, "snr_estimate_db": 10}, t)
    assert ok and notes