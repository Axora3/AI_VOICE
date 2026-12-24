"""Build a local listening page (samples/index.html) from result manifests so
the user can play every generated WAV next to its text, ASR transcript and
metrics, and record a 1-5 score per clip (saved to localStorage + JSON export)."""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "samples"
SOURCES = [
    ("Phase 1 — 3 хоолой × 5 өгүүлбэр", "phase1/results.json", "items"),
    ("Хурд/чанарын benchmark", "bench/results.json", "items"),
    ("Хоолой бүтээх (design) — нэр дэвшигчид", "voice_pack/voices.json", "design"),
    ("Сонгосон 5 хоолой — clone тогтвортой байдал", "voice_pack/voices.json", "clone"),
]


def row(base: str, it: dict) -> str:
    label = it.get("name_mn") or it.get("voice") or f'{it.get("dtype","")} step={it.get("num_step","")} speed={it.get("speed","")}'
    metrics = []
    for k, lab in (("duration_s", "сек"), ("audio_s", "сек"), ("gen_s", "gen сек"), ("gen_seconds", "gen сек"),
                   ("rtf", "RTF"), ("cer_norm", "CER"), ("wer_norm", "WER"), ("peak_vram_gb", "VRAM GB")):
        if k in it:
            v = it[k]
            metrics.append(f"{lab}: {v:.0%}" if k in ("cer_norm", "wer_norm") else f"{lab}: {v}")
    src = f"{base}/{it['file']}"
    return (f'<tr><td><b>{html.escape(str(label))}</b><br><small>{html.escape(it["file"])}</small></td>'
            f'<td><audio controls preload="none" src="{html.escape(src)}"></audio></td>'
            f'<td>{html.escape(it.get("text",""))}<br><small class="asr">ASR: {html.escape(it.get("asr_text","—"))}</small></td>'
            f'<td><small>{" · ".join(metrics)}</small></td>'
            f'<td><select data-k="{html.escape(src)}"><option value="">—</option>'
            + "".join(f"<option>{i}</option>" for i in range(1, 6)) + "</select></td></tr>")


def main() -> int:
    parts = []
    for title, rel, key in SOURCES:
        p = ROOT / rel
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        items = d.get(key) or []
        if not items:
            continue
        summary = ""
        if "cer_norm_overall" in d and key == "items":
            summary = f'<p class="sum">Нийт CER (normalize): {d["cer_norm_overall"]:.1%} · WER: {d["wer_norm_overall"]:.1%}</p>'
        parts.append(f"<h2>{html.escape(title)}</h2>{summary}<table><thead><tr><th>Хоолой</th><th>Сонсох</th>"
                     f"<th>Бичвэр / ASR</th><th>Үзүүлэлт</th><th>Оноо 1–5</th></tr></thead><tbody>"
                     + "".join(row(str(Path(rel).parent).replace("\\", "/"), it) for it in items) + "</tbody></table>")
    page = f"""<!doctype html><html lang="mn"><head><meta charset="utf-8"><title>Сонсголын үнэлгээ — MONGOL VOICE STUDIO</title>
<style>
:root{{--bg:#111315;--sf:#1C2022;--bd:#2D3235;--ac:#E8B17E;--tx:#F1F1F1;--t2:#A3A7AA}}
body{{background:var(--bg);color:var(--tx);font:14px/1.5 "Segoe UI","Noto Sans",system-ui,sans-serif;margin:0;padding:24px 32px}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:15px;color:var(--ac);margin:28px 0 8px}}
p{{color:var(--t2);margin:4px 0}} .sum{{color:var(--tx)}}
table{{width:100%;border-collapse:collapse;background:var(--sf);border:1px solid var(--bd);border-radius:8px;overflow:hidden}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--bd);vertical-align:top}} th{{color:var(--t2);font-weight:500;font-size:12px}}
small{{color:var(--t2)}} .asr{{font-style:italic}} audio{{height:32px;width:240px}}
select,button{{background:var(--bg);color:var(--tx);border:1px solid var(--bd);border-radius:6px;padding:4px 8px}}
button{{border-color:var(--ac);color:var(--ac);cursor:pointer}}
</style></head><body>
<h1>Сонсголын үнэлгээ</h1>
<p>Бүх аудио энэ компьютер дээр OmniVoice (CC-BY-NC, арилжааны бус) ашиглан бодитоор үүссэн. ASR = faster-whisper large-v3; CER/WER нь ASR-ийн өөрийн алдааг агуулна.</p>
<p>Клип бүрт 1–5 оноо өгөөд <button id="ex">Үнэлгээг JSON-оор татах</button> дарна уу.</p>
{''.join(parts)}
<script>
const K='mvs_scores';const s=JSON.parse(localStorage.getItem(K)||'{{}}');
document.querySelectorAll('select[data-k]').forEach(e=>{{e.value=s[e.dataset.k]||'';e.onchange=()=>{{s[e.dataset.k]=e.value;localStorage.setItem(K,JSON.stringify(s))}}}});
document.getElementById('ex').onclick=()=>{{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(s,null,2)],{{type:'application/json'}}));a.download='listening_scores.json';a.click()}};
</script></body></html>"""
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(ROOT / "index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
