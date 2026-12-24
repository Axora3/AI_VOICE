# FINAL REPORT (завсрын хувилбар)

Огноо: 2026-12-24. **Төсөл бүрэн дуусаагүй.** Ажилладаг цөм бэлэн, харин хоолойн олон янз байдал, хүний сонсголын баталгаа, хэд хэдэн модуль үлдсэн.

1. **Upstream код:** `omnivoice` package (Apache-2.0) ба VoiceStudio 0.5.7-ийн Python орчин, FFmpeg. VoiceStudio-г өөрчлөөгүй.
2. **Ажилласан model:** OmniVoice, Монгол wav2vec2, faster-whisper large-v3 (CPU), WavLM-sv, ECAPA.
3. **Ажиллаагүй:** OmniVoice GGUF (Windows binary байхгүй, хойшлуулсан), Whisper GPU дээр (cuDNN 8 дутуу), whisper-tiny (Монголд тохиромжгүй).
4. **Unique voice:** **3** (2 эрэгтэй, 1 эмэгтэй). Хүн баталсан нь 0.
5. **Preset:** 50 шалгалт давсан, 22 quarantine.
6. **Монгол дуудлага:** CER 9.3% Монгол wav2vec2-оор (whisper-аар 29.9%, гэвч ялгаа нь whisper-ийн алдаа). Хамгийн сул нь гадаад үг (18.6%).
7. **Emotion:** 142 tag-аас 15 нь native. Уур, гуниг зэрэг сэтгэл хөдлөл энэ engine дээр ажиллахгүй, UI үүнийг шууд хэлдэг.
8. **VRAM:** FP32 3.3 GB, FP16 2.2 GB.
9. **Хурд:** FP32 32 алхам RTF 1.48, 16 алхам 0.70. Урт бичвэр 16 алхмаар: 713 сек аудио 237 секундэд.
10. **Offline:** бүх үүсгэлт offline горимд хийгдсэн.
11. **Лиценз:** OmniVoice CC-BY-NC. **TOON ARCHIVE-ийн monetized видеонд ашиглах боломжгүй**, систем 403-аар хориглодог.
12. **Тест:** TEST_REPORT.md.
13. **Үлдсэн:** Voice training ба recorder, Dubbing, word-level subtitle, local LLM, Англи UI, Playwright suite.
14. **Хэрэглэгчийн хийх зүйл:** Listening Lab-д сонсож үнэлэх; өөрийн эсвэл зөвшөөрөлтэй хүмүүсийн хоолойг бичих; арилжааны зорилготой бол OmniVoice-ийн эзэмшигчээс лиценз асуух.
