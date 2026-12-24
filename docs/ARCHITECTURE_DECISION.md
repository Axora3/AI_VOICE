# ARCHITECTURE DECISION — MONGOL VOICE STUDIO

Төлөв: **ТӨСӨЛ (Phase 0)** — Phase 1 benchmark болон хэрэглэгчийн сонсголын үнэлгээний дараа баталгаажна.
Огноо: 2026-12-24

## Нөхцөл байдал (бодит шалгалтаас)

- VoiceStudio 0.5.7 энэ компьютер дээр аль хэдийн суусан, OmniVoice GTX 1660 дээр CUDA/FP16-аар бодитоор ажилладаг.
- Upstream stable: v0.6.2 (2026-12-22). v0.6.3-beta нь pre-release тул production base болгохгүй.
- Суусан backend (`project/backend`) дотор аль хэдийн байгаа модулиуд (router-ууд):
  `generation`, `tts_stream`, `batch`, `longform_jobs`, `audiobook`, `projects`, `project_bundles`,
  `profiles` (voice profiles), `gallery`, `pronunciation`, `glossary`, `dub_*`, `exports`,
  `engines`, `model_licenses`, `openai_compat`, `system`, `events` (WebSocket), `settings`.
- Engine adapter-ууд: `omnivoice_subprocess`, **`omnivoice_gguf`** (CPU/Vulkan хурдасгах боломж), `whisper_cpp`, `cosyvoice_gguf`, `indextts`, `voxcpm2`, `pockettts`, гэх мэт.
- Хэрэглэгчийн UI-д шаардлагагүй хэсгүүд мөн байгаа: `auth`, `cloud_sync`, `marketplace`, `community`, `telephony_twilio`, `calls` — **манай frontend эдгээрийг ашиглахгүй, харуулахгүй**.

## Харьцуулалт

| Шалгуур | A. Fork + Монгол UI | B. VoiceStudio backend + шинэ frontend | C. Standalone, engine reuse |
|---|---|---|---|
| Reuse хэмжээ | Хамгийн их | Их (backend бүхэлдээ) | Бага (зөвхөн `omnivoice` package) |
| Windows ажиллагаа | Electron build + Rust native + bun шаардана → эрсдэлтэй | Аль хэдийн ажиллаж буй backend | Энгийн |
| Upstream шинэчлэл merge | Хүнд (том fork, UI зөрчилдөнө) | Хялбар (API түвшинд холбогдоно) | Өөрөө хариуцна |
| UI/UX эрх чөлөө | Upstream React бүтцэд баригдана | Бүрэн | Бүрэн |
| Paid/cloud/login элемент нуух | Код дотор устгах шаардлагатай | Frontend-д зүгээр л байхгүй | Байхгүй |
| GPU memory | Upstream удирдлага | Upstream удирдлага (GPU pool, load/unload) | Өөрөө бичнэ |
| AGPL-3.0 | Бүх өөрчлөлт AGPL | Backend AGPL хэвээр; frontend бол тусдаа client | Apache-2.0 код (omnivoice) |
| Хөгжүүлэлтийн хугацаа | Урт | **Дунд** | Feature бүрийг дахин бичих → урт |

## Шийдвэр: **B** (VoiceStudio backend + Монгол frontend + Монгол хэлний давхарга)

```
MONGOL VOICE STUDIO (frontend, Монгол UI)  ── HTTP/WS 127.0.0.1 ──▶  VoiceStudio backend (pinned)
        │                                                              │
        └── mn-layer (Python): normalizer, dictionary,                ├── OmniVoice (PyTorch FP16 / GGUF)
            chunker, emotion capability matrix,                       ├── ASR (faster-whisper / wav2vec2-mn)
            commercial-safe license filter                            └── SQLite (history, projects, voices)
```

Үндэслэл:
1. Энэ машин дээр бодитоор ажиллаж байгаа зүйлийг дахин ашиглана (REUSE BEFORE REBUILD).
2. Монгол хэлний логик (normalization, тоо → үг, dictionary) нь engine-ээс хамааралгүй тусдаа, regression test-тэй модуль байх ёстой → `mn-layer`.
3. Upstream-ийн auth/cloud/marketplace/Pro хэсгийг fork дотор "устгах" биш, манай UI-д огт холбохгүй.
4. Backend-ийг version pin хийж (одоо 0.5.7, туршилтын дараа v0.6.2 руу шилжих эсэхийг шийднэ) upstream шинэчлэлийг хяналттай авна.

## Бодит хэрэгжилт (Phase 2 шинэчлэл, 2026-12-24)

Хэрэгжүүлэх явцад **B-ийн хөнгөн хувилбар** сонгосон:

- VoiceStudio-ийн **runtime-ийг** (Python 3.11 venv, torch cu128) болон **`omnivoice` package-ийг** (Apache-2.0) in-process байдлаар шууд дахин ашигласан. Model cache-ийг давхар татаагүй.
- VoiceStudio-ийн FastAPI backend-ийг бүтнээр нь ажиллуулаагүй. Шалтгаанууд:
  1. Тусдаа data dir-тэй backend ажиллуулахад OmniVoice-ийн лицензийг дахин "accept" хийх шаардлагатай. Энэ бол хэрэглэгчийн шийдвэр.
  2. Хэрэглэгчийн VoiceStudio апп-ын DB-г (`omnivoice.db`) хуваалцахгүй байх.
  3. 6 GB VRAM-д хоёр backend нэг model-ийг давхар ачаалах эрсдэлтэй.
- Үүний оронд жижиг `server/` (FastAPI, 127.0.0.1:3910) нь Монгол хэлний давхарга (`mn_layer/`), job queue, SQLite, frontend-ийг хариуцна.
- VoiceStudio backend-ийн dubbing, ASR, alignment зэрэг модулийг дараагийн шатанд adapter-аар (HTTP, port 3900) холбох боломжтой хэвээр байна.

## Нээлттэй асуулт / Phase 1-ээр шалгах

- OmniVoice FP16 RTF ≈ 6 (GTX 1660) — хэт удаан. FP32, `num_step` бууруулах, GGUF engine-ийг benchmark хийнэ.
- Khalkha LoRA (CC-BY-NC-4.0, single male narrator, MBSpeech) нь upstream LoRA дэмжлэгтэй commit шаарддаг → суусан `omnivoice` хувилбарт LoRA ачаалах эсэхийг шалгана.
- Backend-ийн API яг `127.0.0.1` дээр bind хийдэг эсэх, CORS тохиргоог `SECURITY_REPORT.md`-д баталгаажуулна.
- Model болон runtime OneDrive дотор байгаа — зөөх эсэхийг хэрэглэгч шийднэ.

## Лицензийн дүгнэлт (товч)

- VoiceStudio код: AGPL-3.0-only. Манай frontend/mn-layer нь localhost API-аар харилцдаг тусдаа програм. Local хэрэглээнд AGPL-ийн network-use заалт идэвхжихгүй; хэрэв хэзээ нэгэн цагт сүлжээгээр бусдад үйлчилгээ үзүүлбэл бүх эх кодыг нээх.
- `omnivoice` Python package: Apache-2.0.
- **OmniVoice weights: CC-BY-NC → арилжааны (monetized YouTube) хэрэглээнд ЗӨВШӨӨРӨГДӨӨГҮЙ гэж үзнэ.** Дэлгэрэнгүйг `MODEL_LICENSES.md`.
