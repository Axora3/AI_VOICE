# MONGOL VOICE STUDIO

Монгол хэлний local-first AI дуу хоолой үүсгэх студи. Интернэтгүй ажиллана. Login, credit, төлбөр байхгүй.

> **Лиценз анхааруулга:** Одоогийн TTS engine (OmniVoice) weights нь **CC-BY-NC** лицензтэй. Үүсгэсэн аудиог **арилжааны (monetized) зорилгоор ашиглахыг зөвшөөрөхгүй**. Studio-ийн арилжааны горим үүнийг хориглож, шалтгааныг харуулна. Дэлгэрэнгүй: [docs/MODEL_LICENSES.md](docs/MODEL_LICENSES.md).

| Студи | Олон яригч | Хоолойн сан |
|---|---|---|
| ![Студи](docs/screenshots/studio.jpg) | ![Олон яригч](docs/screenshots/multi_speaker.jpg) | ![Хоолойн сан](docs/screenshots/voice_library.jpg) |

*Бодит ажиллаж буй програмын screenshot (2026-12-24).*

## Юу ажилладаг вэ (бодитоор шалгасан)

- Монгол бичвэрээс бодит WAV / MP3 / FLAC үүсгэх (OmniVoice, GPU FP32)
- Монгол текст normalization: тоо, огноо, цаг, мөнгө, хувь, нэгж, утас, товчилсон үг, гадаад нэр (regression test-тэй)
- Дуудлагын толь: ерөнхий + төслийн, CSV/JSON импорт/экспорт
- 142 өнгө аясын tag, engine capability matrix-тай. Дэмжигдээгүй tag чангаар уншигдахгүй, анхааруулга гарна
- Урт бичвэр (10,000+ тэмдэгт): утгын chunk, chunk бүрийн явц, цуцлах, үргэлжлүүлэх, зөвхөн алдаатай chunk-ийг дахин үүсгэх
- Хоолойн сан: энэ компьютер дээр үүсгэсэн синтетик хоолойнууд, preview, шүүлтүүр, дуртай, quarantine
- Zero-shot хоолой хувилах (зөвшөөрлийн баталгаажуулалттай), voice design (хүйс/нас/өндөр/шивнээ)
- Түүх (SQLite), төслүүд, SRT/VTT/JSON (chunk түвшний цаг), 1–4 хувилбар үүсгэх
- ChatGPT-assisted өнгө аясын workflow (copy/paste, үг өөрчлөгдөөгүйг шалгана)

Бүрэн жагсаалт болон төлөв: [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md).

## Техник хангамж

Туршсан: Windows 11, i5-10400F, 16 GB RAM, GTX 1660 6 GB.
FP32 + 32 алхам ≈ RTF 1.5 (1 мин аудио ≈ 1.5 мин), FP32 + 16 алхам ≈ RTF 0.7. VRAM ≈ 3.3 GB. [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)

## Quick start

Шаардлага: [VoiceStudio](https://github.com/debpalash/VoiceStudio) суусан, OmniVoice model татагдсан байх. Studio нь түүний Python runtime болон model cache-ийг дахин ашиглана, давхар татахгүй.

```powershell
.\Setup-Studio.ps1
```
```powershell
.\Start-Studio.cmd
```

Хөтөч дээр `http://127.0.0.1:3910` нээгдэнэ. Зогсоохдоо `Stop-Studio.cmd`.

Бусад script: `Diagnose-Studio.ps1`, `Backup-Studio.ps1 [-IncludeAudio]`, `Restore-Studio.ps1 -Zip <file>`.

## Бүтэц

```
mn_layer/    Монгол хэлний давхарга (normalize, numbers, chunker, tags, dictionary), engine-ээс хамааралгүй
server/      FastAPI local API (127.0.0.1), engine adapter, job queue, SQLite
frontend/    Монгол UI (vanilla JS, build шаардлагагүй, offline)
scripts/     engine proof, benchmark, ASR/CER, voice gate, longform тест
tests/       pytest
docs/        тайлангууд
data/        (git-д орохгүй) DB, хоолой, гаралт
```

## Troubleshooting

- **"Backend холбогдохгүй"**: `logs\server.log`-ийг харна уу, эсвэл `Diagnose-Studio.ps1` ажиллуулна.
- **Удаан**: Тохиргоо → Inference алхам-ийг 16 болгоно. FP16-г бүү ашигла, GTX 16xx дээр 3.8× удаан.
- **GPU санах ой (OOM)**: job хадгалагдана → "Дахин оролдох". Chunk-ийн уртыг багасгана.
- **API**: `http://127.0.0.1:3910/docs` (OpenAPI).

## Attribution

- [VoiceStudio](https://github.com/debpalash/VoiceStudio) (AGPL-3.0). Runtime болон `omnivoice` package-ийг дахин ашигласан.
- [OmniVoice](https://github.com/k2-fsa/OmniVoice) by Han Zhu et al.: код Apache-2.0, weights CC-BY-NC. Audio tokenizer нь Boson AI Higgs Audio 2 болон Meta Llama 3 нөхцөлтэй ("Built with Llama").
- Faster-Whisper large-v3 (MIT), FFmpeg.
