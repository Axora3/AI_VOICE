"""Is a trained voice better than plain cloning? Same reference, same seeds, sentences outside the training set.
 similarity : ECAPA of the generated speech against held-out recordings of the speaker (validation clips, never trained on)
 CER        : Mongolian recognition of the generated speech
Usage (server python): train_eval.py <run folder with adapter.safetensors and manifest.json> [adapter file]"""
import json
import os
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("ECAPA_REV", "0f99f2d0ebe89ac095bcc5903c4dd8f72b367286")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from server.config import load_config  # noqa: E402
from server.engine import OmniVoiceEngine  # noqa: E402
from vits_bench import ASR, MORE, score  # noqa: E402

run = Path(sys.argv[1])
ad = sys.argv[2] if len(sys.argv) > 2 else str(run / "adapter.safetensors")
rows = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
P = lambda r: r["file"] if Path(r["file"]).is_absolute() else str(run / r["file"])
dur = lambda r: r.get("duration") or sf.info(P(r)).duration
ref = min((r for r in rows if r["split"] == "train"), key=lambda r: abs(dur(r) - 7))
e, out = OmniVoiceEngine(load_config()["omnivoice_model_dir"]), run / "eval"
out.mkdir(exist_ok=True)
made = []
for tag, a in (("clone", None), ("trained", ad)):
    for i, t in enumerate(MORE[:8]):
        w = e.synthesize(t, ref_audio=P(ref), ref_text=ref["text"], speed=0.9, num_step=16, seed=11, adapter=a)
        f = out / f"{tag}_{i}.wav"
        sf.write(str(f), w, 24000, subtype="PCM_16")
        made.append((tag, f, w, t))
e.unload()
asr = ASR()
cer = {t: [] for t in ("clone", "trained")}
for tag, f, w, t in made:
    cer[tag].append(score(asr, w, {"text": t, "normalized": t})["cer2_norm"])
from identity_calibration import ECAPA, load16  # noqa: E402
m = ECAPA()
held = np.array([m(load16(Path(P(r)))) for r in rows if r["split"] == "val"])
sim = {t: [float(np.mean(held @ m(load16(f)))) for tag, f, _, _ in made if tag == t] for t in cer}
own = float(np.mean([held[i] @ held[j] for i in range(len(held)) for j in range(i)]))
rep = {t: {"similarity": round(float(np.mean(sim[t])), 3), "cer": round(float(np.mean(cer[t])), 3)} for t in cer} | {
    "real_clips_among_themselves": round(own, 3), "sentences_closer_after_training": f"{sum(a > b for a, b in zip(sim['trained'], sim['clone']))} / {len(sim['clone'])}"}
(run / "eval.json").write_text(json.dumps(rep), encoding="utf-8")
print(json.dumps(rep), flush=True)
os._exit(0)  # speechbrain sometimes crashes at interpreter exit
