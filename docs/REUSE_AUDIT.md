# REUSE AUDIT — Phase 0

Суурь: суусан VoiceStudio 0.5.7 (`...\youtube\VoiceStudio\project`). "Test status" = энэ компьютер дээр бодитоор шалгасан эсэх.

| Feature | Existing upstream implementation | Reusable | License | Modification needed | Test status |
|---|---|---|---|---|---|
| TTS inference (Монгол) | `omnivoice/models/omnivoice.py` `OmniVoice.generate(language="mn")` | ✅ | Apache-2.0 (код), CC-BY-NC (weights) | Монгол normalizer-ийг өмнө нь залгах | ✅ Бодит WAV үүсгэсэн (`scripts/engine_proof.py`) |
| Voice design | `instruct` = gender / age / pitch / whisper / accent | ✅ | ↑ | Монгол UI label | ✅ male/female instruct-оор үүсгэсэн |
| Zero-shot clone | `ref_audio` + `ref_text`, `create_voice_clone_prompt` | ✅ | ↑ | Consent flow, audio inspection | ⏳ Хэрэглэгчийн зөвшөөрөлтэй бичлэг шаардлагатай |
| GGUF engine | `backend/engines/omnivoice_gguf` | ✅ магадгүй | CC-BY-NC-4.0 weights | Download (зөвшөөрөл) | ⏳ |
| GPU pool / load-unload | `omnivoice.model` GPU pool (log: "GPU pool sized to 1 worker") | ✅ | AGPL-3.0 | — | ✅ log-оор |
| Generation API | `backend/api/routers/generation.py`, `tts_stream.py` | ✅ | AGPL-3.0 | — | ⏳ |
| OpenAI-compatible API | `openai_compat.py` | ✅ | AGPL-3.0 | — | ⏳ |
| Batch / long-form | `batch.py`, `longform_jobs.py`, `audiobook.py` | ✅ | AGPL-3.0 | Монгол sentence splitter | ⏳ |
| Projects | `projects.py`, `project_bundles.py` | ✅ | AGPL-3.0 | — | ⏳ |
| Voice profiles / library | `profiles.py`, `gallery.py`, `archetypes.py` | ✅ | AGPL-3.0 | License/consent metadata талбар нэмэх | ⏳ |
| Pronunciation dictionary | `pronunciation.py`, `glossary.py` | ✅ | AGPL-3.0 | Монгол дүрэм, project scope | ⏳ |
| SSML-lite / tags | `services/ssml_lite.py` | ✅ хэсэгчлэн | AGPL-3.0 | Монгол emotion tag → capability matrix | ⏳ |
| Dubbing | `dub_core/dub_generate/dub_translate/dub_export` | ✅ | AGPL-3.0 | NLLB = CC-BY-NC; арилжаанд гараар орчуулга | ⏳ |
| ASR / subtitles | faster-whisper large-v3 (суусан), whisperx alignment | ✅ | MIT | Монгол alignment чанар шалгах | ⏳ `scripts/asr_check.py` |
| Model license records | `backend/config/model_licenses.json` + `model_licenses.py` | ✅ | AGPL-3.0 | Commercial-safe filter-т ашиглах | ✅ уншсан |
| History DB | `data/omnivoice.db` (SQLite + alembic) | ✅ | AGPL-3.0 | — | ⏳ |
| Media tools (ffmpeg) | `services/media_tools`, bundled ffmpeg.exe | ✅ | ffmpeg build | — | ✅ log-оор суусан |
| Training (LoRA) | `omnivoice/training/*`, `cli/train.py` | ⏳ | Apache-2.0 | Khalkha LoRA нь тусгай upstream commit шаарддаг | ⏳ BLOCKED эсэхийг шалгана |
| Auth / cloud_sync / marketplace / community / telephony | upstream router-ууд | ❌ ашиглахгүй | AGPL-3.0 | Манай UI-д холбохгүй | — |

## Ашиглахгүй / хориглосон

- Nomad Labs API, хоолойн сан, proprietary asset — ашиглахгүй.
- VoiceStudio Pro feature / лицензийн шалгалтыг тойрохгүй.
