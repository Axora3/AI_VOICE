"""Shared by the voice gates: the identity threshold, pitch and loading."""
import torch
import torchaudio

from identity_calibration import load16

THR = 0.46  # docs/V2_VOICE_IDENTITY.md
to16 = load16


def f0(w):
    x = torchaudio.functional.detect_pitch_frequency(w.unsqueeze(0), 16000, freq_low=70, freq_high=350)[0]
    e = w.unfold(0, 160, 160).pow(2).mean(1)[: len(x)]
    return round(float(torch.median(x[: len(e)][e > e.median()])))
