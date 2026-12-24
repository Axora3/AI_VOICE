# UI QA REPORT

Огноо: 2026-12-24. Арга: Claude desktop-ийн built-in browser (Chromium) ашиглаж `http://127.0.0.1:3910` дээрх бодит server-ийг шалгасан. Mock ашиглаагүй.

## 1. Автомат route шалгалт (21 route)

Цэсний route бүрийг нээж 1.8 сек хүлээгээд дараах зүйлсийг тоолсон: хуудасны текст, товч, `href="#"` dead link, JS `error` / `unhandledrejection`.

| Route | Төлөв | Тэмдэглэл |
|---|---|---|
| studio, voices, history, lab, clone, design, multi, batch, subs, editor, projects, dict, toon, exports, models, settings, device, help, dev | ✅ render, 0 JS алдаа, 0 dead link | |
| train (Хоолой сургах) | ⚪ "удахгүй" гэж идэвхгүй | Хэрэгжээгүй. Хуурамч товчгүй |
| dub (Dubbing Studio) | ⚪ "удахгүй" гэж идэвхгүй | Хэрэгжээгүй. Хуурамч товчгүй |

## 2. Бодит үйлдлийн тест (browser JS / API, бодит өгөгдөл)

| Модуль | Шалгасан урсгал | Үр дүн |
|---|---|---|
| Voice Studio | Бичвэр → Үүсгэх → player → WAV/MP3/FLAC | ✅ |
| Voice Library | шүүлтүүр, preview, сонгох, quarantine, identity шүүлтүүр | ✅ (identity шүүлтүүрийг gate-ийн дараа шалгана) |
| Multi-Speaker | 3 яригч, 4 мөр → mix + 3 track, нэг яригчийг дахин үүсгэх | ✅ |
| Emotion tag picker | хайлт, ангилал, төлвийн badge, cursor байрлалд оруулах | ✅ |
| ChatGPT туслах | буруу хариулт (үг өөрчлөгдсөн) → хориглох + байрлал заах; зөв хариулт → 3 өөрчлөлт, дэмжигдээгүй tag анхдагчаар сонгоогүй; 1-ийг нь хэрэглэх; undo; уншлагын горим 4 өөрчлөлт | ✅ |
| Listening Lab | sets/items/audio API, хураангуй хүснэгт | ✅ (CER нь ASR дуусахад бөглөгдөнө) |
| Batch Studio | бодит ажлыг дундуур нь pause → resume, давхардал алгасах (API) | ✅ |
| Audio Editor | trim+fade+gain+tempo+loudnorm → шинэ бичлэг (2.0с ≈ 2.5/1.25), эх аудио өөрчлөгдөөгүй; merge gap/crossfade | ✅ |
| TOON ARCHIVE | bundle zip (master wav/mp3, srt/vtt, scenes/*.wav, scenes.json, LICENSE.txt); арилжааны экспорт 403 | ✅ |
| Subtitle Studio | SRT/VTT/JSON (chunk-level) | ✅ |
| Projects / Dictionary | CRUD, project толь тусгаарлагдсан, CSV/JSON | ✅ (API) |
| Dark / Light | localStorage theme → light render | ✅ screenshot |
| Voice Clone | API-аар: consent, давхардал, consistency (синтетик reference) | ⚠️ UI форм, микрофон, бодит хүний бичлэгээр туршаагүй |
| Voice Design | API-аар: 2 хувилбар → санд хадгалах → ашиглах | ⚠️ UI товчоор туршаагүй |
| Settings | theme, default voice, reset | ⚠️ гараар бүрэн туршаагүй |

## 3. Screenshot (бодит render, `docs/screenshots/`)

studio.jpg · voice_library.jpg · voice_library_light.jpg · history.jpg · tag_picker.jpg · multi_speaker.jpg · listening_lab.jpg · batch_studio.jpg · audio_editor.jpg · toon_archive.jpg

## 4. Reference design-тай харьцуулалт (Nomad Labs-ийн мэдээллийн бүтцээс санаа авсан, original)

| Зарчим | Хэрэгжилт |
|---|---|
| Гурван хэсэгтэй layout (sidebar, editor, тохиргооны самбар) | ✅ sidebar хураах, баруун самбар resize/нуух |
| Dark-first, copper accent #E8B17E, tokens | ✅ `frontend/app.css` `:root` |
| Нэг icon систем | ✅ 1.7px stroke SVG (`I()`) |
| Login / credit / billing / subscription байхгүй | ✅ top bar: engine, GPU, ажлын тоо, theme |
| Emoji, gradient, glassmorphism байхгүй | ✅ |
| Proprietary logo, asset хуулаагүй | ✅ |

## 5. Илэрсэн ба зассан асуудлууд

- SRT экспорт 500 алдаа өгч байсан (Кирилл filename header). RFC 5987 ашиглаж зассан.
- Дууссан ажлын карт давхар харагдаж байсан. Зассан.
- Subtitle-д engine token (`[sigh]`) харагдаж байсан. Хасдаг болгосон.
- History-д үнэлгээний 100+ клип бий. Эдгээр нь бодит үүсгэлт тул устгаагүй. Хэрэглэгч хүсвэл bulk delete хийнэ.

## 6. Үлдсэн

- Playwright e2e suite байхгүй, browser pane-аар гараар хийсэн.
- Хэрэглэгчийн микрофон, clone урсгалыг хэрэглэгч өөрөө турших шаардлагатай.
- Responsive (<760px)-ийг CSS-ээр хийсэн, mobile viewport дээр screenshot аваагүй.
