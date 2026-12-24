"""CPU worker: prints a JSON list of L2-normalized ECAPA embeddings (or null) for the given audio paths."""
import json
import sys
from pathlib import Path

from huggingface_hub import snapshot_download
import soundfile as sf
import torch
import torchaudio
from speechbrain.inference.speaker import EncoderClassifier
from speechbrain.utils.fetching import LocalStrategy

from server.speaker import MODEL_ID, REVISION

src = snapshot_download(MODEL_ID, revision=REVISION, local_files_only=True)
m = EncoderClassifier.from_hparams(source=src, savedir=str(Path(__file__).resolve().parents[1] / "cache" / "ecapa"),
                                   run_opts={"device": "cpu"}, local_strategy=LocalStrategy.COPY,
                                   overrides={"pretrained_path": src})
out = []
for p in sys.argv[1:]:
    try:
        w, sr = sf.read(p, dtype="float32", always_2d=True)
        w = torchaudio.functional.resample(torch.from_numpy(w.mean(1)), sr, 16000)
        with torch.no_grad():
            e = torch.nn.functional.normalize(m.encode_batch(w.unsqueeze(0)).squeeze(), dim=-1)
        out.append([round(float(x), 6) for x in e])
    except Exception:
        out.append(None)
print(json.dumps(out))
