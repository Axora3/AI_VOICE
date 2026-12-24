"""Export docs/VOICE_INVENTORY.json from the studio DB + voice gate (real data only)."""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    db = sqlite3.connect(str(ROOT / "data" / "studio.db"))
    db.row_factory = sqlite3.Row
    gate_p = ROOT / "samples" / "voice_pack" / "voice_gate.json"
    gate = json.loads(gate_p.read_text(encoding="utf-8")) if gate_p.exists() else {}
    rows = [dict(r) for r in db.execute("SELECT * FROM voices WHERE kind!='design_preset' ORDER BY verification, quality_score DESC")]
    voices = []
    for v in rows:
        gfile = f"design__{v['id'][2:]}.wav" if v["id"].startswith("d_") else None
        g = gate.get(gfile, {}) if gfile else {}
        voices.append({
            "id": v["id"], "name_mn": v["name_mn"], "gender": v["gender"], "language": v["language"],
            "kind": v["kind"], "engine": v["engine"], "engine_compatibility": ["omnivoice"],
            "description": v["description"], "use_cases": json.loads(v["use_cases"] or "[]"),
            "categories": json.loads(v["categories"] or "[]"), "instruct": v["instruct"], "seed": v["seed"],
            "reference_audio": v["ref_audio"], "preview_audio": v["preview_audio"], "license": v["license"],
            "source": v["source"], "consent_status": v["consent"], "commercial_use": bool(v["commercial_use"]),
            "quality_score": v["quality_score"], "verification_status": v["verification"],
            "gate": {k: g.get(k) for k in ("cer_norm", "clipped", "silence_ratio", "reasons", "nearest", "nearest_sim", "duplicate_of")} if g else None,
            "favorite": bool(v["favorite"]), "voice_role": v["voice_role"], "identity_id": v["identity_id"],
        })
    unique = [v for v in voices if v["verification_status"] == "verified" and v["voice_role"] == "identity"]
    out = {
        "generated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "summary": {
            "total_entries": len(voices),
            "verified": sum(v["verification_status"] == "verified" for v in voices),
            "quarantined": sum(v["verification_status"] == "quarantined" for v in voices),
            "unverified": sum(v["verification_status"] == "unverified" for v in voices),
            "unique_verified_identities": len(unique),
            "identities_by_origin": {k: sum(v["kind"] == k for v in unique) for k in sorted({v["kind"] for v in unique})},
            "similar_versions": sum(v["verification_status"] == "verified" and v["voice_role"] != "identity" for v in voices),
            "commercial_safe": sum(v["commercial_use"] for v in voices),
            "note": "donated: CC0 нөхцөлөөр хандивласан бодит хүний хоолойноос энэ компьютер дээр хувилсан. designed: компьютерээр зохиосон. "
                    "Загварын жин CC-BY-NC тул арилжааны хэрэглээ 0. verified нь автомат шалгалт давсан гэсэн үг, хүн сонсож баталсан биш.",
        },
        "voices": voices,
    }
    (ROOT / "docs" / "VOICE_INVENTORY.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
