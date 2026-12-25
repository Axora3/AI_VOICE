# V23 FEATURE MATRIX

Эх өгөгдөл: `requirements.tsv` (220), `requirements_v22.tsv` (21), `requirements_v23.tsv` (шинэ). Үүсгэгч: `scripts/feature_matrix_v23.py`. V2.2-ын төлөвийг Git-ийн `dab05ec`-ээс уншдаг.

`VERIFIED` нь функц ажилласныг хэлнэ. Хоолой сайхан сонсогдоно гэсэн үг биш, түүнийг зөвхөн та сонсож шийднэ.

| Төлөв | Хуучин 241, V2.2 | Хуучин 241, V2.3 | V2.3-ын шинэ |
|---|---|---|---|
| VERIFIED | 222 | 224 | 30 |
| IMPLEMENTED_UNVERIFIED | 0 | 0 | 0 |
| PARTIAL | 12 | 10 | 0 |
| BLOCKED_HARDWARE | 0 | 0 | 0 |
| BLOCKED_LICENSE | 0 | 0 | 0 |
| BLOCKED_DEPENDENCY | 2 | 2 | 0 |
| BLOCKED_USER_INPUT | 5 | 5 | 0 |
| NOT_IMPLEMENTED | 0 | 0 | 0 |
| **Нийт** | **241** | **241** | **30** |

Буцаж муудсан хуучин шаардлага: **0**.

## Үлдсэн 19 шаардлага

| ID | Шаардлага | V2.2 | V2.3 | Нотолгоо | Үлдсэн |
|---|---|---|---|---|---|
| R-01.10 | Stability, similarity | BLOCKED_DEPENDENCY | **BLOCKED_DEPENDENCY** | omnivoice.py: GenerationConfig-ийн 11 параметрийг жагсаасан, ийм нь алга. VITS-д ч алга | Загварт тийм удирдлага байхгүй. Хуурамч гулсуур нэмээгүй |
| R-09.6 | Сэтгэл хөдлөлийн бодит удирдлага (уур, гуниг...) | PARTIAL | **PARTIAL** | v22_e2e.py, Хоолойн дэлгэрэнгүй: «Ердийнтэй харьцуулах» | Өөрийн хоолойд, тэр өнгөөр ярьсан бичлэгтэй бол. Нэр нуусан харьцуулалт нэмсэн. Бодит хүний сэтгэл хөдлөлтэй бичлэгээр сонсож батлаагүй |
| R-12.3 | Урт хугацаа: 300+ ялгаатай хоолой | PARTIAL | **PARTIAL** | 203 / 300. Нэмэлт эх сурвалжийг судалсан: V23_REMAINING.md | Шинэ зөвшөөрөлтэй хүн, таталтын зөвшөөрөл хэрэгтэй |
| R-13.2 | Микрофон бичлэг | BLOCKED_USER_INPUT | **BLOCKED_USER_INPUT** | ui_e2e.mjs, ui_v23_e2e.mjs: ДУУРАЙЛГАСАН микрофон. «Миний 5 шалгалт»-аас хөтөлнө | Таны бодит микрофон хэрэгтэй |
| R-14.2 | Чөлөөт текст тайлбараар хоолой | PARTIAL | **VERIFIED** | test_v22.py, v22_e2e.py: дэмжсэн, дэмждэггүй, ойлгоогүй үгийг тусад нь харуулна | Загвар хүйс, нас, өндөр, шивнээг л гаргана. Бусад тайлбар үйлчлэхгүй, программ үүнийг хэлдэг |
| R-15.3 | Recorder: Space, replay, re-record, skip, prev/next | BLOCKED_USER_INPUT | **BLOCKED_USER_INPUT** | ui_v23_e2e.mjs: ДУУРАЙЛГАСАН микрофон. Сервер бодит төхөөрөмжийн үйлдлийг тусад нь бүртгэнэ | Таны бодит микрофон хэрэгтэй |
| R-15.4 | Микрофон сонгох, level meter, clipping анхааруулга | BLOCKED_USER_INPUT | **BLOCKED_USER_INPUT** | ui_v23_e2e.mjs, test_v23.py: салсан, татгалзсан, 50 Гц-ийн чимээ | Таны 5 бичлэгийн 3 нь цахилгааны чимээ, 2 нь бүрэн чимээгүй. Микрофоноо шалгаад дахин бичнэ |
| R-15.12 | YouTube импорт (өөрийн видео), Demucs | PARTIAL | **PARTIAL** | media_e2e.py: видеоноос 4 клип. Demucs холболтыг санамсаргүй жинтэй загвараар шалгасан | Demucs-ийн 84 MB жин суугаагүй, таны зөвшөөрөл хэрэгтэй. Чанарыг хэмжээгүй. Холбоосоос татахгүй |
| R-20.4 | Хүний blind A/B үнэлгээ | BLOCKED_USER_INPUT | **BLOCKED_USER_INPUT** | v23_api_e2e.py: сонголт сервер дээр хадгалагдаж, дахин нээхэд үлдэнэ | Таны сонголт 0 |
| R-20.6 | Хэрэглэгчийн сонсголын үнэлгээ | BLOCKED_USER_INPUT | **BLOCKED_USER_INPUT** | v23_api_e2e.py, ui_v23_e2e.mjs: оноо, тайлбар хадгалагдана | Таны үнэлгээ 0 |
| R-26.3 | Арилжаанд ашиглах боломжтой Монгол engine | PARTIAL | **PARTIAL** | V22_COMMERCIAL_AUDIT.md. 2026-12-25-нд дахин шалгасан: картад өгөгдөл бичээгүй, асуулт 0. Ноорог: V23_VITS_QUESTION_DRAFT.md | 66 хоолой COMMERCIAL_REVIEW_REQUIRED хэвээр. Бүрэн баталгаатай 0 |
| R-27.4 | Local орчуулга | PARTIAL | **PARTIAL** | test_v23.py, media_e2e.py: тоо, нэгж, үгүйсгэл, нэр шалгана. «30 жил → 300 жил» баригдана. Ноорог, баталсан SRT тусдаа | Орчуулгын чанар өөрөө сайжраагүй, хэмжээгүй. Загвар CC-BY-NC |
| R-29.1 | GGUF, Vulkan benchmark | BLOCKED_DEPENDENCY | **BLOCKED_DEPENDENCY** | 2026-12-25-нд дахин шалгасан: omnivoice.cpp-д нэг ч release гараагүй | Vulkan SDK суулгаж өөрөө хөрвүүлэх шаардлагатай |
| N22-06.3 | OmniVoice CER < 7% | PARTIAL | **PARTIAL** | retake_eval.py: 8 яригч × 10 шинэ өгүүлбэр, 32 алхам: 8.5% (95%: 6.8–10.4%) | Зорилт 7% биелээгүй. Шүүгч BuzzASR өөрөө алддаг |
| N22-06.4 | Сонсож шалгаад дахин унших | PARTIAL | **VERIFIED** | retake_eval.py: ижил эхний аудиотой 80 хос, сонгоход ашиглаагүй шүүгчээр. 8.5% → 8.2%, өөрчлөлт −0.35 нэгж (95%: −1.7…+1.1), хугацаа +47% | Шаардсан хэмжилт хийгдсэн. OmniVoice-д дахин унших нь тустай гэдэг БАТЛАГДААГҮЙ |
| N22-07.2 | 250 ялгаатай хоолой | PARTIAL | **PARTIAL** | 203 / 250. R-12.3-ын завсрын зорилт, тусдаа тоолохгүй | Зөвшөөрөл нь тодорхой шинэ эх сурвалж хэрэгтэй |
| N22-07.3 | Эмэгтэй хоолой нэмэх | PARTIAL | **PARTIAL** | Монгол эмэгтэй нэвтрүүлэгчийн MnTTS олдсон (8 цаг, өгүүлэлд CC BY 4.0). Импортлох зам: Хоолой хувилах, өөрийн файл | Татахад таны зөвшөөрөл, лицензийн зөрүүг тодруулах хэрэгтэй. Хүйсийг дууны өндрөөр тогтоохгүй |
| N22-09.1 | Нэг хүний өөр бичлэгээр яригч ялгахыг шалгах | PARTIAL | **PARTIAL** | identity_sessions.py: өөрчлөгдөөгүй | Нэг хүний өөр бичлэгийн 41%-ийг өөр гэж үзсэн, 4 жүжигчин. Өөр өдрийн бичлэгтэй шинэ өгөгдөл алга |
| N22-15.2 | HyperFrames, Remotion төсөл гаргах | PARTIAL | **PARTIAL** | video_render_e2e.py: HyperFrames 0.10.46-аар бодит MP4: 250 / 250 frame, дууны таарал 1.000, хадмал 1 frame дотор, бүтэн decode | Remotion энэ компьютерт алга, татаагүй (BLOCKED_DEPENDENCY) |

## V2.3-ын шинэ шаардлага

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаар |
|---|---|---|---|---|
| V23-00.1 | Нөөц хоолойн бичлэгийг бүрэн агуулах | VERIFIED | restore_e2e.ps1 (565 файл ижил), test_backup.py | Өмнөх 6 нөөцөд бичлэг байгаагүй |
| V23-00.2 | Сэргээхэд шинэ бичлэг, одоогийн өгөгдөл алдагдахгүй | VERIFIED | test_backup.py, restore_e2e.ps1 |  |
| V23-00.3 | V2.2 руу буцаж, дахин V2.3 болох | VERIFIED | Өгөгдлийн хуулбар дээр хоёр кодыг ээлжлэн ажиллуулсан | V2.2-т хийсэн шинэ бичлэг V2.3-т нэмэгдэнэ, эсрэгээр харагдахгүй |
| V23-REC.1 | Нийт тоо: 30–300, өөрийн тоо, 301 | VERIFIED | test_recorder.py, v23_api_e2e.py, ui_v23_e2e.mjs |  |
| V23-REC.2 | Суулт, өдрийн зорилт, үлдэгдэл | VERIFIED | test_recorder.py, ui_v23_e2e.mjs | Өдрийн зорилт нь сануулга |
| V23-REC.3 | Хугацааг хэрэглэгчийн хурдаар шинэчлэх | VERIFIED | test_recorder.py, browser | 5 бичлэг хүртэл тооцоо гэж бичнэ |
| V23-REC.4 | Ангилал, тэнцвэр, өгүүлэгч, өөрийн жагсаалт | VERIFIED | test_recorder.py: 30, 50, 100-д 9-өөс дээш ангилал |  |
| V23-REC.5 | TXT, CSV, paste импорт, урьдчилж харах | VERIFIED | test_recorder.py, ui_v23_e2e.mjs |  |
| V23-REC.6 | Бичүүлдэггүй 20 шалгах өгүүлбэр | VERIFIED | test_recorder.py, train_v23_e2e.py |  |
| V23-REC.7 | Space, тоолол, дахин бичих, алгасах, сонсох, waveform | VERIFIED | ui_v23_e2e.mjs | ДУУРАЙЛГАСАН микрофон. Бодит нь R-15.3 |
| V23-REC.8 | Олон уншлага, нэг нь тоологдоно, юу ч дарагдахгүй | VERIFIED | test_recorder.py, ui_v23_e2e.mjs |  |
| V23-REC.9 | Чимээгүй, чанга, шуугиантай, давхардсан, буруу бичлэг | VERIFIED | v23_api_e2e.py, test_v23.py | 50 Гц-ийн чимээ, дуу ирэхгүй микрофоныг нэрлэж хэлнэ |
| V23-REC.10 | Тасарсан хадгалалт, салсан микрофон, татгалзсан зөвшөөрөл, дахин асаалт | VERIFIED | test_recorder.py, ui_v23_e2e.mjs |  |
| V23-REC.11 | 30 → 100 → 300, 120 → 50 → 300 | VERIFIED | test_recorder.py |  |
| V23-REC.12 | Профайл бүр тусдаа | VERIFIED | test_recorder.py, v23_api_e2e.py |  |
| V23-REC.13 | Сургалтын жагсаалтыг царцаах, яг ижил өгөгдлөөр үргэлжлүүлэх | VERIFIED | train_v23_e2e.py, бодит GPU | VITS-ийн хоолойгоор. Таны хоолойгоор хийгээгүй |
| V23-REC.14 | Өөр хэмжээтэй сургалтыг ижил шинэ өгүүлбэрээр харьцуулах | VERIFIED | train_v23_e2e.py: 30 ба 40 бичлэг | 100, 300 бичлэгийн үр дүн таны бичлэгийг хүлээнэ |
| V23-01 | Smart Generation | VERIFIED | test_v23.py, v23_api_e2e.py, ui_v23_e2e.mjs | Дүрэмд суурилсан санал. Хоолой, engine солихгүй |
| V23-02 | Selective Retake | VERIFIED | test_v23.py, v23_api_e2e.py | Сэжгийг яриа таних загвар заадаг, алдаж болно |
| V23-03 | Smart Cache | VERIFIED | test_v23.py: түлхүүрийн 15 өөрчлөлт, v23_api_e2e.py |  |
| V23-04 | Voice Consistency | VERIFIED | test_v23.py, v23_api_e2e.py | 48 хүртэл хэсгийн өнгийг жигд сонгож хэмжинэ |
| V23-05 | Thermal Monitor | VERIFIED | test_v23.py, v23_gpu_e2e.py, bench_v23.py |  |
| V23-06 | Automatic Pause | VERIFIED | v23_gpu_e2e.py, train_v23_e2e.py: бодит ажил, ДУУРАЙЛГАСАН халалт | Санаатай халаагаагүй |
| V23-07 | Generation Scheduler | VERIFIED | test_v23.py, v23_api_e2e.py, ui_v23_e2e.mjs | Нойр, хоцролтыг цаг шилжүүлж туршсан. Бодит нойр туршаагүй |
| V23-08 | Accurate ETA | VERIFIED | test_v23.py, v23_gpu_e2e.py, bench_v23.py |  |
| V23-09 | Automatic Pronunciation | VERIFIED | v23_api_e2e.py, ui_v23_e2e.mjs, test_v23.py |  |
| V23-10 | Narration Timeline | VERIFIED | v23_api_e2e.py, ui_v23_e2e.mjs | Хэсэг хуваах, нэгтгэх байхгүй |
| V23-11 | Voice Comparison | VERIFIED | v23_api_e2e.py, ui_v23_e2e.mjs | Хүний сонголт одоогоор 0 |
| V23-12 | Quality Dashboard | VERIFIED | v23_api_e2e.py, ui_v23_e2e.mjs | V2.3-аас өмнөх ажилд ихэнх багана N/A |
| V23-13 | Таны 5 шалгалтын нэг цэс | VERIFIED | v23_api_e2e.py, ui_v23_e2e.mjs | 5-аас 0 нь хийгдсэн |

## Үндсэн 35

| ID | Шаардлага | V2.2 | V2.3 |
|---|---|---|---|
| R-01 | Монгол яриа үүсгэх, offline | PARTIAL | PARTIAL |
| R-02 | Экспорт, тоглуулагч | VERIFIED | VERIFIED |
| R-03 | TXT, DOCX, SRT импорт | VERIFIED | VERIFIED |
| R-04 | Урт бичвэр | VERIFIED | VERIFIED |
| R-05 | Гэмтлээс сэргэх | VERIFIED | VERIFIED |
| R-06 | Яриа биш гаралтыг илрүүлэх | VERIFIED | VERIFIED |
| R-07 | Тоо, товчлол, гадаад үг унших | VERIFIED | VERIFIED |
| R-08 | Дуудлагын толь | VERIFIED | VERIFIED |
| R-09 | Өнгө аясын tag | PARTIAL | PARTIAL |
| R-10 | Хоолойн сан | VERIFIED | VERIFIED |
| R-11 | Ялгаатай хоолой, төстэй хувилбар | VERIFIED | VERIFIED |
| R-12 | 30 / 100 / 300 хоолойн зорилт | PARTIAL | PARTIAL |
| R-13 | Хоолой хувилах | PARTIAL | PARTIAL |
| R-14 | Хоолой бүтээх | PARTIAL | VERIFIED |
| R-15 | Хоолой сургах | PARTIAL | PARTIAL |
| R-16 | Олон яригч | VERIFIED | VERIFIED |
| R-17 | Багцаар үүсгэх | VERIFIED | VERIFIED |
| R-18 | Аудио засварлагч | VERIFIED | VERIFIED |
| R-19 | Хадмал | VERIFIED | VERIFIED |
| R-20 | Сонсголын лаборатори, чанар | PARTIAL | PARTIAL |
| R-21 | AI туслах (ChatGPT) | VERIFIED | VERIFIED |
| R-22 | Локал LLM туслах | VERIFIED | VERIFIED |
| R-23 | Төслүүд | VERIFIED | VERIFIED |
| R-24 | Түүх | VERIFIED | VERIFIED |
| R-25 | TOON ARCHIVE | VERIFIED | VERIFIED |
| R-26 | Арилжааны хэрэглээ | PARTIAL | PARTIAL |
| R-27 | Дуу оруулга | PARTIAL | PARTIAL |
| R-28 | Загварын удирдлага | VERIFIED | VERIFIED |
| R-29 | OmniVoice GGUF | BLOCKED_DEPENDENCY | BLOCKED_DEPENDENCY |
| R-30 | Техник хангамж, CPU, санах ой | VERIFIED | VERIFIED |
| R-31 | Суулгах, асаах, нөөцлөх, тест, баримт | VERIFIED | VERIFIED |
| R-32 | Шинэчлэх | VERIFIED | VERIFIED |
| R-33 | Аюулгүй байдал | VERIFIED | VERIFIED |
| R-34 | Дизайн, хэл, тохиргоо | VERIFIED | VERIFIED |
| R-35 | Төлбөр, бүртгэл, telemetry байхгүй | VERIFIED | VERIFIED |

## Өөрчлөлтгүй VERIFIED

V2.2-ын VERIFIED мөр бүрийн нотолгоо [V2_FEATURE_MATRIX.md](V2_FEATURE_MATRIX.md), [V22_FEATURE_MATRIX.md](V22_FEATURE_MATRIX.md)-д хэвээр. V2.3 дээр дахин ажиллуулсан тестүүд: [V23_REPORT.md](V23_REPORT.md).
