"""Mongolian VITS (Bokhbat/mongolian-vits-tts, Apache-2.0) and its Common Voice 24 fine-tune (almas/mn-tts round2, Apache-2.0).

Only the inference tensors are read from the remote checkpoints with HTTP ranges: about 124 MB each instead of 1,038 / 346 MB.
The pickle is never executed: a restricted reader accepts tensor descriptions only. zipfile checks the CRC of every tensor.
The weights are renamed to the layout of transformers.VitsModel, which the VoiceStudio environment already has, so nothing is installed.
Usage (server python): fetch_vits.py [base] [round2]"""
import collections
import io
import json
import pickle
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from inspect_remote_pth import Remote, open_remote  # noqa: E402

REPO, REV = "Bokhbat/mongolian-vits-tts", "61ec0fb022be472719954a2ee29949da33c32cfd"
SRC = {"base": f"https://huggingface.co/{REPO}/resolve/{REV}/best_model.pth",
       "round2": "https://github.com/almas/mn-tts/releases/download/tts-vits-round2/mn_vits_cv24_round2.pth"}
OUT = Path.home() / ".cache" / "mongol-voice-studio" / "vits"


class Desc:
    def __init__(self, key, offset, size, stride):
        self.key, self.offset, self.size, self.stride = key, offset, size, stride


class Reader(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) == ("torch._utils", "_rebuild_tensor_v2"):
            return lambda st, off, size, stride, *_: Desc(st, off, size, stride)
        if (module, name) == ("collections", "OrderedDict"):
            return collections.OrderedDict
        if (module, name) == ("torch", "FloatStorage"):
            return "f32"
        raise pickle.UnpicklingError(f"not allowed: {module}.{name}")

    def persistent_load(self, pid):
        assert pid[0] == "storage" and pid[1] == "f32", pid
        return pid[2]


def rename(k: str) -> str | None:
    if k.startswith(("disc.", "posterior_encoder.")):
        return None
    if k == "emb_g.weight":
        return "embed_speaker.weight"
    subs = [
        (r"^text_encoder\.emb\.", "text_encoder.embed_tokens."), (r"^text_encoder\.proj\.", "text_encoder.project."),
        (r"^text_encoder\.encoder\.attn_layers\.(\d+)\.conv_([qkv])\.", r"text_encoder.encoder.layers.\1.attention.\2_proj."),
        (r"^text_encoder\.encoder\.attn_layers\.(\d+)\.conv_o\.", r"text_encoder.encoder.layers.\1.attention.out_proj."),
        (r"^text_encoder\.encoder\.attn_layers\.(\d+)\.emb_rel", r"text_encoder.encoder.layers.\1.attention.emb_rel"),
        (r"^text_encoder\.encoder\.norm_layers_1\.(\d+)\.", r"text_encoder.encoder.layers.\1.layer_norm."),
        (r"^text_encoder\.encoder\.norm_layers_2\.(\d+)\.", r"text_encoder.encoder.layers.\1.final_layer_norm."),
        (r"^text_encoder\.encoder\.ffn_layers\.(\d+)\.", r"text_encoder.encoder.layers.\1.feed_forward."),
        (r"^flow\.flows\.(\d+)\.pre\.", r"flow.flows.\1.conv_pre."), (r"^flow\.flows\.(\d+)\.post\.", r"flow.flows.\1.conv_post."),
        (r"^flow\.flows\.(\d+)\.enc\.", r"flow.flows.\1.wavenet."),
        (r"^waveform_decoder\.ups\.", "decoder.upsampler."), (r"^waveform_decoder\.cond_layer\.", "decoder.cond."), (r"^waveform_decoder\.", "decoder."),
        (r"^duration_predictor\.pre\.", "duration_predictor.conv_pre."), (r"^duration_predictor\.proj\.", "duration_predictor.conv_proj."),
        (r"^duration_predictor\.convs\.", "duration_predictor.conv_dds."),
        (r"^duration_predictor\.post_pre\.", "duration_predictor.post_conv_pre."), (r"^duration_predictor\.post_proj\.", "duration_predictor.post_conv_proj."),
        (r"^duration_predictor\.post_convs\.", "duration_predictor.post_conv_dds."),
        (r"^(duration_predictor\.(?:post_)?flows\.\d+)\.pre\.", r"\1.conv_pre."), (r"^(duration_predictor\.(?:post_)?flows\.\d+)\.proj\.", r"\1.conv_proj."),
        (r"^(duration_predictor\.(?:post_)?flows\.\d+)\.convs\.", r"\1.conv_dds."),
        (r"\.translation$", ".translate"), (r"\.convs_sep\.", ".convs_dilated."), (r"\.convs_1x1\.", ".convs_pointwise."),
        (r"\.gamma$", ".weight"), (r"\.beta$", ".bias"),
    ]
    for a, b in subs:
        k = re.sub(a, b, k)
    return k


def convert(name: str):
    import torch
    from safetensors.torch import save_file
    from transformers import VitsConfig, VitsModel
    d = OUT / name
    if (d / "model.safetensors").exists():
        return print(name, "already converted")
    raw = Remote(SRC[name])
    z = zipfile.ZipFile(io.BufferedReader(raw, 4 << 20))
    root = next(n for n in z.namelist() if n.endswith("data.pkl"))[:-len("data.pkl")]
    ck = Reader(io.BytesIO(z.read(root + "data.pkl"))).load()
    want = {k: v for k, v in ck["model"].items() if rename(k)}
    want = dict(sorted(want.items(), key=lambda kv: z.getinfo(f"{root}data/{kv[1].key}").header_offset))
    got = {}
    for k, t in want.items():
        a = np.frombuffer(z.read(f"{root}data/{t.key}"), "<f4")
        n = int(np.prod(t.size)) if t.size else 1
        contiguous = tuple(int(np.prod(t.size[i + 1:])) for i in range(len(t.size)))
        if tuple(t.stride) == contiguous or n == a.size - t.offset and len(t.size) < 2:
            a = a[t.offset:t.offset + n].reshape(t.size)
        else:
            a = np.lib.stride_tricks.as_strided(a[t.offset:], t.size, [s * 4 for s in t.stride])
        got[k] = torch.from_numpy(a.copy())
    # weight norm: fold g and v into one weight, whatever naming the trainer used
    flat = {}
    for k, v in got.items():
        m = re.fullmatch(r"(.*)\.(?:parametrizations\.weight\.original([01])|weight_([gv]))", k)
        if not m:
            flat[k] = v
        elif m[2] == "1" or m[3] == "v":
            g = got[f"{m[1]}.parametrizations.weight.original0" if m[2] else f"{m[1]}.weight_g"]
            flat[m[1] + ".weight"] = v * (g / v.flatten(1).norm(dim=1).view(-1, *[1] * (v.dim() - 1)))
    cfg = VitsConfig(vocab_size=88, hidden_size=192, num_hidden_layers=6, num_attention_heads=2, window_size=4, ffn_dim=768, ffn_kernel_size=3, flow_size=192,
                     spectrogram_bins=513, use_stochastic_duration_prediction=True, num_speakers=78, speaker_embedding_size=256,
                     upsample_initial_channel=512, upsample_rates=[8, 8, 2, 2], upsample_kernel_sizes=[16, 16, 4, 4], resblock_kernel_sizes=[3, 7, 11],
                     resblock_dilation_sizes=[[1, 3, 5]] * 3, sampling_rate=22050, layerdrop=0.0, pad_token_id=0)
    m = VitsModel(cfg)
    need, state, unused = m.state_dict(), {}, []
    for k, v in flat.items():
        n = rename(k)
        if re.search(r"attention\.(q|k|v|out)_proj\.weight$", n):
            v = v.squeeze(-1)
        if n in need:
            state[n] = v.reshape(need[n].shape) if n.startswith("duration_predictor") and v.numel() == need[n].numel() and v.shape != need[n].shape else v
        elif n.endswith(".weight") and n[:-7] + ".parametrizations.weight.original1" in need:
            p = n[:-7] + ".parametrizations.weight.original"
            state[p + "1"], state[p + "0"] = v, v.flatten(1).norm(dim=1).view(-1, *[1] * (v.dim() - 1))
        else:
            unused.append(n)
    missing = [k for k in need if k not in state and not k.startswith("posterior_encoder.")]
    bad = [(k, tuple(v.shape), tuple(need[k].shape)) for k, v in state.items() if v.shape != need[k].shape]
    print(name, "tensors", len(state), "unused", unused[:8], "missing", missing[:8], "shape", bad[:5], "| read", raw.read_bytes >> 20, "MB of", raw.size >> 20)
    assert not (unused or missing or bad), "conversion is incomplete"
    d.mkdir(parents=True, exist_ok=True)
    save_file({k: v.contiguous().clone() for k, v in state.items()}, str(d / "model.safetensors"))
    cfg.save_pretrained(d)


def speakers():
    f = OUT / "tokens.json"
    if f.exists():
        return
    _, z = open_remote(REPO, REV, "speakers.pth")
    ids = Reader(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith("data.pkl"))))).load()
    with Remote(f"https://huggingface.co/{REPO}/resolve/{REV}/config.json") as r:
        c = json.loads(r.read())["characters"]
    vocab = [c["pad"], *c["punctuations"], *c["characters"], c["blank"]]
    assert len(vocab) == 88 and sorted(ids.values()) == list(range(78))
    f.write_text(json.dumps({"vocab": vocab, "speakers": ids, "source": f"{REPO}@{REV}"}, ensure_ascii=False), encoding="utf-8")
    print("speakers", len(ids))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    speakers()
    for n in sys.argv[1:] or list(SRC):
        convert(n)
