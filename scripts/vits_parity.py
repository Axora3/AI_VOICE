"""Does the converted VITS give the same numbers as the original Coqui TTS code? Loads the few official source files (idiap/coqui-ai-TTS, MPL-2.0)
into a temporary package, feeds both implementations the same tokens with zero noise and compares durations and waveform.
Usage (server python): vits_parity.py <new temp folder> [variant]"""
import importlib
import os
import re
import sys
import types
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import torch  # noqa: E402
from safetensors.torch import load_file  # noqa: E402

from fetch_vits import OUT, rename  # noqa: E402
from server.engine_vits import VitsEngine  # noqa: E402

TAG = "v0.27.0"
BASE = f"https://raw.githubusercontent.com/idiap/coqui-ai-TTS/{TAG}/"
work, variant = Path(sys.argv[1]).resolve(), (sys.argv[2:] or ["round2"])[0]


class Fetcher:
    """Import hook: a missing TTS.* module is read from the pinned official repository, everything else is refused."""
    def find_spec(self, name, path=None, target=None):
        if name != "TTS" and not name.startswith("TTS."):
            return None
        rel = name.replace(".", "/")
        d, f = work / rel, work / (rel + ".py")
        if not f.exists() and not (d / "__init__.py").exists():
            try:
                data = urllib.request.urlopen(BASE + rel + ".py", timeout=30).read()
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(data)
            except OSError:
                d.mkdir(parents=True, exist_ok=True)
                (d / "__init__.py").write_text("")
        loc = f if f.exists() else d / "__init__.py"
        return importlib.util.spec_from_file_location(name, loc, submodule_search_locations=None if f.exists() else [str(d)])


importlib.import_module("importlib.util")
e = VitsEngine(variant=variant)
e.load()  # before the stubs below, which would confuse transformers
hf = e._model
sys.meta_path.insert(0, Fetcher())
for stub in ("coqpit", "trainer", "trainer.io", "trainer.torch", "trainer.trainer_utils", "monotonic_alignment_search"):
    if stub not in sys.modules:
        m = types.ModuleType(stub)
        m.__getattr__ = lambda n: type(n, (), {})
        sys.modules[stub] = m
nets = importlib.import_module("TTS.tts.layers.vits.networks")
sdp = importlib.import_module("TTS.tts.layers.vits.stochastic_duration_predictor")
hifi = importlib.import_module("TTS.vocoder.models.hifigan_generator")

W = load_file(str(OUT / variant / "model.safetensors"))
parts = {
    "text_encoder": nets.TextEncoder(88, 192, 192, 768, 2, 6, 3, 0.1),
    "flow": nets.ResidualCouplingBlocks(192, 192, kernel_size=5, dilation_rate=1, num_layers=4, cond_channels=256),
    "duration_predictor": sdp.StochasticDurationPredictor(192, 192, 3, 0.5, 4, cond_channels=256),
    "waveform_decoder": hifi.HifiganGenerator(192, 1, "1", [[1, 3, 5]] * 3, [3, 7, 11], [16, 16, 4, 4], 512, [8, 8, 2, 2], inference_padding=0, cond_channels=256,
                                              conv_pre_weight_norm=False, conv_post_weight_norm=False, conv_post_bias=False),
}
for name, mod in parts.items():
    sd = mod.state_dict()
    for k in sd:
        base = re.sub(r"\.parametrizations\.weight\.original[01]$|\.weight_[gv]$", ".weight", k)
        n = rename(f"{name}.{base}")
        w = W.get(n)
        if w is None:
            g, v = W[n[:-7] + ".parametrizations.weight.original0"], W[n[:-7] + ".parametrizations.weight.original1"]
            w = g if k.endswith(("original0", "weight_g")) else v if base != k else v * (g / v.flatten(1).norm(dim=1).view_as(g))
        elif base != k:
            w = w.flatten(1).norm(dim=1).view(-1, *[1] * (w.dim() - 1)) if k.endswith(("original0", "weight_g")) else w
        sd[k] = w.reshape(sd[k].shape)
    mod.load_state_dict(sd)
    mod.eval()

worst = 0
with torch.inference_mode():
    for spk, text in (("spk_0115", "Чи хэзээ ирэх вэ?"), ("spk_0053", "Өглөө эрт босоод цонхоо нээв.")):
        x = torch.tensor([e.encode(text)])
        g = W["embed_speaker.weight"][e.meta["speakers"][spk]].view(1, -1, 1)
        h, m, logs, mask = parts["text_encoder"](x, torch.tensor([x.shape[1]]))
        logw = parts["duration_predictor"](h, mask, g=g, reverse=True, noise_scale=0.0)
        dur = torch.ceil(torch.exp(logw) * mask)[0, 0].long()
        z = torch.repeat_interleave(m, dur, dim=2)
        ymask = torch.ones(1, 1, z.shape[2])
        wav = parts["waveform_decoder"](parts["flow"](z, ymask, g=g, reverse=True) * ymask, g=g)[0, 0]
        hf.noise_scale, hf.noise_scale_duration, hf.speaking_rate = 0.0, 0.0, 1.0
        ours = hf(input_ids=x, attention_mask=torch.ones_like(x), speaker_id=e.meta["speakers"][spk]).waveform[0]
        same = len(ours) == len(wav)
        d = float((ours[: len(wav)] - wav[: len(ours)]).abs().max())
        worst = max(worst, d if same else 9)
        print(spk, "frames", int(dur.sum()), "samples", len(wav), len(ours), "largest difference", f"{d:.2e}", "of peak", f"{float(wav.abs().max()):.2f}")
print("PASS same output as Coqui" if worst < 1e-2 else "FAIL outputs differ")
sys.exit(worst >= 1e-2)
