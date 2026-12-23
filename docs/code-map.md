# Code map

What lives where. The list of the modules of `app/` at the bottom is built from their docstrings (the first sentence of each) by `tools/code_map.py`; nobody edits it by hand. When you add, rename or change what a module holds, write its docstring, then run `.venv\Scripts\python.exe tools\code_map.py`; `tests/test_code_map.py` fails when the list is out of date or a module has no docstring. Where to put new code — `docs/coding-standards.md`, rule 7. What each test module checks — `docs/tests-map.md` (read on need). Until 2026-11-01 this file was a hand-written table with a long row per file: `git show 142bc26:docs/code-map.md`.

## Architecture

```text
One process app.main (app/runtime.py: start, stop, self-check, watchdog; ADR 0007):
Telegram (aiogram 3.x) -> app/bot (thin handlers) --\
                                                      >-> app/tracker (core: events, delivery) -> sources -> app/providers -> external APIs
Browser -> app/web (FastAPI on uvicorn; app.py assembles; --/
           password login, /health; menu.py, pages.py, posters.py, small_posters.py, one router per page)
Database: SQLite in WAL mode (SQLAlchemy 2 + Alembic), file data/tracker.db, schema only through Alembic (app/tracker/migrations/, alembic_tracker.ini)
Scheduler: APScheduler · events deduplicated by key
```

Stack: Python 3.12, aiogram >= 3.31, FastAPI on uvicorn (upper-bounded, ADR 0007) + HTMX (ADR 0004), httpx, Pydantic v2 + pydantic-settings, SQLAlchemy 2, Alembic, APScheduler, pymorphy3 (the offline dictionary of Russian forms, ADR 0019), Pillow (the small posters of Shikimori, ADR 0025), pytest (+asyncio). Models (titles, external ids, seasons, episodes, season parts, franchise movies, source snapshots, events, delivery queue, settings) — `app/tracker/models.py`. The old database `bot.db` and its copies lie in `data/archive/`; the bot does not read them. All tests run offline on fake sources and SQLite in memory.

## Not Python (written by hand)

- `app/web/templates/` — Jinja pages and fragments. One page per module of `app/web/` (`feed.html` with `feed_body.html` (the Лента: three blocks, each a hidden fold box before its heading card, which sends its change to be remembered, the date lines, the rows as cards with the pill and the buttons at the side, the empty cards), `card.html` (the back bar «‹ <page>» and «⋯», sticky) with `card_body.html` (`#card`: the head card under the blurred cover of the poster with the status pill and the status note under it, the score, the folded description and the row «Трейлер» · «Обзоры» (`trailer_link.html`, also the answer of `card_trailer` with the found video; `store_link.html` of the stores in the same way for `card_playstation`), each block a card with its colour mark (a game's platforms as rows with their boxes, Russian as tiles with the form «Страница на ZoG» in a `<details>` once a page is set, the moments of the checks at the right of the headings), the actions card with the main button, the menu «⋯» and the question «Удалить» as HTML popovers), `title_list.html` (the Список: the heading row with «⋯» and its popover, the search card — the field, «Найти», the filter icon as the label of the hidden box `list-filters-open`, which opens the panel by CSS, the line of the chosen, the panel —; the box stands outside every part HTMX replaces) with `title_list_results.html` (the rows card — at the right of a row the date pill of the next release, the score and the deal — or an empty card, the mode of choosing; an answer of `/list/results` also sends the pieces of the search card out of band), `search_card.html` (the search card of the Список and of the Архив as macros: the whole card, its pieces for an answer, «⋯» of the Список; the rows of the panel come from the page's `FilterCard`), `archive.html` (the Архив: the search card, the strip of groupings outside `#results`) with `archive_results.html` (the groups as cards, each a hidden fold box before its heading, which sends its change with every ticked box to be told the address; the rows with the score (a button with the system list laid unseen over it, sent to `archive_score` with the ticked boxes) and the day at the right outside the link; or an empty card; an answer of `/archive/results` also sends the pieces of the search card and the links of the strip one by one out of band), `search.html` (the Поиск: the place of the notice of a press `#search-notice`, the search card — the line of «Входящие» `#search-inbox`, the field with «Найти», the segments of the kind under it as a fieldset of radio buttons, the kind's note —) with `suggestions.html` (the rows card — each row with the empty place of its «✓ В списке», `in-<kind>-<external id>`, and the place of its link — to the card, else to the look — stretched over the row, `to-<kind>-<external id>` — or the hint card), `search_answer.html` (the answer of «Добавить» and «Убрать» at a row: its side, and out of band its line, its link to the card or the look, the notice, after an item of «Входящие» was closed or came back the menu and `#search-inbox`, empty or with its line) and `search_preview.html` (the look «Просмотр»: the back bar «‹ Поиск», the head card under the blurred cover, the description with «Ещё» and «Открыть в …», the card of «Выход» lines or «Платформы» rows, «Добавить в список» as a plain form with `from=preview`, or to `inbox_add` when opened from a variant of «Входящие»; or the error card with «Назад к поиску»), `inbox.html` (the date lines of the Лента with the items of each day, the place of the notice of a press `#inbox-notice`, the card of the empty page, always there and shown by CSS) with `inbox_item.html` (one item: the hidden fold box, its label with the line of the folded and of the unfolded item, the body — the text, the picture of the post (a frame of a video is a link to the post), the variants, the names, the buttons; also the answer to «+» and «×» of a variant, with the notice out of band) and `inbox_removed.html` (the answer to «Убрать» and to a press at an item that is gone), `settings.html` (Настройки: the place of the notice `#settings-notice`, the top card, the five sections as cards, each a hidden fold box before its heading; a group of fields is a form of its own sent by its change, with its slot `#slot-<group>` under the fields) with `settings_pieces.html` (the macros the page and the answer share: the top card `#settings-now`, the line under a name `#line-<section>`), `settings_copies.html` (the body of «Копии и выгрузка», and the answer to «Сделать копию сейчас» and «Отключить Google Drive»: the body, turned to the section by `HX-Retarget`, with the line and the notice out of band) and `settings_saved.html` (the answer to a change: the red line or the note for the slot, the notice, the top card and the line out of band), `login.html` (the login: a card in the middle of the screen, «Трекер релизов», the error line under the field, the farewell in the card)), `base.html` (loads `htmx.min.js`, `copy.js` and `outside.js` with `defer`; the frame: the top bar with «Трекер» and the menu, the notice, the page heading row of the six pages of the menu from their block `heading`, with `heading_side` at its right and `heading_row` = `page-top-seen` to keep it seen on the PC (the Список, the Архив, Настройки), the Telegram warning), `menu.html` (the menu: two words, four icons, the badge of «Входящие»; also sent out of band), `telegram_note.html` (the Telegram warning block, renewed every minute from `/telegram-note`), `macros.html` (shared pieces: `notice` (the floating notice with the HTMX attributes of its going), `copy_name` and `copy_notice` (a name of a title that a press copies, its hint and its hidden notice), `poster_button` and `full_poster` (the large poster as a button and its window over the whole screen, an HTML popover), `filter_row` (with the counts of `Link.count` and the HTMX address `Link.fetch`), `poster`, `grouping_link` (a link of the strip of groupings), `long_text` (three lines and «Ещё»), `suggestion_row`, `suggestion_main`, `suggestion_side`, `variant_row` (a variant of «Входящие» as a row of the Поиск), `in_list`, `in_list_place` and `card_link_place` (a row of the Поиск: its main part, its side «+», «×», «›» or «Это оно», its «✓ В списке», its link to the card), `list_title` (the poster, the name and the tag of a row of the Список and of the Архив; «год · статус» or the line the caller gives) and `list_side` (the date pill, the score, the green deal), `zog_forms`, `follow_block`, `search_field` (the magnifier inside the field), `error_line` (every red line), `score_select`, `link_buttons` (the buttons of a message page from `pages.Button`), `fault_block` and `fault_window` (the error details: «Скопировать сведения», «Показать текст ошибки» and the popover with the text)), `icons.html` (the macro `icon(name, extra)`: the inline SVG drawings, `chevron` of a block of the Лента among them, and those of the card: `back`, `more`, `external`, `trash` and the statuses `bookmark`, `play`, `clock`, `pause`, `cross`; `filter` of the Список; `plus` of «Добавить» at a row of the Поиск; `bell`, `gamepad`, `tv`, `database` of the sections of Настройки), `message.html` (a message page: heading, sentence, buttons, for «Не получилось» the error details; signed out a card in the middle), `failed.html` (the error of a press: the line, the two link buttons, the window), `title_gone.html`, `refused.html` (a refusal of a press as a red line). Templates compare no kind or status: Python decides.
- `app/web/static/` — `style.css` (every colour once, as tokens on `:root` redefined for the dark theme; cards, buttons by class, fields, filter chips, rows, red lines; the menu as the top bar from 40rem and the fixed bottom bar under it (the words as wide as their text, the icons sharing the rest; the safe areas), the floating notice; the card (the sticky back bar, the cover, block cards with their dots, rows with drawn check boxes, pills, the actions card, the two popovers, anchored to «⋯» where the browser can); asked as `/static/style.css?v=<fingerprint>` (`static_files.static_address`), so an update is never hidden by a kept copy, and a file asked by its current fingerprint is kept by the browser for a year (`static_files.Static`); the phone layout under 40rem — the page heading shows, the rows of filters and the strip of groupings scroll sideways inside themselves; touch targets of 44 px; no `data:` pictures), `htmx.min.js` (HTMX 2.0.4 from the npm package `htmx.org@2.0.4`, file `dist/htmx.min.js` unchanged, asked as `/static/htmx.min.js?v=<fingerprint>`; update the same way and fix this line), `copy.js` (a script of our own, rule 12, two jobs: the error details for `button[data-copy]` (ADR 0020) and a title's name for `[data-copy-name]` with the notice `#copied` (ADR 0021), asked as `/static/copy.js?v=<fingerprint>`), `outside.js` (the second script of our own, rule 12: in the app from the icon it opens the links marked `data-outside` itself and closes their windows when the owner is back, but leaves `data-outside="app"` (stores, Telegram) to the link (ADR 0024); asked as `/static/outside.js?v=<fingerprint>`), `manifest.webmanifest` and `icons/` (installation on PC and iPhone; the PNGs were made once from `icon.svg` with headless Edge, except `apple-touch-icon.png` — the owner's icon, the square 424×424 at (476, 173) of `.scratch/9-2c-interface/icon/source.jpg` scaled to 180×180 without transparency with PowerShell and `System.Drawing` (9.2c.03); the folder is open without a login).
- `app/tracker/migrations/versions/` — Alembic revisions `NNNN_*.py` of the tracker database; the list below shows the newest number.
- Root: `Dockerfile` (the frontend and the base image pinned by digest; installs only `requirements.lock`), `requirements.lock` (exact versions with hashes, built from `requirements.txt`; how — its header), `docker-compose.yml` (the web port on `127.0.0.1` unless `WEB_HOST` says otherwise), `docker-compose.override.example.yml` (the NAS only: the copies folder on another disk, copied to `docker-compose.override.yml`, which git ignores), `start-bot.ps1` (refuses the real bot's token once `real-bot-id` exists, ADR 0017), `setup-test-bot.ps1` (once, stage 7.4: the real `.env` and `data` moved into `real-bot/`, the test bot's `.env` and a copy of `data` made), `stop-bot.ps1`, `logs-bot.ps1`, `restore-bot.ps1` (the restore: the list or a given file, the question, stop → `app.utils.restore apply` in a one-off container → start), `requirements.txt`, `pyproject.toml`, `.env.example`, `tools/code_map.py` (builds the list below).
- `data/` (not in git) — `tracker.db`, `backups/`, `logs/bot.log`, `web_secret`, `web_login.json` (the web sign-ins, the last login and the lock of the login, `app/web/sessions.py`; names devices, no secret), `startup_failure.json` (it records the last startup failure (code, fingerprint, since when, when the report went; no error text). The same failure is reported at most once a day, the same place with another text at most once an hour, another place at once. When `data` cannot be written the record lives in the temp folder (`/tmp/release-tracker-startup_failure.json` in the container); both files are read, the later wins. A successful start deletes both; deleting by hand just makes the next failure report at once), `google_drive_token.json` (the refresh token of the Google Drive copy; secret) and `google_drive_state.json` (the state of its sending, `drive_state`); `backups/upload/` holds the `.7z` archive only during an attempt to send it; `restore/` holds the file given to `restore-bot.ps1` only while the script runs. `temp_failure.txt` — the traceback of the last unhandled error (masked, overwritten each time, `app/bot/error_handler.py`); nothing reads it, deleting it is safe. On the PC since 7.4 `data` and `.env` are the test bot's; the real ones lie in `real-bot/` (not in git, not in the image), the real bot's id in `real-bot-id`.
- `docs/outside-access.md` — what the app needs behind a domain, Cloudflare Tunnel and Cloudflare Access (for the NAS project and the owner): `APP_URL`, host names, `TRUSTED_PROXIES`, the Access Bypass for `/static/*`, the Google Drive sign-in, `data/` files that move, installing on the phone.
- `docs/nas-changes.md` — what the NAS must do beyond a rebuild, newest first; an entry with every such change (ADR 0017)
- `docs/nas-move.md` — the guide of the move to the NAS for the agent of the NAS project: what moves and where, the order with its commands, `.env` for the NAS, start/stop/restore by `docker compose`, the checks, eighteen problems with solutions, the template of the report back.
- `docs/backups.md` — the owner's guide to the copies: what is copied where, turning the Google Drive copy on and off, opening its archive by hand with 7-Zip, restoring the database and the way back, what to do when it fails.

## Modules of `app/` (built)

<!-- code-map:start (built by tools/code_map.py from the docstrings; do not edit by hand) -->
- `app/bot/access.py` — Owner allowlist: one gate in front of every incoming Telegram update.
- `app/bot/app_links.py` — The addresses of the app the bot's links lead to, made from the app address (`APP_URL`); the bot holds them in link mode.
- `app/bot/card_message.py` — The one function that sends a card to the chat: the text and the buttons with the poster above the text.
- `app/bot/error_handler.py` — Error reporting to bot owner via Telegram Bot API.
- `app/bot/inbox_handlers.py` — Bot side of «Входящие»: taking in every other message of the owner, the pause after it, «Что это?», the list of variants and its buttons.
- `app/bot/inbox_list.py` — The bot's list of variants of an inbox item: the album of posters, the text and its buttons.
- `app/bot/inbox_message.py` — Reading a Telegram message of the owner into an `IncomingMessage` and the file of its picture, pure: no bot, no database.
- `app/bot/list_handlers.py` — Bot side of the list: «Мои тайтлы» (the titles as buttons) and «Удалить несколько» (the selection and its question).
- `app/bot/main.py` — The bot's assembly: the access gate and the tracker handlers (`build_dispatcher`), the scheduler's jobs (`add_jobs`).
- `app/bot/runtime_watch.py` — What the runtime watches in the bot: the updates being handled (the stop waits for them) and the answers to getUpdates.
- `app/bot/test_event_handlers.py` — Bot side of «Тестовое событие»: the list of samples, the delivery-rules check and their buttons.
- `app/bot/tracker_handlers.py` — Bot side of the tracker core: the menu, `/start`, «Сводка сейчас», the buttons under messages and cards, and the Telegram sender.
- `app/config.py` — Application configuration loaded from environment variables.
- `app/container_start.py` — Start of the container (`python -m app.container_start`, KI-4).
- `app/healthcheck.py` — The health check for Docker (`python -m app.healthcheck`, KI-3, KI-6): asks `/health`, ends a hung app (ADR 0015).
- `app/main.py` — Process entry point, `python -m app.main`: the bot, the scheduler and the web in one process (ADR 0007).
- `app/providers/anilist.py` — AniList provider: anime metadata + airing schedule via GraphQL.
- `app/providers/google_drive.py` — Google client of the Google Drive copy: the OAuth sign-in of a desktop client and the Drive API requests that send an archive.
- `app/providers/igdb.py` — IGDB client: queries to `/games` in the Apicalypse language of IGDB, with the token of Twitch and the pace of IGDB.
- `app/providers/playstation.py` — PlayStation Store client: one `HEAD` request that says whether a page of the store is there.
- `app/providers/shikimori.py` — Shikimori API client: anime search, franchise grouping, season selection.
- `app/providers/shikimori_pictures.py` — Shikimori pictures: one poster of an anime as the site keeps it, the original.
- `app/providers/steam.py` — Steam client: the prices and the languages of games from `IStoreBrowseService/GetItems` and the Russian name and description from `appdetails`.
- `app/providers/tmdb.py` — TMDb provider: search + details via async httpx, with Phase 7.5 adaptive throttling.
- `app/providers/zog.py` — ZoG client: one game page of zoneofgames.ru as text.
- `app/runtime.py` — One process: the web server, the scheduler and the bot run in one event loop (ADR 0007).
- `app/startup_report.py` — Whether a failure before the start is reported to the owner, and the record of it in `data/startup_failure.json`.
- `app/tracker/actions.py` — Buttons under a message or a card: the core decides which ones, the bot turns them into Telegram buttons.
- `app/tracker/anime_events.py` — Anime events: the episodes the two sources agree on, and the films of a franchise.
- `app/tracker/anime_samples.py` — The samples of the anime events for «Тестовое событие» (pure): one message of each kind, with an hour on a sample clock.
- `app/tracker/backup_events.py` — The event «copy not made» (pure): the reasons, the messages of both places (on this PC, to Google Drive), the once-a-day key and the samples of «Тестовое событие».
- `app/tracker/backup_rows.py` — What the owner reads about the copies (pure): the lines of the Settings block and the notice after «Сделать копию сейчас».
- `app/tracker/backups.py` — The copies of the database for the owner: the Settings block, «Сделать копию сейчас» and the hourly job, with the report of a failed daily copy.
- `app/tracker/candidate_links.py` — The links of sources an inbox item carries, read into typed values (pure).
- `app/tracker/candidate_words.py` — The word lists of the candidate rules (pure): kind words, name markers, the names that are never a title, the common capitalised words and the counting words.
- `app/tracker/candidates.py` — Name candidates of an inbox item (spec 3 and 4 of stage 6.4, section 2 of 9.2b), pure: no database, no network, no clock.
- `app/tracker/cards.py` — Text card of a title: what the owner reads in the bot, and the views of its parts.
- `app/tracker/checks.py` — Whether a check of a title still runs: the one rule every write of a poll asks before it queues what it found.
- `app/tracker/context.py` — What every part of the core shares: the session factory, the clock, the sender, the default time zone, the locks, the running sends, the hourly line of the log.
- `app/tracker/core.py` — Tracker core facade: the only door the bot and the web app use.
- `app/tracker/db.py` — Tracker database: engine (WAL), session factory and Alembic migrations.
- `app/tracker/dedup.py` — Pieces of dedup keys that several kinds of events share.
- `app/tracker/delivery.py` — Delivery rules: when a queued event may reach the owner, and how a summary reads.
- `app/tracker/delivery_service.py` — Delivery: sending what the queue holds to the owner, one message or one summary, and noting every attempt.
- `app/tracker/drive_copies.py` — The sending of the Google Drive copy: the newest copy archived and sent to the folder «Трекер — копии», the old archives rotated, the state written and a failure reported.
- `app/tracker/drive_rows.py` — What the owner reads about the Google Drive copy (pure): its line in Settings, the buttons under it and the notices of the sign-in and the sign-out.
- `app/tracker/drive_state.py` — The state of the Google Drive copy's sending (pure): the content of `google_drive_state.json`, its strict reading and what a success or a failure makes of it.
- `app/tracker/errors.py` — Errors the tracker core raises to its callers (the bot, later the web app).
- `app/tracker/export_all.py` — The JSON document of the export «Всё (JSON)»: every table the owner's data lives in, read from one session.
- `app/tracker/export_rows.py` — The files of the export as bytes (pure): the CSV list with its cell guard and the JSON values, the owner's dates, the file names.
- `app/tracker/exports.py` — The export of the owner's data, download only: the CSV list and the JSON of everything (spec 3 of stage 7.1).
- `app/tracker/failures.py` — Source failure notices: why a title could not be checked, and how the message to the owner reads.
- `app/tracker/feed.py` — The feed (`Tracker.feed()`): one read of the database for «Скоро», «Позже» and «Недавно».
- `app/tracker/feed_released.py` — The rows of «Недавно» from the schedule (pure): what came out in its 7 days before adding or while in the archive, and is not in the event log.
- `app/tracker/feed_rows.py` — The rows of the feed (`Tracker.feed()`): what comes out in the next days, what comes later, and what happened in the last week.
- `app/tracker/follow_ups.py` — The follow-up check of a game (pure): its stored state, which expansions and games of its series are shown, their dates, what is new and the events.
- `app/tracker/franchise_films.py` — Which film of the list a film of an anime franchise is (pure): the same name, and years that agree.
- `app/tracker/game_events.py` — Game events: what changed between two snapshots of a game on the platforms the owner is told about, and how the message reads.
- `app/tracker/game_rows.py` — What the owner reads of a game: the lines of its platforms on the card, its status note's release part, the date outside the country, the store links, the feed pieces.
- `app/tracker/game_scope.py` — What the owner sees of the games: the country of the stores, «Мои платформы» and the marks «играю здесь».
- `app/tracker/games.py` — The dates of a game: the release records of IGDB, which one is ours, backward compatibility and a lost date.
- `app/tracker/genres.py` — Genres as the owner picks them: one genre is one name, whatever the case, the «е» for «ё» or the source that wrote it.
- `app/tracker/google_drive.py` — The connection of the Google Drive copy: whether it is on, the sign-in to Google and the sign-out, and the files of the connection in `data/`.
- `app/tracker/hour_log.py` — The hourly line of the log: what the polling passes and the deliveries did since the previous line.
- `app/tracker/inbox.py` — «Входящие»: taking in what the owner sends to the bot, the states of an item and its moves, the 12 hours, the list, the count, closing and bringing back, and the list of variants of an item.
- `app/tracker/inbox_answers.py` — The answers to an inbox item: the end of its pause, the analysis by its links or by the kind the owner chose, the list of variants and the adds from it (spec 1.3, 2.3 of stage 6.4; 5 of 9.2b).
- `app/tracker/inbox_choices.py` — The end of an inbox item and the choice memory: closing an item with its row of `inbox_choices`, bringing it back, deleting it for good (spec 9.2c · 6, sections 6 and 7).
- `app/tracker/inbox_pictures.py` — The pictures of the posts of «Входящие»: keeping one per inbox item, its sizes for the page, its content for the browser (spec 9.2c · 6, 8.2).
- `app/tracker/kinds.py` — What each kind of title is for the owner: one table, so a new kind cannot be added half-way.
- `app/tracker/list_releases.py` — The releases of the rows of the Список (pure): what is out (`Released`), the next release, the key of «По выходу» and the words of the date pill.
- `app/tracker/listing.py` — What the owner reads of the list: its rows, the numbers of the whole list and the card of a title.
- `app/tracker/login_events.py` — The login report (pure): the types of its two events, their payload, their texts and the sample of «Тестовое событие».
- `app/tracker/login_reports.py` — Recording the login report: the event of a login or of a lock, with its facts, in the delivery queue.
- `app/tracker/migrations/env.py` — Alembic environment of the tracker database.
- `app/tracker/migrations/versions/0001_events_and_delivery_queue.py` — Events and delivery queue.
- `app/tracker/migrations/versions/0002_titles_external_ids_snapshots.py` — Titles, external ids and source snapshots.
- `app/tracker/migrations/versions/0003_snapshot_next_check.py` — Time of the next check on every source snapshot.
- `app/tracker/migrations/versions/0004_seasons_and_episodes.py` — Seasons of a series and their episodes.
- `app/tracker/migrations/versions/0005_settings.py` — Owner's settings (the threshold between parts of a season for now).
- `app/tracker/migrations/versions/0006_anime_parts_and_movies.py` — Parts of anime seasons (each with its own source ids) and movies of anime franchises.
- `app/tracker/migrations/versions/0007_failure_notified_at.py` — When the owner was last told that a title could not be checked (one notice per title in 24 hours).
- `app/tracker/migrations/versions/0008_events_foreign_keys.py` — Foreign keys with cascade: `events.title_id` → `titles.id`, `delivery_queue.event_id` → `events.id`.
- `app/tracker/migrations/versions/0009_code_speaks_glossary.py` — Names from the glossary: `titles.title` → `titles.name`, `titles.original_title` → `titles.original_name`, the setting `digest_at` → `summary_at`.
- `app/tracker/migrations/versions/0010_restored_at.py` — When the owner last brought a title back from the archive («Вернуть в список»): the first check of its own source after that moment records what it finds as the baseline, without events.
- `app/tracker/migrations/versions/0011_scores.py` — The owner's scores: of a title (a film's only one; a series' own one over the average of its seasons) and of a season.
- `app/tracker/migrations/versions/0012_game_platforms.py` — The platforms of a game and the owner's mark «играю здесь» on each (spec 6.2 of part 6.1).
- `app/tracker/migrations/versions/0013_price_history.py` — The price history of the games (spec 4.5 of part 6.2): a record of a Steam price each time a price check saw it change.
- `app/tracker/migrations/versions/0014_inbox.py` — «Входящие» (spec 10 of stage 6.4): the table `inbox_items`, one row per inbox item — what the owner sent to the bot.
- `app/tracker/migrations/versions/0015_issued_ids.py` — The table `issued_ids` (spec 5 of stage 9.1a, KI-24): the last number given to a title, so a deleted title's number never comes back.
- `app/tracker/migrations/versions/0016_drop_failure_notified_at.py` — The column `titles.failure_notified_at` goes (spec 4.4 of stage 9.1a, KI-45).
- `app/tracker/migrations/versions/0017_episode_timing.py` — The column `episodes.timing`: where the stored moment of an episode comes from (spec 1.1 and 11 of stage 9.1c, KI-28, KI-32, KI-77).
- `app/tracker/migrations/versions/0018_anime_check_now.py` — Data only: the Shikimori snapshot of every anime title is due at the moment of the migration (spec 4.6 and 12 of stage 9.1d, KI-81).
- `app/tracker/migrations/versions/0019_inbox_answered_at.py` — The column `inbox_items.answered_at`: when the pause of an inbox item got its answer — the question «Что это?» or the first offer card (spec 9 and 12 of stage 9.1d, KI-57).
- `app/tracker/migrations/versions/0020_franchise_film_timing.py` — The column `franchise_movies.aired_timing`: `month` or `year` for a franchise film Shikimori knows only by its month or year (spec 7.1 of stage 9.2a, KI-85); null — a day, or no date.
- `app/tracker/migrations/versions/0021_inbox_choices.py` — The choice memory of «Входящие» (spec 9.2c · 6, sections 6 and 7): the table `inbox_choices`, one row per closed inbox item, and the column `inbox_items.closed_at`, when the item was closed.
- `app/tracker/migrations/versions/0022_inbox_pictures.py` — The pictures of the posts of «Входящие» (spec 9.2c · 6, 8.2): the table `inbox_pictures`, at most one JPEG per inbox item.
- `app/tracker/models.py` — Tables of the tracker database: titles, seasons, episodes, snapshots, events, the delivery queue, settings, game platforms, prices, the inbox with its choices and pictures, the last number of a title.
- `app/tracker/moment_words.py` — Dates and moments in words for the owner (pure): «15 декабря 2026», «пн, 12 окт», «сегодня в 07:58», «вчера в 18:32».
- `app/tracker/movie_events.py` — Movie events: what changed between two snapshots, how the message reads, how soon to look again.
- `app/tracker/name_forms.py` — The normal form of a Russian name: «Ведьмака 4» → «Ведьмак 4» by the offline dictionary pymorphy3 (pure).
- `app/tracker/offer_cards.py` — An offer as the item keeps it, its lines in the bot's list of variants and its row for the tab (pure).
- `app/tracker/offer_ranking.py` — Which records of a search are variants and in which order (pure): the match, the groups, the popularity, the rounds.
- `app/tracker/offers.py` — The searches of the variants of an inbox item: its links, its name candidates, the companies, the bridge, the budget.
- `app/tracker/platforms.py` — The platforms of the tracker and the countries of the stores: where a game comes out, whose region its dates are, and the words of the other regions.
- `app/tracker/playstation.py` — The link of a game in PlayStation Store, checked once its card is shown: the page of its concept when the store has it, else the search.
- `app/tracker/pollers/anime.py` — An anime franchise: two sources are put together (Shikimori for the seasons, AniList for the schedule), and the source entries behind the seasons and the franchise films are kept beside them.
- `app/tracker/pollers/base.py` — What every kind of title does when it is added and when it is polled: one object per kind, one set of actions.
- `app/tracker/pollers/game.py` — A game: the dates of its platforms are compared for the country of the stores, and the owner is told only about the platforms of «Мои платформы» marked «играю здесь».
- `app/tracker/pollers/game_follow_ups.py` — The weekly check of games for expansions and sequels at the end of a polling pass: which games, the reconciliation, the due games, the queueing, the store, the failures.
- `app/tracker/pollers/game_prices.py` — The price check at the end of a polling pass: which games have their Steam prices checked, the requests in packs of 100, the reference point, the price history and the failures (spec 4 of part 6.2).
- `app/tracker/pollers/game_russian.py` — The official Russian check at the end of a polling pass: which games, the reconciliation, the due games, Steam in packs of 100, the reference point, the events, the store and the card's view.
- `app/tracker/pollers/game_steam.py` — What the owner reads of the Steam prices of games: the block of a card and the marks of the rows of the list.
- `app/tracker/pollers/game_zog.py` — The ZoG check at the end of a polling pass: the fan Russian of the games read from their pages on ZoG, and the card's part of it.
- `app/tracker/pollers/movie.py` — A movie: its own release dates are compared, and its snapshot says when to look again; the feed and the card show the same two dates, and «Недавно» what of them came out before the film's baseline.
- `app/tracker/pollers/seasonal.py` — What a series and an anime share: their seasons decide when to look again, what the feed shows and what the card lists, and what came out in the days of «Недавно».
- `app/tracker/pollers/sequels.py` — An archived movie: its own release is no longer followed, only the collection it belongs to, for sequels.
- `app/tracker/pollers/series.py` — A series: the fresh seasons are compared with the stored ones, and the owner's season marks keep the status.
- `app/tracker/polling.py` — Polling: the pass over the titles whose check time has come, and the one table that says which poller serves a kind.
- `app/tracker/posters.py` — Poster addresses (pure): the address of a picture from the value a title stores, and the sizes of the places a poster is shown (the web page, its full-screen window and the bot card).
- `app/tracker/preview_parts.py` — What the look («Просмотр») of a suggestion shows by kind, in words (pure): «Выход» of a film, a series and an anime, «Платформы» of a game.
- `app/tracker/previews.py` — The look («Просмотр») of a suggestion before adding: what its source knows of it now, read the way an add reads it, stored nowhere.
- `app/tracker/price_events.py` — The events of Steam (pure): a discount and a bundle from two price looks, the page in Steam, texts, keys, folding.
- `app/tracker/price_rows.py` — What the owner reads of the Steam prices of a game: the block of the card, the line of the bot and the mark of the list.
- `app/tracker/prices.py` — Steam prices of a game: what one price check saw (`PriceLook`), an amount of money (`Money`) and «самая низкая с добавления».
- `app/tracker/progress.py` — The status a series takes by itself from the owner's season marks and the state of the show.
- `app/tracker/queue.py` — Putting events into the delivery queue: the events the polls find, the test events, the «could not check» messages.
- `app/tracker/release_dates.py` — A release date that may be approximate: a day, a month, a quarter or a year (pure).
- `app/tracker/results.py` — What the tracker core hands back to its callers.
- `app/tracker/russian.py` — Russian in a game (pure): what a source says (`Support`), the official look and its strict reading, the line «Русский: …», what appeared and «(ПК)».
- `app/tracker/russian_events.py` — The events of Russian in games (pure): the texts, the keys, the payloads, the samples of «Тестовое событие» and `TYPES`.
- `app/tracker/scores.py` — The owner's score: ten points with «+» and «−».
- `app/tracker/season_words.py` — The season lines in words, for the bot's card and the web card: a season's label, its progress, its announcement and the pieces of a web row.
- `app/tracker/seasons.py` — Seasons of a series: what the source says about them and how far each one has got.
- `app/tracker/sequel_events.py` — Sequel announcements for an archived movie: what is new in its collection, how the message reads.
- `app/tracker/series_events.py` — Series events: what changed between two looks at a series and how soon to look again; the texts are `series_messages`.
- `app/tracker/series_messages.py` — The texts of the series events and their samples (pure): the message of each event, the `Flavor` that makes an anime read as itself, and the samples of «Тестовое событие».
- `app/tracker/series_moves.py` — The move of the next episode of a series or an anime between two looks, and the key of its event (pure).
- `app/tracker/settings_store.py` — The owner's settings in the `settings` table: the break that splits a season into parts, the delivery rules, the time zone, the platforms of the games and the country of the stores.
- `app/tracker/sources/anilist_schedule.py` — AniList adapter for anime: the airing schedule of one source entry (a season, or a part of it).
- `app/tracker/sources/dates.py` — Reading a date from text: two readers, and which one to use depends on who wrote the text.
- `app/tracker/sources/igdb_companies.py` — The companies of IGDB asked about the candidates of an inbox item (pure): the text of the request and which names the answer says are companies (7.3 of stage 9.1d).
- `app/tracker/sources/igdb_dates.py` — The release dates in an answer of IGDB (pure): the date of a suggestion and the records of the platforms of a game.
- `app/tracker/sources/igdb_follow_ups.py` — IGDB adapter of the follow-up check: one request a game for its expansions and the games of its series, parsed into a `FollowUpsSnapshot`.
- `app/tracker/sources/igdb_games.py` — IGDB adapter for games: search suggestions and the game snapshot, with the Russian texts of Steam when a game is added.
- `app/tracker/sources/igdb_genres.py` — Our own Russian for the genres of IGDB (pure): KI-30, no mix of languages in the archive; an unknown genre stays as it is.
- `app/tracker/sources/igdb_videos.py` — Which video of IGDB is the trailer of a game (pure: the record in, an id of YouTube out).
- `app/tracker/sources/shikimori_anime.py` — Shikimori adapter for anime: search suggestions and the source of the tracker core.
- `app/tracker/sources/shikimori_chain.py` — The franchise built from the chain of Shikimori entries (pure): the entry, the walk along the chain, the snapshot.
- `app/tracker/sources/shikimori_videos.py` — Which video of Shikimori is the trailer of a season of an anime (pure: the answer in, an id of YouTube out).
- `app/tracker/sources/steam_languages.py` — Steam adapter for languages: what Steam answered about each game becomes what it says about Russian (`russian.Support` or «no data»).
- `app/tracker/sources/steam_prices.py` — Steam adapter for prices: what Steam answered about each game becomes its price look (`PriceLook`), source `steam`.
- `app/tracker/sources/tmdb_find.py` — TMDb adapter for the IMDb links of «Входящие»: `/find` by an IMDb id gives the movie or the series it names.
- `app/tracker/sources/tmdb_movies.py` — TMDb adapter for movies: search suggestions and the movie snapshot.
- `app/tracker/sources/tmdb_sequels.py` — TMDb adapter for sequels of an archived movie: the franchise collection the movie belongs to.
- `app/tracker/sources/tmdb_series.py` — TMDb adapter for series: search suggestions and the series snapshot with its seasons.
- `app/tracker/sources/tmdb_videos.py` — Which video of TMDb is the trailer of a film or of a season of a series (pure: the answer in, an id of YouTube out).
- `app/tracker/sources/zog_pages.py` — ZoG pages (pure): the address of a game's page by its name and its variants, the match key and the year rule, reading a page into the fan support, and the page of a link.
- `app/tracker/status_notes.py` — The status note of the web card: the line under the status pill, made of a progress part and the release part the poller of the kind gave.
- `app/tracker/statuses.py` — The owner's marks on a title (watched, started, dropped, restored, seasons, platforms, scores) and the status that follows from them.
- `app/tracker/storage.py` — What the parts of the core read and write together in one session: a title's seasons and episodes, its stored snapshots, and its status that follows from them.
- `app/tracker/test_samples.py` — «Тестовое событие»: samples of the messages the owner can ask for, and the check of the delivery rules.
- `app/tracker/text.py` — How the owner's text is compared: one function for the order «по названию», the search by name and the merging of genres.
- `app/tracker/titles.py` — The owner's list: searching, adding and deleting titles and «Следить».
- `app/tracker/trailers.py` — Which trailer a title has: the season the owner watches next, the asking of its source, the answers kept for a day.
- `app/tracker/videos.py` — The addresses of YouTube behind «Трейлер» and «Обзоры» and what is asked of a source for a trailer (pure).
- `app/tracker/zog_page.py` — The owner's page on ZoG for a game: «Страница на ZoG» saved from a pasted link, and «Не та игра».
- `app/tracker/zones.py` — The time zones the owner can choose from, and how each one reads in the list.
- `app/utils/archive.py` — The encrypted archive of a copy of the database: one file in a `.7z`, LZMA2 with AES-256 and the names hidden, that 7-Zip opens by the password.
- `app/utils/backup.py` — Backups of the tracker database: the daily copy when the last one is over a day old, the manual copy, the reading of the folder as a list of copies, and the rotation of the old ones.
- `app/utils/logging_config.py` — Logging of the application: the console and the rotated file `data/logs/bot.log`, both with secrets masked.
- `app/utils/restore.py` — The restore of the database from a copy: the list of copies, the checks of a copy or an archive, the replacement of `tracker.db`, and the asking restore.
- `app/utils/secrets_mask.py` — Mask secrets (API keys, tokens) in any text that is about to be logged or sent anywhere.
- `app/web/address_line.py` — The part of Settings about the app address (`APP_URL`): what stands under «Адрес приложения» (spec 9.2c · 8, 4.5); pure.
- `app/web/app.py` — The FastAPI app, assembled: the login and the guard in front of every address, the security headers, the pages behind them.
- `app/web/archive.py` — The routes of the Архив: the page, the part under the search card, a fold or an unfold of a group, and a score.
- `app/web/archive_filters.py` — The filters of the Архив counted from one asking of the core: the address, the rows Тип, Жанр and Статус with their counts, the chips of the chosen, the links of the strip of groupings.
- `app/web/archive_groups.py` — The groupings of the Архив (pure): the groups of a list of titles by date, score, genre, kind, status, year or alphabet, and which of them are unfolded.
- `app/web/auth.py` — The web login without the web framework: the password rules, the signing key, the mark of the sign-ins file, the lock after wrong tries.
- `app/web/card.py` — The card of a title: its details, the marks of seasons and platforms, «Следить» at a row of a follow list, the buttons.
- `app/web/card_blocks.py` — The blocks of the web card that depend on the kind: the films of a franchise, the platforms, the line of an expansion, the follow lists, the source link.
- `app/web/devices.py` — The device of a sign-in in words (pure): the `User-Agent` of a request becomes «Android, Chrome» (spec 6.3 of stage 7.2).
- `app/web/drive_sign_in.py` — The sign-in and the sign-out of the Google Drive copy from Settings: «Подключить Google Drive», Google's return and «Отключить Google Drive».
- `app/web/faults.py` — The error details of an unexpected error of the web: its code, the count since the start (`FaultBook`) and the text for Claude.
- `app/web/feed.py` — The feed, the main page after the sign-in: the blocks «Недавно», «Скоро» and «Позже», each folding by a press on its heading.
- `app/web/filters.py` — What the Список and the Архив share about their filters: a value read from the address, the search card with its counted links and chips, the answer under the search.
- `app/web/frame.py` — The two addresses of the frame every page asks by itself: the Telegram warning (`GET /telegram-note`) and the notice's going (`GET /notice-seen`).
- `app/web/hosts.py` — The layer that lets the web answer only under its own names: `localhost`, `127.0.0.1`, `[::1]`, the host of `APP_URL`, the home network's private addresses.
- `app/web/inbox.py` — The tab «Входящие»: the items the bot could not resolve under the date lines of their days, each folded to one row, with their variants and names.
- `app/web/list_filters.py` — The filters of the Список counted from one asking of the core: the address, the rows of links with their counts, the chips of the chosen, the badge and the rows to show.
- `app/web/login_report.py` — The login report on the web side: records the two events through the core and sends each at once, in the background.
- `app/web/menu.py` — The menu of the app and the one list of the addresses that need no sign-in.
- `app/web/pages.py` — What every page shares: the page, a fragment, the answer to a press, the notice for the next page, «the title is gone» and the net under an unexpected error with its error details.
- `app/web/posters.py` — Posters for the browser: the address of a picture (a small poster of Shikimori comes from our own app) and the sites the page may load pictures from (`img-src`).
- `app/web/proxy.py` — The reading of `TRUSTED_PROXIES` and the two things the web takes from a proxy: the public client address and `https`.
- `app/web/recent_adds.py` — The memory of the titles this browser added within the hour, and taking one of them back («×» of the Поиск and of «Входящие»).
- `app/web/score_choices.py` — The list of a score on the card and in a row of the Архив: its choices and the reading of the one the form sends.
- `app/web/search.py` — The Поиск: the field with the segments of the kind under it, the rows of the suggestions as the owner types, «Добавить» that keeps the page, and «Убрать» within the hour.
- `app/web/search_preview.py` — The look («Просмотр») of a suggestion of the Поиск that is not in the list: its cover, description, release or platforms and «Добавить в список».
- `app/web/server.py` — uvicorn for the runtime (`app/runtime.py`): no signal handling and no logging setup of its own.
- `app/web/sessions.py` — The web sign-ins kept on the server: the store of `data/web_login.json` and the middleware of the session cookie.
- `app/web/settings.py` — The settings page: the top card of this minute, the five sections that fold, and the save of one group of fields.
- `app/web/settings_sections.py` — The sections of Settings (pure): their names and icons, the line of what is chosen now under each name, and the words of the days and of the weeks.
- `app/web/settings_sign_in.py` — The block «Вход» of the last section of Settings and its button «Выйти на всех устройствах» (spec 4.4–4.5 of stage 7.2).
- `app/web/small_posters.py` — The small posters of Shikimori: the address `/poster/…`, the loading and shrinking of an original, the memory of the results and of the failures.
- `app/web/static_files.py` — The files of `/static`: their addresses with the fingerprint of the content, and the leave to keep for a year what was asked by the current one.
- `app/web/status_line.py` — The words of the top card of Settings about the app itself, and the sentence of the Telegram warning.
- `app/web/title_list.py` — The routes of the Список: the page, the part under the search field, the mode of choosing, the question and the deletion of several titles.
- `app/web/title_rows.py` — What the Список and the Архив share: a row of titles, a link of a row of filters and the search query.
- `app/web/way_back.py` — The one way back: where «‹» of a card leads — to the card this one was opened from, or to the section, with its filters.
<!-- code-map:end -->
