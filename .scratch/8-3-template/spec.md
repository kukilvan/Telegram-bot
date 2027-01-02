# Spec 8.3: the template and the publication

Status: accepted

Built from `.scratch/8-github-template/description.md` (accepted), part 8.3; section 14 says what this spec adds to it or changes. Words come from `CONTEXT.md` and `docs/english-texts.md`. ADRs: 0029 (new: how the template is made), 0001 (one instance, one owner), 0004 (Python-only web), 0016 (ZoG), 0017 (the NAS runs only `master`), 0027, 0028. What was measured and what the sources say: `checks.md`.

«The workshop» is this repository, `kukilvan/Telegram-bot`. «The template» is `kukilvan/release-tracker`. «A stranger» is a person who runs their own copy.

## 1. What was checked (2027-01-01)

- A trial template (the app, the tests, the tools, the Docker files, the scripts, six guides and the ADRs) was made by a list and its tests were run without the rest of the workshop. On Windows 8619 pass and 9 fail: the two known ones and 7 that read `docs/nas-move.md` or `CONTEXT.md`. On Linux (the image of the app): 8605 pass and only those 7 fail, in 9 minutes.
- Steam gives prices in all 45 countries asked, and `prices.currency_of` reads the way each is written.
- `tzdata`, which the app already installs, has the table «zone → country» (`zone.tab`); old names of zones (`Europe/Kiev`, `Asia/Tel_Aviv`) are not in it.
- TMDb: nothing of it may be kept longer than 6 months; its content may not be passed on; the sentence and the logo are required. The saved answers in `tests/fixtures/` hold 571 descriptions of TMDb, 17 of IGDB and 13 of Steam.
- Pages and the scanning for secrets come with a public repository on the free plan; a private one has neither. The tests may run in a private one.
- The iPhone icon was made by the owner with Gemini (`docs/history.md`, 2026-12-05): it may go into the template.

## 2. How the template is made (ADR 0029)

**What is neutral is made neutral here, in the workshop.** The script chooses files and never rewrites code, so the code of the template is the code the owner runs and the tests have checked.

`tools/make_template.py <folder>` builds the template from the last commit of the current branch (`git`, never the files lying around), into an empty folder or a clone of `release-tracker`. In a clone it replaces everything but `.git`. It commits and pushes nothing.

### 2.1 Three lists

| List | Files |
|---|---|
| **Goes** | `app/`, `tests/` (but 2.1 «Stays»), `tools/texts.py`, `Dockerfile`, `docker-compose.yml`, `docker-compose.override.example.yml`, `.dockerignore`, `.gitignore`, `.env.example`, `.env.example.ru`, `alembic_tracker.ini`, `pyproject.toml`, `requirements.txt`, `requirements.lock`, `start-bot.ps1`, `stop-bot.ps1`, `logs-bot.ps1`, `restore-bot.ps1`, `script-language.ps1`, the guides of section 9, `docs/adr/` but 0003, 0006, 0017, 0022 |
| **Comes from `template/`** | `README.md`, `README.ru.md`, `LICENSE`, `THIRD-PARTY-NOTICES.md`, `SECURITY.md`, `docs/development.md`, `docs/images/`, `site/`, `.github/`: written for the template alone, laid over the rest |
| **Stays** | `.scratch/`, `.claude/`, `CLAUDE.md`, `PROJECT_CONTEXT.md`, `CONTEXT.md`, `KNOWN_ISSUES.md`, `PROMPT.txt`, the other files of `docs/`, `setup-test-bot.ps1`, `test-bot-guard.ps1`, `tools/code_map.py`, `tools/make_template.py`, `tools/demo.py`, their tests and the tests that read a file that stays, the real pages of ZoG, the real posts |

- **A file of git in none of the three lists stops the script:** «app.toml is in no list: does it go or stay?». A new file is a decision, not an accident.
- Lines of a shared file that are only for the workshop stand between `workshop:start` and `workshop:end` (in a comment of that file's kind) and are cut out. Only for documents, `.gitignore` and `.dockerignore`; in code and scripts the marks are refused.
- The guard of the test bot moves out of `start-bot.ps1` into `test-bot-guard.ps1`, run when the file is there. That is the one line the template has of it.
- `telegram_release_tracker.egg-info/` leaves git altogether.

### 2.2 The check

After the build the script reads every file of the result and **stops, deleting nothing**, when it finds:

| What | How it is known |
|---|---|
| A value of `.env` or `real-bot/.env` | every value of 6 characters or more that is not the one of `.env.example`; the number in `real-bot-id` |
| The shape of a key | a Telegram token, a Google client secret, a private key |
| A private word of the owner | `template-private.txt`, git-ignored: the domain, mail, names, one a line. No file — the script does not start |
| A path of the owner's PC or NAS | `E:\`, `C:\Users\`, `/volume1`, `/volume2` |
| A mail or a home address | any mail but `example.…`; any private IPv4 address but those of the examples |
| A text of somebody else | 8 words in a row out of the saved pages of ZoG or the owner's posts |
| A dead pointer | a link to, or a path of, a file that is not there; an `ADR NNNN` that is not there |

It prints the file, the line number and the name of the rule, **never the text found**. Exit 0 — clean, 1 — found, 2 — a list or a file is missing.

`tests/test_make_template.py` (stays in the workshop) builds the template in a temporary folder at every run of the tests, with a made-up `.env` and private words, so no later ticket breaks it.

### 2.3 Numbers a stranger does not have

Comments in the code and the tests name `KI-…`, specs, stages and tickets about 1300 times. They stay: each such comment gives its reason itself, and a rewriting script would spoil sentences. `docs/development.md` says it in two lines: «Numbers such as KI-45, “spec 4.2” or “stage 7.1” point to the author's working notes, which are not published. The comment says what you need to know.» Paths into `.scratch/` in comments (7) are removed by hand.

### 2.4 Commits

- Worked in `E:\LocalAI\Bionic\release-tracker`, a clone with its own `user.name` (`kukilvan`) and `user.email` (the address GitHub gives for hiding the real one), set in that clone only.
- The first commit is one: «Release Tracker 1.0.0». Later ones: «Release Tracker 1.1.0» with a list of what changed.
- **Nothing is pushed to `release-tracker` without the owner's «ОК»**, as with `master`.

## 3. A new instance starts neutral

### 3.1 Country and work days

They come from the zone of the launch file (`BOT_TIMEZONE`), as long as nothing is stored in Settings:

| Zone | Country of stores | Work days |
|---|---|---|
| its country is in the table of stores | that country | Sunday to Thursday where the week is so (Israel, Saudi Arabia and the others of a short table), else Monday to Friday |
| its country is not in the table (`Asia/Kathmandu`) | United States | by the country, the same way |
| empty, `UTC`, unknown | United States | Monday to Friday |

- One function, `tracker/home_country.py`: zone → country by `zone.tab`, with a short table of old names. It is read from the zone **of the launch file**, not the one of Settings: a zone changed in Settings on a journey moves neither the prices nor the work days.
- A file `zone.tab` that is not there or cannot be read: the last row, a line in the log.
- `platforms.DEFAULT_COUNTRY` and `delivery.DEFAULT_WORKDAYS` become the values of the last row. A stored value that cannot be read falls back the same way.
- `.env.example`: `BOT_TIMEZONE=` is empty, its comment says what depends on it.

**The owner notices nothing.** Migration 0026 writes into the settings `store_country = "il"` and `workdays = [6, 0, 1, 2, 3]`, each only when the row is absent and only in a base that has a title or any setting. An empty base is a new instance and gets nothing. The ticket compares the page of Settings on a copy of the NAS's kind of base before and after.

### 3.2 The countries

The table of stores grows from 9 to 45 (the list: `checks.md`), each with a Russian and an English name; Settings show them in the order of the language, as now.

- **PlayStation:** the address of each country's store is checked live by the ticket, one page of a game each; a country without a store, or one that leads to another store, has none (the button is not shown), like Russia and Kazakhstan now.
- **Release dates:** the regions of IGDB: the world first, then the country's own (Japan 5, Korea 9, Australia 3, New Zealand 4, Brazil 10, Asia 7 for India, Singapore and the Gulf), then the near one. The nine of today do not change. A date of Europe or North America can now be «outside the country», so both get their words: «в Европе» / “in Europe”, «в Северной Америке» / “in North America”.

### 3.3 The link of an anime

In English the card and the «Просмотр» offer “Open on MyAnimeList” (`https://myanimelist.net/anime/<number>`) in place of Shikimori, a site in Russian: Shikimori uses the numbers of MyAnimeList, and the app already asks AniList by them. In Russian nothing changes.

### 3.4 Small things

- The Russian lines of the log (35 at stage 8.1, left for this spec and missed by it; the owner at the slicing, 2027-01-02) become English: a stranger reads the log by `logs-bot.ps1`. Texts for a person stay in both languages.
- The name by which the app calls itself to Shikimori: `release-tracker` instead of `Telegram-Bot`.
- `pyproject.toml`: `release-tracker`, version `1.0.0`, the licence. The example address in texts and tests: `192.168.1.50`.
- `.env.example` in English and `.env.example.ru` in Russian: the same names, order and values, the required four on top, then a line «everything below is optional». A test compares the two. An entry in `docs/nas-changes.md`: nothing to do.

## 4. «Источники данных»

At the end of Settings → «Приложение и вход», for every language:

| | Russian | English |
|---|---|---|
| Heading | «Источники данных» | “Data sources” |
| The logo of TMDb | a link to `https://www.themoviedb.org`, about 20 px high | the same |
| Line 1 | “This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.” and under it «Приложение берёт данные из TMDB, но TMDB его не одобряла и не проверяла» | the English sentence alone |
| Line 2 | «Аниме — Shikimori и AniList, игры — IGDB и Steam, русификаторы — ZoG. Трекер не связан ни с кем из них» | “Anime: Shikimori and AniList. Games: IGDB and Steam. The tracker is not affiliated with any of them” |

The logo is one of the approved SVG files of TMDb, unchanged in colour and shape, served from `/static/`; readable in the dark theme (on a light plate if need be). The sentence stands in the README too.

## 5. Texts of TMDb are renewed

TMDb allows keeping its data for 6 months. Polling renews no name or description, and the archive is not polled at all. What the owner gains: posters TMDb has replaced do not turn into empty frames in the Архив.

- `title_texts.asked_at` (migration 0027): when the source gave the texts of this row; empty for the rows of today.
- The pass of the translation (`translation.py`, every minute) takes a second kind of work, after the first: films and series whose row in either language was asked more than 150 days ago, or never. Ten a pack, one request a title and a language, by the pace and the lock it has now.
- It writes through `title_texts.keep`: an empty text keeps the old one; statuses, marks, scores, dates and the next check stay; no event, no message, no line in Settings.
- A title TMDb no longer has keeps its texts, and is asked again in 150 days. TMDb does not answer: 30 minutes of waiting, as in the pass now.
- The first run after the update asks all films and series of the owner once: about 30 titles, two requests each, under two minutes.
- Dates in the archive are not renewed: the owner's marks rest on them.

## 6. What a stranger cannot mend by hand

| KI | What is done |
|---|---|
| KI-107 | a film whose dates cannot be read is skipped by the Лента and the Список with one line in the log; its card says «Не получилось» as now |
| KI-116 | a game whose state cannot be read is skipped by the price check and the storing of the library, its price snapshot kept |
| KI-117, 119, 122 | the three tests are mended as their entries say |
| KI-112 | not met on Linux, where the tests of the template run (the wait is in Python's code for Windows); stays open for the PC |
| KI-118 | the clean start (section 11) says whether it comes back |
| KI-93, 95, 102, 105, 109, 113, 115, 121 | a test that pins what happens now; the entry names it, the status stays open |
| KI-90, 91, 114 | settings of one machine, nothing to test; the entry says so |
| KI-96–99, 123, 124 | 9.2d; 123 and 124 have tests, 96–99 get theirs here |

The two tests that fail on Windows without any change are skipped there, with the reason.

## 7. Other people's texts

- **Descriptions** in the saved answers of TMDb, IGDB and Steam are replaced in the workshop itself by invented ones of the same language («Выдуманное описание фильма 438631»). Names, dates, numbers and the shape stay: the tests are about them. About 15 checks of a text follow.
- **ZoG:** two or three invented pages of the same build as the real ones, with tests of their own (found, by the name and the year; partial and full translations; «Ошибка»; the encoding `windows-1251`). The real pages and `test_zog_pages.py` stay in the workshop and go on proving the rules.
- **Posts:** 12 invented Russian posts of the kinds the real ones have, with the expected first name, as the English ones of 8.2. The tests of the real posts stay in the workshop in files of their own; tests of the bot and the web that borrowed a real post take an invented one.
- `THIRD-PARTY-NOTICES.md`: HTMX 2.0.4 (0BSD), the logo of TMDb (not under MIT), names and dates in the saved answers (they belong to their sources, MIT does not cover them), packages are installed by `pip` under their own licences.

## 8. The repository

- **LICENSE:** MIT, «Copyright (c) 2026–2027 kukilvan».
- **About:** «Self-hosted release tracker for movies, TV series, anime and games: Telegram bot notifications, Steam price alerts, web app. Трекер релизов фильмов, сериалов, аниме и игр.» Address: the page of section 10.
- **Topics (20):** telegram-bot, release-tracker, media-tracker, self-hosted, anime, movies, tv-shows, games, episode-tracker, release-calendar, steam, price-tracker, tmdb, igdb, anilist, shikimori, watchlist, docker, python, fastapi.
- **Issues on**, with two forms (a mistake; an idea), each asking for the version, the system and the log without secrets, and the line «A personal project: I answer when I have time». Discussions, Wiki and Projects off. `SECURITY.md`: write through GitHub's private report, not an issue.
- **The mark «Template repository» is not set.** A copy made by «Use this template» has no common history and cannot take updates; the README leads to `git clone` or the ZIP.
- **The tests on GitHub** (`.github/workflows/tests.yml`), at every push, with rights to read only:

| Job | What |
|---|---|
| `tests` (Ubuntu) | the whole suite, Python 3.12, packages from `requirements.lock` |
| `windows` | the tests of the `.ps1` scripts |
| `docker` (Ubuntu) | the image is built and started with the values of `.env.example`; `/health` answers within 2 minutes, the web works without the bot |

The badge of `tests` stands in both README files. No key of anybody is needed: all tests run offline.

## 9. README and guides

Everything in two languages but `docs/development.md` and the ADRs (English). Russian guides lie in `docs/ru/` under the same names. A test compares each pair: the same sections in number and order, the same commands.

**README**, both languages, in this order:
1. The name, the badge, the other language.
2. Two sentences. «**A self-hosted release tracker for movies, TV series, anime and games, with a Telegram bot.** It tells you when a new episode is out, a release date is announced, a game comes out on your platform or goes on sale on Steam.» Russian: «**Трекер релизов фильмов, сериалов, аниме и игр для себя, с Telegram-ботом.** Он напишет, когда вышла новая серия, объявили дату выхода, игра вышла на вашей платформе или подешевела в Steam.»
3. Three pictures (section 10), «What it does» — at most 8 lines.
4. What you need: a computer or a NAS that is on, Docker, 15 minutes for the keys. What it costs: nothing.
5. Quick start: Windows (step by step, each command in its own block), Linux and NAS (four commands and the guide).
6. The keys: a table — what for, required or not, where — and `docs/keys.md` with the steps.
7. Update, stop, log, copies — the commands and the guides.
8. FAQ: Can I get Telegram notifications about new anime episodes? · Does it track Steam discounts? · Can several people use one instance? · Does it need a server on the internet? · Is my data sent anywhere? · How is it different from Trakt, Yamtrack or Simkl? · Which languages? · Can I use it without Telegram?
9. The sources and the sentence of TMDb, «not affiliated», the licence, «made with Claude Code».

Each answer of the FAQ begins with the answer itself and is true of the app as it is. What is said of other projects is checked on the day by their own pages, without a judgement.

**Windows, known from the start:** scripts out of a downloaded ZIP are blocked by Windows. The steps have `Get-ChildItem *.ps1 | Unblock-File` and, should PowerShell refuse scripts at all, `Set-ExecutionPolicy -Scope Process Bypass`, each explained in a sentence.

| Guide | What |
|---|---|
| `docs/keys.md` | BotFather, the own number, TMDb, IGDB, Steam: step by step; each name of `.env` |
| `docs/linux-nas.md` | new: the folder on a local disk, `.env`, `PUID`/`PGID`, start, update, copies on another disk, moving between machines, the problems of `docs/nas-move.md` that anyone can meet |
| `docs/backups.md` | as today, without the owner's paths and the test bot (`workshop` marks) |
| `docs/outside-access.md` | the phone at home, a domain with Cloudflare Tunnel and Access; written for a stranger, for the NAS project it says the same |
| `docs/development.md` | the layout in one page, how to run the tests, how a text is written in two languages, 2.3 |

Eight ADRs in Russian (0001, 0002, 0004, 0005, 0007, 0008, 0009, 0010) are translated in place, their decisions unchanged; personal details of all ADRs that go are taken out.

## 10. Pictures, the page, being found

- **`tools/demo.py`** (stays here) starts the web on an invented list in a temporary folder: about 15 invented titles of all kinds and statuses with posters drawn by itself, no request to the outside, no Telegram. So no poster of somebody else gets into the pictures, and they can be made anew after any change.
- Pictures: the Лента, the card of a series and the Список on a phone, in both languages; a message of the bot: made by the owner in Telegram from the test bot by a step-by-step instruction, with an invented title.
- **The picture for links** (1280 × 640, under 1 MB): the icon, the name, one line. The owner sets it in Settings of the repository: GitHub has no other way.
- **The page** `https://kukilvan.github.io/release-tracker/` (English) and `…/ru/`: one screen — the two sentences, pictures, what it does, the FAQ, the button to GitHub. One HTML file each, no scripts, no counters, no fonts from elsewhere; light and dark. For search engines: title and description, `hreflang`, the picture for links, the data «SoftwareApplication» and «FAQPage», `sitemap.xml`. Published from `site/` by GitHub Actions.
- After the publication the owner adds the page to Google Search Console and Yandex Webmaster by an instruction (optional).
- **Places to tell about it:** `.scratch/8-3-template/places.md` — each place with its rules as read on the day, a ready text in its language and when to post. The owner posts.
- Said to the owner plainly: nobody can promise a place in the results; the first weeks a new page is usually not found at all.

## 11. The order of the publication

1. `kukilvan/release-tracker` is made **private**, the first commit pushed (ticket 05, after the owner's «ОК» to create it).
2. **The clean start** (ticket 08): the session follows the README word for word in an empty folder on the PC, from the ZIP, with the test bot's token (the test bot is stopped); then the guide for Linux in a Linux container. In both languages. Every stumble is mended in the README, not worked around.
3. **The review of the stage**, on Fable (`docs/models.md`), the template as a stranger sees it included.
4. **The publication** (ticket 09, after the review), step by step with the owner:
   1. The new keys: the bot token, TMDb, IGDB, Steam, the Google client secret. The owner makes each, a session of the NAS project sets them (hidden input); the old token dies at once, so the NAS session is open before BotFather is asked. Then the same four on the PC for the test bot, which keeps its own token. `BACKUP_PASSWORD` stays. Each key is checked by its work: a message, a search, the line of the library, a copy to Google Drive.
   2. The old keys are dead: each is tried once and refused.
   3. The web password is changed too if it is still the one in the stash.
   4. `tools/make_template.py` once more; the whole history of `release-tracker` is searched for the new and the old values.
   5. **The owner's separate «ОК»**, in words, for making it public.
   6. Public; then what a private one cannot have: Pages, the scanning for secrets with push protection, the private reports, the picture for links; the release `v1.0.0`.
   7. Looked at without signing in: the repository, the page, the pictures, the badge.
   8. The three stashes on the PC are shown and deleted, with the owner's «да».

## 12. Edge cases

| Case | What happens |
|---|---|
| The workshop has changes not committed | the script says so and builds the last commit |
| The folder given is the workshop itself, or a folder with other files | refused, nothing is touched |
| An existing base without titles but with settings | counts as an existing one: Israel and Sunday–Thursday are written |
| A stranger already runs the workshop's code | their base keeps the values they saw until now |
| `BOT_TIMEZONE` is changed later | the country and the days follow until chosen in Settings |
| A base restored from before 0026 | the migration writes the old defaults: they were the ones in force |
| A stranger has no IGDB or Steam key | games are «not connected», the rest works; the README says so |
| A country is taken out of the table later | the stored one cannot be read: the default, a line in the log, as now |
| The tests on GitHub fail by chance | the run is repeated by hand; the same test twice — a known issue |
| A key is found after the publication | replaced at once; the history of the template may be rewritten, unlike `master` |

## 13. Tests and checks

**Automatic:** 2.2 (each rule on a planted example, and that the value is not printed); the lists; the default of each row of 3.1; migration 0026 on an empty base, a base with a title, one with its own values; the 45 countries have both names and regions; 3.3 in both languages; the block of section 4; the renewal (due, not due, a failure, a title that is gone, no event); section 6; the pairs of guides and of `.env.example`. In the tests the country stays Israel by `conftest.py`, as the work days are set there now, so the 8645 present tests do not change for it.

**By the session:** the clean start; Settings of the owner before and after; the pictures looked at.

**By the owner:** Settings on the NAS are as they were and «Источники данных» is there; the README read in Russian; the pictures; the new keys; the page opened from the phone.

## 14. What this spec adds to the description

- The country and the work days by the time zone; 45 countries; the guides in Russian too; Issues on (the owner, 2027-01-01).
- The mark «Template» is not set, though the mockup shows «Use this template»: such copies get no updates.
- Descriptions of TMDb, IGDB and Steam in the saved answers are replaced too: the description named only ZoG and the posts.
- The texts of TMDb are renewed by themselves (an open question of the description).
- MyAnimeList in English (left by the spec of 8.2).
- The publication is a ticket of its own after the review, so the review sees what will be published, and the keys are replaced once.
- 12 sessions instead of 9: two languages of the guides, the countries, and the publication apart from the review.

## 15. Docs and proposed tickets

Docs: ADR 0029 (with this spec); `CONTEXT.md` (the term «Шаблон», with this spec; «Страна магазинов», «Рабочие дни», «Перевод тайтлов» by their tickets); `docs/workflow.md` (renewing the template), `docs/english-texts.md`, `docs/project-spec.md`, `docs/nas-changes.md`, `KNOWN_ISSUES.md`.

| # | What | Complexity | After |
|---|---|---|---|
| 01 | A new instance starts neutral (section 3): the zone's country and week, migration 0026, 45 countries, MyAnimeList, the small things, both `.env.example` | complex | — |
| 02 | «Источники данных» and the renewal of TMDb's texts (4, 5), migration 0027 | complex | 01 |
| 03 | Spoiled records, a test for every open entry, the unsteady tests, the suite on Linux (6) | medium | — |
| 04 | Other people's texts out of the tests (7) | medium | 03 |
| 05 | The script, its check, the lists, the eight ADRs, `docs/development.md`, the licence, the tests on GitHub; the private repository (2, 8) | complex | 01–04 |
| 06 | The guides in two languages (9) | medium | 05 |
| 07 | The demo, the pictures, both README files, the page, the places (9, 10) | complex | 06 |
| 08 | The clean start by the README, in both languages (11.2) | medium | 07 |
| — | Review, on Fable | | 08 |
| 09 | The publication: keys, «ОК», public (11.4) | medium | the review |
