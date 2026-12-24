"""Export docs/VOICE_INVENTORY.json from the studio DB + voice gate (real data only)."""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def counts(voices: list[dict], unique: list[dict]) -> dict:
    """The 13 numbers of the V2.1 report. A candidate is one speaker or recipe that was rendered and measured."""
    load = lambda f, d: json.loads((ROOT / "samples" / f).read_text(encoding="utf-8")) if (ROOT / "samples" / f).exists() else d
    bank, vits = load("voice_bank/bank.json", []), load("vits/library.json", {"items": []})["items"]
    speakers = {i["voice"] for i in load("vits/all.json", {"items": []})["items"]}
    of = lambda k: [v for v in voices if v["kind"] == k]
    made = {"donated": sum(bool(b.get("mn_file")) for b in bank), "designed": len(of("designed")), "vits_speakers": len(speakers)}
    ok = {"donated": sum(bool(b.get("pass")) for b in bank), "designed": sum(v["verification_status"] == "verified" for v in of("designed")), "vits_speakers": sum(i["pass"] for i in vits)}
    un = lambda ks: sum(v["kind"] in ks for v in unique)
    return {
        "01_voice_sources": {"n": 4, "list": ["kyutai/tts-voices voice-donations (CC0)", "CSTR VCTK Corpus via kyutai/tts-voices (CC BY 4.0)", "OmniVoice voice design", "Mongolian VITS (Common Voice, CC0)"], "ready_for_user": ["clone", "trained"]},
        "02_reference_recordings": len(bank), "03_generated_candidates": {"n": sum(made.values()), **made}, "04_successful": {"n": sum(ok.values()), **ok},
        "05_failed": {k: made[k] - ok[k] for k in made}, "06_quarantined_in_library": sum(v["verification_status"] == "quarantined" for v in voices),
        "07_estimated_unique": un(("donated", "designed", "native")), "08_verified_unique": {"n": un(("donated", "native")), "rule": "docs/V2_VOICE_IDENTITY.md: three rules including a second sentence", "human_approved": 0},
        "09_style_presets": sum(v["verification_status"] == "verified" and v["voice_role"] != "identity" for v in voices),
        "10_commercial": {"cleared": sum(v["rights"] == "cleared" and v["verification_status"] == "verified" for v in voices), "review_required": sum(v["rights"] == "review_required" and v["verification_status"] == "verified" for v in voices), "review_required_unique": sum(v["rights"] == "review_required" for v in unique)},
        "11_mongolian_native": {"voices": sum(v["kind"] == "native" and v["verification_status"] == "verified" for v in voices), "unique": un(("native",))},
        "12_cross_lingual": {"voices": sum(v["kind"] == "donated" and v["verification_status"] == "verified" for v in voices), "unique": un(("donated",))},
        "13_user_created": sum(v["kind"] in ("cloned", "trained") for v in voices)}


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
            "kind": v["kind"], "engine": v["engine"], "engine_compatibility": [v["engine"]], "engine_voice": v["engine_voice"], "last_verified": v["verified_at"],
            "description": v["description"], "use_cases": json.loads(v["use_cases"] or "[]"),
            "categories": json.loads(v["categories"] or "[]"), "instruct": v["instruct"], "seed": v["seed"],
            "reference_audio": v["ref_audio"], "preview_audio": v["preview_audio"], "license": v["license"],
            "source": v["source"], "consent_status": v["consent"], "commercial_use": v["rights"] == "cleared", "rights": v["rights"] or "non_commercial",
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
            "commercial_cleared": sum(v["rights"] == "cleared" for v in voices),
            "note": "donated: CC0 эсвэл CC BY 4.0 (VCTK) нөхцөлтэй бодит хүний бичлэгээс энэ компьютер дээр хувилсан. designed: компьютерээр зохиосон. "
                    "native: Монгол VITS, арилжааны эрхийг шалгах шаардлагатай (V22_COMMERCIAL_AUDIT.md). Бусад нь OmniVoice (CC-BY-NC) тул болохгүй. verified нь автомат шалгалт давсан гэсэн үг, хүн сонсож баталсан биш.",
        },
        "voices": voices,
    }
    out["counts"] = counts(voices, unique)
    (ROOT / "docs" / "VOICE_INVENTORY.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out["counts"], ensure_ascii=False, indent=1))
    print(json.dumps(out["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
