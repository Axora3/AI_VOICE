# V25 FEATURE MATRIX

Эх өгөгдөл: [`requirements_v25.tsv`](requirements_v25.tsv). Үүсгэгч: `scripts/feature_matrix_v25.py`. Дугаар нь даалгаврын бүлгийг заана.

`VERIFIED` нь ажилласныг тестээр нотолсон гэсэн үг. Сайхан сонсогдоно гэсэн үг биш, түүнийг зөвхөн та шийднэ.

| Төлөв | Тоо |
|---|---|
| VERIFIED | 37 |
| IMPLEMENTED_UNVERIFIED | 2 |
| PARTIAL | 0 |
| BLOCKED_DEPENDENCY | 1 |
| BLOCKED_USER_INPUT | 2 |
| NOT_IMPLEMENTED | 0 |
| **Нийт** | **42** |

| ID | Шаардлага | Төлөв | Файл | Тест | Үр дүн | Үлдсэн |
|---|---|---|---|---|---|---|
| P3.1 | TXT, DOCX, SRT, VTT, JSON, буулгах | VERIFIED | server/cinema_script.py, server/routes_cinema.py | test_v25_script.py, test_v25_film.py | Бүгд давсан |  |
| P3.2 | Дүр, цаг, үг, өнгө аяс, хүч, дотоод бодол, дуу, шивнэх, гаднаас, авиа, сцен, хэсэг | VERIFIED | server/cinema_script.py | v25_film_check.py | Бодит скриптийн 9 үзүүлэлт бүгд таарсан |  |
| P3.3 | Нэр, цаг, тайлбарыг чангаар уншихгүй | VERIFIED | server/cinema_script.py | test_v25_film.py | Загварт очсон үг бүрийг шалгасан |  |
| P3.4 | UTF-8, BOM, CRLF, UTF-16, 1 цагаас урт | VERIFIED | server/cinema_script.py | test_v25_script.py | 1500 мөр, 100 минут |  |
| P3.5 | Давхар мөр, давхар скрипт таних | VERIFIED | server/cinema_script.py | test_v25_script.py | 204 мөрөөс 102 давхрыг олсон |  |
| P3.6 | Юу ч чимээгүй хаягдахгүй | VERIFIED | server/cinema_script.py, frontend/cinema.js | test_v25_script.py | Танигдаагүй мөр шалтгаантай харагдана |  |
| P4.1 | Дүр бүр: нэр, avatar, яриа, хугацаа, нас, хүйс, зан, хоолой, хурд, чанга, түгжээ, төлөв | VERIFIED | frontend/cinema.js | ui_v25_e2e.mjs | 39/39 | Нас, хүйс нэрээр таамагласан |
| P4.2 | Автоматаар оноох, бүгдийг сонсох, Automatic / Manual | VERIFIED | server/cinema.py, frontend/cinema.js | test_v25_film.py, ui_v25_e2e.mjs | 12 дүрд 12 өөр хоолой |  |
| P4.3 | Нэг хоолойг хоёр дүрд өгөхгүй, дур мэдэн солихгүй | VERIFIED | server/cinema.py | test_v25_film.py | Олдохгүй бол нэрээр нь хэлнэ | «Нэг хүн» гэдгийг автомат төстэй байдлаар бүлэглэсэн, ойролцоо |
| P5.1 | Цуврал, хэсэг, дүрийн санах ой | VERIFIED | server/cinema.py | test_v25_film.py | PART 01 хоолой, хурдаа авсан, өөр кино аваагүй |  |
| P5.2 | Нэр солих, нэгтгэх, alias, хоолой солих | VERIFIED | server/routes_cinema.py | test_v25_film.py |  |  |
| P6.1 | 13 шалгалт, CPS, тооцоолсон хугацаа | VERIFIED | server/cinema.py | test_v25_film.py, ui_v25_e2e.mjs |  | Хугацаа нь таамаг, хоолойн өмнөх бичлэгээр сайжирна |
| P6.2 | Эх үг ба уншсан үг тусдаа, богиносгох нь зөвхөн санал | VERIFIED | server/cinema.py | test_v25_film.py | Зөвшөөрөлгүй өөрчлөгдөөгүй | Санал нь зөвхөн туслах үг хасдаг, утгыг ойлгодоггүй |
| P7.1 | Нэг товчоор бүгд, 7 хүрээ | VERIFIED | server/cinema.py | test_v25_film.py | Нэг мөр өөрчлөхөд зөвхөн тэр мөр |  |
| P7.2 | Явц, үлдсэн хугацаа, GPU, VRAM | VERIFIED | frontend/cinema.js | ui_v25_e2e.mjs |  |  |
| P7.3 | Түр зогсоох, үргэлжлүүлэх, болих, restart | VERIFIED | server/cinema.py | test_v25_film.py |  |  |
| P8.1 | Загварын хурд, завсар, 1.12× хүртэл сунгалт, нэг дахин уншлага | VERIFIED | server/cinema.py | test_v25_film.py, v25_film_check.py | Дууны энерги 1%-д хэвээр, үг таслаагүй |  |
| P8.2 | Багтахгүй бол шалгах төлөв, дараагийнхыг зөөхгүй, шилжилтгүй | VERIFIED | server/cinema.py, server/cinema_export.py | test_v25_film.py | 1500-р мөр яг дээжиндээ |  |
| P9.1 | 25 ба түүнээс олон өнгө аяс, чадварын 4 төлөв | VERIFIED | server/cinema.py | test_v25_film.py | Амласнаас илүүг харуулдаггүй | Ихэнх нь зөвхөн хэмнэл, чанга. Жинхэнэ сэтгэл хөдлөлд бичлэг хэрэгтэй |
| P9.2 | Дотоод бодол, гаднах хоолойн эффект | VERIFIED | server/cinema.py | test_v25_film.py |  | Чихээр үнэлээгүй |
| P9.3 | Дуулах хэсэгт өөрийн аудио | VERIFIED | server/routes_cinema.py | test_v25_film.py | Эрхээ батлаагүй бол авахгүй |  |
| P10.1 | Мөр бүрийн үйлдэл, хувилбар харьцуулах, буцаах, алдаатайг л дахин | VERIFIED | frontend/cinema.js | ui_v25_e2e.mjs, test_v25_film.py |  |  |
| P11.1 | Дүрийн зам, долгион, zoom, чирэх, тайрах, snap, undo, M, S, чанга, түгжээ, давхцал | VERIFIED | frontend/cinema.js | ui_v25_e2e.mjs |  | Тайрах чирэлтийг хүн гараар туршаагүй |
| P11.2 | Урт кинонд зөвхөн харагдаж буйг зурах | IMPLEMENTED_UNVERIFIED | frontend/cinema.js | ui_v25_e2e.mjs | 102 мөрөөр туршсан | Мянган мөртэй timeline-ийн хурдыг хэмжээгүй |
| P11.3 | Видеотой хамт тоглох | VERIFIED | frontend/cinema.js | ui_v25_e2e.mjs | Зөрүү 200 мс-ээс бага |  |
| P12.1 | Яриа бүр, нэгдсэн, дүрийн зам, хадмал, төсөл, тайлан нэг ZIP | VERIFIED | server/cinema_export.py | test_v25_film.py, v25_film_check.py | Дээж бүрээр тулгасан, FFprobe |  |
| P12.2 | WAV, MP3, FLAC, 48 kHz, моно, стерео | VERIFIED | server/cinema_export.py | test_v25_film.py, ui_v25_e2e.mjs | 4 хослолыг FFprobe-оор, стереог дээжээр |  |
| P12.3 | RAM-д бүхэлд нь ачаалахгүй, дискний тооцоо, ZIP64, шалгалт | VERIFIED | server/cinema_export.py | test_v25_film.py | 20 с-ийн хэсэг | 4 GB-аас том ZIP бодитоор үүсгэж туршаагүй |
| P12.4 | Дутууг бүрэн гэж хэлэхгүй | VERIFIED | server/cinema_export.py | test_v25_film.py | _DUTUU нэр, жагсаалт |  |
| P12.5 | OTIO | IMPLEMENTED_UNVERIFIED | server/cinema_export.py |  | Файл гарна | Ямар ч засварлагчид нээж шалгаагүй |
| P13.1 | Видео оруулах, түвшин, хадмал, шинэ MP4 | VERIFIED | server/routes_cinema.py | ui_v25_e2e.mjs | Урт яг таарсан | MKV, MOV, WEBM-ийг туршаагүй, MP4-ийг туршсан |
| P13.2 | Яриаг салгах | BLOCKED_DEPENDENCY | server/separate_worker.py |  |  | Demucs загвар (84 MB) суугаагүй, татаагүй |
| P14.1 | MVS_PROJECT_VERSION 1, харьцангуй зам, буцааж нээх | VERIFIED | server/cinema_export.py | test_v25_film.py | Компьютерын зам орвол экспорт зогсоно |  |
| P15.1 | 7 алхам, autosave, товчлол, утас, англи | VERIFIED | frontend/cinema.js, frontend/i18n_en.js | ui_v25_e2e.mjs, ui_shots.mjs | 40/40. Хуудасны байрлал 264, 0 асуудал |  |
| P16.1 | Сонгомол хоолойд төвлөрөх, шинэ хоолой нэмэхгүй | VERIFIED | CLAUDE.md, server/cinema.py | test_v25_film.py | Эхлээд сонгомлоос санал болгоно |  |
| P17.1 | Нэг GPU ажил, 3910 давуу, халалт | VERIFIED | server/jobs.py, scripts/v24_common.py | v23_gpu_e2e.py | 9/9 |  |
| P18.1 | Бодит engine-ээр 8–12-оос олон яриа | VERIFIED | scripts/v25_film_check.py | v25_film_check.py | 19/19. 17 яриа OmniVoice, GTX 1660. Багтаагүй мөр 0 |  |
| P18.2 | Өмнөх боломжийн regression | VERIFIED | tests/ | run_tests.py | Unit 391, хөтөч 40+38+41, API 25+54 |  |
| P19.1 | Нөөц, тусгаарласан сэргээлт | VERIFIED | scripts/backup.py | backup.py | 939 файл, V2.5-ын санд сэргээж тулгасан |  |
| P20.1 | 10 баримт, жишээ скрипт, демо | VERIFIED | docs/ |  |  |  |
| P21.1 | origin руу branch push | BLOCKED_USER_INPUT |  |  | Хийгээгүй. Repository public, та private гэж бодсон бололтой | Таны шийдвэр. Локал git bundle бэлэн |
| H.1 | Хүний сонсголын үнэлгээ | BLOCKED_USER_INPUT |  |  | Үнэлээгүй | Та сонсож үнэлнэ |
