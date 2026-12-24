# BENCHMARK REPORT — OmniVoice on GTX 1660 (6 GB)

Огноо: 2026-12-24 · Script: `scripts/bench_omnivoice.py` · Түүхий өгөгдөл: `samples/bench/results.json`
Бичвэр: 125 тэмдэгт Монгол үлгэрийн 2 өгүүлбэр · `language="mn"` · auto voice · seed 1234 · warmup хийсний дараа хэмжсэн.
Тэмдэглэл: хэмжилтийн үеэр CPU дээр Whisper ASR зэрэг ажиллаж байсан (хоёр dtype-д адил нөхцөл).

| dtype | num_step | speed | Model load (с) | Үүсгэх (с) | Аудио (с) | **RTF** | Peak VRAM (GB) |
|---|---|---|---|---|---|---|---|
| float16 | 32 | 1.0 | 36.1 | 38.02 | 6.79 | 5.60 | 2.16 |
| float16 | 16 | 1.0 | 36.1 | 19.27 | 7.09 | 2.72 | 2.16 |
| float16 | 8 | 1.0 | 36.1 | 9.70 | 7.61 | 1.27 | 2.16 |
| float16 | 32 | 0.85 | 36.1 | 49.19 | 7.92 | 6.21 | 2.16 |
| **float32** | **32** | 1.0 | 24.0 | **10.06** | 6.78 | **1.48** | 3.31 |
| float32 | 16 | 1.0 | 24.0 | 4.95 | 7.10 | 0.70 | 3.31 |
| float32 | 8 | 1.0 | 24.0 | 2.46 | 7.52 | 0.33 | 3.31 |
| float32 | 32 | 0.85 | 24.0 | 9.79 | 7.92 | 1.24 | 3.31 |

RTF = үүсгэх хугацаа / аудионы урт (1-ээс бага = бодит хугацаанаас хурдан).

## Дүгнэлт

1. **Энэ GPU дээр FP32 нь FP16-аас 3.8 дахин хурдан.** GTX 16xx (TU116) нь tensor core-гүй. Upstream-ийн "CUDA = float16" анхдагч тохиргоо энэ машинд тохирохгүй байна. Studio-ийн анхдагч dtype-ийг **float32** болгосон (`server/engine.py`, `config/studio.json`-аар өөрчилж болно).
2. FP32 + 32 алхам: 1 минут аудио ≈ 1.5 минутад үүснэ. 40–60 минутын өгүүлэмж ≈ 60–90 минут.
3. FP32 + 16 алхам бодит хугацаанаас хурдан (RTF 0.70). Чанарын ялгааг сонсголын үнэлгээгээр шийднэ (`samples/index.html`).
4. VRAM: FP32 3.3 GB. 6 GB GPU-д TTS + desktop (~1 GB) багтана, гэхдээ өөр том model (LLM, Whisper GPU) зэрэг ачаалах зай бага.
5. `speed` параметр нь RTF-д бараг нөлөөлөхгүй, аудиог уртасгадаг.
6. Ачаалах хугацаа: 24–36 сек (OneDrive дээрх файлаас уншдаг).

## Studio дотор бодитоор хэмжсэн

- Эхний job (model ачаалалт + clone prompt + 5.9 сек аудио): нийт 56.6 сек (CPU ачаалалтай нөхцөлд).
- Урт бичвэрийн тест (10k+ тэмдэгт, 16 алхам): `samples/longform_report.json` (тайлан `TEST_REPORT.md`-д).

## Шалгаагүй / BLOCKED

| Хувилбар | Төлөв | Шалтгаан |
|---|---|---|
| OmniVoice GGUF (omnivoice.cpp) | BLOCKED_DEPENDENCY | Windows prebuilt binary байхгүй. Build хийхэд VS Build Tools + CUDA Toolkit/Vulkan SDK (~8–10 GB суулгалт) шаардлагатай → хэрэглэгчийн зөвшөөрөл хүлээж байна |
| CPU-only inference | Хэмжээгүй | `device=cpu` тохиргоо байгаа, benchmark дараагийн шатанд |
| Whisper GPU (ctranslate2) | BLOCKED_DEPENDENCY | ctranslate2 4.4.0 нь cuDNN 8 шаарддаг, venv-д cuDNN 9 байгаа. VoiceStudio-ийн venv-ийг эвдэхгүйн тулд CPU int8-ээр ажиллуулсан |
