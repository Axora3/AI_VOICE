# V22 FEATURE MATRIX

Эх өгөгдөл: `requirements.tsv` (хуучин 220), `requirements_v22.tsv` (шинэ). `VERIFIED` нь функц ажилласныг хэлнэ, хоолой сайхан гэсэн үг биш.

| Төлөв | Үндсэн 35, V2.1 | Үндсэн 35, V2.2 | 220, V2.1 | 220, V2.2 | Шинэ |
|---|---|---|---|---|---|
| VERIFIED | 17 | 25 | 184 | 207 | 15 |
| IMPLEMENTED_UNVERIFIED | 0 | 0 | 6 | 0 | 0 |
| PARTIAL | 17 | 9 | 17 | 6 | 6 |
| BLOCKED_HARDWARE | 0 | 0 | 0 | 0 | 0 |
| BLOCKED_LICENSE | 0 | 0 | 0 | 0 | 0 |
| BLOCKED_DEPENDENCY | 1 | 1 | 5 | 2 | 0 |
| BLOCKED_USER_INPUT | 0 | 0 | 2 | 5 | 0 |
| NOT_IMPLEMENTED | 0 | 0 | 6 | 0 | 0 |

## Үндсэн 35

| ID | Шаардлага | V2.1 | V2.2 | Дэд VERIFIED |
|---|---|---|---|---|
| R-01 | Монгол яриа үүсгэх, offline | PARTIAL | PARTIAL | 15 / 16 |
| R-02 | Экспорт, тоглуулагч | VERIFIED | VERIFIED | 6 / 6 |
| R-03 | TXT, DOCX, SRT импорт | VERIFIED | VERIFIED | 1 / 1 |
| R-04 | Урт бичвэр | PARTIAL | VERIFIED | 7 / 7 |
| R-05 | Гэмтлээс сэргэх | VERIFIED | VERIFIED | 2 / 2 |
| R-06 | Яриа биш гаралтыг илрүүлэх | VERIFIED | VERIFIED | 1 / 1 |
| R-07 | Тоо, товчлол, гадаад үг унших | VERIFIED | VERIFIED | 10 / 10 |
| R-08 | Дуудлагын толь | VERIFIED | VERIFIED | 5 / 5 |
| R-09 | Өнгө аясын tag | PARTIAL | PARTIAL | 7 / 8 |
| R-10 | Хоолойн сан | PARTIAL | VERIFIED | 12 / 12 |
| R-11 | Ялгаатай хоолой, төстэй хувилбар | VERIFIED | VERIFIED | 2 / 2 |
| R-12 | 30 / 100 / 300 хоолойн зорилт | PARTIAL | PARTIAL | 4 / 5 |
| R-13 | Хоолой хувилах | PARTIAL | PARTIAL | 8 / 9 |
| R-14 | Хоолой бүтээх | PARTIAL | PARTIAL | 1 / 2 |
| R-15 | Хоолой сургах | PARTIAL | PARTIAL | 10 / 13 |
| R-16 | Олон яригч | PARTIAL | VERIFIED | 6 / 6 |
| R-17 | Багцаар үүсгэх | VERIFIED | VERIFIED | 1 / 1 |
| R-18 | Аудио засварлагч | PARTIAL | VERIFIED | 6 / 6 |
| R-19 | Хадмал | VERIFIED | VERIFIED | 4 / 4 |
| R-20 | Сонсголын лаборатори, чанар | PARTIAL | PARTIAL | 4 / 6 |
| R-21 | AI туслах (ChatGPT) | VERIFIED | VERIFIED | 6 / 6 |
| R-22 | Локал LLM туслах | VERIFIED | VERIFIED | 1 / 1 |
| R-23 | Төслүүд | PARTIAL | VERIFIED | 6 / 6 |
| R-24 | Түүх | VERIFIED | VERIFIED | 5 / 5 |
| R-25 | TOON ARCHIVE | VERIFIED | VERIFIED | 5 / 5 |
| R-26 | Арилжааны хэрэглээ | VERIFIED | PARTIAL | 4 / 5 |
| R-27 | Дуу оруулга | PARTIAL | PARTIAL | 6 / 7 |
| R-28 | Загварын удирдлага | PARTIAL | VERIFIED | 6 / 6 |
| R-29 | OmniVoice GGUF | BLOCKED_DEPENDENCY | BLOCKED_DEPENDENCY | 0 / 1 |
| R-30 | Техник хангамж, CPU, санах ой | PARTIAL | VERIFIED | 10 / 10 |
| R-31 | Суулгах, асаах, нөөцлөх, тест, баримт | PARTIAL | VERIFIED | 17 / 17 |
| R-32 | Шинэчлэх | VERIFIED | VERIFIED | 1 / 1 |
| R-33 | Аюулгүй байдал | VERIFIED | VERIFIED | 5 / 5 |
| R-34 | Дизайн, хэл, тохиргоо | PARTIAL | VERIFIED | 13 / 13 |
| R-35 | Төлбөр, бүртгэл, telemetry байхгүй | VERIFIED | VERIFIED | 10 / 10 |

Дэд 220-ын нотолгоо: [V2_FEATURE_MATRIX.md](V2_FEATURE_MATRIX.md). Үлдсэн 36: [V22_REMAINING_TASKS.md](V22_REMAINING_TASKS.md).

## V2.2-ын шинэ шаардлага

| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаар |
|---|---|---|---|---|
| N22-06.1 | VITS-ийн 4 хувилбарыг шинэ өгүүлбэрээр харьцуулах | VERIFIED | vits_opt.py | Хүн сонсоогүй |
| N22-06.2 | VITS CER < 15% | VERIFIED | V22_AUDIO_QUALITY.md, BuzzASR | 4 яригчийн дундаж. CTC танигчаар ч мөн биелсэн эсэхийг тайлангаас үз |
| N22-06.3 | OmniVoice CER < 7% | PARTIAL | verify_eval.py | Нэг удаа уншвал 8.2%, дахин уншвал 6.9%. 32 хос, баттай биш |
| N22-06.4 | Сонсож шалгаад дахин унших | PARTIAL | verify_eval.py, test_v22.py | Ажилладаг. VITS-д бага зэрэг тусалсан (14.7 → 13.9%). OmniVoice-д тус нь батлагдаагүй |
| N22-07.1 | 200 ялгаатай хоолой | VERIFIED | voice_inventory.py | Автомат шалгалт. VCTK-ийн яригчдын тусгай зөвшөөрлийн маягт олдоогүй |
| N22-07.2 | 250 ялгаатай хоолой | PARTIAL | 203 / 250 | Зөвшөөрөл нь тодорхой шинэ эх сурвалж хэрэгтэй |
| N22-07.3 | Эмэгтэй хоолой нэмэх | PARTIAL | Өндөр хоолой 6 → 28 | Монгол эмэгтэй яригчийн бичлэг алга |
| N22-08.1 | Хоолойн тоо өгөгдлийн сантай таарах | VERIFIED | db_check.py, test_db_consistency.py |  |
| N22-09.1 | Нэг хүний өөр бичлэгээр яригч ялгахыг шалгах | PARTIAL | identity_sessions.py | Expresso-гийн 4 жүжигчин. Нэг хүний өөр бичлэгийн 41%-ийг өөр гэж үзсэн |
| N22-10.1 | Checkpoint-уудыг хэмжиж, нэр нууж сонгох | VERIFIED | train_e2e.py | Нийтийн бичлэгээр. Таны хоолойгоор шалгаагүй |
| N22-11.1 | Уншлагын 12-оос дээш бэлэн хэв маяг | VERIFIED | ui_e2e.mjs | 16 хэв маяг. Хурд, завсарлага, хувиралтыг өөрчилдөг, сэтгэл хөдлөл нэмдэггүй |
| N22-13.1 | 4 хүртэл хоолойг нэр нууж харьцуулах | VERIFIED | v22_e2e.py, browser |  |
| N22-13.2 | Зориулалтаар хоолой санал болгох | VERIFIED | browser | Хэмжсэн өндөр, дуудлагын оноогоор. Чихний үнэлгээ биш |
| N22-14.1 | Туслах нэр, тоо, tag-ийг хамгаалах | VERIFIED | test_textools.py |  |
| N22-14.2 | Туслахын шинэ 4 горим | VERIFIED | engines_e2e.py, test_textools.py | Локал загварын Монгол хэл алдаатай байж болно |
| N22-15.1 | TOON: үзэгдэл, бүлэг, дүр, дахин үүсгэх, багц | VERIFIED | v22_e2e.py, test_video_export.py |  |
| N22-15.2 | HyperFrames, Remotion төсөл гаргах | PARTIAL | test_video_export.py | Файлын бүтцийг шалгасан. Тэдгээр программаар видео болгож үзээгүй |
| N22-16.1 | Арилжааны аудит, баталгаагүй хоолойг хориглох | VERIFIED | V22_COMMERCIAL_AUDIT.md, test_v22.py | Хуулийн зөвлөгөө биш |
| N22-17.1 | Загварыг 10 удаа сэлгэх | VERIFIED | switch_e2e.py |  |
| N22-17.2 | Бодит санах ойн дүүргэлт | VERIFIED | oom_real.py |  |
| N22-18.1 | 9 дэлгэцийн хэмжээ | VERIFIED | ui_shots.mjs |  |
