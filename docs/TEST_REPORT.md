# TEST REPORT

Огноо: 2026-12-24.

## 1. Model-гүй тест

| Багц | Үр дүн |
|---|---|
| `pytest tests/` | 79 / 79 |
| `node tests/js/test_ai_diff.mjs` | 9 / 9 |

## 2. Ажиллаж буй server (GPU-гүй)

`scripts/api_smoke2.py`: 38 / 38. Импорт, толь, төсөл, хамгаалалт, editor, merge, TOON bundle, дараалал, Listening Lab.

## 3. Бодит model (OmniVoice, GTX 1660)

| Тест | Үр дүн |
|---|---|
| eval20: 5 хоолой × 20 өгүүлбэр | 100/100 үүссэн |
| `gpu_e2e.py`: design → хадгалах → ашиглах; batch-ийг дундуур нь зогсоож үргэлжлүүлэх | бүгд давсан |
| `clone_e2e.py`: clone, давхардал, consistency | давсан (синтетик reference) |
| `longform_test.py`: 10,222 тэмдэгт, cancel → resume | 48/48 chunk, 713 сек аудио |
| `crash_e2e.py`: ажлын дундуур process унагаж сэргээх; Lab үнэлгээ хадгалагдах (тусдаа server) | 5/5 |
| Олон яригч, нэг яригчийг дахин үүсгэх | давсан |

## 4. Windows script

Setup, Start, Stop (давтан ажиллуулах орсон), Diagnose, Backup бүгд ажилласан. Restore-ийг түр фолдерт туршиж, 73 хоолой, 130 үүсгэлт эх DB-тэй таарсан. Update зөвхөн parse шалгасан.

## 5. Тестээр илэрч зассан алдаанууд

| Алдаа | Нөлөө |
|---|---|
| Start-Studio.cmd-ийн health шалгалт үргэлж унадаг | Ассан server-ийг "асахгүй байна" гэж мэдээлэх байсан |
| .ps1 файлд BOM байхгүй | Setup, Update PowerShell 5.1 дээр ажиллахгүй байсан |
| `backups/` git-д ignore хийгдээгүй | Хувийн хоолой repo руу орох эрсдэл |
| SpeechBrain-ийг server дотор import хийх | Дараагийн бүх TTS ажлыг эвддэг байсан; тусдаа process болгосон |
| Нэг batch доторх давхардал | Алгасдаггүй байсан |
| Кирилл нэртэй SRT экспорт | 500 алдаа |

## 6. Туршаагүй

Микрофон ба бодит хүний clone, CPU fallback, OOM, Update-Studio.ps1, жижиг дэлгэц, автомат Playwright suite.
