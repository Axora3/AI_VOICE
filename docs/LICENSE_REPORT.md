# LICENSE REPORT

Огноо: 2026-12-24. Хууль зүйн зөвлөгөө биш. Эх сурвалжийн текстийг уншсан дүгнэлт. **"Тодорхойгүй" бол зөвшөөрөл гэж үзэхгүй.** Дэлгэрэнгүй хүснэгт: [MODEL_LICENSES.md](MODEL_LICENSES.md).

## 1. Энэ компьютер дээр ашиглаж буй бүх model

| Model | Revision | Хэмжээ | Зориулалт | GPU/CPU | Лиценз | Арилжаа | Эх сурвалжийг уншсан |
|---|---|---|---|---|---|---|---|
| k2-fsa/OmniVoice | c5fdb5cc | 3.26 GB | TTS (үндсэн engine) | GPU FP32 ~3.3 GB VRAM | Weights CC-BY-NC; код Apache-2.0; tokenizer Higgs Audio 2 + Llama 3 | ❌ | Model card ✓ |
| Systran/faster-whisper-large-v3 | edaa852e | 3.1 GB | ASR (CER шалгалт) | CPU int8 | MIT | ✅ | VoiceStudio record |
| microsoft/wavlm-base-plus-sv | feb593a6 | 405 MB | Speaker similarity | CPU | CC-BY-SA 3.0 (UniSpeech LICENSE) | ✅ (attribution + ShareAlike) | LICENSE ✓ |
| bayartsogt/wav2vec2-large-xlsr-mongolian | b615fb88 | 1.26 GB | Монгол ASR (CER шалгалт) | GPU/CPU | Apache-2.0 | ✅ | Model card ✓ |
| speechbrain/spkrec-ecapa-voxceleb | 0f99f2d0 | 90 MB | Speaker similarity cross-check | CPU | Apache-2.0 | ✅ | Model card ✓ |
| facebook/nllb-200-distilled-600M | f8d333a0 | (VoiceStudio-д суусан, MVS ашиглаагүй) | Орчуулга | — | CC-BY-NC-4.0 | ❌ | VoiceStudio record |

Энэ session-д шинээр татсан model: **WavLM (405 MB)**, **Монгол wav2vec2 (1.26 GB)** (хоёуланг нь хэрэглэгч зөвшөөрсөн) ба **ECAPA (90 MB, хэрэглэгч ECAPA cross-check хийхийг тусгайлан хүссэн)**. WavLM, ECAPA зөвхөн CPU дээр; wav2vec2 зөвхөн үнэлгээний script-д ашиглагдана.

## 2. Аппликэйшний код

| Хэсэг | Лиценз | Тэмдэглэл |
|---|---|---|
| MONGOL VOICE STUDIO (`mn_layer/`, `server/`, `frontend/`, `scripts/`) | Хэрэглэгчийн өөрийн код (лиценз сонгоогүй) | `omnivoice` package (Apache-2.0)-ийг import хийдэг. VoiceStudio-ийн AGPL кодыг хуулаагүй, өөрчлөөгүй |
| VoiceStudio runtime (venv, `omnivoice` package) | AGPL-3.0 / Apache-2.0 | Дахин ашиглана, түгээхгүй |
| FFmpeg (VoiceStudio bundled) | LGPL/GPL | Subprocess-оор дууддаг |

> AGPL: MVS нь VoiceStudio-ийн AGPL backend-ийг ажиллуулдаггүй, зөвхөн Apache-2.0 `omnivoice` package-ийг ашигладаг. Хэрэв ирээдүйд VoiceStudio-ийн backend кодыг хуулж эсвэл өөрчилж, сүлжээгээр бусдад үйлчилбэл бүх эх кодыг AGPL-ээр нээх ёстой.

## 3. Хоолой (voice) эрх

| Төрөл | Тоо | Эрх | Арилжаа |
|---|---|---|---|
| OmniVoice voice design (синтетик) | VOICE_INVENTORY.json-г үз | Бодит хүн биш. Гаралт нь OmniVoice-ийн CC-BY-NC нөхцөлтэй | ❌ |
| Хэрэглэгчийн clone | 0 (одоогоор) | `consent = own / owner_permission` заавал | ❌ (engine CC-BY-NC) |
| VoiceStudio Gallery (YouTube) | 0, ашиглахгүй | Эзэмшигчийн зөвшөөрөлгүй | — |
| Nomad Labs | 0, хориглосон | Proprietary | — |

## 4. Арилжааны (TOON ARCHIVE, monetized YouTube) дүгнэлт

**BLOCKED_LICENSE.** Монгол хэл дэмждэг, арилжааны хэрэглээг баталгаатай зөвшөөрсөн open-weight TTS model олдсонгүй. Studio дараах гурван газарт хориглодог (бодитоор шалгасан, 403):
- `/api/generate` болон `/api/dialogue` (`commercial=true`)
- `/api/history/{id}/bundle?commercial=true`

Боломжит гарц (хэрэглэгчийн шийдвэр):
1. OmniVoice-ийн эзэмшигчээс (k2-fsa / Xiaomi) арилжааны лиценз асуух.
2. Apache-2.0 multilingual model-ийг Монгол хэлэнд fine-tune хийх. VoxCPM2 2B нь 6 GB VRAM дээр сургахад багтахгүй байх магадлалтай.
3. Шинэ permissive Монгол TTS гарахыг хянах.

## 5. Attribution (заавал)
- "OmniVoice by Han Zhu et al. (k2-fsa)", "Built with Llama" (tokenizer). TOON bundle-ийн `LICENSE.txt`-д автоматаар бичигддэг.
- WavLM: "Microsoft UniSpeech / WavLM, CC BY-SA 3.0".
- SpeechBrain ECAPA: Apache-2.0.
