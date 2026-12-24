# HARDWARE REPORT — MONGOL VOICE STUDIO

Шалгасан огноо: 2026-12-24. Бүх утгыг PowerShell командаар бодитоор уншсан (таамаг биш).

## Төхөөрөмж

| Үзүүлэлт | Утга | Эх сурвалж |
|---|---|---|
| OS | Windows 11 Pro 10.0.22631 | системийн мэдээлэл |
| CPU | Intel Core i5-10400F @ 2.90GHz (6 цөм / 12 thread) | `Win32_Processor` |
| RAM | 15.9 GB | `Win32_ComputerSystem` |
| GPU | NVIDIA GeForce GTX 1660 (Turing TU116, tensor core-гүй) | `nvidia-smi` |
| VRAM | 6144 MiB (нийт), ~947 MiB desktop/апп-ууд эзэлсэн → ~5 GB чөлөөтэй | `nvidia-smi` |
| NVIDIA driver | 610.88 (CUDA UMD 13.3) | `nvidia-smi` |
| Disk C: | 103.6 GB чөлөөтэй / 361.2 GB ашигласан | `Get-PSDrive` |

> Тэмдэглэл: `Win32_VideoController.AdapterRAM` нь 4 GB гэж харуулдаг — энэ бол 32-bit талбарын алдартай хязгаар. Бодит VRAM = 6 GB (`nvidia-smi`).

## GPU боломжийн дүгнэлт (GTX 1660)

- **BF16**: техник хангамжаар дэмжигдэхгүй (Ampere+ шаардлагатай) → ашиглахгүй.
- **FlashAttention 2**: Ampere+ шаардлагатай → ашиглахгүй.
- **FP16**: ажилладаг (tensor core-гүй тул хурдасгал бага). VoiceStudio анхдагчаар CUDA дээр float16 сонгодог (`omnivoice/utils/dtype.py`).
- **FP32**: 6 GB-д OmniVoice (0.6B) багтана, гэхдээ VRAM ихэсгэнэ. Бодит харьцуулалтыг `BENCHMARK_REPORT.md`-д хийнэ.
- **CUDA Toolkit**: шинээр суулгах шаардлагагүй — PyTorch wheel өөрийн CUDA runtime-тэй.

## Програм хангамж

| Хэрэгсэл | Төлөв |
|---|---|
| Python (system) | 3.14.0 (default `py`), 3.13.17 (`python` PATH) |
| Python (VoiceStudio venv) | 3.11.16 — uv-ээр удирдагддаг, `torch 2.8.0+cu128`, `torch.cuda.is_available() = True` |
| Git | 2.51.0.windows.1 |
| Node.js / npm | 22.19.0 / 10.9.3 |
| pnpm / bun / uv (PATH) | байхгүй (uv нь VoiceStudio дотроо bundled) |
| FFmpeg (PATH) | байхгүй — VoiceStudio өөрийн ffmpeg.exe-г `data\media_tools` дотор суулгасан |
| winget | байгаа |
| Ollama / llama.cpp | байхгүй |
| yt-dlp | байхгүй |
| Visual C++ 2022 x64 runtime | 14.51.36247 |
| CUDA Toolkit | суугаагүй (шаардлагагүй) |

## Одоо байгаа VoiceStudio суулгалт

- Апп: **VoiceStudio 0.5.7** (`%LOCALAPPDATA%\Programs\VoiceStudio`). Upstream хамгийн сүүлийн stable: **v0.6.2** (2026-12-22).
- Идэвхтэй runtime root: `...\OneDrive\Desktop\youtube\VoiceStudio` (`%APPDATA%\VoiceStudio\runtime-location.json`).
- `%APPDATA%\VoiceStudio\runtime` дотор `.runtime-installing` тэмдэгтэй дуусаагүй хуучин runtime байна (~0.3 GB+). Устгаагүй — хэрэглэгчийн шийдвэр.
- Analytics: `analytics_enabled: false` (prefs.json) ✅
- Log-оос: OmniVoice model GPU дээр амжилттай ачаалагдсан, нэг generation бодитоор дууссан (synthesis 60.5 сек).

### Татсан model-ууд (нийт 18.2 GB, HF cache формат)

| Model | Зориулалт |
|---|---|
| `k2-fsa/OmniVoice` (rev `c5fdb5cc…`) | TTS (2.45 GB + audio tokenizer 0.8 GB) |
| `Systran/faster-whisper-large-v3` | ASR |
| `csukuangfj/sherpa-onnx-whisper-tiny` | dictation ASR |
| `csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` | dictation ASR |
| `facebook/nllb-200-distilled-600M` | орчуулга (mn = `khk_Cyrl`) |

Бусад HF cache: `~\.cache\huggingface\hub\models--microsoft--wavlm-base-plus-sv`.

## Эрсдэл ба зөвлөмж

1. **OneDrive дотор 18 GB model + venv.** OneDrive sync нь том файл, олон жижиг venv файл дээр удаашрал, "Files On-Demand" үед файл offline болох эрсдэлтэй. Зөвлөмж: model болон runtime-ийг `C:\MVS_DATA` гэх мэт OneDrive-аас гадуур зөөх. **Хэрэглэгчийн зөвшөөрлөөр л** хийнэ.
2. Шинэ төслийн model/voice/audio файлуудыг Git болон OneDrive-д оруулахгүй (`.gitignore`).
3. RAM 16 GB: TTS + ASR (large-v3) + local LLM зэрэг ачаалахгүй — engine load/unload удирдлага заавал.
