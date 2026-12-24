"""Seed the voice library from REAL generated design candidates.

Only clips that exist on disk are imported. Quality gate from measured data
(voice_gate.json produced by scripts/voice_gate.py): pass -> 'verified'
(smoke-tested), fail -> 'quarantined' (kept, hidden, not selectable).
No voice is invented; every entry points to a real reference WAV.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .db import DB, dumps, now

GENDER = {"er": "эрэгтэй", "em": "эмэгтэй"}
USE = {
    "er_guun": (["Өгүүлэгч", "Аудио ном", "Нууцлаг", "Гүн хоолой"], ["narration", "audiobook", "manhwa_recap"]),
    "er_dund": (["Өгүүлэгч", "Мэдээ", "Сургалт"], ["news", "education", "narration"]),
    "er_zaluu": (["Эрч хүчтэй", "Подкаст", "Зар сурталчилгаа"], ["podcast", "advertisement", "shorts"]),
    "er_ahmad": (["Үлгэр", "Тайван", "Гүн хоолой"], ["fairy_tale", "calm_storytelling"]),
    "em_zaluu": (["Өгүүлэгч", "Подкаст", "Сургалт"], ["podcast", "education", "narration"]),
    "em_dund": (["Мэдээ", "Аудио ном", "Тайван"], ["news", "audiobook"]),
    "em_zuuulun": (["Зөөлөн хоолой", "Үлгэр", "Тайван"], ["fairy_tale", "calm_storytelling"]),
    "em_tsangi": (["Эрч хүчтэй", "Зар сурталчилгаа", "Дүрийн хоолой"], ["advertisement", "character", "shorts"]),
    "er_huuhed": (["Дүрийн хоолой", "Үлгэр"], ["character", "fairy_tale"]),
    "em_huuhed": (["Дүрийн хоолой", "Үлгэр"], ["character", "fairy_tale"]),
    "er_osvor": (["Дүрийн хоолой", "Эрч хүчтэй"], ["character", "shorts"]),
    "em_osvor": (["Дүрийн хоолой", "Эрч хүчтэй"], ["character", "shorts"]),
    "er_mash_nam": (["Гүн хоолой", "Нууцлаг", "Өгүүлэгч"], ["manhwa_recap", "narration"]),
    "er_ondor": (["Дүрийн хоолой"], ["character"]),
    "em_ahmad": (["Үлгэр", "Тайван"], ["fairy_tale", "calm_storytelling"]),
    "em_mash_ondor": (["Дүрийн хоолой", "Эрч хүчтэй"], ["character", "advertisement"]),
    "em_dund_nam": (["Өгүүлэгч", "Аудио ном", "Тайван"], ["audiobook", "narration"]),
    "er_ahmad_ondor": (["Үлгэр", "Өгүүлэгч"], ["fairy_tale", "narration"]),
}


def seed_voices(db: DB, data: Path, root: Path) -> int:
    pack = root / "samples" / "voice_pack"
    man, gate_p = pack / "voices.json", pack / "voice_gate.json"
    if not man.exists():
        return 0
    design = json.loads(man.read_text(encoding="utf-8")).get("design", [])
    gate = json.loads(gate_p.read_text(encoding="utf-8")) if gate_p.exists() else {}
    n = 0
    for d in design:
        src = pack / d["file"]
        if not src.exists():
            continue
        vid = Path(d["file"]).stem.replace("design__", "d_")
        g = gate.get(d["file"], {})
        status = "verified" if g.get("pass") else ("quarantined" if g else "unverified")
        ident = g.get("identity")
        ident_id = ("id_" + Path(ident).stem.replace("design__", "")) if ident else None
        role = "identity" if (ident and ident == d["file"]) else ("style_preset" if ident else None)
        extra = {"identity_id": ident_id, "voice_role": role, "embedding_sim": g.get("identity_sim")}
        vdir = data / "voices" / vid
        vdir.mkdir(parents=True, exist_ok=True)
        letter = {11: "А", 22: "Б", 33: "В", 44: "Г"}.get(d["seed"], str(d["seed"]))
        existing = db.q("SELECT id FROM voices WHERE id=?", (vid,))
        if existing:
            shutil.copy(src, vdir / "reference.wav")  # regenerated candidates replace their reference
            db.update("voices", {"id": vid}, {"verification": status, "quality_score": g.get("quality"),
                                              "name_mn": f"{d['name_mn']} {letter}", **extra})
            continue
        shutil.copy(src, vdir / "reference.wav")
        cats, uses = USE.get(d["voice_key"], ([], []))
        db.insert("voices", {
            "id": vid, "name_mn": f"{d['name_mn']} {letter}", "gender": GENDER.get(d["voice_key"][:2]),
            "language": "mn", "description": f"OmniVoice voice design ({d['instruct']}, seed {d['seed']}) — синтетик хоолой, бодит хүн биш",
            "use_cases": dumps(uses), "categories": dumps(cats), "engine": "omnivoice", "kind": "designed",
            "instruct": d["instruct"], "seed": d["seed"], "ref_audio": f"voices/{vid}/reference.wav",
            "ref_text": d["text"], "preview_audio": f"voices/{vid}/reference.wav",
            "license": "Синтетик (OmniVoice voice design) — CC-BY-NC, арилжааны бус",
            "source": "MONGOL VOICE STUDIO voice_pack.py (энэ компьютер дээр үүсгэсэн)",
            "consent": "synthetic", "commercial_use": 0, "quality_score": g.get("quality"),
            "verification": status, "created": now(), **extra})
        n += 1
    return n
