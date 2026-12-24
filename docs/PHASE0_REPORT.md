# PHASE 0 REPORT — Discovery

Огноо: 2026-12-24

## 1. Skills inventory (бодит байдал)

Энэ Claude Code session-д **байгаа** холбогдох skill-үүд:

| Skill | Байгаа эсэх | Ашиглах газар |
|---|---|---|
| frontend-design | ✅ | Phase 4 UI |
| security-review | ✅ | Phase 10 |
| code-review / simplify | ✅ | QA |
| run (app launch/screenshot) | ✅ | UI тест |
| Built-in browser (Claude_Browser) | ✅ | UI screenshot / e2e |
| master-prompt-architect, UI/UX Pro Max, superpowers, systematic-debugging, test-driven-development, verification-before-completion, performance-optimization, browser-testing | ❌ байхгүй | — |
| voicestudio, voicestudio-maintainer, mongolian-voice-engine, mongolian-storyteller, toon-sound-design-engine, toon-word-sync-engine, toon-quality-control, toon-archive-director | ❌ байхгүй | — |

`~/.claude/skills` болон project `.claude/` фолдер хоосон. Байхгүй skill-ийг ашигласан гэж тайлагнахгүй; тэдгээрийн шалгуурыг (TDD, verification-before-completion) ажлын журмаар мөрдөнө. Шинэ skill / MCP / hook суулгаагүй.

## 2. Workspace

- `AI_VOICE\AI_VOICE` = хоосон git repo (commit байхгүй). Төслийн файлуудыг энд үүсгэсэн. Commit/push хийгээгүй.
- Хэрэглэгчийн одоо байгаа файл өөрчлөгдөөгүй. VoiceStudio суулгалт, venv, model-уудад **зөвхөн уншилт** + venv python-оор script ажиллуулсан.

## 3. Гол олдворууд

1. **VoiceStudio 0.5.7 + OmniVoice weights аль хэдийн суусан** → шинэ download хийлгүйгээр Монгол TTS бодитоор ажилласан.
2. **Хурд:** GTX 1660 FP16, 32 step → RTF ≈ 5.5–6.5 (1 мин аудио ≈ 6 мин). GPU 100% ачаалалтай ч 44W/120W — benchmark-аар FP32 / бага step / GGUF шалгана.
3. **Лиценз:** Монгол хэлтэй арилжааны зөвшөөрөлтэй open TTS олдсонгүй. OmniVoice, Khalkha LoRA = CC-BY-NC. TOON ARCHIVE monetized хэрэглээнд одоогоор BLOCKED_LICENSE.
4. **OneDrive:** 18 GB model + venv OneDrive дотор — шилжүүлэх эсэхийг хэрэглэгч шийднэ.
5. **Upstream:** v0.6.2 stable гарсан (суусан нь 0.5.7). Шинэчлэх нь хэрэглэгчийн суулгалтыг өөрчилнө → зөвшөөрөл шаардлагатай.

Дэлгэрэнгүй: `HARDWARE_REPORT.md`, `ARCHITECTURE_DECISION.md`, `REUSE_AUDIT.md`, `MODEL_LICENSES.md`, `FEATURE_MATRIX.md`.
