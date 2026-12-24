# MONGOL VOICE STUDIO

Монгол хэлний local-first AI дуу хоолой үүсгэх студи. Интернэтгүй ажиллана. Login, credit, төлбөр байхгүй.

> **Лиценз:** ихэнх хоолой OmniVoice загвараар (CC-BY-NC) ярьдаг тул орлоготой видеонд **ашиглаж болохгүй**. Монгол VITS хоолойн эрхийг ашиглахын өмнө шалгах шаардлагатай. Дэлгэрэнгүй: [V22_COMMERCIAL_AUDIT](docs/V22_COMMERCIAL_AUDIT.md).

| Студи | Хоолойн сан | Аудио засварлагч |
|---|---|---|
| ![Студи](docs/screenshots/v22/studio_1600x900.jpg) | ![Хоолойн сан](docs/screenshots/v22/voices_1600x900.jpg) | ![Аудио засварлагч](docs/screenshots/v22/editor_1600x900.jpg) |

*Ажиллаж буй програмын зураг (2026-12-25).*

## Юу хийдэг вэ

- Монгол бичвэрээс WAV, MP3, FLAC. Тоо, огноо, мөнгө, товчлол, гадаад үгийг Монголоор уншина
- 203 ялгаатай хоолой, 4 хүртэл хоолойг нэрийг нь нууж харьцуулах, хоолой хувилах, бүтээх, өөрийн хоолойг сургах: бичлэгийн тоо, хуваариа өөрөө тохируулна
- Хоёр загвар: OmniVoice (GPU, чанартай), Монгол VITS (CPU, төрөлх аялга). Хоолой сонгоход автоматаар солигдоно
- Урт бичвэр: түр зогсоох, үргэлжлүүлэх, зөвхөн дутуу хэсгийг дахин үүсгэх
- Олон яригч, багц, 1–4 хувилбарыг зэрэгцүүлж сонсох
- Өгүүлэмжийн timeline: нэг хэсгийг засахад бусад нь яг хэвээр, буцаах боломжтой
- Ухаалаг тохиргоо, хуваарь, дууссан хугацааны тооцоо, чанарын хуудас, GPU-ийн халалтаас хамгаалах
- Аудио засварлагч, үг бүрийн хугацаатай хадмал, видеонд дуу оруулах (яриа таних, яригч ялгах, ноорог орчуулга)
- TOON ARCHIVE: үзэгдэл, бүлэг, дүрээр өгүүлэмж хийж, HyperFrames, Remotion төсөл болгож татах
- Туслах: интернэтгүй загвар (нэмэлт 2.8 GB) эсвэл ChatGPT гараар. Өнгө аяс, уншлага, найруулга, зөв бичих
- Төсөл: загвар, хуулбар, нэг файл болгож зөөх
- Монгол, англи интерфейс, бараан ба цайвар горим

Юу ажилладаггүй вэ: сангийн хоолойд уур, гуниг өгөх (өөрийн хоолойд жишээ бичлэгээр болно), найдвартай орчуулга. Төлөв бүр нотолгоотойгоо: [V23_FEATURE_MATRIX](docs/V23_FEATURE_MATRIX.md). Хэрхэн ашиглах: [гарын авлага](docs/USER_GUIDE_MN.md), [хоолойгоо бичих заавар](docs/V23_RECORDING_GUIDE_MN.md).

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

Хөтөч дээр `http://127.0.0.1:3910` нээгдэнэ. Аудио, хоолой Git-д ордоггүй тул шинэ компьютерт сан хоосон эхэлнэ. Хуучнаасаа `Backup-Studio.ps1`, `Restore-Studio.ps1`-ээр зөөнө. Зогсоохдоо `Stop-Studio.cmd`.

Нэмэлт загварууд (заавал биш): Монгол VITS 250 MB, туслах 2.8 GB, Монгол яриа таних 3.1 GB, яриаг хөгжмөөс салгах 84 MB. «Загварын удирдлага» хуудаснаас татна, эсвэл:

```powershell
& (& .\scripts\find-python.ps1) scripts\fetch_vits.py
```
```powershell
& (& .\scripts\find-python.ps1) scripts\fetch_llm.py
```

Бусад script: `Diagnose-Studio.ps1`, `Backup-Studio.ps1 [-IncludeAudio]`, `Restore-Studio.ps1 -Zip <file>`.

## Бүтэц

```
mn_layer/    Монгол хэлний давхарга (normalize, numbers, chunker, tags, dictionary), engine-ээс хамааралгүй
server/      FastAPI local API (127.0.0.1), engine adapter, job queue, SQLite
frontend/    Монгол UI (vanilla JS, build шаардлагагүй, offline)
scripts/     engine proof, benchmark, ASR/CER, voice gate, longform тест
tests/       pytest (scripts/run_tests.py), JS тест
docs/        тайлангууд
data/        (git-д орохгүй) DB, хоолой, гаралт
```

## Troubleshooting

- **"Backend холбогдохгүй"**: `logs\server.log`-ийг харна уу, эсвэл `Diagnose-Studio.ps1` ажиллуулна.
- **Удаан**: «Чанар»-ыг Хурдан болгоно. FP16-г бүү ашигла, GTX 16xx дээр 3.8× удаан.
- **GPU санах ой (OOM)**: студи хүлээж, хэсгийг жижиглэж, эцэст нь CPU руу шилжинэ. [V22_PERFORMANCE](docs/V22_PERFORMANCE.md)
- **API**: `http://127.0.0.1:3910/docs` (OpenAPI).

## Attribution

- [VoiceStudio](https://github.com/debpalash/VoiceStudio) (AGPL-3.0). Runtime болон `omnivoice` package-ийг дахин ашигласан.
- [OmniVoice](https://github.com/k2-fsa/OmniVoice) by Han Zhu et al.: код Apache-2.0, weights CC-BY-NC. Audio tokenizer нь Boson AI Higgs Audio 2 болон Meta Llama 3 нөхцөлтэй ("Built with Llama").
- Хоолойн донорууд: [kyutai/tts-voices](https://huggingface.co/kyutai/tts-voices) voice-donations (CC0). CSTR VCTK Corpus, University of Edinburgh ([CC BY 4.0](https://datashare.ed.ac.uk/handle/10283/3443)).
- Монгол яриа таних: [BuzzASR/mongolian](https://huggingface.co/BuzzASR/mongolian) (MIT). Ноорог орчуулга: NLLB-200 (CC-BY-NC).
- Монгол VITS: [Bokhbat/mongolian-vits-tts](https://huggingface.co/Bokhbat/mongolian-vits-tts), [almas/mn-tts](https://github.com/almas/mn-tts) (Apache-2.0), Mozilla Common Voice (CC0).
- Qwen3.5-4B (Apache-2.0), [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT).
- Onest фонт (OFL), Faster-Whisper large-v3 (MIT), FFmpeg.
