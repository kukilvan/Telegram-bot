# Release tracker — project spec

The product as agreed. Once a stage's description is approved, it overrides that stage's section here; a session that changes the plan of later stages updates this file. Stage ids are the roadmap numbers from before the move to this workflow (0–9, with parts 5.1–5.4 and 6.1–6.4).

## Vision

A personal tracker of releases of movies, series, anime and games for one owner. It tells about important events (a date is announced, an episode is out, a game is out on my platform, a discount), keeps the owner's progress and scores. The web app is the main interface (ADR 0002); the Telegram bot stays a delivery channel. Later the code goes to GitHub as a template «make yourself one» (a second repository with a clean history), the app in Russian and English (stage 8).

## Users and access

One owner per instance (ADR 0001). The web is protected by a password (`WEB_PASSWORD`); the bot answers only users from a whitelist. Anyone who wants can deploy their own instance on their own API keys.

## Core scenarios

1. Find a title in Search (movie · series · anime · game), add it to the list.
2. See what comes out soon in the Feed (soon · later · recently); get a Telegram message and a daily summary (15:00 by default; work days, quiet hours).
3. Open a title card: seasons and parts with checkmarks, status, score, platforms of a game, sequels.
4. Mark watched / started / finished / dropped; the title goes to the Archive; score 5–10 with «+» and «−».
5. Games: platforms «I play here», release dates by region, links to Steam and PS Store; Steam prices, discounts and bundles (6.2).
6. Settings: time zone, work days, summary hour, quiet hours, my platforms, store country.

## Features

- **Done:** everything in scenarios 1–4 and 6 for movies, series, anime, games (stages 0–6.1); prices, discounts and bundles of Steam for games in «Хочу» with the PC checkmark (6.2).
- **Next** (in this order; changed 2026-11-17: the known issues and the move come before real use): 9.1 every open known issue fixed before the move; 7.3 NAS readiness and the move guide (the move itself and outside access — the owner's separate NAS project, ADR 0013); 7.4 the NAS project's report taken in; 9.2 fixes after real use on the NAS (9.2a known issues and the log, 9.2b the recognition of «Входящие», 9.2c the new interface); 8 two languages and the template for GitHub. Done since 6.1: 6.3 expansions and sequels, 6.4 «Входящие» (ADR 0010), 7.1 backups and export, 7.2 the app address, the phone, bot links and a safer login.
- **Never:** notes and tags, the commands `/add`, `/remove`, `/watchlist`, `/note`, `/notes`, `/events`, `/search`, `/searchgame`, inline search, the events «Русская озвучка» and «KinoPub», RAWG and the unofficial PSN request, PlayStation prices (ADR 0009), anything hard-coded for one owner.

## Interface

Web (FastAPI + HTMX, no own JavaScript, ADR 0004), Russian UI (English too from stage 8.1), installable on phone (PWA manifest). Telegram bot: takes posts and names for «Входящие» (ADR 0010); menu «📚 Мои тайтлы», «📋 Сводка сейчас», «🧪 Тестовое событие», «Карточка» under events. In 7.2, once the address of the app is set: «Карточка» becomes a link to the web card, «Мои тайтлы» goes, «Сводка сейчас» stays; «Тестовое событие» moves to the web Settings; without the address the bot stays as it is.

## Running and data

Bot, polling and web in one process (ADR 0007), in Docker on the owner's PC until a NAS appears (ADR 0006); the web is open to the home network on request (ADR 0008). Data: SQLite in WAL mode `data/tracker.db` (ADR 0005); copies in `data/backups/` (at start, hourly if the last is older than a day, before a migration; 14 + 12 rotation). Sources: TMDb, AniList, Shikimori, IGDB, Steam; keys in `.env` (`PROJECT_CONTEXT.md`, "Environment").

## Quality

Automated tests run offline on fake sources and SQLite in memory (`docs/tests-map.md`). The owner checks live in the browser and in Telegram after every ticket. Secrets are masked in logs; the whitelist is closed by default; login is rate-limited; the bot and the web run as one instance only.

## Stages

Finished (details — `docs/history.md`, `.scratch/`):

- **0–4** urgent fixes, data model, sources for movies/series/anime, events and delivery, the cut-down bot.
- **5.1–5.4** the web app: Docker and skeleton with login, search/list/card, feed/archive/scores, settings and PWA manifest.
- **6.1** games in the list and release events (IGDB, my platforms, «Пройдено»).

### Stage 6.2. Steam prices, discounts and bundles (done)

- Goal: tell the owner about discounts, bundles and a Steam page for games he waits for.
- The owner sees at the end: a «Steam» block in the game card (price, discount with end day, lowest price since adding, bundles), a «−30 %» mark in the List, a price line in the bot card, messages «скидка», «бандл», «появилась страница в Steam».
- Contains: `.scratch/games-2-steam-prices/` — 01 cleanup (accepted), 02 Steam client + adapter + pure prices module (complex), 03 price check in the polling pass, history, migration 0013 (complex), 04 Steam events and sending (complex), 05 what the owner sees (medium); then the review.
- Sessions (est.): 4 tickets + review.

### Stage 6.3. Expansions and sequels of games

- Goal: know about big expansions and new games of a series the owner follows.
- The owner sees at the end: games in «Хочу», «В процессе», «Пройдено» checked in IGDB once a week; messages «Анонсировано дополнение» and «Анонсирована новая игра серии» (on «Мои платформы», remakes included) with «Следить»; card blocks «Дополнения» and «Продолжения»; an expansion followed is a game of its own (dates, «вышла», Steam prices), marked «дополнение» in the List.
- Contains: `.scratch/6-3-game-dlc-sequels/description.md` (accepted) → spec → tickets → review.
- Sessions (est.): 6 (spec, about 4 tickets, review).

### Stage 6.4. «Входящие» (idea 001)

- Goal: add a title from Telegram by a forwarded post or a name; a «Входящие» tab in the web; posters in bot cards; the «➕ Добавить» button goes away.
- The owner sees at the end: forward a post to the bot, find the title in «Входящие», confirm it.
- Contains: `.scratch/6-4-inbox/description.md` (accepted; takes in `docs/ideas/001-telegram-inbox.md` and its examples; ADR 0010) → spec → tickets → review.
- Sessions (est.): about 8 (spec, slicing, about 5 tickets, review).

### Stage 7. Backups, NAS and phone — split into 7.1, 7.2, 7.3

Split by `.scratch/7-1-backups-export/description.md` (2026-11-07). Changed by `.scratch/7-2-access-phone/description.md` (2026-11-15, ADR 0013): outside access by the owner's domain, Cloudflare Tunnel and Cloudflare Access instead of Tailscale, and the NAS move itself are done by the owner's separate NAS project for two apps; 7.3 here only prepares the move. Order: 7.1 → 7.2 → 9.1 → 7.3 → 7.4 → 9.2 → 8 (7.4 added 2026-11-24; changed 2026-11-17 by the owner: every known issue fixed and the app on the NAS before real use, so the fixes after real use are made where the app lives).

### Stage 7.1. Backups and export

- Goal: the data can be got back after a dead disk or a lost PC.
- The owner sees at the end: Settings block «Копии и выгрузка» (copies on the PC, the Google Drive copy state, «Сделать копию сейчас», «Скачать список (CSV)», «Скачать всё (JSON)», no import); an encrypted copy in Google Drive once a day, through the Google Drive API with the owner's own Google client (ADR 0012; rclone dropped by the spec), 30 kept, off by default, an archive 7-Zip opens by the password; `.\restore-bot.ps1` restores a local copy or a downloaded archive, keeping the current database aside.
- Contains: `.scratch/7-1-backups-export/description.md` → `spec.md` → tickets → review.
- Sessions (est.): about 8 (spec, slicing, 5 tickets, review).

### Stage 7.2. The app address, the phone, the bot as links, a safer login

- Goal: open the card of a bot message in the web on the PC or the phone; every screen fits a phone; the login ready for the internet.
- The owner sees at the end: the address of the app in `.env` (until the NAS — the PC's home address); bot buttons as links (see Interface); «Тестовое событие» and the delivery-rules check in the web Settings; the «Вход» block with «Выйти на всех устройствах»; a Telegram message on every login; every screen walked at phone width; PWA installability checked on the PC; KI-7, KI-8, KI-12, KI-13 fixed and trusted proxy headers; a short document of what the app needs behind a domain (for the NAS project). Not here: the domain and the tunnel (ADR 0013).
- Contains: `.scratch/7-2-access-phone/description.md` → spec → tickets → review.
- Sessions (est.): about 7 (spec, slicing, 4–5 tickets, review).

### Stage 9.1. Known issues before the move

- Goal: every open `KNOWN_ISSUES.md` entry is fixed before the app moves to the NAS (the owner's decision, 2026-11-17), so real use on the NAS starts from a clean base. KI-15 and KI-70 belong to 7.3.
- The owner sees at the end: each open entry `fixed (test: …)`. An entry that cannot be fixed within the app's rules (no JavaScript of its own, ADR 0004: KI-72, KI-74) or where a source gives no data (KI-48) gets a test that pins the behaviour and the owner's decision in the entry. The description groups the entries (anime and series, the start and stop of the app, statuses and polling, games, Steam prices, «Входящие», copies, the web, code health) and may split the stage.
- Split by `.scratch/9-1-known-issues/description.md` (2026-11-20) into four parts, each starting from its spec: 9.1a start, stop, polling and delivery (17 entries); 9.1b games and Steam prices (14); 9.1c Лента, web and login (11); 9.1d «Входящие», copies and code health (15). KI-43, KI-46, KI-72 (and KI-48 if no source has data) close as `won't fix` with a test and the owner's decision.
- Idea 002 (`docs/ideas/002-russian-in-games.md`, added 2026-11-20) joins 9.1b, taken in by `.scratch/9-1b-games-steam/description.md` (2026-11-20; 9.1b has a description of its own for it): the «Русский: …» line of the game card in the web and the bot (official from Steam, else IGDB; fan translations from ZoG; text, voice, both, none, no data; the «(ПК)» mark), the «Страница на ZoG» field, messages when Russian appears for a game in «Хочу» or «В процессе».
- 9.1c has a description of its own too (`.scratch/9-1c-feed-web/description.md`, 2026-11-22): the anime episode hour only when the source gave it (also in the card and the bot), «Недавно» with episodes and films out before adding, one name per genre in the Archive filter, the chosen phone filter first in its row, «Это оно — убрать запись» in the Search from «Входящие»; with KI-77 from spec 9.1a.
- 9.1d has a description of its own as well (`.scratch/9-1d-inbox-copies-code/description.md`, 2026-11-23): 18 entries with KI-81, 83, 84 of 9.1c. The approximate date of an offer reads «выйдет в 4 квартале 2027». An anime premiere known by the month or the year shows as such and sends no message until the exact day, as with games. The companies of a post come from IGDB. «Что это?» survives a restart. The copies show the time of Settings. The six unread names leave `.env`. The core's long modules are split first.
- Sessions (est.): about 32 (9.1a 7, 9.1b 10 with its description and idea 002, 9.1c 6–7 with its description, 9.1d 9 with its description).

### Stage 7.3. NAS readiness and the move guide

- Goal: the owner's separate NAS project can move the app to a UGREEN DXP2800 (Intel N100, NVMe SSD, 3 TB HDD) and everything keeps working; the move itself is not done here (ADR 0013).
- The owner sees at the end: the app proven to run in its container on the NAS (the same `amd64` image, the database on a local SSD volume, never on a network share; copies may go to the HDD), start, stop and restore by `docker compose` without PowerShell, KI-15, KI-70, and a guide: what to move (`data`, `.env`, the compose file), where, in what order, the one-instance rule, the checks after the move, the Google Drive connection, the app address.
- Comes after 9.1 and before real use (changed 2026-11-17; it used to come after stage 8). The guide names this repository (stage 8 changes the address).
- Changed by `.scratch/7-3-nas-readiness/description.md` (2026-11-24): this project does not touch the NAS; the checks run on the PC, and the guide `docs/nas-move.md` names every foreseeable problem with its solution and asks the NAS project for a report back. The copies may go to the HDD by a NAS-only compose file; the restore on the NAS is three `docker compose` commands; no code guard against two instances, only the rule in the guide.
- Sessions (est.): 6 (spec, slicing, about 3 tickets, review).

### Stage 6.5. Meta Quest (idea 003)

- Goal: follow VR games on Meta Quest like games on the other platforms.
- The owner sees at the end: «Meta Quest» in «Мои платформы»; in the card a row «Meta Quest — <date>» (Quest 2 and first-Quest versions count, without a version text; spec 6.5) with «играю здесь» and the link «Открыть в магазине Meta» (the game's page, else the store's search); the release message on Meta Quest with the same link button; «Meta Quest» in the line of platforms of Search; a Meta store link sent to the bot gives «Это оно?» at once; SteamVR counts as ПК (the ПК row, messages and Steam prices of VR games; spec 6.5, section 0). No Meta store prices.
- Contains: `.scratch/6-5-meta-quest/description.md` (takes in `docs/ideas/003-meta-quest.md`) → spec → tickets → review. Done while stage 7.4 waits for the NAS project's report.
- Sessions (est.): about 5 (description, spec, slicing, about 2 tickets, review).

### Stage 7.4. The move taken in

- Goal: after the NAS project has moved the app and written its report, the sessions of this project work with the app on the NAS.
- The owner sees at the end: the NAS in `PROJECT_CONTEXT.md` («Environment»), «Run» of `CLAUDE.md` and «Session on the owner's PC» of `docs/workflow.md` rewritten by ADR 0017: checks run on a **test bot on the PC** (its own token from BotFather, its own `.env` and `data`, without the Google Drive connection), `.\start-bot.ps1` refuses the real token, the PC's real `data` and `.env` kept aside as the way back; the NAS gets only `master` after «ОК», by the NAS project's update command, which a session runs; the health and the log on the NAS read from the PC.
- Changed 2026-11-25 by the answer to the NAS project (`.scratch/7-3-nas-readiness/nas-answer.md`, ADR 0017): it used to send a session's branch to the NAS.
- Done 2026-11-28 (`.scratch/7-4-move-taken-in/`): the test bot (`docs/test-bot.md`) runs only for a session's checks and is stopped after «ОК», since it would send the same events as the real one.
- Sessions (est.): 1 («Приём переезда»).

### Stage 9.2. Fixes after real use

- Goal: fix what 1–2 weeks of real use on the NAS show (outside access, the phone over `https`, the installed app); the live check of early tickets happens here.
- Contains: the owner's notes; the `KNOWN_ISSUES.md` entries found since 9.1.
- Changed 2026-12-04 by its description (`.scratch/9-2-real-use/description.md`), after 6 days of real use: three parts, in this order — **9.2a** the open known issues of 9.2 (KI-78, 79, 80, 82, 85, 92), a quieter NAS log and the early tickets closed by real use plus one short check list; **9.2b** «Входящие»: every name-like piece of a post is a candidate (Russian too, other cases by their normal form), all likely titles offered at once, in the bot and the web, with KI-86–89, 94; **9.2c** the interface redone page by page in one new style, the owner choosing between drawn variants in the browser pane.
- 9.2c described 2026-12-05 (`.scratch/9-2c-interface/description.md`): style A «Спокойный» chosen on the Лента; a bottom bar on the phone (Лента and Список as words, icons for Поиск, Входящие, Архив, Настройки), «Выйти» and the status line moved to Настройки; the web only, the bot stays; order frame → Лента → карточка → Список → Поиск → Входящие → Архив → Настройки, one spec per group with its tickets written in the same session, one review at the end.
- Added 2026-12-12 by the spec of «Входящие» (`.scratch/9-2c-interface/spec-6-inbox.md`): **9.2d** «Входящие» learn from what the owner chose (`docs/ideas/004-inbox-learning.md`), after 9.2c and before 8. Ticket 9.2c.14 starts to keep the choices; the description of 9.2d compares the ways to learn on them. Since 2026-12-14 it waits until the owner has closed about 50 posts; since 2026-12-22 it is the last of the plan, after stage 8, unless the posts are there sooner.
- Added 2026-12-14: **9.2e** the owner's small wishes for the web, before 9.2d while that one waits for posts: a press on a title's name copies it, a press on the poster opens it over the whole screen (`docs/ideas/005-copy-name-and-poster.md`, ADR 0021); in a card the films of an anime's franchise and the names in «Продолжения» and «Дополнения» lead to their card, else to the Поиск or the «Просмотр», and «‹» leads back (`docs/ideas/006-links-from-the-card.md`); «Трейлер» in a card and under the bot's messages opens the official trailer on YouTube, else its search, and «Обзоры» of a game that is out opens the search (`docs/ideas/008-trailers-and-reviews.md`; the one wish that also touches the bot); last in the stage, the sections of the menu and «‹» to them open at once as they were left and renew themselves, the delay measured first (`docs/ideas/007-fast-tabs.md`, ADR 0022); KI-106, a double click on a heading that folds selects no text. The owner adds more ideas to it until its description begins.
- Added 2026-12-18 to **9.2e**: in the app from the icon an outside page (ZoG, a store, a post, a trailer) is closed when the owner comes back to the app, so its video stops; if the iPhone does not allow it, the iPhone opens outside links in Yandex Browser (`docs/ideas/010-outside-links-close-on-return.md`, ADR 0024). With idea 008, whose links open YouTube.
- Added 2026-12-18 to **9.2e**: «Посмотрел», «Начал играть», «Прошёл», «Бросил» are offered only for what is out — the Лента's «Недавно» and the bot's messages by the card's rule, and the core refuses such a mark of a title not out (`docs/ideas/011-buttons-only-when-out.md`; the bot too).
- 9.2e described 2026-12-22 (`.scratch/9-2e-small-wishes/description.md`): three parts, each with one session for its spec and tickets — карточка (ideas 011, 005, 006, KI-106) → трейлеры и внешние страницы (008, 010) → быстрые разделы (007, measured first) —, one review at the end; the button «Трейлер» in the card holds the address of YouTube itself, not a redirect of the app; before the release an official teaser counts when there is no trailer.
- Changed 2026-12-23 in **9.2e**: idea 007 without the script. The measurement found that the Лента and the Список wait for the posters of Shikimori, loaded anew at every opening; the app will give them small and let the browser keep them, and the Список will read its data once (`.scratch/9-2e-small-wishes/spec-3-sections.md`, ADR 0025 instead of 0022).
- Sessions (est.): 9.2a 5–6, 9.2b 7–8, 9.2c about 25 (the frame and «Входящие» take three tickets each), 9.2e about 15, 9.2d about 5.

### Stage 6.6. The Steam wishlist (idea 009)

- Goal: the games of the owner's Steam wishlist reach «Хочу поиграть» by themselves, and a game of the tracker not in the wishlist is one press away from it (`docs/ideas/009-steam-wishlist.md`, ADR 0023).
- The owner sees at the end: «Профиль Steam» in Настройки → «Игры» with the line of the wishlist; the first read adds the whole wishlist with one message of the result; a game new in the wishlist added within 6 hours with the message «Из вишлиста Steam добавил…» («Карточка», «Убрать»); a game the owner deleted never comes back; in the card «В вишлисте Steam» or «В желаемое Steam» (the game's page in Steam); the filter «Нет в вишлисте Steam» in the Список. The tracker never signs in to Steam.
- Added 2026-12-15, after 9.2e and before 9.2d.
- Described 2026-12-23 (`.scratch/6-6-steam-wishlist/description.md`): the button and the mark stand among the store links under «Платформы», the button only in «Хочу поиграть»; «Проверить сейчас» in Settings; a hidden wishlist is told from an empty one by its count.
- Sessions (est.): about 8 (description, spec, slicing, about 4 tickets, review).

### Stage 6.7. Steam: the program on the PC, the bought games (ideas 012, 013)

- Goal: on the PC a link to Steam opens the Steam program; a game the owner has bought in Steam is not offered for the wishlist (`docs/ideas/012-steam-links-open-the-program.md`, `013-games-bought-in-steam.md`).
- The owner sees at the end: «В желаемое Steam» and «Открыть в Steam» bring up the program on the PC; a bought game says so in its card and is not in «Нет в вишлисте Steam». The key of the Steam Web API this needs changes ADR 0023.
- Added 2026-12-24, after 6.6 and before 8 and 9.2d.
- Described 2026-12-24 (`.scratch/6-7-steam-program-library/description.md`): on the PC the program only; the mark «Куплено в Steam»; discounts, bundles and the price of a bought game neither told nor shown; its status stays; no filter of bought games, no adding from the library; the key `STEAM_API_KEY` is optional; KI-111 is fixed here.
- Sessions (est.): about 7 (description, spec, slicing, 3 tickets, review).

### Stage 8. Two languages and the template for GitHub

- Goal: anyone can find the project and deploy their own instance, in Russian or in English.
- Described 2026-12-25 (`.scratch/8-github-template/description.md`), three parts in this order: **8.1** the interface, the bot and the scripts in two languages, chosen in Settings; **8.2** English names and descriptions from the sources, the titles already added translated by a pass of its own, rules for English posts in «Входящие»; **8.3** the template: a second, public repository `kukilvan/release-tracker` made by a script from this one (which stays the working one and the source of the NAS), MIT, an English README with a full Russian one, neutral defaults, the notice TMDb requires, a page and topics so that it is found.
- **Replace all API keys before publishing.** The new values are set on the NAS by the NAS project's command (hidden input), not in the PC's `.env` (it is the stale way back). A final review on Fable; the repository becomes public only after a separate «ОК».
- Changed 2027-01-01 by `.scratch/8-3-template/spec.md` (ADR 0029): a new instance takes its country and work days from its time zone, 45 countries of stores instead of 9, the guides in both languages, Issues on; the publication is a ticket of its own after the review.
- Sessions (est.): 8.1 about 10, 8.2 about 8, 8.3 about 12.

Risks to the estimates: Shikimori has no official «part of a season» link (a heuristic on names can err); realistic events do not come on schedule, so part of the checks runs on faked events; open question — how to tell reliably «closed or cancelled» for anime.
