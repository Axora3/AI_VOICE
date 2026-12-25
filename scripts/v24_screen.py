"""First look at every voice from the preview it already has: clarity (BuzzASR), level, noise, bandwidth, pitch movement, tempo. Resumable.
Usage: v24_screen.py <data folder> -> ~/.cache/mvs-v24/screen.json"""
import json
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from v24_common import WORK, save, score, wait_gpu

DATA, OUT = Path(sys.argv[1]), WORK / "screen.json"
SAID = "Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой."


def one(a):
    import audio_metrics as m
    vid, path, text = a
    return vid, m.measure(*m.load(path), text)


if __name__ == "__main__":
    db = sqlite3.connect(f"file:{(DATA / 'studio.db').as_posix()}?mode=ro", uri=True)
    rows = [(v, DATA / p, t or SAID) for v, p, t in db.execute("SELECT id, preview_audio, ref_text FROM voices WHERE verification='verified' AND preview_audio IS NOT NULL")]
    res = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    todo = [r for r in rows if r[0] not in res]
    with ProcessPoolExecutor(5) as ex:
        for vid, d in ex.map(one, todo, chunksize=8):
            res[vid] = d
    save(OUT, res)
    from server.asr_mn_worker import load16, open_asr
    wait_gpu()
    asr = open_asr()
    for i, (vid, p, t) in enumerate(rows):
        if "heard" not in res[vid]:
            if i % 40 == 0:
                wait_gpu()
            h = asr(load16(p))
            res[vid] |= {"heard": h} | score(t, h)
    save(OUT, res)
    print(len(res), "voices")
