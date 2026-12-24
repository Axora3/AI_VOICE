# SECURITY REPORT

Огноо: 2026-12-24 · Хамрах хүрээ: `server/` (MONGOL VOICE STUDIO API), `frontend/`, scripts.

## Бодитоор шалгасан (curl / browser)

| Шалгалт | Үр дүн | Нотолгоо |
|---|---|---|
| Bind хаяг | `127.0.0.1:3910` (hard-coded, `server/app.py:main`) | uvicorn log "running on http://127.0.0.1:3910" |
| Гадны `Origin`-тэй POST (CSRF) | **403** | `curl -H "Origin: https://evil.example" -X POST /api/generate` |
| Гадны `Host` толгой (DNS rebinding) | **403** | `curl -H "Host: attacker.example" /api/health` |
| Арилжааны горимд CC-BY-NC model | **403** + Монгол тайлбар | `POST /api/generate {commercial:true}` |
| Request size limit | 25 MB (`MAX_BODY`) | middleware |

## Код түвшний хамгаалалт

- **Path traversal:** файлын бүх зам `inside(DATA, rel)`-ээр data фолдер дотор байгааг шалгадаг; хэрэглэгчийн өгсөн зам ашигладаггүй. Project id нь `[a-f0-9]{12}` regex-ээр шалгагдана.
- **Filename sanitize:** `safe_filename()` — экспортын нэрээс зам/тусгай тэмдэгтийг хасна. UTF-8 нэрийг RFC 5987 `filename*`-аар дамжуулна.
- **Subprocess:** FFmpeg-ийг зөвхөн list argv-аар (`shell=False`) дууддаг; бичвэрээс команд үүсгэдэггүй. Timeout-тэй.
- **SQL:** бүх утга `?` параметрээр. Хүснэгт/баганын нэр зөвхөн дотоод тогтмол (PATCH endpoint-ууд whitelist ашиглана).
- **Upload:** өргөтгөл whitelist (wav/mp3/flac/m4a/ogg/webm; txt/docx/srt; csv/json), хэмжээ хязгаар, DOCX-ийг stdlib zip+XML-ээр задлах (macro ажиллуулдаггүй).
- **Overwrite хамгаалалт:** chunk/гаралтыг `tmp → replace` аргаар бичнэ; Restore нь одоогийн өгөгдлийг эхлээд `data.before-restore-*` руу зөөнө.
- **Устгах үйлдэл:** төсөл устгахад аудиог зөвхөн `delete_audio=true` тодорхой өгсөн үед устгана (UI тусдаа асууна).
- **Хоолой хувилах:** `consent ∈ {own, owner_permission}` байхгүй бол 400.
- **Response header:** `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- **Telemetry:** байхгүй. `HF_HUB_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`. Frontend гаднын font/CDN ачаалдаггүй (offline).
- **ChatGPT workflow:** зөвхөн хуулах/буулгах + `chatgpt.com`-ийг шинэ tab-д нээх. Cookie, token, undocumented API ашиглахгүй.

## Мэдэгдэж буй эрсдэл / хязгаарлалт

1. **Authentication байхгүй** — localhost-д л аюулгүй. Тухайн компьютерийн бусад local процесс API-г дуудаж чадна. LAN-д нээхийг хориглоно.
2. Model, venv болон data нь **OneDrive** фолдер дотор байна — cloud sync-ээр хувийн бичлэг (voices/) OneDrive руу синк хийгдэж болно. Зөвлөмж: `config/studio.json`-д `data_dir`-ийг OneDrive-аас гадуур (жишээ нь `C:\MVS_DATA`) тохируулах.
3. Upstream VoiceStudio venv-ийг (AGPL) дахин ашиглаж байгаа — dependency-ийн аудит upstream `uv.lock`-оос хамаарна.
4. `trust_remote_code` ашиглаагүй. Шинэ model татаагүй.
5. Windows Defender / firewall-д өөрчлөлт хийгээгүй. Admin эрх шаардлагагүй.
