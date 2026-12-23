# Stage 9.2e: the owner's small wishes

Status: accepted

Takes in ideas 005, 006, 007, 008, 010, 011 (`docs/ideas/`) and KI-106. The ideas hold the scenarios, edge cases, decisions and tests in detail, and the specs are written from them; this file says how they fit together, what this session added or changed, and in what order they are built. Where this file and an idea differ, this file is right. Terms come from `CONTEXT.md`. ADRs it leans on: 0004 and 0020 (no JavaScript of our own but what an ADR allows), 0021 (the copy script also copies names), 0022 (the script of the sections), 0024 (closing outside pages), 0013 (the domain behind Cloudflare Access), 0017 (checks on the test bot). None is contradicted.

> Changed on 2026-12-23 with the owner (`spec-3-sections.md`): the measurement found the cause of the slow sections, so part 3 removes it and writes no script. What this file says below of the script of part 3 (the last look, «Нет связи», ADR 0022) no longer holds; ADR 0025 took the place of 0022.

## Goal

With the new interface in use, the owner has named small things that still get in the way: a name cannot be taken elsewhere by one press, the poster is small, a film named in a card leads nowhere, a trailer has to be searched by hand, the menu makes them wait, a video goes on playing after they come back to the app, and «Посмотрел» is offered for a film that is not out. The stage removes these one by one. Nothing new is stored about a title.

## What the owner will see at the end

- **A status button only for what is out** (011): «Недавно» of the Лента and the bot's messages have no «Посмотрел» for a film still to come.
- **A double click on a heading that folds selects no text** (KI-106).
- **The name is copied by a press, the poster opens on the full screen** (005), in the card and the «Просмотр».
- **Films of a franchise, «Продолжения» and «Дополнения» lead to their titles, «‹» leads back** (006).
- **«Трейлер» and «Обзоры»** (008) in the card, under the bot's messages and in the list of variants.
- **An outside page closes when the owner comes back** to the app from the icon (010).
- **The sections of the menu open at once** as they were left (007).

Mockups, drawn with the real style of the app (the names and dates in them are examples):
- `mockups/card.html` — the head card with the new buttons (a film, a game that is out without a description, phone and PC), the notice «Скопировано: …», the full-screen poster;
- `mockups/links.html` — «Фильмы франшизы», «Продолжения» (look А chosen), the Поиск opened from a card, the line «Нет связи»;
- `mockups/bot.html` — the buttons under an announcement and a release, the list of variants, the message and the pop-up of a film not out.

## Parts and order

The owner chose this order. Each part has one session that writes the spec **and its tickets** (as in 9.2c, no separate slicing), then its ticket sessions; one review closes the stage.

| # | Part | Ideas | Spec file | Sessions (est.) |
|---|---|---|---|---|
| 1 | Карточка | 011, KI-106, 005, 006 | `spec-1-card.md` | spec + 4 |
| 2 | Трейлеры и внешние страницы | 008, 010 | `spec-2-trailers.md` | spec + 4 |
| 3 | Быстрые разделы | 007 | `spec-3-sections.md` | spec (with the measurement) + 2 |
| — | Review of the whole stage | | `review.md` | 1 |

About 15 sessions after this one. Titles: «Спека 9.2e · карточка», «Спека 9.2e · трейлеры», «Спека 9.2e · разделы», «Тикет 9.2e.NN» (numbers run through the stage from 01, files in `issues/`), «Ревью 9.2e». Branches: `claude/s9-2e-spec-card`, `claude/s9-2e-spec-trailers`, `claude/s9-2e-spec-sections`, `claude/s9-2e-ticket-NN`, `claude/s9-2e-review`.

Why this order:
- Part 1 starts with 011 because it corrects a wrong offer: one stray press sends a film not out to the Архив and stops following it.
- 010 goes with 008: the trailers are the outside pages with a video, the very case 010 is about.
- Part 3 is last: it keeps and brings back whole pages, so it must know the final cards, back bars and scripts of parts 1 and 2. It is also the riskiest.

## How the ideas meet

1. **The way back** (006 and 007). The card reads the page it was opened from out of the `Referer` today; 006 carries a card in the address, 007 opens sections without a new page. Part 1 decides one way that does not depend on how the page was opened, so that part 3 does not rebuild it.
2. **Trailers in the app from the icon** (008 and 010; changes a decision of idea 008). Idea 008 lets the button lead to an address of our app that redirects to YouTube, as «Открыть в PlayStation Store» does (`card_playstation`). In the app from the icon the phone's in-app tab may not share the app's sign-in, so the owner could meet the login page or Cloudflare Access instead of the video. So **the button in the card holds an address of YouTube itself**: the search at first, replaced by the found video once the source has answered (kept for a day, asked after the card is shown, never holding it up). The spec chooses how. It also checks on the owner's iPhone whether «Открыть в PlayStation Store» has this fault today; if so, that goes to `KNOWN_ISSUES.md` or into the part.
3. **Scripts of our own** (005, 007, 010). Rule 12 of `docs/coding-standards.md` and its tests change three times, each in the ticket that writes the code, only by what ADR 0021, 0024 and 0022 allow. Whether 010 is a job of `copy.js` or a file of its own is for spec 2. The script of part 3 has to leave the listeners of the other two working on the pages it brings back.
4. **The refused mark** (011 and 007). A section shown as it was left can hold an old «Посмотрел»; the refusal in the core makes such a press harmless.
5. **The head card gets everything at once**: names that can be pressed, a poster that can be pressed, the row of buttons. Part 1 leaves the place of the row (under the description, else under the status and the score) to part 2.

## Where the status buttons stand (idea 011 asked for the walk)

| Place | Status button | Now |
|---|---|---|
| Card, web | «Начал играть», «Посмотрел» / «Прошёл», «Бросил» | right: only when out (`_actions`, `app/web/card.py`) |
| Card, web: the seasons, «Отметить все вышедшие» | marks | right: only seasons with something out |
| Card, bot | «✅ Посмотрел», «📺 Просмотренные сезоны» | right: a film only when out; a season without an episode out cannot be marked |
| Лента, «Недавно» | «Посмотрел» | **wrong**: by the event and the status only (`_recent_row`, `app/tracker/feed_rows.py`) |
| Messages of the bot | «✅ Посмотрел» | **wrong**: by the type of the event only (`event_actions`, `app/tracker/actions.py`) |
| Поиск, Просмотр, Список, Архив, «Входящие» | none | nothing to change |

The core (`_set_watched`, `_mark_started`, `_mark_dropped`, `app/tracker/statuses.py`) checks no release today; it will refuse a title not out.

## Decisions of this session

With the owner:
- Three parts in the order карточка → трейлеры → разделы.
- The name in «Продолжения» and «Дополнения» is blue, as a link (look А, over a plain name with «›»).
- A title **still to come** without an official trailer opens its **official teaser**; once a trailer is there, the trailer. A title that is out: no teaser, the search.
- No further wishes for the stage; no remarks on the mockups.

By the agent (named to the owner):
- The button «Трейлер» in the card holds the address of YouTube itself (point 2 above).
- A refused mark on the web answers with the page drawn anew and a notice with the words of the bot's pop-up: «Фильм ещё не вышел — отметить можно после выхода»; for a game «Игра ещё не вышла — …». Without it the button would just vanish and look like a fault.
- 007 begins with a measurement; the owner signs in to the tracker through the domain in the browser pane for it. If the cause turns out to be a plain fault, it is corrected first, and the spec says again how much of the script is still needed.
- «Нет связи» stands as a line above the section with the hour of the last look and «Обновить» («Нет связи. Список на 14:05»); the exact words are for spec 3.

## In scope · out of scope

- In: what the six ideas and KI-106 list, on the web at phone and PC width, in both themes; in the bot only 008 and 011.
- Out: everything under «Out of scope» of each idea; the Steam wishlist (6.6); the learning of «Входящие» (9.2d); Cloudflare, the tunnel and the NAS (a finding there goes to the NAS project).
- No migration, no new key, no `.env` name; nothing expected for `docs/nas-changes.md`.

## Pulled-in entries and wishes

- KI-106 (part 1), with the fix and test its entry describes.
- Not pulled in: KI-93, 95–99, 102, 103, 105 — their fix waits until they are met.
- `core.py` has 462 lines of the 470 its test allows: part 2 needs a facade method for the trailers, so a group of methods moves out first (wish of review 9.1b). `app/web/card.py` has 463 lines and gets links, a way back and the trailer: spec 1 looks at the limit of rule 7 and says what moves out.

## Risks

- **010 may be impossible on the iPhone.** The first ticket of the job finds out on the owner's phone; the fallback is chosen already (Yandex Browser).
- **007 may not reach 300 ms by the script alone** if the time goes to Cloudflare Access or the NAS. The measurement comes before the spec chooses.
- **The suite has no browser:** copying, the poster window, closing pages and the quick sections are checked by hand, on the PC and on the iPhone, over `https` and at home over `http`.
- **A wrong video:** whatever is not clearly the official trailer (or, before the release, the teaser) of this title and season gives way to the search.

## Open questions for the specs

The «Open questions for the stage» of each idea stay with its part, except those answered above (the teaser; the look of the names in the follow lists; the text of a refused mark; the mockup of the head card). Added here:
- Spec 1: the one way back for cards (point 1), and what it does when the title it names is gone.
- Spec 2: how the found video gets into the button (point 2); how the owner opens the test bot as an app from the icon on the iPhone.
- Spec 3: how the script brings a page back with the listeners of `copy.js` and of the outside links alive.
