"""CPU worker: translation into Mongolian with NLLB-200-distilled-600M (Meta, CC-BY-NC 4.0, already in the VoiceStudio model cache).
stdin: JSON {"model": dir, "source": "en", "texts": [...]}   stdout: last line = JSON [translation, ...]
The checkpoint is a .bin file, so it is read with weights_only (no code can run)."""
import json
import os
import re
import sys

os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="")
CODES = {"en": "eng_Latn", "ru": "rus_Cyrl", "ko": "kor_Hang", "ja": "jpn_Jpan", "zh": "zho_Hans", "de": "deu_Latn", "fr": "fra_Latn", "es": "spa_Latn", "kk": "kaz_Cyrl", "tr": "tur_Latn", "mn": "khk_Cyrl"}


def main() -> None:
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    j = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if j["source"] not in CODES:
        raise SystemExit("unsupported language")
    tok = AutoTokenizer.from_pretrained(j["model"], src_lang=CODES[j["source"]])
    m = AutoModelForSeq2SeqLM.from_pretrained(j["model"], dtype=torch.float32, weights_only=True).eval()
    out, bos = [], tok.convert_tokens_to_ids(CODES[j.get("target", "mn")])
    for t in j["texts"]:
        parts = [p for p in re.split(r"(?<=[.!?…。？！])\s*", t.strip()) if p.strip()]  # the model was trained on single sentences
        got = []
        for p in parts:
            x = tok(p, return_tensors="pt", truncation=True, max_length=400)
            with torch.inference_mode():
                y = m.generate(**x, forced_bos_token_id=bos, num_beams=4, max_new_tokens=min(400, 3 * x.input_ids.shape[1] + 20), no_repeat_ngram_size=4)
            got.append(tok.batch_decode(y, skip_special_tokens=True)[0].strip())
        out.append(" ".join(got))
    print(json.dumps(out, ensure_ascii=False))


main()
