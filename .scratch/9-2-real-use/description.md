# Stage 9.2: fixes after real use

Status: in review

Terms come from `CONTEXT.md`. The stage is planned in `docs/project-spec.md` (stage 9.2); this description replaces that section and splits the stage into three parts. ADRs it leans on: 0002 (the web is the main interface), 0004 (no own JavaScript), 0007 (bot, polling and web in one process), 0010 (the bot takes posts and names; rules, not AI), 0017 (checks on a test bot, the NAS runs only `master`).

## Goal

The app has run on the owner's NAS since 2026-11-28. After a week of real use (the owner said on 2026-12-04 that the period is over) the owner wants three things fixed:

1. **The interface looks plain, cheap and unattractive, and it is hard to read.** Every page gets a new look in one common style, page by page, with the owner choosing between drawn variants.
2. **The recognition of names in «Входящие» is weak.** Today it mostly catches random Latin words of a post. It should catch everything that looks like a name, Russian too, offer all the variants at once, and know a name in another case («в «Ведьмаке»» is «Ведьмак»), in the bot and in the tab.
3. **What was written down for 9.2 earlier:** the open `KNOWN_ISSUES.md` entries with «Fix in 9.2», the live check of the early tickets (`release-tracker-v2`) and, found in this session, a log on the NAS too noisy to read.

The owner may add notes found later: they go to the description or spec of the part they fit, as long as that step has not started.

## What the owner will see at the end

- **Part a:** no visible change but a few texts (an unreadable ZoG page, a restore refused for no network, the day word of a late login report, an anime film known by its month: «фильм — в марте 2027», not «1 марта 2027»). The NAS log (`python E:\NAS\tools\nas.py logs tracker`) shows hours of useful lines instead of 8 minutes of «Running job». Every early ticket is closed: seen working in real use or checked once on the NAS by a short list.
- **Part b:** a forwarded post gets all its likely titles at once in one bot message (layout decided with a mockup in part b's description), names in another case and Russian names are found, the «Входящие» tab and its «Найти» use the same recognition.
- **Part c:** every page of the web (Лента, Список, Архив, Поиск, the card of each kind, Настройки, Входящие, the login page, the error pages, the menu) in one new style, more readable, with buttons added where they are missing and removed where they are not needed; the phone and the installed app included.
- Mockups: none in this file. Part b's description draws the new bot message; part c draws every page, as variants to choose from.

## Parts

Each part has its own folder `.scratch/9-2<letter>-<slug>/`. Ids: «Спека 9.2a», «Тикет 9.2a.02», «Ревью 9.2a»; branches `claude/s9-2a-spec`, `claude/s9-2a-ticket-02`. Order (the owner's choice): **9.2a → 9.2b → 9.2c**, then stage 8. Part c goes last so it redraws the «Входящие» tab once, after part b has changed it.

Sessions (est.): 9.2a 5–6, 9.2b 7–8, 9.2c about 20 — about 33 in all (the stage was estimated at 2+).

### 9.2a — known issues, the log, the early tickets · `.scratch/9-2a-errors-log/`

Starts from its spec (no screens, decisions below). Entries that are about the recognition of posts go to part b.

| KI | What | Direction of the fix |
|---|---|---|
| KI-78 | A send Telegram has not answered within 5 s of a stop can come again after the start | A longer grace for a send in progress at a stop, within Docker's stop timeout; the spec checks the timeout of `docker compose stop` and of the NAS project's stack |
| KI-79 | A game added before 9.1b says «Ещё не проверяли» until its own poll | Likely gone on its own after a week on the NAS: the spec checks the NAS cards (the owner or the home address); gone — `won't fix`/closed with a test of the hint; else a hint of its own for «IGDB not asked yet» and no log line every minute |
| KI-80 | ZoG: while its layout cannot be read, a game whose page is not known yet shows no ZoG hint | The state `{"page": null, "by": "unreadable"}` with the hint of an unreadable page |
| KI-82 | A login report that waits past midnight says «сегодня» of the day before | The payload keeps the moment; the words are made at the send |
| KI-85 | An anime franchise film known by the month or the year stands on a made-up first day | Its precision stored (a migration), shown as the seasons are since KI-81 («в марте 2027», «в 2027») |
| KI-92 | Restore: with no answer from the name service a stopped bot counts as running | A text of its own for «no answer» and a way past it once `docker compose ps` shows the bot stopped |

**The log (owner's «да»):** the lines «Running job …» and «Job … executed successfully» of the scheduler leave the log (every 30 s now); errors, warnings and the app's own lines stay; one summary line of polling per hour (checks, failures). Every other line repeated each minute (e.g. «Russian check: 1 games, 0 failed» of KI-79) is checked too. The self-check of `docs/workflow.md` (step 3 looks for `Job "Tracker.poll_due …" executed successfully`) changes in the same ticket.

**The early tickets (owner's choice: by real use plus a short list).** The 17 tickets of `release-tracker-v2` still waiting for the owner's check (all but 02; 25 has no file). Their checks were written for the old bot, whose «Добавить» and «Мои тайтлы» are gone, so each is restated as today's behaviour:

| Ticket | What to see today |
|---|---|
| 01 | «Тестовое событие» (web Settings) comes to Telegram once |
| 03 | A movie: a date announced, moved, out in cinemas, out digitally — a message each |
| 04 | «Посмотрел» moves a movie to the Archive; an announced sequel comes with «Следить» |
| 05, 07 | A series card: the seasons of TMDb, a season split into parts |
| 06 | A series: a new season announced, an episode out — a message each |
| 08, 18 | Watched seasons by checkmarks; the status «В процессе» of a started series or anime |
| 09 | An anime card: the seasons and parts of its franchise by the sequel chain |
| 10 | An anime: an episode out with its number and the next date; a franchise film announced |
| 11 | Work days, the summary at 15:00, quiet hours, «📋 Сводка сейчас» |
| 12 | The bot menu as it is now, no old commands |
| 15 | «Не удалось проверить» at most once a day per title and source |
| 16 | A deleted title leaves nothing (no messages about it later) |
| 27 | Settings refuse a summary hour inside the quiet hours; a moved date is never lost |
| 28, 29 | Nothing visible: closed by their tests and a week without errors in the NAS log |

The spec asks the owner which of these they have seen in the week; the rest becomes one short check list on the NAS (the real bot and the web by the domain), walked once. A ticket the check fails on becomes a known issue of this part. All 17 files get `Status: accepted` (or a pointer to the entry) when part a is accepted.

### 9.2b — «Входящие»: the recognition of names · `.scratch/9-2b-inbox-names/`

Starts from **its own description**: the new bot message needs a mockup, and the rules need the owner's real posts where the bot went wrong (the owner keeps them meanwhile: forwards them again to the test bot in that session, or pastes their text).

- Every name-like piece of a post is a candidate: Russian names in any position, names in quotes, after a kind word, in bold, hashtags, Latin runs (as now), the slug of a link.
- All likely titles are offered at once in one message (a list with a button each, plus «Ничего из этого»), not «Что это?» and then one card after another; the layout is chosen in part b's description.
- A name in another case is searched in its normal form: «в «Ведьмаке»» → «Ведьмак», «про Человека-паука» → «Человек-паук». The tool is open for part b's spec: a Russian morphology dictionary that works offline (e.g. `pymorphy3`), or variants of the endings tried in the search. ADR 0010 stays: rules, no AI and no new key.
- The bot and the web: the same recognition for a post, a name message and «Найти» of the «Входящие» tab.
- Pulled-in entries: KI-86 (a number after a colon glued to a Latin name), KI-87 (an item moved to «Входящие» during its lookups still gets its card — may disappear with the new flow), KI-88 (the series «From» alone), KI-89 (a hyphenated Russian name cut at the hyphen), KI-94 (a Meta store link IGDB does not know asks «Что это?»: its slug becomes the candidate).
- Wish of review 9.1d: `pollers/game_follow_ups.py` (400 lines) is split at its next change — not touched here unless part b changes it.

### 9.2c — the interface · `.scratch/9-2c-interface/`

Starts from **its own description**, the way the owner set it:

1. **The common style first:** 2–3 directions (colours, type, spacing, the look of buttons, cards and lists) drawn on one key page (the Лента) as HTML mockups and shown in the browser pane of the Claude app; the owner picks one or says what does not fit. The description also fixes the order of pages and the menu.
2. **Then page by page:** for each page the session proposes changes, draws variants in the chosen style, shows them in the browser pane; the owner picks or says what does not fit, and the next page follows. Buttons are added where they are missing and removed where they are not needed.
3. **Then the code**, page by page: one or two tickets per page, the owner checks each page live.

How the five steps fit this loop (one spec session per page or per group of pages, with the variants) is decided in part c's description. Limits: ADR 0004 — HTMX and CSS, no own JavaScript; a variant that needs JavaScript is named as such before the owner chooses, and taking it needs a new ADR. Every page at phone width too (decision of 7.2). The texts stay Russian and keep the words of `CONTEXT.md`.

## Pulled-in entries and wishes

- `KNOWN_ISSUES.md` with «Fix in 9.2»: KI-78, 79, 80, 82, 85, 92 (part a); KI-86, 87, 88, 89, 94 (part b). All to be fixed (the owner's choice, as in 9.1).
- Not pulled in: KI-93 (its window closes on 2026-12-05; it waits for the next IGDB platform number taken). KI-90, 91 do not apply on the NAS.
- Wishes of earlier reviews: `core.py` is at 490 of 500 lines — a part that adds facade methods moves a group out first (review 9.1b); `pollers/game_follow_ups.py` split at its next change (review 9.1d); `docs/coding-standards.md` in English stays for stage 8.
- Seen on the NAS in this session, not this project's: on 2026-12-03 the Cloudflare tunnel (`cloudflared`, the NAS project's stack) lost its connection several times for minutes. If the site by the domain does not open now and then, that goes to a session of the NAS project, not here.

## Decisions taken with the owner

1. The real-use period is over on 2026-12-04 (6 days instead of 1–2 weeks): the owner's answer.
2. Stage 9.2 has three parts, in the order a → b → c (the owner's choice; the agent proposed the split).
3. Every open entry with «Fix in 9.2» is fixed (the owner's choice over «only those met in real use»).
4. The early tickets are closed by real use plus one short check list (over a full rewritten list or closing them by tests alone).
5. The NAS log gets quieter (the owner's «да»).
6. The interface is redone page by page, the owner choosing between drawn variants in the browser pane, every page in one style (the owner's own process).
7. The recognition of «Входящие» catches every name-like piece, offers all variants at once and knows other cases, in the bot and the web (the owner's wish).

## Open questions for the parts

- 9.2a: the stop timeout of the NAS stack (KI-78); whether KI-79 is still seen on the NAS; which early tickets the owner has seen working; the exact hourly summary line of polling.
- 9.2b: the owner's real posts; the layout of the message with all variants (and of the «Входящие» tab); the tool for other cases; how many variants at most in one message; what happens to «Что это?» when no candidate is found.
- 9.2c: the common style; the order of pages; how a page's variants become a spec and tickets; whether the bot's messages (text and buttons) are part of the new look.
