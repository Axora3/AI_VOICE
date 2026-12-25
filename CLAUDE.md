# Mongol Voice Studio

Local Mongolian speech studio. Windows, one GTX 1660 6 GB, offline, $0, localhost only. Talk to the user in Mongolian.

## Voice library: quality first (user's decision, 2026-12-26)

- Keep all 421 voices. Never delete them. The old goals of 250, 300 and 500 voices are cancelled: do not add voices to raise a number.
- About 20 selected voices («Сонгомол хоолой»). Measurements may only propose; a voice is «Шилдэг» only after the user has listened and said so. Fewer than 20 is fine, never lower a limit to reach 20.
- Library groups, in this order: Сонгомол хоолой, Миний дуртай, Миний бүтээсэн, Бүх хоолой, Шалгах шаардлагатай.
- Work on pronunciation, emotion, inference, consistency and benchmarks on the selected voices. Do not benchmark the whole library again; reuse the results in `docs/V24_VOICE_LIBRARY.md`.
- Ordinary regression tests use 3-5 voices: `eval/v24_voices.json`.
- Add a voice only when the user asks or a specific character needs one.

## Rules that stay

- Never touch the live studio (port 3910), its data or the user's recordings. Test with a copy of the library and another port. One GPU job at a time; the user's work goes first.
- No push, deploy, merge into main, download, install, deletion or change to Avast without the user's explicit yes.
- No recordings, voices, models or databases in Git. No login, tokens, paid API or telemetry.
- OmniVoice is non-commercial. Mongolian VITS stays `COMMERCIAL_REVIEW_REQUIRED` until its author proves the data. The server enforces both.
- Never call something passed that was not run, or rated that nobody rated. Keep first failures in the report.
- New columns never go into `chunk_takes` or `chunk_checks`: older versions write them by position, and a rollback would break.

## Commands

- Python: `scripts/find-python.ps1` prints the right one. Set `PYTHONUTF8=1`.
- Unit tests: `python scripts/run_tests.py`. Pages: `node scripts/ui_v24_e2e.mjs <isolated url>`, alone, not beside other heavy work.
- Missing translations: `node scripts/i18n_extract.mjs --missing`.
- Reports: `docs/V24_REPORT.md`.
