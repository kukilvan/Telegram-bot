# Stage 7.4: the move taken in

Status: in review

The NAS project's report (`nas-report.md` here, a copy of `E:\NAS\.scratch\11-release-tracker\nas-report.md`) and its update instructions (`docs/nas-update.md`, a copy) taken in on 2026-11-28. Placeholders only.

## What changed in this project

- **The test bot** (ADR 0017, `docs/test-bot.md`): `setup-test-bot.ps1`, run once by the owner, moves the real `.env` and `data` into `real-bot/` untouched (the way back of the move), writes the real bot's id into `real-bot-id`, makes the test `.env` (the test token typed hidden; no Google Drive lines) and a copy of `data` without the Google Drive connection. `start-bot.ps1` refuses a `.env` with the real token. Both names are in `.gitignore` and `.dockerignore`. Tests: `tests/test_test_bot.py` run both scripts in PowerShell.
- **The process:** `CLAUDE.md` («Rules», «Run»), `docs/workflow.md` («Session on the owner's PC», «Self-check», «End of a session»): checks on the test bot; after «ОК» and `master` the session runs `python E:\NAS\tools\tracker.py update <commit>` and acts by `docs/nas-update.md`; `status` and `logs` read from the PC; stop, start and restore of the NAS stay with the NAS project.
- **The facts:** `PROJECT_CONTEXT.md` (State, Environment with the NAS, a gotcha on `/static`), `docs/nas-move.md` (marked done, the report is right where they differ), `docs/backups.md` (the PC restore is the test bot's), `docs/code-map.md`.

## The wishes of review 7.3

| Wish | From the report |
|---|---|
| Docker and Compose versions | Engine 29.6.2, Compose 5.1.3 |
| `docker compose stop` + the asking restore as on the PC | rehearsed: «Отменено. Ничего не изменено.», the bot back after `up -d` |
| the HDD's sleep (KI-90) | the HDDs never sleep, the copies are on the SSD: KI-90 does not apply |
| `df` after a restart (KI-91) | no override, the copies in `data/backups` on the SSD after a restart: KI-91 does not apply |

## Answers to the NAS project

1. **`data/temp_failure.txt`:** the app writes it (`app/bot/error_handler.py`): the traceback of the last unhandled error, masked, overwritten each time. Nothing reads it, and the app does not need it. It may be deleted; it comes back at the next such error. The one on the NAS was written on the PC on 2026-11-26. It is now in our layout of `data` (`docs/code-map.md`).
2. **`/static` open without a sign-in:** taken in as a rule of this project (`PROJECT_CONTEXT.md`, «Gotchas»): nothing private is ever served under `/static`.
3. **The PC ran ahead of `master`:** no longer possible for the NAS. The PC's `data` is the test bot's now and is never carried to the NAS (`docs/test-bot.md`).
4. **The way back:** the real `.env` and `data` of the PC, frozen by the move, lie in `E:\LocalAI\Bionic\Telegram-bot\real-bot\` from the owner's run of `setup-test-bot.ps1`. Bringing them back is in `docs/test-bot.md`, «The way back»: only with a session of the NAS project, the NAS bot stopped first.
5. **The iPhone icon after the monthly sign-in** (about 2026-12-28): if something is wrong, it goes to our stage 9.2.
