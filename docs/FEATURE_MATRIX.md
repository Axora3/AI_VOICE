# FEATURE MATRIX

Шинэчилсэн: 2026-12-24. Төлөв: `VERIFIED` (бодитоор ажиллуулж шалгасан) · `IMPLEMENTED_UNVERIFIED` · `PARTIAL` · `BLOCKED` · `NOT_IMPLEMENTED`.
**VERIFIED нь функц ажилладаг гэсэн үг. Хоолой сайн сонсогдоно гэсэн үг биш**, түүнийг хэрэглэгч сонсож шийднэ.

| ID | Боломж | Хэрэгжилт | Нотолгоо | Төлөв | Хязгаарлалт |
|---|---|---|---|---|---|
| R-01 | Монгол TTS, offline | server/engine.py, jobs.py | 100/100 eval20 | VERIFIED | Чанар: AUDIO_QUALITY_REPORT |
| R-02 | WAV/MP3/FLAC экспорт | server/app.py | browser fetch | VERIFIED | |
| R-03 | TXT/DOCX/SRT импорт | server/app.py | api_smoke | VERIFIED | DOCX: зөвхөн текст |
| R-04 | 10,000+ тэмдэгт, cancel/resume | mn_layer/chunker.py, jobs.py | longform_report.json | VERIFIED | |
| R-05 | Crash recovery (process унах үед) | jobs.py | crash_e2e.py | VERIFIED | |
| R-06 | Яриа биш гаралтыг илрүүлж дахин оролдох | jobs.py | test_speech_check | VERIFIED | |
| R-07 | Normalization | mn_layer/normalize.py | pytest | VERIFIED | Нөхцөл залгах, он сарын хэлбэр бүрэн биш |
| R-08 | Дуудлагын толь | mn_layer/dictionary.py | pytest, api_smoke | VERIFIED | |
| R-09 | 142 tag + capability matrix | mn_layer/tags.py | pytest, UI | VERIFIED | Native 15; сэтгэл хөдлөлийн tag-ууд OmniVoice-д ажиллахгүй |
| R-10 | Voice Library (хайлт, шүүлт, preview, дуртай) | frontend, /api/voices | UI | VERIFIED | |
| R-11 | Identity ID, identity шүүлтүүр | db.py, seed.py, frontend | UI: 50 хоолой → 3 identity | VERIFIED | |
| R-12 | 30 ялгаатай хоолой (V1.0) | — | VOICE_LIBRARY_REPORT | BLOCKED | Voice design олон янз хоолой гаргадаггүй |
| R-13 | Voice clone + давхардал + consistency | /api/voices/clone, speaker.py | clone_e2e.json | VERIFIED (API, синтетик reference) | Бодит хүний бичлэг, микрофоноор туршаагүй |
| R-14 | Voice design → санд хадгалах | /api/voices/design | gpu_e2e.py | VERIFIED | Зөвхөн хүйс/нас/өндөр/шивнээ |
| R-15 | Voice training / LoRA, recorder | — | — | NOT_IMPLEMENTED | |
| R-16 | Multi-speaker, тусдаа track | /api/dialogue | UI | VERIFIED | |
| R-17 | Batch: pause/resume, давхардал | /api/batch, /api/queue | gpu_e2e.py | VERIFIED | |
| R-18 | Audio Editor | /api/edit, /api/merge | api_smoke2 | VERIFIED | Split, EQ, denoise байхгүй |
| R-19 | Subtitle | /subtitles | api_smoke2 | PARTIAL | Chunk түвшин; word-level байхгүй |
| R-20 | Listening Lab | /api/lab/* | api_smoke2, crash_e2e.py | VERIFIED | Хэрэглэгчийн үнэлгээ 0 |
| R-21 | ChatGPT туслах, уншлага сайжруулах | frontend | test_ai_diff.mjs, UI | VERIFIED | ChatGPT-ийн жинхэнэ хариултаар туршаагүй |
| R-22 | Local LLM туслах | — | — | NOT_IMPLEMENTED | Дүрмийн санал бий |
| R-23 | Projects | /api/projects | api_smoke | PARTIAL | Төслийн backup, preset байхгүй |
| R-24 | History | /api/history | api_smoke2, UI | VERIFIED | |
| R-25 | TOON ARCHIVE bundle | /bundle | api_smoke2 | VERIFIED (арилжааны бус) | |
| R-26 | Арилжааны хэрэглээ | 403 хориг | api_smoke2 | BLOCKED | OmniVoice CC-BY-NC |
| R-27 | Dubbing Studio | — | — | NOT_IMPLEMENTED | UI-д идэвхгүй |
| R-28 | Model Manager | /api/models | UI | PARTIAL | Татах, checksum UI байхгүй |
| R-29 | OmniVoice GGUF | — | — | BLOCKED | Windows binary байхгүй; хэрэглэгч хойшлуулсан |
| R-30 | CPU fallback, OOM | engine.py | — | IMPLEMENTED_UNVERIFIED | |
| R-31 | Setup/Start/Stop/Diagnose/Backup/Restore | repo root, scripts/ | бүгдийг ажиллуулсан | VERIFIED | |
| R-32 | Update-Studio.ps1 | repo root | зөвхөн parse | IMPLEMENTED_UNVERIFIED | |
| R-33 | Localhost-only, origin/host хамгаалалт | server/app.py | api_smoke | VERIFIED | |
| R-34 | Dark / Light | app.css | screenshot | VERIFIED | Англи UI байхгүй |
| R-35 | Login, төлбөр, telemetry байхгүй | — | — | VERIFIED | |
