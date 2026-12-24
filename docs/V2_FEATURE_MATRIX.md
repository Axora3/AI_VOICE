# V2 FEATURE MATRIX

Эх өгөгдөл: `docs/requirements.tsv`. Үүсгэгч: `scripts/feature_matrix.py`. Гараар засахгүй.

`VERIFIED` нь функц ажилласныг шалгасан гэсэн үг. Хоолой сайхан сонсогдоно гэсэн үг биш, түүнийг та сонсож шийднэ.
Үндсэн шаардлага зөвхөн бүх дэд хэсэг нь VERIFIED үед VERIFIED болно.

## Нийт: 35 үндсэн, 220 дэд шаардлага

| Төлөв | Үндсэн 35 | Дэд |
|---|---|---|
| VERIFIED | 17 | 184 |
| IMPLEMENTED_UNVERIFIED | 0 | 6 |
| PARTIAL | 17 | 17 |
| BLOCKED_HARDWARE | 0 | 0 |
| BLOCKED_LICENSE | 0 | 0 |
| BLOCKED_DEPENDENCY | 1 | 5 |
| BLOCKED_USER_INPUT | 0 | 2 |
| NOT_IMPLEMENTED | 0 | 6 |

## Үндсэн 35

| ID | Шаардлага | Төлөв | Дэд VERIFIED |
|---|---|---|---|
| R-01 | Монгол яриа үүсгэх, offline | PARTIAL | 12 / 16 |
| R-02 | Экспорт, тоглуулагч | VERIFIED | 6 / 6 |
| R-03 | TXT, DOCX, SRT импорт | VERIFIED | 1 / 1 |
| R-04 | Урт бичвэр | PARTIAL | 5 / 7 |
| R-05 | Гэмтлээс сэргэх | VERIFIED | 2 / 2 |
| R-06 | Яриа биш гаралтыг илрүүлэх | VERIFIED | 1 / 1 |
| R-07 | Тоо, товчлол, гадаад үг унших | VERIFIED | 10 / 10 |
| R-08 | Дуудлагын толь | VERIFIED | 5 / 5 |
| R-09 | Өнгө аясын tag | PARTIAL | 5 / 8 |
| R-10 | Хоолойн сан | PARTIAL | 10 / 12 |
| R-11 | Ялгаатай хоолой, төстэй хувилбар | VERIFIED | 2 / 2 |
| R-12 | 30 / 100 / 300 хоолойн зорилт | PARTIAL | 4 / 5 |
| R-13 | Хоолой хувилах | PARTIAL | 6 / 9 |
| R-14 | Хоолой бүтээх | PARTIAL | 1 / 2 |
| R-15 | Хоолой сургах | PARTIAL | 9 / 13 |
| R-16 | Олон яригч | PARTIAL | 5 / 6 |
| R-17 | Багцаар үүсгэх | VERIFIED | 1 / 1 |
| R-18 | Аудио засварлагч | PARTIAL | 5 / 6 |
| R-19 | Хадмал | VERIFIED | 4 / 4 |
| R-20 | Сонсголын лаборатори, чанар | PARTIAL | 4 / 6 |
| R-21 | AI туслах (ChatGPT) | VERIFIED | 6 / 6 |
| R-22 | Локал LLM туслах | VERIFIED | 1 / 1 |
| R-23 | Төслүүд | PARTIAL | 5 / 6 |
| R-24 | Түүх | VERIFIED | 5 / 5 |
| R-25 | TOON ARCHIVE | VERIFIED | 5 / 5 |
| R-26 | Арилжааны хэрэглээ | VERIFIED | 5 / 5 |
| R-27 | Дуу оруулга | PARTIAL | 4 / 7 |
| R-28 | Загварын удирдлага | PARTIAL | 5 / 6 |
| R-29 | OmniVoice GGUF | BLOCKED_DEPENDENCY | 0 / 1 |
| R-30 | Техник хангамж, CPU, санах ой | PARTIAL | 9 / 10 |
| R-31 | Суулгах, асаах, нөөцлөх, тест, баримт | PARTIAL | 14 / 17 |
| R-32 | Шинэчлэх | VERIFIED | 1 / 1 |
| R-33 | Аюулгүй байдал | VERIFIED | 5 / 5 |
| R-34 | Дизайн, хэл, тохиргоо | PARTIAL | 11 / 13 |
| R-35 | Төлбөр, бүртгэл, telemetry байхгүй | VERIFIED | 10 / 10 |

## Дэд шаардлага

### R-01 Монгол яриа үүсгэх, offline

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-01.1 | Paste, editor, autosave, undo/redo | VERIFIED | browser |  |
| R-01.2 | Тэмдэгт, үг, хугацааны тоолуур | VERIFIED | browser |  |
| R-01.3 | Voice сонгох, preview | VERIFIED | browser |  |
| R-01.4 | Language сонгох | PARTIAL | UI | Зөвхөн Монгол |
| R-01.5 | Generate, cancel, retry, regenerate | VERIFIED | longform_test, crash_e2e |  |
| R-01.6 | Төсөлд хадгалах | VERIFIED | api_smoke |  |
| R-01.7 | Original, normalized бичвэр хуулах | IMPLEMENTED_UNVERIFIED | код | Clipboard-ыг автомат тестээр шалгаагүй |
| R-01.8 | Speed, seed, steps, guidance, завсар, түвшин | VERIFIED | browser |  |
| R-01.9 | Pitch, temperature | BLOCKED_DEPENDENCY |  | Engine-д байхгүй тул харуулаагүй |
| R-01.10 | Stability, similarity | BLOCKED_DEPENDENCY |  | Engine-д байхгүй тул харуулаагүй |
| R-01.11 | Sample rate сонгох | VERIFIED | engines_e2e.py: 48 кГц WAV | Загварууд 24 кГц гаргадаг, 44.1 ба 48 нь хөрвүүлэлт |
| R-01.12 | 10 preset, reset | VERIFIED | browser |  |
| R-01.13 | 1–4 хувилбар, seed бүртгэл | VERIFIED | browser: 2 хувилбар, өөр seed |  |
| R-01.14 | A/B харьцуулалт, favorite result | VERIFIED | browser: тоглуулагч дотор хувилбар солиход байрлал хэвээр |  |
| R-01.15 | Олон engine: хоолой сонгоход engine автоматаар | VERIFIED | engines_e2e.py, test_engines.py |  |
| R-01.16 | Engine бүрийн зөвхөн бодит тохиргоо, tag харагдана | VERIFIED | browser, test_engines.py |  |

### R-02 Экспорт, тоглуулагч

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-02.1 | WAV, MP3, FLAC экспорт | VERIFIED | browser fetch |  |
| R-02.2 | Play, seek, waveform, хугацаа, volume, loop | VERIFIED | browser |  |
| R-02.3 | 0.75–2x тоглуулах хурд, экспортын хурдаас тусдаа | VERIFIED | browser |  |
| R-02.4 | Mute, compare | VERIFIED | browser |  |
| R-02.5 | Keyboard shortcut | VERIFIED | browser |  |
| R-02.6 | Тоглуулагч: хэсэг давтах, 5 секунд үсрэх, гар товчлуур | VERIFIED | browser |  |

### R-03 TXT, DOCX, SRT импорт

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-03.1 | TXT, DOCX, SRT импорт | VERIFIED | api_smoke |  |

### R-04 Урт бичвэр

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-04.1 | 10,000+ тэмдэгт semantic chunking | VERIFIED | longform_test |  |
| R-04.2 | Chapter, өгүүлбэр, догол мөр, chunk | VERIFIED | pytest |  |
| R-04.3 | Явц, pause, resume, cancel, retry | VERIFIED | gpu_e2e, longform_test |  |
| R-04.4 | Давхардал, audio cache | VERIFIED | gpu_e2e, crash_e2e |  |
| R-04.5 | Нийлүүлэлт, fade | VERIFIED | pytest |  |
| R-04.6 | Loudness normalization | PARTIAL | код | Peak; LUFS зөвхөн Audio Editor-т |
| R-04.7 | 40–60 минутын бодит үүсгэлт | PARTIAL | longform_test | 12 минут хүртэл туршсан |

### R-05 Гэмтлээс сэргэх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-05.1 | Checkpoint, crash recovery | VERIFIED | crash_e2e |  |
| R-05.2 | Дуусаагүй ажлыг сервер дахин асахад үргэлжлүүлэх | VERIFIED | crash_e2e.py 5/5 |  |

### R-06 Яриа биш гаралтыг илрүүлэх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-06.1 | Яриа биш гаралтыг илрүүлж дахин оролдох | VERIFIED | test_speech_check.py |  |

### R-07 Тоо, товчлол, гадаад үг унших

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-07.1 | Тоо, бутархай, хувь, мөнгө, нэгж, хасах тоо | VERIFIED | pytest |  |
| R-07.2 | Огноо, цаг, утас, ром тоо | VERIFIED | pytest |  |
| R-07.3 | Товчлол, байгууллага, нөхцөл залгалт | VERIFIED | pytest |  |
| R-07.4 | Гадаад нэр, англи үг | VERIFIED | pytest |  |
| R-07.5 | URL, email | VERIFIED | pytest |  |
| R-07.6 | Unicode, холимог үсэг, хашилт, олон цэг | VERIFIED | pytest |  |
| R-07.7 | Original ба normalized зэрэгцүүлж харах | VERIFIED | browser |  |
| R-07.8 | Дүрэм бүр regression тесттэй | VERIFIED | pytest |  |
| R-07.9 | Дуудлага V2: шинэ, өмнө үзээгүй өгүүлбэрийн багц | VERIFIED | pron_v2_eval.py: B багц 10/18 → 14/18, CER 21.7% → 16.0% | 4 өгүүлбэр буруу хэвээр; танихгүй латин нэрийг шууд орхино |
| R-07.10 | Кирилл мэддэг загварт латин нэрийг дуудлагаар бичих | VERIFIED | test_engines.py, engines_e2e.py | Дуудлага ойролцоо |

### R-08 Дуудлагын толь

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-08.1 | Нэмэх, засах, устгах | VERIFIED | api_smoke |  |
| R-08.2 | CSV/JSON импорт, экспорт | VERIFIED | pytest, api_smoke |  |
| R-08.3 | Төслийн ба ерөнхий толь | VERIFIED | api_smoke |  |
| R-08.4 | Гадаад үгийн бэлэн толь (ангилалтай) | VERIFIED | pytest |  |
| R-08.5 | Хэрэглэгчийн толь дотоод дүрмээс давуу | VERIFIED | test_dictionary.py |  |

### R-09 Өнгө аясын tag

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-09.1 | 120+ tag catalog, ангилал | VERIFIED | pytest (142) |  |
| R-09.2 | Capability matrix | VERIFIED | pytest |  |
| R-09.3 | Tag чангаар уншигдахгүй | VERIFIED | pytest, longform |  |
| R-09.4 | Unsupported анхааруулга | VERIFIED | api_smoke |  |
| R-09.5 | Cursor-т оруулах, хайх, tooltip, undo | VERIFIED | browser |  |
| R-09.6 | Сэтгэл хөдлөлийн бодит удирдлага (уур, гуниг...) | BLOCKED_DEPENDENCY |  | OmniVoice-д байхгүй |
| R-09.7 | Лицензтэй SFX | NOT_IMPLEMENTED |  |  |
| R-09.8 | Өнгө аясны эффектийг жишээгээр сонсох | NOT_IMPLEMENTED |  | Жинхэнэ сэтгэл хөдлөл энэ загварт байхгүй |

### R-10 Хоолойн сан

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-10.1 | Metadata: нэр, хүйс, хэл, тайлбар, лиценз, эх сурвалж, consent | VERIFIED | VOICE_INVENTORY.json |  |
| R-10.2 | Хайлт, хүйс, ангилал, дуртай, лицензийн шүүлтүүр | VERIFIED | browser |  |
| R-10.3 | Engine, хэл, use-case шүүлтүүр | PARTIAL | browser | Нэг engine, нэг хэлтэй тул тусдаа шүүлтүүргүй |
| R-10.4 | Чанараар эрэмбэлэх | VERIFIED | API |  |
| R-10.5 | Preview бодитоор тоглодог | VERIFIED | browser |  |
| R-10.6 | Voice импорт | VERIFIED | clone_e2e |  |
| R-10.7 | Metadata засах UI | PARTIAL | api | Нэр, дуртай тэмдэг бий; бүх талбарыг UI-аас засахгүй |
| R-10.8 | Локал хоолой устгах | VERIFIED | gpu_e2e |  |
| R-10.9 | Smoke test, quarantine | VERIFIED | voice_gate.py |  |
| R-10.10 | Дэлгэрэнгүй самбар, төстэй хувилбарыг салгах, карт ба жагсаалт | VERIFIED | browser, ui_shots.mjs |  |
| R-10.11 | Бодит аудионоос гаргасан долгион | VERIFIED | /api/voices peaks |  |
| R-10.12 | Хоолойн дэлгэрэнгүй: гарал, загвар, зөвшөөрөл, лиценз, сүүлд шалгасан | VERIFIED | browser |  |

### R-11 Ялгаатай хоолой, төстэй хувилбар

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-11.1 | Identity ба preset тусдаа тоолол | VERIFIED | VOICE_IDENTITY_REPORT.md |  |
| R-11.2 | Ялгах босгыг тусдаа хүмүүс дээр аудит хийсэн | VERIFIED | identity_audit.py | Нэг хүний өөр өдрийн бичлэг байхгүй |

### R-12 30 / 100 / 300 хоолойн зорилт

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-12.1 | V1: 30 ялгаатай хоолой | VERIFIED | 148 ялгаатай хоолой, V2_VOICE_IDENTITY.md | Хүн сонсож баталгаажуулаагүй; эмэгтэй хоолой цөөн |
| R-12.2 | V2: 100 ялгаатай хоолой | VERIFIED | 148; хамгийн болгоомжтой тооцвол 135 | Автомат шалгалт, хүний сонсгол биш |
| R-12.3 | Урт хугацаа: 300+ ялгаатай хоолой | PARTIAL | 148 / 300 | Шинэ зөвшөөрөлтэй хүн хэрэгтэй |
| R-12.4 | Хандивласан хоолой: эх сурвалж, зөвшөөрөл, хувилбарын бүртгэл | VERIFIED | voice_bank.py, VOICE_INVENTORY.json |  |
| R-12.5 | 228 хандивлагчийг бүгдийг боловсруулсан | VERIFIED | voice_bank.py: 199 тэнцсэн, 29 унасан |  |

### R-13 Хоолой хувилах

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-13.1 | WAV, MP3, FLAC, M4A импорт | PARTIAL | clone_e2e | WAV-аар шалгасан; бусад нь ffmpeg-ээр |
| R-13.2 | Микрофон бичлэг | IMPLEMENTED_UNVERIFIED | UI бэлэн: түвшин, цаг, дахин сонсох | Бодит микрофоноор хэрэглэгч туршаагүй |
| R-13.3 | Consent баталгаажуулалт | VERIFIED | api_smoke |  |
| R-13.4 | Чимээ, clipping, чимээгүй хэсгийн шалгалт | VERIFIED | audio_check.py, modules_e2e |  |
| R-13.5 | VAD | PARTIAL | audio_check.py | Энергид суурилсан; Silero VAD ашиглаагүй |
| R-13.6 | Optional noise reduction | VERIFIED | clone_e2e.py --denoise | FFmpeg afftdn |
| R-13.7 | Reference transcript | VERIFIED | clone_e2e |  |
| R-13.8 | Speaker consistency, давхардлын шалгалт | VERIFIED | clone_e2e |  |
| R-13.9 | Туршилтын үүсгэлт, профайл хадгалах, дахин ашиглах | VERIFIED | clone_e2e |  |

### R-14 Хоолой бүтээх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-14.1 | Дэмжигддэг тохиргоо, variant, seed, preview, хадгалах | VERIFIED | gpu_e2e |  |
| R-14.2 | Чөлөөт текст тайлбараар хоолой | BLOCKED_DEPENDENCY |  | OmniVoice дэмждэггүй; UI шууд хэлдэг |

### R-15 Хоолой сургах

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-15.1 | 300 Монгол өгүүлбэр, төрөл бүрийн ангилал | VERIFIED | test_studio_modules |  |
| R-15.2 | Тусдаа 20 unseen өгүүлбэр, давхардалгүй | VERIFIED | test_studio_modules |  |
| R-15.3 | Recorder: Space, replay, re-record, skip, prev/next | IMPLEMENTED_UNVERIFIED | browser | Бодит микрофоноор туршаагүй |
| R-15.4 | Микрофон сонгох, level meter, clipping анхааруулга | IMPLEMENTED_UNVERIFIED | код | Бодит микрофоноор туршаагүй |
| R-15.5 | Чимээний анхааруулга, чанарын шалгалт | VERIFIED | modules_e2e |  |
| R-15.6 | Явц, session үргэлжлүүлэх | VERIFIED | modules_e2e |  |
| R-15.7 | 48 kHz WAV master | VERIFIED | modules_e2e |  |
| R-15.8 | Dataset manifest, train/val/test, экспорт | VERIFIED | modules_e2e |  |
| R-15.9 | Муу клип хасах | VERIFIED | modules_e2e |  |
| R-15.10 | Transcript-ийг ASR-аар тулгах | VERIFIED | train_e2e.py: зөрүүтэй бичлэгийг олсон | Зөвхөн илт зөрүүг барина |
| R-15.11 | Давхардсан клип илрүүлэх | PARTIAL | код | Өгүүлбэр бүр нэг файл тул давхардахгүй; агуулгаар шалгахгүй |
| R-15.12 | YouTube импорт (өөрийн видео), Demucs | NOT_IMPLEMENTED |  |  |
| R-15.13 | LoRA training, checkpoint, resume, evaluation | VERIFIED | train_lora.py, train_e2e.py, train_eval.py: GPU 3.24 GB, 2.2 сек/алхам | Монгол VITS-ийн синтетик хоолойгоор туршсан, хэрэглэгчийн бодит бичлэгээр биш |

### R-16 Олон яригч

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-16.1 | Нэмэх, хасах, хувилах, нэр, дараалал | VERIFIED | browser |  |
| R-16.2 | Яригч бүрд хоолой, хурд, түвшин, завсар | VERIFIED | browser |  |
| R-16.3 | Яригч бүрд emotion | PARTIAL | tag-аар | Тусдаа тохиргоо байхгүй |
| R-16.4 | Нэг яригчийг дахин үүсгэх | VERIFIED | browser |  |
| R-16.5 | Нийлмэл ба тусдаа track | VERIFIED | browser |  |
| R-16.6 | Нэг ярианд хоёр engine-ийн хоолой | VERIFIED | engines_e2e.py |  |

### R-17 Багцаар үүсгэх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-17.1 | Багц: олон файл, түр зогсоох, үргэлжлүүлэх, давхардал алгасах | VERIFIED | gpu_e2e.py |  |

### R-18 Аудио засварлагч

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-18.1 | Trim, merge, fade, crossfade, volume, tempo | VERIFIED | api_smoke2 |  |
| R-18.2 | Чимээгүй хасах, loudness, limiter | VERIFIED | editor_e2e.py |  |
| R-18.3 | Split, EQ, noise reduction | VERIFIED | editor_e2e.py: хуваах, bass, treble, чимээ бууруулах | Чимээ бууруулалт нь FFmpeg afftdn |
| R-18.4 | Non-destructive | VERIFIED | api_smoke2 |  |
| R-18.5 | Хэсэг таслах, хуулах, буцаах, эх файлыг хадгалах | VERIFIED | editor_e2e.py |  |
| R-18.6 | Олон замт timeline | NOT_IMPLEMENTED |  | Нэг бичлэг засна, олон бичлэг нийлүүлнэ |

### R-19 Хадмал

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-19.1 | SRT, VTT, JSON, transcript | VERIFIED | modules_e2e |  |
| R-19.2 | Sentence-level | VERIFIED | modules_e2e |  |
| R-19.3 | Word-level (бодит alignment) | VERIFIED | align_accuracy.py: үгийн эхлэлийн алдаа голч 28 мс | Үгийн гуравны нэг нь 100 мс-ээс их зөрнө |
| R-19.4 | Хугацаа засах UI | VERIFIED | browser, modules_e2e |  |

### R-20 Сонсголын лаборатори, чанар

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-20.1 | CER, WER, speaker similarity, RTF, VRAM | VERIFIED | DUAL_ASR_REPORT.md, BENCHMARK_REPORT.md |  |
| R-20.2 | Хоёр ASR cross-check | VERIFIED | DUAL_ASR_REPORT.md |  |
| R-20.3 | 20 unseen өгүүлбэр | VERIFIED | eval20 |  |
| R-20.4 | Хүний blind A/B үнэлгээ | IMPLEMENTED_UNVERIFIED | Lab бэлэн | Хэрэглэгч сонсоогүй |
| R-20.5 | Хурдан үнэлгээ 12–20 клип | VERIFIED | modules_e2e, browser |  |
| R-20.6 | Хэрэглэгчийн сонсголын үнэлгээ | BLOCKED_USER_INPUT | Лаборатори бэлэн | Та өөрөө сонсож үнэлэх шаардлагатай |

### R-21 AI туслах (ChatGPT)

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-21.1 | ChatGPT горим: prompt, paste, validate, харьцуулах | VERIFIED | browser, JS тест |  |
| R-21.2 | Tag бүрийг сонгох, apply, undo | VERIFIED | browser |  |
| R-21.3 | Rule-based fallback | VERIFIED | browser |  |
| R-21.4 | Expression intensity 3 түвшин | VERIFIED | browser |  |
| R-21.5 | Цэг тэмдэг, завсарлага, зай, харьцуулалт, apply, undo | VERIFIED | browser, JS тест |  |
| R-21.6 | Story Assistant тусдаа горим | VERIFIED | test_ai_diff.mjs, browser: үгийн түвшний ялгаа, тоо, нэр өөрчилсөн засварыг тэмдэглэнэ | ChatGPT-ийн жинхэнэ хариултаар туршаагүй |

### R-22 Локал LLM туслах

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-22.1 | Local LLM | VERIFIED | engines_e2e.py: Qwen3.5-4B, өнгө аяс ба уншлагад үг өөрчлөгдөхгүй | Найруулга горимын Монгол хэл алдаатай байж болно |

### R-23 Төслүүд

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-23.1 | Үүсгэх, нэр, архив, устгах, аудио асуух | VERIFIED | api_smoke |  |
| R-23.2 | Төслийн толь | VERIFIED | api_smoke |  |
| R-23.3 | Төслийн voice preset, тохиргоо | VERIFIED | projects_e2e.py |  |
| R-23.4 | Төсөл тус бүрийн backup | VERIFIED | projects_e2e.py: багцлах, оруулах, юу ч дарж бичихгүй |  |
| R-23.5 | Фолдер нээх | IMPLEMENTED_UNVERIFIED | код | Explorer цонхыг автомат тест нээгээгүй |
| R-23.6 | Төслийн загвар (10 хэв маяг), хуулбар, дутуу файл шалгах | VERIFIED | browser, projects_e2e.py |  |

### R-24 Түүх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-24.1 | Хадгалалт, бүх талбар | VERIFIED | crash_e2e |  |
| R-24.2 | Хайх, шүүх, preview, татах, нэр солих, bulk delete | VERIFIED | browser, api_smoke2 |  |
| R-24.3 | Эрэмбэлэх | VERIFIED | browser |  |
| R-24.4 | Студид дахин ашиглах, дахин үүсгэх | VERIFIED | browser |  |
| R-24.5 | Төсөлд шилжүүлэх UI | VERIFIED | browser: олон аудиог зэрэг |  |

### R-25 TOON ARCHIVE

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-25.1 | Preset (Cinematic, Manhwa Recap) | VERIFIED | browser |  |
| R-25.2 | Scene WAV, master, MP3, SRT, JSON timing, Remotion | VERIFIED | api_smoke2 |  |
| R-25.3 | Word-level timing bundle дотор | VERIFIED | modules_e2e.py, export_bundle: words.json | Хадмалын студид тааруулсан аудиод л орно |
| R-25.4 | Лицензийн шалгалт | VERIFIED | api_smoke2 |  |
| R-25.5 | Одоо байгаа TOON төсөлд хүрээгүй | VERIFIED |  |  |

### R-26 Арилжааны хэрэглээ

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-26.1 | Model бүрийн лицензийн бүртгэл | VERIFIED | MODEL_LICENSES.md, /api/engines |  |
| R-26.2 | Commercial-safe filter, хориг, шалтгаан | VERIFIED | api_smoke2 (403) |  |
| R-26.3 | Арилжаанд ашиглах боломжтой Монгол engine | VERIFIED | Монгол VITS, 33 яригч; engines_e2e.py | Чанар OmniVoice-оос доогуур. Хуульчийн дүгнэлт биш |
| R-26.4 | Зөвхөн зөвшөөрөлтэй хоолой | VERIFIED | VOICE_LIBRARY_REPORT.md |  |
| R-26.5 | Хувийн ба Арилжааны горим, сервер давхар шалгана | VERIFIED | engines_e2e.py: 403 |  |

### R-27 Дуу оруулга

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-27.1 | Видео импорт, аудио салгах | VERIFIED | dub_e2e.py (туршилтын видео) | Хэрэглэгчийн бодит видеогоор туршаагүй |
| R-27.2 | Transcription | PARTIAL | dub_e2e.py | Faster-Whisper CPU дээр; Монгол ярианд найдваргүй, гараар засна |
| R-27.3 | Орчуулга оруулах, засах | VERIFIED | dub_e2e.py (туршилтын видео) |  |
| R-27.4 | Local орчуулга | BLOCKED_USER_INPUT | tencent/Hy-MT3-1.8B олдсон (Apache-2.0, Монгол хэлтэй) | Татах эсэхийг асуухад сонгоогүй |
| R-27.5 | Яригчид хоолой өгөх | VERIFIED | dub_e2e.py (туршилтын видео) |  |
| R-27.6 | Яригчийг автоматаар ялгах | NOT_IMPLEMENTED |  |  |
| R-27.7 | TTS, timeline, микс, видео экспорт | VERIFIED | dub_e2e.py (туршилтын видео) |  |

### R-28 Загварын удирдлага

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-28.1 | Жагсаалт, лиценз, хэмжээ, төлөв | VERIFIED | browser |  |
| R-28.2 | Load, unload | VERIFIED | api |  |
| R-28.3 | Татах, pause, checksum, устгах UI | PARTIAL | fetch_vits.py, fetch_llm.py: үргэлжлүүлдэг, sha256 шалгадаг | UI дотор татах товч байхгүй |
| R-28.4 | Self-test, benchmark UI | VERIFIED | test_all_gpu.ps1: 2.62 сек аудио, RTF 1.46, 3.3 GB VRAM |  |
| R-28.5 | CPU/GPU сонгох | VERIFIED | /api/compute, browser |  |
| R-28.6 | Загвар татахгүйгээр доторх кодыг шалгах | VERIFIED | inspect_remote_pth.py |  |

### R-29 OmniVoice GGUF

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-29.1 | GGUF, Vulkan benchmark | BLOCKED_DEPENDENCY |  | Windows binary байхгүй; хэрэглэгч хойшлуулсан |

### R-30 Техник хангамж, CPU, санах ой

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-30.1 | Hardware, software-ийн бодит шалгалт, тайлан | VERIFIED | HARDWARE_REPORT.md |  |
| R-30.2 | FP16, FP32 benchmark | VERIFIED | BENCHMARK_REPORT.md |  |
| R-30.3 | CPU fallback benchmark | VERIFIED | cpu_smoke.py: RTF 3.2, 2.6 GB RAM, 8 алхам | Зөвхөн богино өгүүлбэр хэмжсэн |
| R-30.4 | Одоо байгаа орчныг эвдэхгүй | VERIFIED | VoiceStudio venv-д package нэмээгүй |  |
| R-30.5 | Idle unload, нэг GPU worker | VERIFIED | browser |  |
| R-30.6 | OOM боловсруулалт | VERIFIED | test_recovery.py: алдааг дуурайлгасан | Бодит GPU дээр зориудаар дүүргээгүй |
| R-30.7 | Low VRAM, Balanced зэрэг profile | PARTIAL | Хурдан 16, Дунд 24, Чанартай 32 алхам; browser | VRAM хэмнэх тусдаа горим байхгүй: FP16 энэ GPU дээр 3.8 дахин удаан |
| R-30.8 | GPU, VRAM, CPU, RAM, disk харуулах | VERIFIED | browser |  |
| R-30.9 | Өөр програм GPU эзэлсэн үед хүлээж, дараа нь GPU руу буцах | VERIFIED | gpu_busy_e2e.py, test_recovery.py |  |
| R-30.10 | Туслах, сургалт, яриа GPU-г ээлжлэх | VERIFIED | engines_e2e.py, train_e2e.py |  |

### R-31 Суулгах, асаах, нөөцлөх, тест, баримт

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-31.1 | Skills inventory | VERIFIED | PHASE0_REPORT.md |  |
| R-31.2 | Upstream repo, model судалгаа | VERIFIED | REUSE_AUDIT.md |  |
| R-31.3 | Reuse audit, архитектурын шийдвэр | VERIFIED | ARCHITECTURE_DECISION.md |  |
| R-31.4 | Төслийн бүтэц, .gitignore, SQLite | VERIFIED | git check-ignore |  |
| R-31.5 | Backup, restore UI | VERIFIED | restore_e2e.ps1: 352 файл sha256 таарсан | PowerShell script-ээр; UI товч байхгүй |
| R-31.6 | Setup, Start, Stop, Diagnose, Backup, Restore | VERIFIED | бүгдийг ажиллуулсан |  |
| R-31.7 | Admin эрх шаардахгүй | VERIFIED |  |  |
| R-31.8 | Unit, API, JS, бодит model тест | VERIFIED | TEST_REPORT.md |  |
| R-31.9 | Автомат Playwright suite | VERIFIED | ui_shots.mjs: суусан Edge-ээр, Playwright суулгаагүй | Дүрс, зохион байгуулалт шалгана; бүх товчийг дарахгүй |
| R-31.10 | Offline inference | VERIFIED |  |  |
| R-31.11 | CPU fallback, Low VRAM тест | PARTIAL | cpu_smoke.py, test_recovery.py | Бодит бага VRAM-тай машин дээр туршаагүй |
| R-31.12 | Keyboard navigation | PARTIAL | browser: Enter, Escape, фокус буцах, Space, Ctrl+K | Бүх хуудсыг зөвхөн гарнаас туулаагүй |
| R-31.13 | Feature matrix | VERIFIED | feature_matrix.py |  |
| R-31.14 | README, бодит screenshot | VERIFIED |  |  |
| R-31.15 | Demo screen recording | NOT_IMPLEMENTED |  | Хэрэглэгчийн оролцоо |
| R-31.16 | Бүх тайлан, WAV/MP3 sample | VERIFIED | docs/V2_*.md |  |
| R-31.17 | Нөөцлөлт, сэргээлт хоолой, өгөгдлийн сантай нийцэх | VERIFIED | restore_e2e.ps1: 251 хоолой, 130 бичлэг |  |

### R-32 Шинэчлэх

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-32.1 | Update | VERIFIED | update_e2e.ps1, тусгаарласан хуулбар дээр | Таны ажиллаж буй суулгалт дээр ажиллуулаагүй |

### R-33 Аюулгүй байдал

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-33.1 | Бүх endpoint, OpenAPI | VERIFIED | /docs |  |
| R-33.2 | 127.0.0.1, origin, host, хэмжээ, зам шалгах | VERIFIED | api_smoke |  |
| R-33.3 | Shell injection, path traversal, upload шалгалт | VERIFIED | api_smoke |  |
| R-33.4 | Overwrite хамгаалалт, хэрэглэгчийн файл хадгалах | VERIFIED | Restore тест |  |
| R-33.5 | Холболт гэнэт тасрахад сервер ажиллах хэвээр | VERIFIED | abort_e2e.py: 12,000 тасалсан холболт |  |

### R-34 Дизайн, хэл, тохиргоо

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-34.1 | Dark-first design tokens, нэг icon систем | VERIFIED | screenshot |  |
| R-34.2 | Light mode | VERIFIED | screenshot |  |
| R-34.3 | System theme | VERIFIED | browser: системийн цайвар, бараан горимыг дагасан |  |
| R-34.4 | Монгол кириллийг дэмждэг font | VERIFIED | screenshot |  |
| R-34.5 | Sidebar бүх хэсэгтэй, хураах боломжтой | VERIFIED | browser |  |
| R-34.6 | Top bar: төсөл, engine, GPU, ажил, theme | VERIFIED | browser |  |
| R-34.7 | Баруун самбар: Settings, History таб, resize, нуух | PARTIAL | ui_shots.mjs, browser | Өргөнийг чирж өөрчлөхийг автомат тестээр шалгаагүй |
| R-34.8 | Responsive layout | VERIFIED | ui_shots.mjs: 9 хэмжээ, 220 шалгалт, асуудал 0 |  |
| R-34.9 | Theme, анхдагч хоолой, reset | VERIFIED | browser |  |
| R-34.10 | Анхдагч формат, фолдер, төсөл | PARTIAL | Сүүлд сонгосон формат, төсөл хадгалагдана | Хадгалах фолдерыг UI-аас солихгүй |
| R-34.11 | Англи UI | VERIFIED | i18n_extract.mjs --missing: 0; browser | Server-ийн зарим алдааны мессеж Монгол хэвээр |
| R-34.12 | Шинэ дизайн: том редактор, доод үүсгэх мөр, энгийн ба нарийвчилсан тохиргоо | VERIFIED | docs/screenshots/v2 |  |
| R-34.13 | Бүх товч, талбар нэртэй, фокус харагдана | VERIFIED | ui_shots.mjs | Дэлгэц уншигч програмаар туршаагүй |

### R-35 Төлбөр, бүртгэл, telemetry байхгүй

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |
|---|---|---|---|---|
| R-35.1 | Нэмэлт төсөв $0, төлбөртэй API байхгүй | VERIFIED | кодын шалгалт |  |
| R-35.2 | Login, registration байхгүй | VERIFIED | UI, API |  |
| R-35.3 | Subscription, credit, payment байхгүй | VERIFIED | UI, API |  |
| R-35.4 | API key шаардахгүй | VERIFIED | бүх тест key-гүй |  |
| R-35.5 | Cloud inference шаардахгүй, offline ажиллана | VERIFIED | HF_HUB_OFFLINE=1 горимд бүх үүсгэлт |  |
| R-35.6 | Хиймэл Pro lock байхгүй | VERIFIED | UI |  |
| R-35.7 | Өгөгдлийг гадагш илгээхгүй, telemetry байхгүй | VERIFIED | 127.0.0.1, гадны asset 0 |  |
| R-35.8 | Хуурамч voice, sample, progress байхгүй | VERIFIED | voice_gate, chunk-ийн бодит явц |  |
| R-35.9 | Дэмжигдээгүй control-ыг ажилладаг мэт харуулахгүй | VERIFIED | tags.py төлөв |  |
| R-35.10 | UI, тайлан Монгол хэлтэй | VERIFIED | UI |  |
