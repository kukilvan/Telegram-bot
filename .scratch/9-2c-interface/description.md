# Stage 9.2c: the interface page by page in one new style

Status: accepted

Part c of `.scratch/9-2-real-use/description.md` (accepted 2026-12-04). This file is the source of truth for the part. Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (no JavaScript of our own: HTMX and CSS only), 0008 and 0013 (the phone at home and over `https`), 0017 (checks on the test bot; the NAS gets only `master`). No ADR is contradicted. A font kept in `/static` is open without a sign-in, like the rest of the folder: fonts are not private, so the gotcha about `/static` holds.

## Goal

After a week of real use the owner finds the web plain, cheap-looking and hard to read. The pages run together: in the Лента you cannot tell where «Скоро» ends and «Позже» begins. The date stands above the titles in «Скоро» and under them in «Позже» (on a phone the right-hand date of «Позже» wraps below the name). The menu sits at the top, unlike the phone apps the owner is used to. The part gives every page one new style, page by page. At each step the owner chooses between drawn variants. Buttons are added where they are missing and removed where they are not needed.

The owner cannot describe the whole app at once. **Every spec session of this part leads with guiding questions** about the key elements and the small details of its pages (AskUserQuestion, in Russian), draws variants from the answers and asks again. It never writes down a look the owner has not seen.

## What the owner will see at the end

Every page — Лента, Список, Архив, Поиск, the card of each kind (movie, series, anime, game), Входящие, Настройки, the login page, the error pages and the menu — in style A, at the width of a PC and of a phone, in the installed app too, light or dark as the system says.

Mockups: `mockups/feed-style-a.html` (**chosen**), `mockups/feed-style-b.html` and `mockups/feed-style-c.html` (not chosen, kept for the record). Texts and numbers there are drafts; the specs fix them.

### The common style: A «Спокойный»

- A soft grey page (`#f2f3f6`; dark `#111318`). Each logical block is a white card (dark `#1b1e25`) with rounded corners (about 16 px) and a light shadow (dark: a thin border instead).
- One blue accent (`#3461e8`; dark `#7c9cff`) for the current menu item, buttons and links. Red (`#e5484d`) only for the number on «Входящие» and for errors.
- Each part of a page has its own colour mark: a dot in its heading, and the colour of its date line and of its hour «pill». The Лента uses violet for «Недавно», blue for «Скоро» and grey for «Позже».
- Compact but readable (the owner's two wishes): a row about 56 px high with a small poster (about 36×54), the name in bold, the second line smaller and grey. More air and clearer separation between blocks, not between rows.
- The theme follows the system, as now (the owner's choice).
- The font: the spec of the frame shows the Лента in two or three fonts made for Russian, kept in the app (no outside sites), plus the system font, and the owner chooses.

### The menu

- **Phone and installed app: a bottom bar** (the owner's design). «Лента» and «Список» as words take the left half. The right half holds four icons only: a magnifier (Поиск), an envelope with the number of items waiting (Входящие), a zip file (Архив) and a wrench (Настройки).
- **PC: a bar at the top** in the same order: «Лента» and «Список» as words, then the four items as an icon with its word (the owner's choice).
- «Выйти» leaves the header and goes to Настройки (the owner's design).
- The line «В списке N тайтлов · последняя проверка источников …» leaves the top of every page and goes to Настройки (the owner's choice). The warning «Бот не подключён к Telegram …» stays at the top of every page while it holds.

### The Лента (decided here, details for its spec)

- Three parts, each a card that folds and unfolds by a press on its heading: **«Недавно» on top, folded when the page opens**, then **«Скоро» unfolded**, then **«Позже»** (the owner's design). The heading shows the part's name, a count («5 за неделю», «7 за 14 дней») and an arrow.
- **The date always stands as a line above its titles**, in every part (the owner's choice over a calendar sheet at the left): «СЕГОДНЯ пт, 5 декабря», «ЗАВТРА сб, 6 декабря», «СРЕДА 10 декабря». «Позже» groups its titles too, by what is known: a month («ЯНВАРЬ 2027»), a quarter («1 КВАРТАЛ 2027») or a year («2027 ГОД»).
- The right side of a row holds only what is more exact than its date line: the hour in «Скоро» and «Недавно» («17:30»), the day in «Позже» («9 янв»), else nothing.
- **A row of «Недавно» reads like a row of «Скоро»**: the title's name in bold, the event in the line below («Вышла серия: сезон 2, серия 5»), instead of today's whole message text with the name inside it (the owner's choice). «Посмотрел» and «Следить» stay at the right of their rows.

## How the five steps fit the loop

The owner accepted this process:

1. **This description** fixes the style, the menu, the order of pages and the process.
2. **For each group of pages, one session «Спека 9.2c · <group>»**: guiding questions, variants drawn in style A as HTML mockups in `mockups/` and shown in the browser pane, the owner's choice. It then writes `spec-<n>-<group>.md` (the format of a spec, without repeating what this file says) and, **in the same session, the ticket files** (no separate slicing session). The spec's «ОК» covers its tickets.
3. **1–2 ticket sessions per group** («Тикет 9.2c.NN», numbers run through the part from 01, files in `issues/`). The owner checks each page live on the test bot.
4. **One review of the whole part at the end** («Ревью 9.2c»), not one per page.

Branches: `claude/s9-2c-spec-<group>` (`claude/s9-2c-spec-frame`, `claude/s9-2c-spec-feed`, …), `claude/s9-2c-ticket-01`, `claude/s9-2c-review`.

## The order of pages (the owner's «подходит»)

| # | Group | Spec session | What it covers | Sessions (est.) |
|---|---|---|---|---|
| 1 | The frame | «Спека 9.2c · рамка» | colours, font (samples), buttons, fields, notices, cards, the menu (bottom bar and top bar), the status line and «Выйти» moved to Настройки, the login page, the error pages, the icons of the app — **on every page at once** | spec + 2 tickets |
| 2 | Лента | «Спека 9.2c · Лента» | the layout above in detail | spec + 1–2 |
| 3 | Карточка | «Спека 9.2c · карточка» | the card of a movie, a series, an anime and a game | spec + 2–3 |
| 4 | Список | «Спека 9.2c · Список» | | spec + 1 |
| 5 | Поиск | «Спека 9.2c · Поиск» | with the suggestions | spec + 1 |
| 6 | Входящие | «Спека 9.2c · Входящие» | keeps the layout of the mockup accepted in 9.2b (wish of review 9.2b) | spec + 1 |
| 7 | Архив | «Спека 9.2c · Архив» | | spec + 1 |
| 8 | Настройки | «Спека 9.2c · Настройки» | with the status line and «Выйти» placed by the frame | spec + 1–2 |
| — | Review | «Ревью 9.2c» | the whole part | 1 |

About 22 sessions in all (the part was estimated at about 20).

**Why the frame goes first:** every accepted step goes to the NAS. If pages were redone one by one, the app would be half old and half new for weeks. The frame's tickets change the shared CSS, `base.html`, the menu, the login and the error pages, so every page takes the new colours, type, buttons and menu at once. The old layouts only look plainer until their turn.

## In scope · out of scope

- In: every web page and fragment (HTMX answers too), the menu, the PWA look (the bar colour of `theme-color`, the bottom bar inside the safe area of an iPhone), texts on these pages where a variant needs them (Russian, the words of `CONTEXT.md`), buttons added or removed with the owner.
- Out: **the bot's messages and buttons** (the owner's choice: the web only). One exception, the owner's choice in the spec of the card (`spec-3-card.md`, section 5): the new words of the statuses stand in the bot's card and in the exports too. The core's rules (what a row says is still decided in Python, templates compare no kind or status). New features beyond buttons and layout (a page that needs new data says so in its spec, and the owner decides). JavaScript of our own: a variant that needs it is named as such before the owner chooses, and taking it needs a new ADR.

## Pulled-in entries and wishes

- `KNOWN_ISSUES.md`: no open entry is about the look of the web (KI-93, 95–99 are polling and recognition). None pulled in.
- Review 9.2b: the «Входящие» tab keeps the layout of its accepted mockup (`.scratch/9-2b-inbox-names/mockups/inbox-tab.html`); its new look is this part's (group 6).
- Review 9.1b: `core.py` is near its 500-line limit. A spec that needs a new facade method moves a group of methods out first.
- Decision of 7.2: every page at phone width, touch targets of at least 44 px.

## Decisions taken with the owner

1. **Style A «Спокойный»** over B «Контраст» and C «Календарь» (mockups in `mockups/`).
2. **The bottom bar on the phone** in the owner's order: Лента and Список as words on half the width, then icons: Поиск (magnifier), Входящие (envelope), Архив (zip file), Настройки (wrench). On the PC a top bar in the same order, the four as an icon with a word.
3. **«Выйти» and the status line move to Настройки.** The Telegram warning stays on every page.
4. **The Лента:** «Недавно» on top and folded, «Скоро» unfolded, «Позже»; each part folds. The date is always a line above its titles; «Позже» is grouped by month, quarter or year; a «Недавно» row has the name in bold and the event below.
5. **Clearer separation between logical blocks on every page** (the owner's wish), compact and readable.
6. **The theme follows the system.**
7. **The font is chosen from samples** in the spec of the frame.
8. **Only the web**: the bot stays as it is.
9. **The order:** frame → Лента → карточка → Список → Поиск → Входящие → Архив → Настройки.
10. **The process:** one spec per group with guiding questions and variants, its tickets written in the same session, 1–2 ticket sessions with a live check, one review at the end.

## Open questions for the specs

- Frame: the font (samples); the look of buttons (main and secondary), fields, the filter rows, notices and errors; the icons drawn as inline SVG (no icon font); the bottom bar inside the iPhone safe area (`viewport-fit=cover`, `env(safe-area-inset-bottom)`); the page heading on the phone (a big «Лента» on top, as in the mockup); `theme-color` of both themes; the login and error pages.
- Лента: whether a folded or unfolded part is remembered. Without JavaScript of our own, `<details>` opens as the page says every time. HTMX can send the state on `toggle` and the server keep it, which needs no ADR. A press in «Недавно» («Посмотрел», «Следить») answers with the whole feed, so «Недавно» must come back unfolded. Also: the size of the posters, the empty texts, the counts in the headings.
- Карточка: one layout for the four kinds or a shared frame with blocks per kind; where the buttons go; the back link now that the menu is at the bottom.
- Every page: which buttons are missing or not needed — asked in its spec.
