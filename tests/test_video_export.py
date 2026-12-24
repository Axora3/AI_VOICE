import json
import re
from html.parser import HTMLParser

from server.video_export import chapters, hyperframes, remotion

S = [{"id": 1, "start": 0.0, "end": 2.0, "startFrame30": 0, "durationInFrames30": 60, "text": "Бүлэг нэг. Эхлэл <b>", "speaker": None},
     {"id": 2, "start": 2.5, "end": 6.0, "startFrame30": 75, "durationInFrames30": 105, "text": "Тэр явлаа.", "speaker": "Бат"},
     {"id": 3, "start": 6.5, "end": 9.0, "startFrame30": 195, "durationInFrames30": 75, "text": "Бүлэг хоёр. Төгсгөл", "speaker": None}]


def test_hyperframes_has_the_required_attributes_and_times():
    seen = []

    class P(HTMLParser):
        def handle_starttag(self, t, a):
            a = dict(a)
            if "data-start" in a:
                seen.append((t, a))
    P().feed(hyperframes("Т <x>", 9.0, S))
    root, audio, *clips = seen
    assert root[1]["data-composition-id"] and root[1]["data-width"] == "1920" and audio[0] == "audio" and audio[1]["src"] == "master.wav"
    assert [(float(c[1]["data-start"]), float(c[1]["data-duration"])) for c in clips] == [(0, 2), (2.5, 3.5), (6.5, 2.5)] and all("clip" in c[1]["class"] for c in clips)


def test_remotion_frames_match_the_scenes():
    t = remotion(9.0, S)
    rows = json.loads(re.search(r"const SCENES = (\[.*?\n\]);", t, re.S)[1])
    assert "DURATION = 270" in t and [r["from"] for r in rows] == [0, 75, 195] and t.count("{") == t.count("}")


def test_chapters_point_to_their_scene():
    c = chapters(S, "Бүлэг нэг\nЭхлэл\nТэр явлаа.\n\nБүлэг хоёр\nТөгсгөл")
    assert [(x["scene"], x["start"]) for x in c] == [(1, 0.0), (3, 6.5)]
