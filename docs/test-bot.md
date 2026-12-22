# The test bot on the PC

Since stage 7.4 (2026-11-28) the real bot lives on the NAS (`.scratch/7-4-move-taken-in/nas-report.md`), and this PC runs only a **test bot** for the sessions' checks (ADR 0017). It is a second Telegram bot of the owner, made in BotFather, with its own token, its own `.env` and its own `data`. ADR 0001 stands: one instance per token.

## What lies where on the PC

| Path | What | Who changes it |
|---|---|---|
| `.env` | the test bot's settings: the real ones with the test token, without `GOOGLE_DRIVE_CLIENT_ID`, `GOOGLE_DRIVE_CLIENT_SECRET`, `BACKUP_PASSWORD` (commented out) | sessions may add a setting for a check |
| `data/` | the test bot's database and files: a copy of the real `data` of 2026-11-28 without `google_drive_token.json` and `google_drive_state.json` | the test bot, sessions, the tests of restore |
| `real-bot/` | the real `.env` and `data` as they were when the move froze them: **the way back of the move**; not in git, not in the image | nobody (below) |
| `real-bot-id` | the real bot's id, the number before the colon of its token; not in git, not in the image | nobody |

All four come from `.\setup-test-bot.ps1`, run once by the owner (it asks the test token with hidden input, refuses the real one and a second run, prints no value).

## When it runs

Only while a session checks its work: the session starts it with `.\start-bot.ps1` and stops it with `.\stop-bot.ps1` after «ОК». It polls the same titles as the real bot and sends the same events, summaries and failure reports, to the owner's chat with the test bot; that chat may be muted in Telegram.

While it runs, nothing on Windows opens `data/tracker.db` with SQLite (a copy for a web preview included): file locks do not cross the Docker Desktop mount, and the Windows side, closing as the "last" connection, deletes `tracker.db-wal` and `-shm` under the container, whose new connections then fail with «unable to open database file» until `.\stop-bot.ps1` and `.\start-bot.ps1` (seen 2026-12-05, ticket 9.2c.08). A copy is made while the bot is stopped, or inside the container.

## The phone at home

The owner's phone opens the test bot's web over the home Wi-Fi when `.env` has `WEB_HOST=0.0.0.0` (ADR 0008): the address is `http://<the PC's address in the network>:8080`, the password is the test bot's `WEB_PASSWORD`. This is plain `http`, so what only `https` and the installed icon on the domain show is still checked on the NAS. The app from the icon can be made of this address too («Поделиться» → «На экран „Домой“»).

## The guard

`.\start-bot.ps1` reads `real-bot-id` and refuses a `.env` whose token starts with that id followed by a colon: «В .env токен настоящего бота…». Nothing is stopped or built then. A spoiled `real-bot-id` (not only digits) refuses too. `restore-bot.ps1` starts the bot through `start-bot.ps1`, so the guard covers it.

## What the test bot does not show

The domain, Cloudflare Access, the phone over `https`, the icon made of the domain and the Google Drive copy work only on the NAS. They are checked there after «ОК» and the update (`docs/workflow.md`, «End of a session»). The test bot shares the TMDb and IGDB keys with the NAS: its polling adds to the same request limits (both are small).

The test `data` is never carried to the NAS: it may hold what only a newer, unaccepted build understands (the NAS report, «Problems met»).

## The way back

Only with a session of the NAS project and the owner, never by this project alone: the NAS bot must be stopped first, or two bots share the real token. Then, in `E:\LocalAI\Bionic\Telegram-bot`: delete `real-bot-id`, put the test `.env` and `data` aside, move `real-bot\.env` and `real-bot\data` back, `.\start-bot.ps1`. The real `data` is the frozen state of the move: what the NAS bot changed since lives only on the NAS and in its copies.

## Stage 8

The new keys go to the NAS by the NAS project's command (`python E:\NAS\tools\nas.py env tracker <NAME>`, hidden input; `.scratch/7-4-move-taken-in/nas-report.md`, «For stage 7.4», 4). `real-bot/.env` then holds stale values. The test `.env` keeps its own test token but needs the new TMDb and IGDB values too: the owner types them into it.
