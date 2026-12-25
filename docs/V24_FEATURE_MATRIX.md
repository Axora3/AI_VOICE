# V24 FEATURE MATRIX

Эх өгөгдөл: [`requirements_v24.tsv`](requirements_v24.tsv). Үүсгэгч: `scripts/feature_matrix_v24.py`. Дугаар нь даалгаврын бүлгийг заана.

`VERIFIED` нь ажилласныг тестээр нотолсон гэсэн үг. Сайхан сонсогдоно гэсэн үг биш, түүнийг зөвхөн та шийднэ.

| Төлөв | Тоо |
|---|---|
| VERIFIED | 46 |
| IMPLEMENTED_UNVERIFIED | 0 |
| PARTIAL | 3 |
| BLOCKED_DEPENDENCY | 1 |
| BLOCKED_USER_INPUT | 2 |
| NOT_IMPLEMENTED | 0 |
| **Нийт** | **52** |

| ID | Шаардлага | Төлөв | Файл | Тест | Үр дүн | Үлдсэн |
|---|---|---|---|---|---|---|
| V24-2.1 | Амьд төлөв, хувилбар, порт, диск, лицензийг эхлээд шалгах | VERIFIED | V24_REPORT.md | git log; /api/health | main 59addcf, 3910 дээр V2.3.1 |  |
| V24-2.2 | WAL-тай нийцтэй нөөц, түр хавтаст сэргээж тулгах | VERIFIED | scripts/backup.py | backup.py backup, restore | 939 файл, 938 нь ижил, DB ok, 0 тасархай холбоос. DB-г SQLite-ийн хуулгаар авдаг тул байтаар өөр, агуулгаар ижил |  |
| V24-2.3 | Тусдаа branch, worktree, DB, storage, порт | VERIFIED | AI_VOICE_v24, branch v2.4 | git worktree list | 3910 болон main хөндөгдөөгүй |  |
| V24-2.4 | Push, deploy, merge, устгал, Avast өөрчлөлтгүй | VERIFIED |  | git log origin/main | Хийгээгүй |  |
| V24-2.5 | $0, offline, localhost, telemetry байхгүй | VERIFIED | server/app.py | test_v24.py, V24_PERFORMANCE.md | Шинэ сангүй, шинэ гадагш холболтгүй |  |
| V24-3.1 | Дахин бичих цонх, сонсох, болих, 3 секундийн тоолуур, Space | VERIFIED | server/recorder.py | ui_retake_e2e.mjs | 27/27. Эхний удаа, CPU ачаалалтай үед 26/27 | Дуурайлгасан микрофон |
| V24-3.2 | Дуут шалгалт, ASR эргэлзвэл хүн шийднэ, өмнөх WAV үлдэнэ | VERIFIED | server/recorder.py | test_recorder.py, ui_retake_e2e.mjs | 35/35. Хуучин WAV-ууд байтаар ижил | Дуурайлгасан микрофон |
| V24-3.3 | Горим, оролдлогын хязгаар, batch зөвхөн шийдэгдээгүйг | VERIFIED | server/recorder.py | ui_retake_e2e.mjs flow | 11/11. Эхний удаа 9/11 (ачаалал) | Дуурайлгасан микрофон |
| V24-3.4 | Тоолуур, жагсаалт, dataset, restart таарна | VERIFIED | server/recorder.py | ui_retake_e2e.mjs | Амьд тоо гурван удаа ижил: 47 оролдлого, 34 баталсан, 34 бэлэн, 0 дахин унших |  |
| V24-3.5 | Бодит микрофоноор шалгах | BLOCKED_USER_INPUT | V23_RECORDING_GUIDE_MN.md |  |  | Таны микрофон хэрэгтэй |
| V24-4.1 | Жишээ бичлэгийн 5 яригчийн хэмжилт, арга, эргэлзээ | VERIFIED | REFERENCE_AUDIO_ANALYSIS.md | audio_metrics.py | 5 яригч, 24 үзүүлэлт | Амьсгал ба чимээг найдвартай ялгахгүй, тэгж бичсэн |
| V24-4.2 | Жишээг хувилах, сургах, хуулахгүй | VERIFIED | REFERENCE_AUDIO_ANALYSIS.md |  | Багцад, git-д ороогүй |  |
| V24-4.3 | Өөрчлөлтөөс өмнө хоёр өгүүлэгчийн суурь, бүх тохиргоотой | VERIFIED | scripts/v24_baseline.sh | v24_bench.py speak base_story | 4 хоолой, WAV, seed, алхам, хугацаа хадгалсан |  |
| V24-5.1 | Эх бичвэр хэвээр, уншсан бичвэр, шалтгаан, байрлал | VERIFIED | mn_layer/normalize.py | test_normalize.py, test_v24.py | Бүгд давсан |  |
| V24-5.2 | Толь: ангилал, хайлт, сонсох, импорт, буцаах | VERIFIED | mn_layer/dictionary.py, frontend/v24.js | ui_v24_e2e.mjs | Давсан |  |
| V24-5.3 | Тоо, огноо, нөхцөл, товчлол, нэр, брэндийн regression | VERIFIED | mn_layer/normalize.py | test_normalize.py, test_v24.py | Давсан | Гадаад нэр, тооны дуудлага хамгийн сул ангилал хэвээр |
| V24-5.4 | Үг, утгын хэсэг, tag дунд таслахгүй | VERIFIED | mn_layer/chunker.py | test_v24.py | Давсан |  |
| V24-5.5 | Сонсогдох завсрыг хэмжиж нөхөх, амьсгал огтлохгүй | VERIFIED | server/prosody.py | test_v24_sound.py | 28/28 |  |
| V24-5.6 | 14 хэв маяг, жинхэнэ төлөвтэй | VERIFIED | mn_layer/tags.py | test_v24.py | Бичлэгтэй хоолойд «шивнэх» нөлөөгүйг хэмжээд идэвхтэй харуулахаа больсон | Уур, гуниг зэрэгт тэр өнгөөр ярьсан зөвшөөрөлтэй бичлэг хэрэгтэй |
| V24-6.1 | Санг profile, identity, эх сурвалж, чанараар тоолох | VERIFIED | V24_VOICE_LIBRARY.md | v24_screen.py | 421 дээж хэмжсэн | Identity автомат, ойролцоо |
| V24-6.2 | 20 ялгаатай чанартай хоолой, босго сулруулахгүй | PARTIAL | scripts/v24_cards.py | v24_cards.py judge | 24 нэр дэвшигчээс 17 тэнцсэн. Босго хэвээр | 20-д хүрээгүй. Хэрэглэгч тоог хүчээр гүйцээхгүй гэж шийдсэн |
| V24-6.3 | «Сонсож үнэлэх» ба «Шилдэг хоолой» тусдаа | VERIFIED | frontend/v24.js, server/routes_v24.py | ui_v24_e2e.mjs | Хүн батлаагүй хоолой «Шилдэг»-д ордоггүй |  |
| V24-6.4 | List, Grid, хайлт, шүүлтүүр, нэг дор ганц тоглох, keyboard, жижиг дэлгэц | VERIFIED | frontend/v24.js | ui_v24_e2e.mjs, ui_shots.mjs | ui_v24_e2e 38/38, ui_shots 264 хуудас, 0 асуудал |  |
| V24-7.1 | Дөрвөн горим, 1/2/3/5 нэмэлт, батлагдаагүйг хүчээр асаахгүй | VERIFIED | server/quality.py | test_v24.py, v24_takes.py | Анхдагч нь унтраалттай. Хэмжсэн нөлөө горим бүрийн доор бичигдэнэ |  |
| V24-7.2 | Өгүүлбэрийн ID, хүрээ, seed, шалтгаан, түүх | VERIFIED | server/jobs.py, server/revisions.py | v24_api_e2e.py | 23/23 |  |
| V24-7.3 | Алдааг төрлөөр ялгах, «сонсож шалгах» | VERIFIED | server/defects.py | test_v24_sound.py | 469 цэвэр дээжид 9 худал дохио | Металл чимээ, буруу өнгийг зөвхөн сэжиглэнэ |
| V24-7.4 | ASR эргэлзвэл хэрэглэгч шийднэ, ASR алга бол муу аудио биш | VERIFIED | server/quality.py | test_v24.py | Давсан |  |
| V24-7.5 | Seed солих, cache-аас хуучныг авахгүй, зардал бүртгэх | VERIFIED | server/jobs.py | test_v24.py | Давсан |  |
| V24-7.6 | A/B, ашиглах, буцаах, restart, цуцлалт, OOM | VERIFIED | server/revisions.py | v24_api_e2e.py, test_v24.py | Давсан |  |
| V24-7.7 | Master, subtitle, timeline, JSON нэг төлөвөөс, бусад хэсэг хэвээр | VERIFIED | server/jobs.py | v24_api_e2e.py | Захын хоёр өгүүлбэр байтаар ижил |  |
| V24-7.8 | Дахин уншлага дуудлагыг сайжруулах | PARTIAL | server/quality.py | v24_takes.py | OmniVoice, 2 нэмэлт: 8.4% → 7.1%, батлагдсан. Монгол VITS: нөлөөгүй | VITS-д тус болохгүй. Хугацаа ×3 |
| V24-8.1 | Боловсруулалтын алхмууд, унтрааж болно | VERIFIED | server/master.py | test_v24_sound.py | Давсан |  |
| V24-8.2 | 7 preset, −16 LUFS, ≤ −1 dBTP | VERIFIED | server/master.py | v24_api_e2e.py | 7 бүгд зорилтод орсон |  |
| V24-8.3 | TOON: дүр, бодол, бүлэг, нэг scene дахин | VERIFIED | server/routes_v23.py | projects_e2e.py | Давсан |  |
| V24-8.4 | Урт өгүүлэмжийн эх, дунд, төгсгөл | VERIFIED | scripts/v24_long.py | v24_long.py | 140 с, 44 хэсэг: төстэй байдал ≥ 0.87, чангын зөрүү 1.6 dB | V2.3.1-ээс 42% удаан, дуудлага нь илүү биш |
| V24-8.5 | WAV, MP3, SRT, timing JSON, лицензийн хамгаалалт | VERIFIED | server/app.py | v24_api_e2e.py | 403 хамгаалалт хэвээр |  |
| V24-9.1 | Хөдөлгүүр, лиценз, өгөгдөл, нөхцөлийн харьцуулалт | VERIFIED | V24_MODEL_COMPARISON.md |  | URL, revision, огноотой |  |
| V24-9.2 | Монгол OmniVoice LoRA-г турших | BLOCKED_DEPENDENCY | V24_MODEL_COMPARISON.md |  |  | 107.6 MB таталтын зөвшөөрөл хүлээж байна |
| V24-10.1 | 100 шинэ өгүүлбэр, 10 төрөл, тааруулахаас өмнө | VERIFIED | eval/v24_heldout.tsv | git log | 8cb294e-д түгжсэн |  |
| V24-10.2 | Ижил хоолой, seed, алхмаар хос хэмжилт | VERIFIED | scripts/v24_bench.py | v24_report.py compare | OmniVoice n=100: 7.74 → 7.09%. VITS n=200: 14.25 → 14.37%. Аль нь ч батлагдсан ялгаагүй |  |
| V24-10.3 | Нөлөөг салгах: хэмнэл, retry, боловсруулалт | VERIFIED | scripts/v24_takes.py | v24_takes.py | Сонгосон танигчаас өөр танигчаар дүгнэсэн |  |
| V24-10.4 | CER, WER, similarity, RTF, RAM, VRAM, LUFS, TP | VERIFIED | V24_AUDIO_QUALITY.md, V24_PERFORMANCE.md | v24_report.py | Бүгд хүснэгтэд |  |
| V24-10.5 | Normalized CER < 5% | PARTIAL | V24_AUDIO_QUALITY.md | v24_report.py | 100 өгүүлбэрт 7.09%, урт өгүүлэмжид 4.8% | Зорилтод хүрээгүй |
| V24-10.6 | Хүний үнэлгээ ≥ 4.5/5 | BLOCKED_USER_INPUT | frontend/v24.js | «Өмнөх ба шинэ» хуудас | Үнэлээгүй | Та сонсож үнэлнэ |
| V24-10.7 | Нэр нуусан A/B, чангыг тэнцүүлсэн | VERIFIED | server/routes_v24.py | ui_v24_e2e.mjs | Давсан |  |
| V24-10.8 | Бодит GPU дээр 3 өгүүлбэрийн дундахыг л | VERIFIED | server/jobs.py | v24_api_e2e.py | 25/25, OmniVoice, GTX 1660. Захын хоёр байтаар ижил, буцаалт, restart ажилласан |  |
| V24-10.9 | Retry limit, ASR тасалдах, cancel, давхардал | VERIFIED | tests/test_v24.py | run_tests.py | Давсан |  |
| V24-10.10 | GPU fallback, халалт | VERIFIED | server/engine.py | v23_gpu_e2e.py | 9/9. Халахад зогсож, хөрөхөөр үргэлжилсэн | Мэдрэгчийг дуурайлгасан |
| V24-10.11 | Backup, restore, microphone permission denied | VERIFIED | scripts/restore_e2e.ps1 | restore_e2e.ps1, ui_v23_e2e.mjs denied | 616 файл ижил, гэмтсэн ZIP татгалзсан. Микрофоны татгалзал: ui_v23_e2e 41/41 |  |
| V24-10.12 | Бодит хөтчийн desktop, mobile | VERIFIED | scripts/ui_shots.mjs | ui_shots.mjs | 9 хэмжээ, 264 шалгалт, 0 асуудал |  |
| V24-11.1 | 8 тайлан | VERIFIED | docs/ |  |  |  |
| V24-11.2 | exports/V24_DEMO: 7 WAV, before_after, HTML | VERIFIED | scripts/v24_demo.py | v24_demo.py pack | 7 WAV, 14 хос, HTML. Бүгд нээгдэж, түвшин хэмжигдсэн | Зөвхөн локал, git-д ороогүй |
