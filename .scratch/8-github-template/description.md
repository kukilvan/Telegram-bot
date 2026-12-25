# Stage 8: the app in two languages and a template on GitHub

Status: in review

Terms come from `CONTEXT.md`. This description replaces the section of stage 8 in `docs/project-spec.md` and splits the stage into three parts. ADRs it leans on: 0001 (one instance, one owner), 0004 (Python-only web), 0010 (rules, not AI), 0016 (ZoG), 0017 (the NAS runs only `master`), 0019 (the Russian dictionary).

## Goal

Anyone who looks for «a bot that tells me when an episode, a film or a game is out» can find this project, understand it in a minute and run their own copy in an evening, in Russian or in English. Two things are missing today:

1. **The app speaks only Russian.** On 2026-12-25 the owner decided that it becomes fully usable in two languages, Russian and English.
2. **The repository is the owner's workshop, not a product:** 390 files of `.scratch/`, half a megabyte of history, guides for the owner's NAS, no README, no licence, defaults made for one person.

## What the owner will see at the end

- **Part 8.1:** Settings → «Приложение» has «Язык · Language». A choice of English changes every page, button, bot message, error and report at once; back to Russian the same way. In Russian nothing changes.
- **Part 8.2:** in English the titles have English names, descriptions and genres; the titles already in the list are translated by themselves within hours, with a line of progress in Settings; the bot finds names in English posts.
- **Part 8.3:** a public repository `kukilvan/release-tracker` with one first commit, an MIT licence, an English README and a full Russian one, screenshots of an invented list, a small project page for search engines, and all keys of the owner replaced.
- Mockups: `mockups/app-two-languages.html` (Settings in both languages, the Лента and the bot in English), `mockups/github-page.html` (the page of the repository). Rough: exact texts belong to the specs.

## Parts

Each part has its own folder, starts from its spec (this file is the description of all three) and ends with its own review. Order: **8.1 → 8.2 → 8.3**. 9.2d (learning) may come between two parts once about 50 posts are closed.

| Part | Folder | Sessions (est.) |
|---|---|---|
| 8.1 The interface and the bot in two languages | `.scratch/8-1-two-languages/` | spec, slicing, about 7 tickets, review — 10 |
| 8.2 English data and «Входящие» | `.scratch/8-2-english-data/` | spec, slicing, about 5 tickets, review — 8 |
| 8.3 The template and the publication | `.scratch/8-3-template/` | spec, slicing, about 6 tickets, review — 9 |

About 27 sessions; the old plan said 1, for a cleanup without the second language.

### 8.1 — the interface and the bot in two languages

Measured on 2026-12-25: about 1340 Russian strings in 103 Python files (two thirds in `app/tracker/`), 133 lines in 28 of the 37 templates, 5 lines in `copy.js`, the PWA manifest.

- One language per instance, for the web and the bot together. Chosen in Settings, works at once, without a restart.
- The language of a new instance comes from a new, not required name in `.env` (working name `APP_LANGUAGE`, `ru` or `en`); the choice in Settings wins from then on. A base that exists today stays Russian.
- Everything a person reads: pages, bot messages and buttons, the summary, errors, login and copy reports, Settings, the start report, `.\start-bot.ps1` and the other scripts for the user. English has its own plurals, dates («Fri, 15 Jan») and word order: whole phrases are translated, not glued words.
- Buttons of messages sent before the change keep working.
- The Russian texts do not change: the present tests (about 7600 Russian strings in 219 files) stay as they are and prove it. A new test fails when a text exists in one language only.
- The log and the code stay as they are.

### 8.2 — English data and «Входящие»

- In English the sources are asked for English: TMDb names, descriptions and genres, English or romaji names of anime, IGDB names and genres, English texts of Steam. The original name stays the second line of a card.
- **A change of the language translates the titles by degrees.** Found in this session: polling never renews the name of a title today, and the archive is not polled at all, so «at the next check» is not enough. The part adds a pass of its own over all titles, the archive included, within the limits of the sources; it can be interrupted by a restart and goes on. Marks, scores, statuses and dates are untouched, and no message is sent because of it. A title the source has no text for keeps the old one.
- In English a trailer is looked for in English first.
- The block «Русский язык» of a game, its checks (IGDB, Steam, ZoG), filter and messages work only in the Russian interface.
- «Входящие» get rules for English posts: their own service words and signs of a name, beside the Russian ones and chosen by the text of the post, not by the language of the app. Checked on about 20 posts written for it. The Russian rules and their results do not change.

### 8.3 — the template and the publication

**Two repositories** (the owner's choice). `kukilvan/Telegram-bot` stays the working one; the NAS takes its updates from it as now. `kukilvan/release-tracker` is made from `master` by a script in `tools/`, so it can be renewed after 9.2d with one command. The script takes files by a list of what is allowed, not of what is forbidden, and stops when it meets a key, the owner's Telegram number, a home address or a path of the owner's PC.

**What goes in:** the app, migrations, tests, Docker files, scripts for Windows, guides (keys, copies and restore, outside access, Linux and NAS), the ADRs in English without personal details, `LICENSE` (MIT) and notices of other people's code.
**What stays out:** `.scratch/`, `docs/history.md`, `docs/ideas/`, the workflow and NAS documents, `CLAUDE.md`, `PROJECT_CONTEXT.md`, `KNOWN_ISSUES.md`, `PROMPT.txt`, `telegram_release_tracker.egg-info/`, `setup-test-bot.ps1` and the guard of the test bot, with their tests.

**Made neutral** (today they are the owner's): the default country Israel and the working week from Sunday to Thursday (`platforms.DEFAULT_COUNTRY`, `delivery.DEFAULT_WORKDAYS`), the home address in `.env.example`, links to the old repository. The owner's own instance must notice nothing: where it lives by a default, the value is written into its Settings first.

**Other people's texts out of the tests:** the saved pages of ZoG and the Telegram posts in `tests/fixtures/` cannot be given out under MIT; invented ones of the same shape take their place in the template.

**TMDb's condition** (its API terms, read 2026-12-25): the logo and the sentence «…uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB» in an «about» place of the app. The app has none, so Settings get «Источники данных».

**To be found** (the owner's wish):
- the name, the «About» line in English with a Russian sentence, the 20 topics GitHub allows; a release `v1.0.0`; a picture for links in messengers;
- a README that says in its first two sentences what it is and for whom, in the words people search by, and answers real questions in a FAQ (a form that search engines and AI chats quote);
- a one-page site on GitHub Pages in both languages, with the description for search engines and a site map;
- a list of places where the owner may tell about the project, with ready texts. The owner posts, never a session.
- No list of keywords for its own sake: search engines lower such pages. Nobody can promise a place in the results; this is said to the owner.

**Trust:** the tests run on GitHub at every push, with a badge in the README.

**The keys**, right before the publication: the bot token, TMDb, IGDB, Steam and the client secret of Google Drive are replaced by the owner, step by step, and set on the NAS by a session of the NAS project (hidden input). `BACKUP_PASSWORD` stays: it never leaked, and old archives open only with it.

**The order of the publication:** the repository is made private → a clean start by its README in an empty folder, as a stranger would do it → the final review (`docs/models.md`: Fable) → keys replaced → the owner's separate «ОК» → public.

## Found while preparing (2026-12-25)

- **The working repository is already public.** All its pushed commits were searched for the values of both `.env` files and for the shape of keys: no key was ever pushed. The owner's Telegram number stands in tests of September 2026 (removed on 2026-10-24, still in the history). It opens nothing; the new repository will not have it.
- **A git stash on the PC holds real keys:** `stash@{0}`, made by GitHub Desktop on 2026-10-28, has `.env.backup` with the token, TMDb, IGDB and the web password. It was never pushed. Two more stashes hold old trial scripts and an old draft of the bot. All three are to be deleted in 8.3 after the keys are replaced, with the owner's «да».
- 187 branches on GitHub and as many on the PC: cleaned at the very end, after 9.2d, by the owner's earlier decision.

## In scope · out of scope

In scope: the three parts above.

Out of scope: a third language; more than one person per instance; a ready image in a registry (everyone builds their own, as now); closing the working repository (the NAS reads it without a key); translation of the working documents; paid promotion; accounts or posts on other sites.

## Known issues taken in

| KI | What | Part |
|---|---|---|
| KI-103 | Enter does not open the filter panel | 8.1, with the pages it touches |
| KI-107, KI-116 | One spoiled record takes down the Лента and the Список, or the prices | 8.3: a stranger cannot mend a base by hand |
| KI-112, KI-117 | A test hangs or fails at times | 8.3: the tests run on GitHub |
| KI-118 | The first start failed once in the build | 8.3: the clean start shows whether it comes back |

By the rule of `KNOWN_ISSUES.md` every other open entry gets a test in 8.3, before the publication. KI-96–99 (Russian names in posts) stay for 9.2d. Review 6.7 left no wishes; `docs/ideas/` has none for stage 8.

## Decisions taken with the owner (2026-12-25)

1. Two repositories, the template made from the working one — the NAS and 9.2d go on undisturbed.
2. The template holds only what a person needs to run the app — no workshop.
3. The app is translated into English in full; it is ready for use in two languages.
4. The first README is English, with a full Russian one beside it (the old plan had a Russian one only) — English is found more often.
5. A change of the language translates the titles already added by degrees — not only new ones.
6. English posts get rules of their own — not only links and plain names.
7. The name `release-tracker`.
8. The repository is made to be found: topics, words people search by, a page for search engines and AI chats.

## Open questions for the specs

- 8.1: how the texts are kept (gettext catalogs or modules of our own) — an ADR; how the English of 1340 phrases is checked; whether the scripts read the language from `.env`.
- 8.1: a new `.env` name makes the update of the NAS stop for a session of the NAS project (exit 2), though the NAS does not need the name: one entry in `docs/nas-changes.md`, one session.
- 8.2: which name of an anime is «English» (the official one, else romaji); whether both languages of a name are stored, so that a search by either finds the title; how long the pass takes on the owner's list.
- 8.3: the default country and working week of a new instance, perhaps by its language; whether the first start should ask for them.
- 8.3: comments in the code point to specs and `KI-` numbers a stranger will not have (305 mentions of `KI-`): a note in the guide or a cleanup by the script.
- 8.3: the iPhone icon is made from a picture the owner gave; where the picture comes from, else the icon is made anew from our own `icon.svg`.
- 8.3: TMDb allows keeping its data for no more than 6 months; whether texts of the archive have to be renewed.
