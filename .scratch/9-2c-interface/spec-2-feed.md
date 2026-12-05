# Spec 9.2c · 2: the Лента — blocks that fold, date lines, rows as cards

Status: accepted

Group 2 of `description.md` (accepted 2026-12-05), which this file does not repeat; the frame is `spec-1-frame.md` (its tokens, buttons and icons are used here as they are). Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (HTMX and CSS, no frontend of its own), 0020 (the only script of our own copies the error details: this spec adds none). No ADR is contradicted, and none is new: the memory of the folded blocks is an HTMX request and a cookie.

**Mockups.** The reference is `mockups/feed-chosen.html` («итог выбора»): the PC, the phone at the first opening and with everything unfolded, the dark theme, the empty blocks and the empty list. The menu there is drawn after the app's; **the menu does not change** (the owner's words). The variant sheets are kept for the record: `mockups/feed-recent-rows.html` (the line under the name: Н1, Н2, Н3; the buttons: К-а … К-г) and `mockups/feed-separation.html` (Р1 «Линии», Р2 «Плитки», Р3 «Карточки»). Texts in the reference are final unless this file says otherwise; titles and numbers are samples.

**Words.** The owner calls «Недавно», «Скоро» and «Позже» the parts of the Лента; in code and in this file they are **blocks** (`CONTEXT.md`: «Blocks: …»), because `part` already means the part of a season.

## 1. Where the change lies

| Place | What changes |
|---|---|
| `app/tracker/feed_rows.py` | `RecentRow` gets `event` (the line under the name, 4.3) and loses `headline` and `details`; the rule of the event line; `Piece` and `UpcomingRow` carry `rough: ReleaseDate \| None` instead of the label `when`; `Feed.later` becomes groups (`LaterGroup`, 3.3) |
| `app/tracker/feed_released.py` | a row from the schedule builds its event line itself (4.3) |
| `app/tracker/game_rows.py`, `feed_rows.season_pieces`, `feed_rows.franchise_pieces` | they hand the `ReleaseDate` of an approximate piece, not its label |
| `app/tracker/moment_words.py` | three words of a day (3.1, 3.3) |
| `app/web/feed.py` | the view of 2–5; `POST /feed/blocks/{block}` and the cookie (2.4) |
| `templates/feed.html`, `templates/feed_body.html` | no page card; the three blocks, the date lines, the rows (2–6) |
| `templates/icons.html` | the drawing `chevron` |
| `static/style.css` | the old feed rules go; the rules of section 5 |
| `app/tracker/core.py` | **nothing** (469 of 470 lines): the web reads `feed.later` by its attributes and imports no new name |

No migration, no new package, nothing for the NAS beyond a rebuild (`docs/nas-changes.md` gets no entry). The bot's messages and the Telegram texts do not change.

## 2. The page

### 2.1 Order and structure

The page heading «Лента» (frame 4.3) stays. Under it `#feed` holds, in this order: the notice of a press (frame 3.5, as today), then three blocks — **«Недавно», «Скоро», «Позже»** — each a `<section class="feed-block feed-recent|feed-soon|feed-later">`. The one `<section class="card">` around the feed goes: in style Р3 the blocks stand on the page colour.

An empty list (no title at all) shows no blocks, only one empty card (section 6).

### 2.2 The heading of a block

The heading is the press that folds and unfolds the block. Markup of one block (the names are binding, the order of the elements too — the CSS selects by siblings):

```html
<section class="feed-block feed-soon" aria-labelledby="block-soon-name">
  <input class="fold visually-hidden" type="checkbox" id="block-soon" name="open" value="1" checked
         aria-controls="block-soon-body"
         hx-post="/feed/blocks/soon" hx-trigger="change" hx-swap="none">
  <h2 class="block-head"><label for="block-soon">
    <span class="block-name" id="block-soon-name">Скоро</span>
    <span class="block-count">5 за 14 дней</span>
    {{ icon("chevron") }}
  </label></h2>
  <div class="block-body" id="block-soon-body">…</div>
</section>
```

- **Why a checkbox, not `<details>`.** The memory of 2.4 must know whether the block is open after the press. HTMX sends the value of the element that fired the request: a checked box sends `open=1`, an unchecked one sends nothing. A `<details>` sends nothing either way, and reading its `open` needs `js:` in `hx-vals`, which the page's `Content-Security-Policy` forbids (no `unsafe-eval`). The box is hidden for the eye only (`visually-hidden`), so it stays focusable: Tab reaches it, Space folds, the screen reader reads «Скоро, 5 за 14 дней, флажок, отмечен». Without HTMX the box still folds the block (CSS); only the memory is lost.
- The count (`block-count`), 13 px `--muted`:
  - «Недавно»: «N за неделю» — the number of rows;
  - «Скоро»: «N за 14 дней» — the number of rows (a title on two days counts twice);
  - «Позже»: «N тайтлов» — the number of rows, one per title (`cards.titles_word`: «1 тайтл», «2 тайтла», «5 тайтлов»);
  - an empty block has no count.
- The chevron points down when the block is folded and up when it is open (rotated 180°).

### 2.3 Folded and open at the opening

A device that has never folded anything gets: **«Недавно» folded, «Скоро» open, «Позже» folded** (the owner's choice for «Позже»: it can hold dozens of titles). After that each device opens the Лента as it left it (2.4).

### 2.4 The memory, per device

Each device (each browser) remembers its own blocks; the phone and the PC do not share it (the owner's choice).

- **The request.** A change of the box sends `POST /feed/blocks/{block}` (`block` is `recent`, `soon` or `later`) with `open=1` when the box is checked and no field when it is not. The answer is `204` with no body and one `Set-Cookie`; HTMX swaps nothing (`hx-swap="none"`). The requests of the boxes wait for one another (`hx-sync="#feed:queue all"`, added by ticket 05): each is sent with the cookie the one before it left, so quick presses on two blocks lose neither.
- **The cookie** `feed_blocks`:
  - its value is the open blocks in the order of the page, joined by `-` (`soon`, `recent-soon-later`), or `none` when all are folded;
  - `Path=/`, `Max-Age=34560000` (400 days, the longest a browser keeps), `HttpOnly`, `SameSite=Lax`, and `Secure` when the request came over `https` (`proxy.is_https`, as the session cookie);
  - it is not signed: it holds nothing private, and a forged one only folds blocks.
- **Reading it** (the page and every answer that draws the feed): no cookie → the defaults of 2.3; `none` → all folded; otherwise the known words are open and the rest folded; unknown words are skipped; a value with no known word that is not `none` → the defaults.
- **Writing it**: the server reads the cookie of the request, sets or clears the one block, and writes the whole value back. An unknown `block` in the address → `404`, cookie untouched.
- The route sits behind the sign-in and the `Origin` check like every `POST` (rule 10): without sign-in HTMX gets `401` with `HX-Redirect`, as any press.
- **A press in «Недавно»** («Посмотрел», «Следить») answers with the whole feed (as today). That answer draws «Недавно» **open** whatever the cookie says, because the press came from it; the cookie is not changed by a press. The other two blocks follow the cookie.
- Without HTMX a press ends in `303` to `/`, and the page follows the cookie (the memory then never worked, so «Недавно» is folded unless the cookie says otherwise). Accepted: the owner's browsers run HTMX.

## 3. Date lines

A date line (`<h3 class="feed-day">`) stands above its rows in every block (description). It has two pieces: the big one (13 px, bold, capitals by CSS, letter spacing .04em, the block's colour) and the small one (13 px `--muted`, as written). The HTML holds the words in normal case: «Сегодня», not «СЕГОДНЯ».

### 3.1 «Скоро» and «Недавно»: one line per day

| Day | Big | Small | Example |
|---|---|---|---|
| today | «Сегодня» | short weekday, day, month | СЕГОДНЯ пт, 5 декабря |
| tomorrow («Скоро» only) | «Завтра» | short weekday, day, month | ЗАВТРА сб, 6 декабря |
| yesterday («Недавно» only) | «Вчера» | short weekday, day, month | ВЧЕРА чт, 4 декабря |
| any other day | the weekday in full | day, month | СРЕДА 10 декабря |

- The days are the ones the core gives (`Feed.upcoming`, `Feed.recent`), in its order: «Скоро» from today on, «Недавно» from today back.
- No year: both blocks span at most 14 days, and the weekday with the day is never ambiguous there, across the new year too.
- `moment_words` gets two words: `format_weekday_day(value)` → «пт, 5 декабря» (the short weekday of `_WEEKDAYS`, the day, the month in the genitive) and `weekday_name(value)` → «Среда» (a new table of full names with a capital letter).

### 3.2 The hour and the day at the right

The right side of a row holds only what is more exact than its date line (description), as a «pill» in the block's colour (5.3):

| Block | Pill |
|---|---|
| «Скоро» | the hour of an exact moment, «17:30» (no «в» now; today «в 17:30»); none for a day-only date |
| «Недавно» | the hour the event was found, «10:15» (`RecentRow.at`, on the owner's clock); for a folded row the latest of its events (as the core gives); none for a row from the schedule |
| «Позже» | the day of an exact date, «9 янв» (day and short month, no year); none for an approximate date |

`moment_words.format_short_day(value)` → «9 янв» (`_SHORT_MONTHS`, «мая» for May as the others already read).

### 3.3 «Позже»: groups by what is known

«Позже» stops being one flat list. The core groups its rows (`feed_rows.later_groups`, pure):

- **The group of a row** is the period that names it:
  - a row of an exact day → the month of that day;
  - a row of an approximate date → its own period: a month, a quarter or a year (`ReleaseDate` without a day).
- **One group per period.** A month group holds the exact days of that month and the titles known only by that month.
- **The order of groups:** by the last day of the period, then month before quarter before year. So «Март 2027» comes before «1 квартал 2027», and «2027 год» stands after «Декабрь 2027» and «4 квартал 2027».
- **The order in a group:** by day (an approximate row stands on the last day of its period, as today), then the exact rows before the approximate ones of the same day, then by name (`text.key`), then by id.
- `LaterGroup(label, year, rows)` in `feed_rows`, with the words of the date line:

| Period | `label` (big) | `year` (small) |
|---|---|---|
| month | «Январь» | «2027» |
| quarter | «1 квартал» | «2027» |
| year | «2027 год» | — (empty) |

  The month names come from `release_dates` (nominative, capitalised for the label); the year is always written, the current year too.
- `Feed.later: tuple[LaterGroup, ...]`; `Feed.later_count` is not added: the web counts the rows of the groups.

**Why `rough`.** Today a piece and a row carry only the label of an approximate date (`when`: «4 квартал 2026»), from which no period can be read. They carry the `ReleaseDate` itself (`rough`); the label is `rough.label` where it is still needed. The three places that cut approximate pieces already hold that `ReleaseDate`: `season_pieces` (`episode.rough`), `franchise_pieces` (`aired`) and `game_rows.feed_pieces` (`full.date`). The rule «an approximate date goes only to «Позже»» stays, now read from `rough is not None`; grouping of pieces into rows keys on `rough` instead of the label.

## 4. Rows

### 4.1 Every row is a card (Р3)

Each row is its own card (`<li class="feed-row">`) with two parts:
- **the link** (`a.row-link`) to the title's card: the small poster (`poster` macro, `LIST_SIZE`, 36×54 — frame 2.4), then two lines — the title's name in bold (`.title-name`) and the line under it (`.feed-event`, 14 px `--muted`), then the pill of 3.2 when the row has no button;
- **the side** (`.row-side`), only for a row of «Недавно» with a button or «В списке»: the pill on top, the button or «В списке» under it (К-в, the owner's choice).

The name and the line wrap anywhere; nothing is cut with «…».

### 4.2 «Скоро» and «Позже»

- The name: the title's name (as today).
- The line: what comes out (`UpcomingRow.text`, unchanged: «Сезон 2, серия 7», «Премьера в кино», «Выход на ПК и PS5»).
- The pill: 3.2.

### 4.3 «Недавно»: the name and the event line (Н2)

The row reads like a row of «Скоро» (description): the title's name in bold and, under it, **one line: what happened**. It is the first line of the bot's message without the kind's icon and without the title's name; the other lines of the message are not shown (the owner's choice Н2: they are in the card and in Telegram).

The core builds it (`feed_rows.event_line(text, names)`, pure) from the message text the event stored, so old events read the same way:

1. Take the first line of the text (of a folded unit: its text, as the summary folds it).
2. Drop a leading kind icon and the space after it (the icons of `KINDS`).
3. Drop the title's name with what joins it to the rest. The names tried, in order: the `name` of the event's payload, if any (games, prices and Russian keep the name they were found under), then the title's name now. For each name, the first form that fits wins:
   - `{name} — …` and `{name}: …` → «…»;
   - the same after the original in brackets, `{name} ({original}) — …` (an anime's messages name both: «🎌 Монолог фармацевта (Kusuriya no Hitorigoto) — вышла серия 10»; added by ticket 04: the examples below missed it) → «…»;
   - `{name} …` where «…» starts with a small letter (the verbs of games: «вышла на», «продаётся в бандле») → «…»; a capital letter after the space means the name is only the start of a longer one («Fable II»), so this form does not fit;
   - `В «{name}» …` and `Для «{name}» …` (Russian) → «…».
4. Write the first letter as a capital.
5. Nothing fits (an announcement names the new title first, a title renamed since the event): the line after step 2, as it is.

Examples (the texts of today's messages):

| Message, first line | Event line |
|---|---|
| 📺 Укрытие — вышла серия 5 из 10 | Вышла серия 5 из 10 |
| 📺 Укрытие — вышли серии 5–6 (folded) | Вышли серии 5–6 |
| 🎌 Фрирен — началась часть 2 сезона 2 | Началась часть 2 сезона 2 |
| 🎬 Ловушка — вышел цифровой релиз | Вышел цифровой релиз |
| 🎮 Resident Evil Requiem: скидка −30 % в Steam — ₪279 → ₪195,30, до 3 ноября | Скидка −30 % в Steam — ₪279 → ₪195,30, до 3 ноября |
| 🎮 Hades II продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком | Продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком |
| 🎮 Hollow Knight: Silksong вышла на ПК, PS5 (folded platforms) | Вышла на ПК, PS5 |
| 🎮 В «Stray» появился русский текст (ПК) | Появился русский текст (ПК) |
| 🎮 Для «Lorelei and the Laser Eyes» вышла народная русская озвучка | Вышла народная русская озвучка |
| 🎮 Анонсировано дополнение: Sea of Sorrow | Анонсировано дополнение: Sea of Sorrow |
| 🎬 Анонсировано продолжение: Пила XII | Анонсировано продолжение: Пила XII |
| 🎌 Магическая битва — анонсирован фильм франшизы | Анонсирован фильм франшизы |

- **A row from the schedule** (what came out before the title's baseline, `feed_released`) is built by our code, so its line is made directly: what came out, « · », the grey reason — «Сезон 2, серии 3–4 · вышли до добавления в список», «Премьера в кино · вышла, пока тайтл был в архиве». The grey line of `CONTEXT.md` thus stays visible.
- `RecentRow(title, event, at, watched, follow)`: `headline` and `details` go (only the feed read them). The bot reads nothing of `RecentRow`.
- The case of a title renamed after its event (step 5) is accepted: the line then keeps the old name inside it («Укрытие — вышла серия 5 из 10» under the new name). It says nothing wrong, and it happens only to events found before the rename, for a week.

### 4.4 The buttons of «Недавно» (К-в)

- «Посмотрел» and «Следить» stay where the core gives them (as today: `watched`, `follow`), with their busy captions («Сохраняю…», «Добавляю…») and their forms and HTMX attributes unchanged.
- They become **secondary** buttons (`busy_button(…, extra_class="secondary")`: `--tint` fill, `--accent` text, frame 3.1), 44 px high, at the right of the row, under the pill of the hour. They are never as wide as the screen, on the phone too.
- «В списке» (the announced title is in the list): a link to its card in the side, 15 px `--muted`, weight 500, at least 44 px high, the word «В списке» and the `check` icon (18 px) after it.

## 5. The style (Р3)

The rules use the frame's tokens (`spec-1-frame.md` 2.1); `--recent`, `--soon`, `--later` were defined there for this spec. Every block sets `--c` to its colour (`.feed-recent { --c: var(--recent) }` and so on), and the rules below read `--c`.

### 5.1 The block

- `.feed-block`: no background of its own, 18 px below it.
- `.block-head` (the `<h2>`): no margin; its `label` is a card — `--card` fill, 16 px corners, the light shadow of `.card` (dark: a 1 px `--line` border, no shadow), **a 5 px `--c` border on the left and at the bottom** (none at the top or the right: the owner's choice В1 «Уголок» at the check of ticket 04, `mockups/feed-heading-strip.html`, so the heading stands out from the row cards), at least 56 px high, padding 14 px 16 px, a flex row with 10 px gaps, `cursor: pointer`.
- `.block-name`: 18 px, bold, `--text`, with a 10 px round dot of `--c` before it (`::before`).
- The chevron (`.chevron`): 20 px, `--muted`, at the far right (`margin-left: auto`); `.fold:checked + .block-head .chevron` is rotated 180°, with a .15 s transition (none under reduced motion).
- `.fold:not(:checked) ~ .block-body { display: none }`.
- `.fold:focus-visible + .block-head label`: the focus outline of the frame (2 px `--accent`, 2 px offset).

### 5.2 Date lines and rows

- `.feed-day`: no margin, padding 14 px 6 px 6 px; the big word in `--c` (5.1 colours), the small one `--muted` (section 3). The first date line of a block has the same padding: the gap under the heading card.
- `.feed-rows`: no list marks, a column with 8 px gaps.
- `.feed-row`: `--card` fill, 14 px corners, padding 6 px 12 px, a flex row with 10 px gaps, centred; the shadow `0 1px 2px rgb(0 0 0 / .06), 0 2px 8px rgb(0 0 0 / .04)`; dark: a 1 px `--line` border, no shadow.
- `.feed-row .row-link`: flex 1, at least 56 px high, 12 px gaps; the name underlined on hover (the frame's rule for `.row-link:hover .title-name`).
- `.feed-event`: 14 px `--muted`, wraps anywhere.
- `.row-side`: a column aligned to the right, 6 px gaps, no shrinking.
- The phone rules of the list rows (`.title-row` wraps, `.row-action` goes full width) do not touch the feed: its rows have their own classes.

### 5.3 The pill

`.pill`: 13 px, weight 600, `tabular-nums`, no wrapping, padding 3 px 8 px, round ends, `color-mix(in srgb, var(--c) 12%, transparent)` fill and `--c` text.

### 5.4 What goes

The rules of `.feed-block h2`, `.feed-day` (old), `.feed-text`, `.feed-headline`, `.row-time` and the phone rule of `.feed-text`; the hover rule names `.feed-headline` no more.

## 6. Empty states (the owner: «показывать с текстом»)

| State | What shows |
|---|---|
| The list is empty | No blocks. One empty card (`.feed-empty`): «В списке пока ничего нет.» and the link «Найдите тайтл в Поиске» |
| «Недавно» has no rows | The block, without a count; inside, an empty card «За неделю ничего не случилось» |
| «Скоро» has no rows | The block, without a count; «В ближайшие 14 дней ничего не выходит» |
| «Позже» has no rows | The block, without a count; «Дальше 14 дней пока ничего не объявлено» |
| Neither «Скоро» nor «Позже» has rows | As above; the text of «Позже» ends with «. Найдите тайтл в Поиске» (the link) |

`.feed-empty`: the look of `.feed-row` (5.2), padding 16 px 14 px, 15 px `--muted`. An empty block folds like the others and keeps its memory; «Позже» empty is folded at the first opening, so its text shows after a press. Today the empty «Позже» is hidden and the link stands in «Скоро»: both change.

## 7. Edge cases

| Case | Behaviour |
|---|---|
| No cookie (a new device, cleared browser) | The defaults of 2.3 |
| `feed_blocks=none` | All three folded |
| `feed_blocks=soon-xyz` | «Скоро» open, the others folded |
| `feed_blocks=garbage` (no known word) | The defaults |
| Two tabs of one browser | Each draws what the cookie said when it opened; the last press of either is stored |
| A press in «Недавно» with «Недавно» stored folded (the toggle's request failed) | The answer draws «Недавно» open; the cookie stays as it was |
| The toggle's request fails (no network) | Nothing shows; the block is folded or open on the screen; the next opening follows the old cookie |
| `POST /feed/blocks/other` | `404`, cookie untouched |
| The sign-in ended | The toggle gets `401` with `HX-Redirect`: the page goes to the login, as any press |
| No HTMX | Folding works (CSS); nothing is remembered |
| A title renamed after its event | The event line keeps the old text after the icon (4.3, step 5) |
| A game whose payload name differs from the title's name now | The payload name is tried first, so the line is clean |
| A name that is the start of a longer one in the text («Fable» and «Fable II вышла…») | The small-letter rule leaves the text whole |
| A month group and a quarter group ending on the same day | The month first |
| An approximate period that began before today and ends later («декабрь 2026» on 5 December) | Its group in «Позже» («Декабрь 2026»), as today an approximate date goes only there |
| An exact date in «Позже» in the current month (day 20 of today's month) | Group «Декабрь 2026», pill «20 дек» |
| «Скоро» across the new year | Date lines without a year («ЧЕТВЕРГ 1 января») |
| A row of «Недавно» with a button at 320 px | The text wraps; the side keeps its width; no sideways scroll |
| A long name or event line | Wraps anywhere, nothing is cut |
| Dark theme | Cards with a border, the pill and the dot in the dark tokens |
| Reduced motion | The chevron turns without a transition |

## 8. Tests

All automated tests run offline, as today.

- **Core (ticket 04).**
  - `event_line`: every row of the table of 4.3, word for word; each message builder of today through its own function (series, anime, movie, sequel, franchise film, game release, early access, date announced and moved, folded platforms, discount, bundle, Steam page, official and fan Russian, expansion and sequel announcements, folded episodes); a payload name that differs from the title's; a renamed title; «Fable» against «Fable II»; a text without an icon.
  - A row from the schedule: its line «… · вышли до добавления в список» for both reasons.
  - `RecentRow` has `event` and no `headline` or `details`; the rest of `test_tracker_feed` and `test_tracker_feed_released` passes with the new field.
- **Web of the blocks and rows (ticket 04).**
  - The page: no `card` around the feed; three `feed-block` sections in the order of 2.1, each with its checkbox, label, count and body ids of 2.2.
  - The defaults of 2.3 without a cookie; the answer to a press: «Недавно» checked.
  - The counts: «N за неделю», «N за 14 дней», «1 тайтл / 2 тайтла / 5 тайтлов»; none on an empty block.
  - The date lines of 3.1 on a frozen clock: «Сегодня» + «пт, 5 декабря», «Завтра», «Вчера», «Среда» + «10 декабря».
  - The pills of 3.2: «17:30» without «в», the hour of an event, none for a schedule row.
  - A row of «Недавно»: the name and the event line; the side with the pill above «Посмотрел» / «Следить» (`secondary`) / «В списке» with the check icon; a row without a button has no side.
  - The empty states of section 6 word for word.
  - `moment_words`: `format_weekday_day`, `weekday_name`, `format_short_day` (May reads «мая»).
- **Memory and «Позже» (ticket 05).**
  - `POST /feed/blocks/{block}`: `204`, the cookie's value after each combination (open one, close one, close the last → `none`), its attributes (`Path=/`, `Max-Age=34560000`, `HttpOnly`, `SameSite=Lax`, `Secure` only under `https`), `404` for an unknown block, sign-in and `Origin` (the existing helpers).
  - The page drawn from each cookie of section 7; a press answers with «Недавно» open and the others as stored.
  - `later_groups`: month, quarter and year groups; their order (a month before a quarter of the same end, a year after December); the order inside (exact before approximate of the same day, then name); the labels of 3.3; the current year written.
  - The web of «Позже»: the date lines and the pills «9 янв», none for an approximate row.
  - The tests of approximate dates (`test_tracker_feed`, `test_tracker_game_feed_card`) read `rough` (and `rough.label`) instead of `when`.
- **Not automated** (no browser in the suite): the look, the folding by a press and the memory across a reload are walked by each ticket's session in the browser pane at 375 and 1280 px in both themes; the owner checks them on the test bot (the phone at home too).

## 9. Docs

- **`CONTEXT.md`**, the entry «Лента» (ticket 04, then 05): the blocks fold by a press on their heading and each device remembers them (the cookie `feed_blocks`, ticket 05); a row of «Недавно» shows the title's name and the event line (code `event`, `feed_rows.event_line`); «Позже» is grouped by month, quarter or year (`LaterGroup`, ticket 05). The rows from the schedule keep their grey reason inside the event line.
- **`docs/code-map.md`:** the docstrings of `app/web/feed.py`, `feed_rows.py`, `feed_released.py`, `moment_words.py` (and `game_rows.py` if its first sentence changes), then `tools\code_map.py`; in «Not Python», `feed_body.html` (the blocks with the fold box, the date lines, the rows as cards) and the `chevron` icon.
- **`docs/tests-map.md`:** the rows of `test_web_feed`, `test_tracker_feed`, `test_tracker_feed_released`, `test_web_feed_follow_ups`, and of a new test module if one is added.
- **`KNOWN_ISSUES.md`:** nothing new.

## 10. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 04 | The Лента in style Р3: the blocks with their headings, counts and fold, the date lines, the rows as cards, the event line of «Недавно», the buttons К-в, the empty states | complex | — | 1, 2.1–2.3, 3.1, 3.2, 4, 5, 6 |
| 05 | The memory of the blocks per device; «Позже» grouped by month, quarter and year | medium | 04 | 2.4, 3.3 |

- 04 is the page as the owner chose it, with the defaults of 2.3 at every opening; «Позже» is still one list there, with the date of each row in its pill as today («9 января 2027», «4 квартал 2026»), inside one block.
- 05 adds the route and the cookie, and the groups of «Позже» (a core change in `feed_rows` and the three cutters of approximate pieces).
- Each ticket goes to the NAS after its «ОК»; between them the Лента is whole.

## 11. Decisions taken with the owner

1. **Folded blocks are remembered on each device apart** (the phone and the PC each keep their own).
2. **«Позже» is folded at the first opening** («Недавно» folded, «Скоро» open, as the description says).
3. **An empty block shows with its text**, not hidden («Позже» too).
4. **No new buttons** on the Лента («Пожеланий нет»).
5. **The line of «Недавно» is one line** under the name: the first line of the bot's message without the name (Н2); the details stay in the card and in Telegram.
6. **The buttons are secondary, at the right, under the hour** (К-в).
7. **Every title is a card of its own; the block's heading is a card with a colour strip at the left and at the bottom (В1, at the check of ticket 04); the date lines stand on the page** (Р3) — the owner asked for a clear separation between titles, days and blocks.
8. **The menu stays as it is** in the app: the mockups first drew it simplified, and the owner asked to keep its icons.
