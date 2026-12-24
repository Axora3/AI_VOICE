# MODEL LICENSES — MONGOL VOICE STUDIO

Шалгасан огноо: 2026-12-24. Эх сурвалж: upstream model card-ууд (HTTP-ээр уншсан) + VoiceStudio-ийн `backend/config/model_licenses.json`.
**"Тодорхойгүй" = зөвшөөрөл биш.** Commercial-safe filter нь зөвхөн `commercial = ✅ VERIFIED` model/voice-ийг арилжааны горимд сонгохыг зөвшөөрнө.

## TTS — Монгол хэл дэмждэг

| Model | Repo / Version | Монгол | Код лиценз | Weights лиценз | Арилжаа | Non-commercial | Attribution | Verification |
|---|---|---|---|---|---|---|---|---|
| OmniVoice | `k2-fsa/OmniVoice` rev `c5fdb5cc` (суусан) | ✅ `mn` (lang_map) — бодит WAV үүсгэсэн | Apache-2.0 | **CC-BY-NC** (хувилбар заагаагүй) + audio tokenizer: Boson Higgs Audio 2 + Meta Llama 3 нөхцөл | ❌ | ✅ | Han Zhu et al.; Boson AI; "Built with Llama" | Model card уншсан |
| OmniVoice GGUF | `Serveurperso/OmniVoice-GGUF` | ✅ (ижил weights) | — | CC-BY-NC-4.0 + Higgs + Llama | ❌ | ✅ | дээрхтэй ижил | VoiceStudio record |
| Khalkha LoRA | `khanddorj/omnivoice-khalkha-lora` (108 MB adapter) | ✅ нэг эрэгтэй өгүүлэгч | Тодорхойгүй (repo-д LICENSE байхгүй) | **CC-BY-NC-4.0** | ❌ | ✅ | khanddorj; MBSpeech | Model card уншсан; татаагүй |
| Meta MMS TTS | `facebook/mms-tts-khk` / `mms-tts-mon` | ✅ (нэрээр) | — | Тодорхойгүй — card HTTP 401, уншиж чадаагүй | ❓ (баталгаажаагүй → ❌ гэж үзнэ) | ❓ | — | **UNVERIFIED** |

## TTS — Арилжааны зөвшөөрөлтэй (Apache-2.0) боловч Монгол хэл **жагсаагдаагүй**

| Model | Лиценз | Хэлүүд | Тэмдэглэл |
|---|---|---|---|
| `openbmb/VoxCPM2` (2B) | Apache-2.0 | 30 хэл, mn байхгүй | Russian байгаа — кирилл уншина гэсэн үг биш, Монгол дуудлага шалгаагүй |
| `OpenMOSS-Team/MOSS-TTS-v1.5` (~8B) | Apache-2.0 | 31 хэл, mn байхгүй | 6 GB VRAM-д багтахгүй байх магадлалтай |
| `dots-studio/dots.tts-soar` (2B) | Apache-2.0 | жагсаалтгүй | — |
| `netease-youdao/Confucius4-TTS` | Apache-2.0 | 14 хэл, mn байхгүй | — |
| `IndexTeam/IndexTTS-2.5` | bilibili model license (custom) | 5 хэл | арилжааны эрх тодорхойгүй |

> **Чухал дүгнэлт:** Phase 0-ийн байдлаар **Монгол хэл дэмждэг, арилжааны хэрэглээг баталгаатай зөвшөөрсөн open-weight TTS model олдсонгүй.**
> TOON ARCHIVE (monetized YouTube)-д OmniVoice-ийн гаралтыг ашиглах нь CC-BY-NC нөхцөлтэй зөрчилдөнө гэж үзнэ.
> Commercial-safe горимд одоогоор сонгох боломжтой TTS engine = **0**. Боломжит гарц:
> 1. Apache-2.0 multilingual model-ийг (жишээ нь VoxCPM2) **өөрийн хоолой + MIT dataset**-ээр Монгол хэлэнд fine-tune хийх (GTX 1660-д багтах эсэх — BLOCKED_HARDWARE байх магадлалтай).
> 2. Model эзэмшигчээс арилжааны лиценз авах (хэрэглэгчийн шийдвэр).
> 3. Монгол хэлтэй permissive model гарахыг хүлээж, catalog-ийг үе үе шалгах.

## ASR / Alignment / Audio tools

| Model / Tool | Лиценз | Арилжаа | Тэмдэглэл |
|---|---|---|---|
| `Systran/faster-whisper-large-v3` (суусан) | MIT | ✅ (код/weights MIT) | Монгол ASR чанар — Phase 1-д хэмжинэ |
| `bayartsogt/wav2vec2-large-xlsr-mongolian` | Apache-2.0 | ✅ | Common Voice mn, WER 45.82% (self-reported) — CER cross-check-д ашиглах боломжтой |
| `sonsyo/sonsyo-whisper-mn-ct2` | Тодорхойгүй (model card байхгүй) | ❌ (тодорхойгүй) | Ашиглахаас өмнө эзэмшигчээс тодруулах |
| `speechbrain/spkrec-ecapa-voxceleb` | Apache-2.0 | ✅ | Speaker similarity |
| `snakers4/silero-vad` | MIT (repo) | ✅ | README badge дээр CC BY-NC гэсэн зөрүүтэй текст байгаа — model файлын лицензийг суулгахаас өмнө дахин шалгана |
| `facebook/nllb-200-distilled-600M` (суусан) | CC-BY-NC-4.0 | ❌ | Dubbing орчуулга — арилжааны горимд хэрэглэгч өөрөө орчуулна |
| FFmpeg (VoiceStudio bundled) | LGPL/GPL (build-ээс хамаарна) | ✅ (хэрэглээ) | — |
| yt-dlp | Unlicense | ✅ | Зөвхөн эзэмшигчийн зөвшөөрөлтэй видео |
| Demucs | MIT | ✅ | — |

## Dataset

| Dataset | Лиценз | Агуулга | Тэмдэглэл |
|---|---|---|---|
| `btsee/mbspeech-mn` | MIT (HF tag) | ~3k мөр, нэг эрэгтэй өгүүлэгч, Библийн орчуулгын текст | Хоолойн эзэмшигчийн voice consent тодорхойгүй — dataset лиценз нь хоолой хувилах зөвшөөрөл биш |

## Upstream application code

| Component | Лиценз |
|---|---|
| VoiceStudio (backend, electron, native) | AGPL-3.0-only |
| `omnivoice` Python package | Apache-2.0 |

## V2-д нэмэгдсэн

| Зүйл | Лиценз | Хэрэглээ |
|---|---|---|
| kyutai/tts-voices, `voice-donations`, хувилбар `323332d3` | CC0 | Хандивласан хоолой. Гаралт нь OmniVoice-ийн CC-BY-NC хязгаартай хэвээр |
| bayartsogt/wav2vec2-large-xlsr-mongolian | Apache-2.0 | Дуудлага шалгах, хадмал тааруулах. Аудио үүсгэхэд оролцохгүй |
| Onest фонт | SIL OFL 1.1 (`frontend/fonts/OFL-Onest.txt`) | Интерфейс |
| Bokhbat/mongolian-vits-tts `61ec0fb0` | Apache-2.0, өгөгдөл Common Voice гэж скриптэд бичсэн, албан ёсоор зарлаагүй | Монгол яригч. Арилжааны эрхийг шалгах шаардлагатай, [аудит](V22_COMMERCIAL_AUDIT.md) |
| almas/mn-tts `tts-vits-round2` | Apache-2.0, өгөгдөл Common Voice гэж скриптэд бичсэн, албан ёсоор зарлаагүй | Монгол яригч. Арилжааны эрхийг шалгах шаардлагатай, [аудит](V22_COMMERCIAL_AUDIT.md) |
| unsloth/Qwen3.5-4B-GGUF `e87f1764` | Apache-2.0 | Интернэтгүй туслах |
| llama.cpp `b13688` | MIT | Туслахыг ажиллуулах программ |

## V2.2-т нэмсэн

| Эх сурвалж | Лиценз | Юунд |
|---|---|---|
| [BuzzASR/mongolian](https://huggingface.co/BuzzASR/mongolian) | MIT | Монгол яриа таних, чанарын бие даасан шалгалт. Гаралтын аудиод ордоггүй |
| NLLB-200 distilled 600M (VoiceStudio-гийн суусан cache-ээс уншина) | CC-BY-NC-4.0 | Ноорог орчуулга. **Арилжаанд болохгүй** |
| VCTK, [Corpus for CSTR Voice Cloning Toolkit](https://datashare.ed.ac.uk/handle/10283/3443) | CC BY 4.0 | 106 хүний жишээ бичлэг. Эх сурвалжийг дурдах шаардлагатай: University of Edinburgh, CSTR. Гаралт нь OmniVoice-ийн CC-BY-NC хязгаартай хэвээр |
| [Expresso](https://speechbot.github.io/expresso/) | CC-BY-NC-4.0 | Зөвхөн яригч ялгах хэмжилтэд. Хоолой болгоогүй, программд ордоггүй |

11 дууны эффектийг программ өөрөө тооцоолж гаргадаг, гадны файл ашиглаагүй.
