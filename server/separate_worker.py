"""CPU worker: takes the voice out of a recording with music (Demucs htdemucs, MIT). Usage: python -m server.separate_worker <in.wav> <out.wav>
The weights are a file the user downloaded; it is only opened when its SHA-256 starts with the value Demucs puts into the file name."""
import hashlib
import sys
from pathlib import Path

NAME = "955717e8-8726e21a.th"
HOME = Path.home() / ".cache" / "mongol-voice-studio" / "demucs"


def installed(home: Path = HOME) -> bool:
    return (home / NAME).exists()


def separate(src: str, dst: str, home: Path = HOME, name: str = NAME) -> None:
    import functools

    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    f = home / name
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    if not h.startswith(name.split("-")[1].split(".")[0]):
        raise SystemExit("checksum mismatch, not used")
    from demucs import states
    from demucs.apply import apply_model
    load, torch.load = torch.load, functools.partial(torch.load, weights_only=False)  # the format holds a class name; the checksum above decides
    try:
        m = states.load_model(f)
    finally:
        torch.load = load
    m.eval()
    w, sr = sf.read(src, dtype="float32", always_2d=True)
    x = torchaudio.functional.resample(torch.from_numpy(w.T.copy()), sr, m.samplerate)
    x = x.expand(2, -1) if x.shape[0] == 1 else x[:2]
    mean, std = x.mean(), x.std() + 1e-8
    with torch.inference_mode():
        y = apply_model(m, ((x - mean) / std)[None], shifts=0, split=True, overlap=0.25, device="cpu")[0]
    v = (y[m.sources.index("vocals")] * std + mean).mean(0)
    v = torchaudio.functional.resample(v, m.samplerate, sr).numpy()
    sf.write(dst, np.clip(np.pad(v, (0, max(0, len(w) - len(v))))[: len(w)], -1, 1), sr, subtype="PCM_16")


if __name__ == "__main__":
    separate(sys.argv[1], sys.argv[2])
