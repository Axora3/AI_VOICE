"""LoRA fine-tune of OmniVoice for one consented voice, sized for a 6 GB card (V2.1 section 10).

Follows upstream (k2-fsa/OmniVoice docs/lora_finetuning.md): rank 16, alpha 32, dropout 0.05, lr 1e-4, attention and MLP projections, the same
sample builder (omnivoice.data.processor). Different, to fit 6 GB: one clip per step with accumulation, gradient checkpointing, float32
(float16 is slow and unstable on GTX 16xx), and the audio embeddings and heads stay frozen. No extra package is needed.

data dir : manifest.json = [{"file": "x.wav", "text": "...", "split": "train" | "val"}]
out dir  : adapter.safetensors (best validation loss), progress.json (real numbers only), state.pt (resume)
Usage (server python): train_lora.py --data D --out O [--steps 300] [--resume]"""
import argparse
import json
import math
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.config import load_config  # noqa: E402

CFG = load_config()
sys.path.append(CFG["voicestudio_root"] + r"\project")
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TORCH_COMPILE_DISABLE="1")
import torch  # noqa: E402
from safetensors.torch import load_file, save_file  # noqa: E402
from torch import nn  # noqa: E402

TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")


class LoRA(nn.Module):
    def __init__(self, base: nn.Linear, r: int, alpha: int, drop: float):
        super().__init__()
        self.base, self.scale, self.drop = base, alpha / r, nn.Dropout(drop)
        self.A = nn.Parameter(torch.empty(r, base.in_features, device=base.weight.device))
        self.B = nn.Parameter(torch.zeros(base.out_features, r, device=base.weight.device))
        nn.init.kaiming_uniform_(self.A, a=math.sqrt(5))

    def forward(self, x):
        return self.base(x) + (self.drop(x) @ self.A.T @ self.B.T) * self.scale


def inject(model, r, alpha, drop):
    n = 0
    for name, mod in list(model.llm.named_modules()):
        for child, lin in list(mod.named_children()):
            if child in TARGETS and isinstance(lin, nn.Linear):
                setattr(mod, child, LoRA(lin, r, alpha, drop))
                n += 1
    return n


def lora_state(model):
    return {k: v.detach().cpu().contiguous() for k, v in model.state_dict().items() if k.endswith((".A", ".B"))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--steps", type=int, default=300)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-seconds", type=float, default=12)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    log = {"status": "loading", "step": 0, "steps": a.steps, "history": [], "started": time.time()}
    old = a.out / "progress.json"
    if a.resume and old.exists():  # keep the starting error: "improved" is measured against the untrained voice
        log |= {k: v for k, v in json.loads(old.read_text(encoding="utf-8")).items() if k in ("val_before", "history", "step", "best", "started", "rested_s")}

    def report(**kw):
        log.update(kw, updated=time.time())
        tmp = a.out / "progress.tmp"
        tmp.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
        tmp.replace(a.out / "progress.json")
    report()
    import soundfile as sf
    import torchaudio
    from omnivoice.data.processor import OmniVoiceSampleProcessor
    from omnivoice.models.omnivoice import OmniVoice
    random.seed(1)
    torch.manual_seed(1)
    items = json.loads((a.data / "manifest.json").read_text(encoding="utf-8"))
    from server.engine import OmniVoiceEngine
    free = OmniVoiceEngine._free_vram()
    if free < 3.6:
        report(status="failed", error=f"GPU-д {free:.1f} GB сул байна. 3.6 GB хэрэгтэй. Бусад програмаа хаана уу.")
        sys.exit(2)
    m = OmniVoice.from_pretrained(CFG["omnivoice_model_dir"], device_map="cuda", dtype=torch.float32)
    tok, sr = m.audio_tokenizer, m.sampling_rate
    data = {"train": [], "val": []}
    for it in items:  # tokens once, then the audio tokenizer leaves the GPU
        w, s = sf.read(str(a.data / it["file"]), dtype="float32", always_2d=True)
        w = torchaudio.functional.resample(torch.from_numpy(w.mean(1)), s, sr)
        if not 1 <= len(w) / sr <= a.max_seconds:
            continue
        w = w[: len(w) // tok.config.hop_length * tok.config.hop_length]
        with torch.inference_mode():
            codes = tok.encode(w[None, None].to("cuda")).audio_codes[0].cpu().clone()
        data[it["split"]].append({"audio_tokens": codes, "label": {"text": it["text"], "language_id": "mn"}})
    assert data["train"] and data["val"], "needs train and val clips"
    m.audio_tokenizer = None
    del tok
    torch.cuda.empty_cache()
    m.requires_grad_(False)
    layers = inject(m, a.rank, 2 * a.rank, 0.05)
    m.llm.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    params = [p for p in m.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01)

    def lr_at(s):
        return min(1, (s + 1) / max(1, a.steps // 20)) * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * s / a.steps)))
    make = lambda drop, prompt, mask: OmniVoiceSampleProcessor(m.text_tokenizer, m.config.num_audio_codebook, m.config.audio_mask_id, prompt, mask, drop, 1.0, 0.0, 0.0, 0.0)
    train_p, val_p = make(0.1, (0.0, 0.3), (0.0, 1.0)), make(0.0, (0.2, 0.2), (0.5, 0.5))

    def loss_of(x, proc):
        b = proc(x)
        return m(input_ids=b["input_ids"][None].cuda(), audio_mask=b["audio_mask"][None].cuda(), labels=b["labels"][None].cuda(),
                 attention_mask=torch.ones(1, 1, b["length"], b["length"], dtype=torch.bool, device="cuda")).loss

    def validate():
        m.eval()
        st, cs = random.getstate(), torch.random.get_rng_state()
        random.seed(0)
        torch.manual_seed(0)  # same masks every time
        with torch.no_grad():
            v = [float(loss_of(x, val_p)) for x in data["val"] for _ in range(3)]
        random.setstate(st)
        torch.random.set_rng_state(cs)
        m.train()
        return round(sum(v) / len(v), 4)
    start, best = 0, None
    if a.resume and (a.out / "state.pt").exists():
        s = torch.load(a.out / "state.pt", weights_only=True)
        m.load_state_dict(s["lora"], strict=False)
        opt.load_state_dict(s["opt"])
        start, best, log["history"] = s["step"], s["best"], json.loads(s["history"])
        if "rng" in s:  # the same clips and masks as if it had never stopped
            v, st, g = json.loads(s["rng"])
            random.setstate((v, tuple(st), g))
            torch.random.set_rng_state(s["rng_cpu"])
            torch.cuda.set_rng_state(s["rng_gpu"])
    torch.cuda.reset_peak_memory_stats()
    first = validate()
    best = first if best is None else best
    report(status="training", step=start, clips={k: len(v) for k, v in data.items()}, layers=layers, trainable=sum(p.numel() for p in params), val_before=log.get("val_before", first), best=best)
    print(f"clips {len(data['train'])}/{len(data['val'])} layers {layers} trainable {sum(p.numel() for p in params):,} val before {first}", flush=True)
    t0, run = time.time(), json.loads(s["run"]) if a.resume and start and "run" in s else []

    def save(n):
        f = a.out / "state.tmp"
        torch.save({"lora": lora_state(m), "opt": opt.state_dict(), "step": n, "best": best, "history": json.dumps(log["history"]), "run": json.dumps(run),
                    "rng": json.dumps(random.getstate()), "rng_cpu": torch.random.get_rng_state(), "rng_gpu": torch.cuda.get_rng_state()}, f)
        f.replace(a.out / "state.pt")  # a crash while writing keeps the previous state
    for step in range(start, a.steps):
        if (a.out / "PAUSE").exists() and not (a.out / "STOP").exists():  # the GPU must cool down: state on disk first, then rest
            save(step)
            t1 = time.time()
            report(status="paused", step=step, paused_why=(a.out / "PAUSE").read_text(encoding="utf-8"))
            while (a.out / "PAUSE").exists() and not (a.out / "STOP").exists():
                time.sleep(0.5)
            t0 += time.time() - t1  # resting is not training time
            report(status="training", rested_s=round(log.get("rested_s", 0) + time.time() - t1))
        if (a.out / "STOP").exists():
            (a.out / "STOP").unlink()
            if step > start:
                save(step)
            report(status="stopped", step=step)
            break
        for g in opt.param_groups:
            g["lr"] = a.lr * lr_at(step)
        for _ in range(a.accum):
            l = loss_of(random.choice(data["train"]), train_p)
            (l / a.accum).backward()
            run.append(float(l))
        if not math.isfinite(run[-1]):
            report(status="failed", error="Сургалт тогтворгүй болсон (алдаа тоо биш утга болов)")
            sys.exit(3)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        n = step + 1
        if n % 5 == 0:
            report(step=n, sec_per_step=round((time.time() - t0) / (n - start), 2), eta_s=round((time.time() - t0) / (n - start) * (a.steps - n)))
        if n % 25 == 0 or n == a.steps:
            v = validate()
            log["history"].append({"step": n, "train": round(sum(run) / len(run), 4), "val": v})
            run = []
            if v < best or not (a.out / "adapter.safetensors").exists():
                best = min(v, best)
                save_file(lora_state(m), str(a.out / "adapter.safetensors"), metadata={"rank": str(a.rank), "alpha": str(2 * a.rank), "step": str(n)})
            keep = a.out / "checkpoints"
            keep.mkdir(exist_ok=True)
            save_file(lora_state(m), str(keep / f"{n:04d}.safetensors"), metadata={"rank": str(a.rank), "alpha": str(2 * a.rank), "step": str(n)})
            vals = {h["step"]: h["val"] for h in log["history"]}
            files = sorted(keep.glob("*.safetensors"))
            for f in sorted(files[:-1], key=lambda f: vals.get(int(f.stem), 9))[7:]:  # the latest and the 7 best, 40 MB each
                f.unlink()
            save(n)
            sec = (time.time() - t0) / (n - start)
            report(step=n, best=best, sec_per_step=round(sec, 2), peak_vram_gb=round(torch.cuda.max_memory_allocated() / 1024**3, 2), eta_s=round(sec * (a.steps - n)))
            print(log["history"][-1], f"{sec:.2f} s/step peak {log['peak_vram_gb']} GB", flush=True)
    else:
        report(status="done", improved=best < log["val_before"])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        o = Path(sys.argv[sys.argv.index("--out") + 1]) / "progress.json"
        d = json.loads(o.read_text(encoding="utf-8"))
        full = isinstance(e, torch.cuda.OutOfMemoryError)
        d.update(status="failed", error="GPU-ийн санах ой хүрэлцсэнгүй. Богино бичлэг ашиглах эсвэл бусад програмаа хаана уу." if full else f"Сургалт алдаа өглөө: {str(e)[:200]}")
        o.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        raise
