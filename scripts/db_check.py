"""Voice library consistency, read only. Definitions used in every report:
 reference recording  a source clip of a real person (donation) before anything is generated
 candidate            one recipe or speaker that was rendered and measured
 profile              a row of `voices`: something the library knows
 identity             a profile judged to be a different voice from all other identities
 style preset         a passed profile that sounds like an existing identity
 preview              the audio played by the Listen button; never counted as a voice
Usage: db_check.py [path/to/studio.db]   exit 1 when a rule is broken"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(path: Path, files: bool = True) -> dict:
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    V = [dict(r) for r in db.execute("SELECT * FROM voices WHERE kind!='design_preset'")]
    bad = []
    ident = {}
    for v in V:
        n = v["name_mn"]
        if v["voice_role"] == "identity" and v["verification"] == "verified" and v["identity_id"]:
            if v["identity_id"] in ident:
                bad.append(f"two rows for identity {v['identity_id']}: {ident[v['identity_id']]}, {n}")
            ident[v["identity_id"]] = n
        if v["verification"] == "quarantined" and v["voice_role"] == "identity":
            bad.append(f"failed voice counted as identity: {n}")
        if v["engine"] not in ("omnivoice", "vits_mn"):
            bad.append(f"unknown engine {v['engine']}: {n}")
        if v["engine"] == "vits_mn" and not v["engine_voice"]:
            bad.append(f"no speaker number: {n}")
        if v["engine"] == "omnivoice" and v["commercial_use"]:
            bad.append(f"commercial flag on a CC-BY-NC engine: {n}")
        if v["commercial_use"] and v.get("rights") not in ("cleared", "review_required"):
            bad.append(f"commercial flag without a rights status: {n}")
        for k in ("ref_audio", "preview_audio"):
            if files and v[k] and not (path.parent / v[k]).exists():
                bad.append(f"missing file {v[k]}: {n}")
    for v in V:
        if v["voice_role"] == "style_preset" and v["verification"] == "verified" and v["identity_id"] not in ident:
            bad.append(f"style preset of an unknown identity {v['identity_id']}: {v['name_mn']}")
    names = [v["name_mn"] for v in V if v["verification"] == "verified"]
    bad += [f"two voices are called {n}" for n in {x for x in names if names.count(x) > 1}]
    orphans = db.execute("SELECT COUNT(*) FROM chunks WHERE generation_id NOT IN (SELECT id FROM generations)").fetchone()[0]
    if orphans:
        bad.append(f"{orphans} chunks without a generation")
    ok = [v for v in V if v["verification"] == "verified"]
    by = lambda rows, k: {x: sum(str(r.get(k)) == x for r in rows) for x in sorted({str(r.get(k)) for r in rows})}
    return {"profiles": len(V), "passed": len(ok), "quarantined": sum(v["verification"] == "quarantined" for v in V), "passed_by_kind": by(ok, "kind"), "quarantined_by_kind": by([v for v in V if v["verification"] == "quarantined"], "kind"),
            "identities": len(ident), "identities_by_kind": by([v for v in ok if v["voice_role"] == "identity"], "kind"), "style_presets": sum(v["voice_role"] != "identity" for v in ok),
            "user_created": sum(v["kind"] in ("cloned", "trained") for v in V), "rights": by(ok, "rights"), "problems": bad}


if __name__ == "__main__":
    r = check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "studio.db")
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(bool(r["problems"]))
