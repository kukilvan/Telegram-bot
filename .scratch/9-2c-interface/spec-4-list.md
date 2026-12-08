# Spec 9.2c · 4: the Список — one card of rows, filters behind an icon, «Выход» and «По выходу»

Status: in review

Group 4 of `description.md` (accepted 2026-12-05), which this file does not repeat; the frame is `spec-1-frame.md` (its tokens, buttons, fields, chips, icons and page heading are used here as they are), the rows and pills follow `spec-2-feed.md` (5.2, 5.3). Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (HTMX and CSS, no frontend of its own), 0020 (the only script of our own copies the error details: this spec adds none). No ADR is contradicted, and none is new: the panel of filters opens by a CSS checkbox, its presses are HTMX requests.

**Mockups.** The reference is `mockups/list-chosen.html` («итог выбора»): the phone at the opening, with three and four filters chosen, the panel open (with and without a choice), the date at the right, «⋯» and the mode of choosing, the empty states, the dark theme and the PC. The variant sheet is kept for the record: `mockups/list-filters.html` (Ф1 «Кнопка «Фильтры»», Ф2 «Ленты», Ф3 «Выпадающие списки», Ф4 «Смешанный»). The menu there is drawn simplified; **the menu does not change**. Texts in the reference are final unless this file says otherwise; titles, numbers and dates are samples.

**Words.** «Выход» (the row of filters) and «По выходу» (the order) are new words of the owner. «Вышло» of a title is the card's `released` (`CONTEXT.md` gets it, section 8). «Ближайший выход» (the date at the right of a row) is the first row the title has in the Лента's «Скоро» or «Позже».

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/web/title_list.py` | the routes only: the page, the results, the selection, the question, the deletion; filters and counts move out | 09 |
| `app/web/list_filters.py` (new, web) | `Filters` with `out` (10), its address, the rows of links with counts and hidden zeros, the chosen chips, the badge (3) | 09, 10 |
| `templates/title_list.html`, `title_list_results.html` | the search card, the chips, the panel, the rows card, the mode of choosing (2) | 09 |
| `templates/base.html` | a block `heading_side` at the right of the page heading, and a block that keeps the page heading seen on the PC (2.2) | 09 |
| `templates/macros.html` | `filter_row` takes a count per link (`Link.count`, None: no count); `row_tail` draws the date pill, the score and the deal (2.6); the archive keeps its look | 09, 10 |
| `templates/icons.html` | the drawing `filter` (three lines of falling length, as in the mockup) | 09 |
| `static/style.css` | the old list rules go (`.shown`, the list's `.title-row` look); the rules of section 5 | 09 |
| `app/web/title_rows.py` | `Row` gets `released`, `when`, `when_rough`; the line under the name «год · статус» (2.6) | 09, 10 |
| `app/tracker/results.py` | `TitleSummary` gets `released`, `when`, `when_rough`; `ListOrder.RELEASE` | 10 |
| `app/tracker/listing.py`, `app/tracker/list_releases.py` (new, pure) | what is out, the next release, the last release, the order «По выходу» and the words of the pill (4) | 10 |
| `app/tracker/pollers/base.py`, `movie.py`, `seasonal.py`, `game.py` | `Poller.list_releases` (4.2); the card's `released` and the list's come from one function per kind | 10 |
| `app/tracker/moment_words.py` | the words of the pill (4.5) | 10 |
| `app/tracker/core.py` | **nothing** (469 of 470 lines): `list_titles` keeps its signature, the new fields ride on `TitleSummary`, the new order on `ListOrder` | — |

No migration, no new package, nothing for the NAS beyond a rebuild (`docs/nas-changes.md` gets no entry). The bot's messages, its list «Мои тайтлы» (chat mode) and the Архив look as today: the Архив gets its look in group 7.

## 2. The page

### 2.1 Order

Under the page heading, in this order: the notice of a press (frame 3.5, as today); **the search card**; **the rows card** (or the empty card, 2.8); in the mode of choosing the hint line above the rows card and the delete bar under it (2.7). The one `<section class="card">` around everything goes.

### 2.2 The heading and «⋯»

- The page heading «Список» (frame 4.3) gets **«⋯» at its right**: the frame's `more-button` with the `more` drawing, `aria-label="Ещё"`, `popovertarget="list-menu"`, as on the card (spec 3, 2.8).
- **On the PC the heading row of the Список is seen** (the word and «⋯», as drawn in the reference), unlike the other pages of the menu, which keep it hidden on the PC until their specs. `base.html` gets `{% block heading_side %}` inside the heading row and a class on it that the Список sets to keep it seen.
- The menu `#list-menu` is an HTML popover (light dismiss, no script) with one item: the `check` drawing and **«Выбрать и удалить несколько»**, a link to the address of the list with `select=1` (as «Удалить несколько» today). In the mode of choosing the item is not shown (the menu holds nothing then, and «⋯» is not shown either).
- A browser without popovers shows the menu's item in the page under the heading (as the card's menu does).

### 2.3 The search card

- One line: **the field** (the frame's search field with the magnifier, the placeholder «Название»; the label «Название» stays for screen readers only), **«Найти»** (the main button, as today: the form also sends itself without HTMX) and **the filter icon** at the right.
- **The filter icon** is a 44×44 button-like label: the `filter` drawing, `--tint` fill and `--accent` drawing; filled `--accent` with `--on-accent` drawing while the panel is open or any filter is chosen. When something is chosen it carries **the badge**: the number of chosen rows (3.4), a small round mark at its top right corner (`--card` fill, `--accent` text and ring). Its accessible name is «Фильтры», with «, выбрано N» when N > 0.
- The search as the letters come and the ticked rows that go with it (KI-31) stay as today.

### 2.4 The line of the chosen

- Under the field line, only when something is chosen: **one chip per chosen row**, in the order Тип, Статус, Выход, then the order when it is not «Сначала новые»: the label of the chosen link without its count («Игры», «Хочу», «Вышло», «Весь список», «По выходу») and a `cross` drawing.
- A press on a chip **resets that row**: to «Все», the order to «Сначала новые»; the search and the other rows stay.
- The chips are small (26 px high, 12 px semibold, `--tint` fill, `--accent` text, 4 px apart), but each is a link 44 px high (its padding takes the rest), so the touch target holds.
- **The line never wraps.** Three filters fit a 390 px phone even with the longest words («Сериалы», «Жду новый сезон», «Не вышло»: ≈300 of 326 px, measured in the reference); when the order chip does not fit as well, the line scrolls sideways inside itself.
- The line is not shown on the PC (the rows of the panel show the choice there).

### 2.5 The panel of filters

- The filter icon opens and closes **the panel** under the line of the chosen, inside the search card: four rows, each under its small heading and apart by a line (as ticket 08 made them): **Тип** «Все · Фильмы · Сериалы · Аниме · Игры», **Статус** «Все · Хочу · Смотрю, играю · Жду новый сезон · Досмотреть · Посмотрел · Прошёл · Бросил · Весь список», **Выход** «Все · Вышло · Не вышло» (ticket 10), **Сортировка** «Сначала новые · По названию · По выходу» (the last one ticket 10).
- **Each link of the first three rows carries its count** (3.3), 13 px `--muted` after the word (on the chosen chip the `--on-accent` text at 75 %). The order row has no counts.
- **A link whose count is 0 is not shown**, unless it is chosen or it is the «Все» of its row: with «Игры» chosen the statuses «Жду новый сезон», «Досмотреть», «Посмотрел» and «Бросил» are gone (reference, «панель раскрыта»).
- In the panel a row **wraps** (it no longer scrolls sideways on the phone as frame 3.3 said: the panel is opened to see all of it); the chosen chip stays in its place.
- A second press on a chosen link puts its row back to «Все» (an order to «Сначала новые»), as ticket 08 made it.
- **Open and closed without a script**: a visually hidden `<input type="checkbox" id="list-filters-open">` in the search card, outside the part HTMX replaces; the filter icon is its `<label>`; `.search-card:has(#list-filters-open:checked) .filter-panel` is shown. The checkbox keeps its focus outline on the icon (`:has(:focus-visible)`), and Space or Enter on it opens the panel.
- **A press inside the open panel keeps it open**: the links of the panel and the chips of 2.4 are HTMX requests of the results (3.5); the checkbox is not replaced, so the panel stays as it was. Without HTMX a link is a plain address and the page comes with the panel closed.
- **On the PC** (wider than 40rem) the panel is always shown, and the filter icon and the line of the chosen are not.
- The page opens with the panel closed, every time.

### 2.6 Rows

- **One card of rows** (the owner's «Один список»), 2 14 px padding, a 1 px `--line` between rows.
- A row is a link to the card, at least 56 px high: the **poster** 36×54 (6 px corners, the kind's icon in the frame under the picture, as today), then the **name** 16 px bold (600) with the tag («дополнение») as a small `--tint` chip after it, and under it **«год · статус»** in 14 px `--muted` («2026 · Хочу посмотреть»; a title without a year: the status alone).
- **The kind's icon before the name goes** (it stands in the poster's frame, as in the Лента).
- **At the right**, one above the other, only what there is: **the date pill** of the next release (ticket 10; 4.5), **the score** («ср. 9+», 15 px bold) and **the deal** («−45 %»: white bold 13 px on a green fill, `--deal` #2f9e44, dark #2b8a3e, 6 px corners; the owner's «Зелёная плашка»). The status leaves the right side.
- **The date pill** stands at the right of every row that has a next release, **whatever the order** (the owner's «Б — дата справа всегда»): an exact day in the accent pill of the Лента (`spec-2-feed.md` 5.3: `--accent` text on its 12 % fill), an approximate one in `--muted` on `--field` (`when_rough`).
- Long names wrap (`overflow-wrap: anywhere`); the right side never shrinks.

### 2.7 The mode of choosing

- «Выбрать и удалить несколько» (2.2) opens the list with `select=1`, as «Удалить несколько» did: the search card stays (the search keeps the ticked rows, KI-31); above the rows card the hint line **«Отметьте тайтлы, которые удалить»** (14 px `--muted`); each row gets the card's **check box** (spec 3, 6: 24×24, `appearance: none`) at its left and is a label, not a link.
- Under the rows card **the delete bar** is a card of its own: **«Удалить выбранные (N)»** (the frame's confirm delete, `button.danger`, twice as wide) and **«Отмена»** (secondary). Both are 44 px high and keep their words on one line.
- The question that takes the bar's place («Удалить N тайтлов со всеми сезонами и событиями? «…»»), «Да, удалить» and «Отмена», the page without HTMX and the report after the deletion stay as today, in the bar's card.
- A press on a filter (2.4, 2.5) leaves the mode, as today.

### 2.8 Empty states

Each a card of its own instead of the rows card, the texts of today with the link in `--accent` weight 600:

| When | Text |
|---|---|
| The list has no title at all | «В списке пока ничего нет. Найдите тайтл в Поиске» (link to Поиск) |
| The search finds nothing | «Ничего не нашлось по запросу «…». Сбросить поиск» |
| The filters leave nothing | «Под этот фильтр ничего не подходит. Сбросить фильтры» (link to the list with every row at «Все» and the search kept) |

The search card stays above each of them. «Сбросить фильтры» now keeps the search and puts the status at «Все» (today it leads to «Весь список»: with the new rows «Все» is the reset).

### 2.9 What goes

- **«Показано N тайтлов»** and the link «Удалить несколько» after it (the owner: «убери «Показано x тайтлов»»).
- The visible label «Название» over the field (2.3).
- The status at the right of a row and the kind's icon before the name (2.6).

## 3. Filters and counts (the web, ticket 09; «Выход» ticket 10)

### 3.1 The address

| Parameter | Values | Default |
|---|---|---|
| `kind` | `movie`, `series`, `anime`, `game` | any kind |
| `status` | a status, or `all` («Весь список») | not in the archive («Все») |
| `out` (ticket 10) | `yes` («Вышло»), `no` («Не вышло») | either («Все») |
| `order` | `name`, `release` (ticket 10) | `added` |
| `q` | the search | none |
| `select` | `1` | — |

A value nobody knows counts as none, as today; `order=release` before ticket 10 counts as none.

### 3.2 One asking of the core

The page asks the core **once**: `list_titles(query=q, order=order)` — every title the search finds, of every kind and status, in the chosen order. The rows shown, the counts and the hidden links are all taken from these rows in `list_filters` (pure web code: it compares statuses and kinds in Python, never in a template, rule 6). The core's filters by kind and status stay for the Архив and the bot.

### 3.3 The counts

For a link of the rows Тип, Статус and Выход: **the number of the found titles that the list would show if this link were pressed**, with the other two rows as they are chosen. «Все» of Статус counts the titles not in the archive; «Весь список» every status; «Все» of Тип and of Выход every kind and both. The search counts in all of them.

### 3.4 The badge and the chips

The badge is the number of rows chosen: Тип not «Все», Статус not «Все» («Весь список» is chosen), Выход not «Все», and the order not «Сначала новые». The chips of 2.4 are the same rows, each with the address of the list with that row reset.

### 3.5 The answers

- A link of the panel and a chip of 2.4 carry `hx-get` to `/list/results` with the same parameters, `hx-target` the rows region and the address of the page pushed (`HX-Push-Url`, as `results_answer` does today).
- Every answer of `/list/results` (a press, a letter of the search) also carries **out of band** (`hx-swap-oob`) the line of the chosen, the panel's rows, the badge of the icon and the hidden inputs of the search form, so the search typed next keeps the new filters and the counts follow the search.
- Without HTMX the links are plain addresses of the page, as today.

## 4. Release data (the core, ticket 10)

### 4.1 «Вышло»

A title **is out** exactly when its web card is `released` (spec 3, 4.3: the moment its status buttons appear): a film in the cinema or at home by the owner's today, or an old film without dates by its year; a series or an anime with an episode out; a game out (full release or early access on an exact day) on any platform of the tracker that is not cancelled. **One rule per kind**: `card_part` and `list_releases` call the same function (rule 5 and `tests/test_tracker_one_rule.py`).

### 4.2 `Poller.list_releases`

`list_releases(session, titles, basis) -> dict[int, Released]` — for these titles (all of the kind), `Released(out: bool, last_day: date | None)`: whether each is out (4.1) and **the day of its last release by the owner's today**: a film — the later of its cinema and digital days that have come; a series or an anime — the day of the latest episode out (an anime's on the owner's clock, `KINDS[…].local_times`); a game — the latest full release or early access on an exact day, on any platform, that has come. None: nothing dated has come. In a number of reads that does not grow with the number of titles (one read per kind, as `feed` does). The base `Poller` answers `out=False, last_day=None`.

### 4.3 The next release

The next release of a title not in the archive is **its first piece of the Лента** (`Poller.feed`, the pieces from today on): the earliest `day`, an exact day before an approximate one ending the same day, then the earlier hour. A title in the archive has none (the Лента does not show it). The listing asks each kind's `feed` once for the listed titles that are not in the archive (`shown`), with one `FeedBasis` read once.

### 4.4 The order «По выходу» (`ListOrder.RELEASE`)

1. The titles with a next release, by it (4.3); the same moment — by name (`text.by_name`).
2. Then the titles without one that have a `last_day`, **the latest first**; the same day — by name.
3. Then the rest (nothing dated has come and nothing is ahead), by name.

The other orders do not change. The Архив does not offer «По выходу».

### 4.5 The words of the pill (`TitleSummary.when`, `when_rough`)

| Next release | Pill | `when_rough` |
|---|---|---|
| today | «сегодня» | no |
| tomorrow | «завтра» | no |
| an exact day this year | «18 дек» (`format_short_day`) | no |
| an exact day of another year | «12 мар 2027» (`format_short_date`) | no |
| a month | «янв 2027» | yes |
| a quarter | «1 кв. 2027» | yes |
| a year | «2028» | yes |
| none | (no pill) | — |

«This year» and «today» are the owner's (the zone read in the listing, rule 2). The hour is not shown.

### 4.6 `TitleSummary`

Gets `released: bool = False` (4.1), `when: str = ""` and `when_rough: bool = False` (4.5). Every caller keeps working: the bot's list ignores them, the Архив shows no pill (its look is group 7). `listing._list_titles` reads the releases and the next releases only once per asking, for the titles found.

## 5. The style

- **Search card**: the frame's card, 12 px padding; the field line 8 px gaps; the chips line 8 px under it; the panel's headings 13 px `--muted` weight 600, 12 px above their row, a 1 px `--line` between rows (as ticket 08).
- **Chips of the panel**: the frame's chips (3.3), 40 px high in the panel on the phone (the row of chips stays a 44 px touch target with its gaps), the count inside.
- **Rows card**: section 2.6; the right column 4 px gaps, aligned right.
- **Empty card**: the card, 16 14 px padding, 15 px `--muted`.
- **Dark**: the tokens of the frame; the deal keeps its green (#2b8a3e).
- No style in the markup (rule 12).

## 6. Edge cases

| Case | Behaviour |
|---|---|
| Nothing chosen | No line of the chosen, no badge; the icon in `--tint` |
| The search finds nothing | The empty card of the search; the panel shows every row's «Все 0» and the chosen links; the badge as chosen |
| A chosen link whose count is now 0 (the search changed) | Stays shown, with 0 |
| `status=all` with «Вышло» | Archive titles count and show (they are out by their dates or not, as the rule says) |
| A title in the archive | No date pill; «По выходу» puts it by its `last_day` |
| A film out in the cinema, the digital day ahead | Out («Вышло»), and the digital day is its next release (the pill, the top part of «По выходу») |
| A series waiting for a new season with a date | Out, the premiere is its next release |
| A game with no platform of the tracker dated, or only cancelled ones | Not out; no pill unless the Лента shows a piece of it |
| A game announced on «Мои платформы» the owner is not told about (no «играю здесь») | Its release counts for «Вышло» (any platform), but the pill follows the Лента (none when the Лента has no piece) |
| An old film without any date, year before this one | Out by its year (as the card), `last_day` None: in part 3 of «По выходу» |
| An approximate release in this month («декабрь 2026») | «дек 2026», grey; after the exact days of December in «По выходу» |
| Two titles with the same next day | By name |
| Four chips that do not fit the phone | One line that scrolls sideways (2.4) |
| A very long name with a pill, a score and a deal | The name wraps; the right column keeps its width |
| The mode of choosing and a press on a filter | The mode is left (as today) |
| A press in the panel without HTMX (old browser) | A page load; the panel comes closed |
| `order=release` in the Архив's address | Counts as none there (its own orders, as today) |
| A browser without `:has()` | The panel never opens on the phone; the PC shows it always. The owner's phone (iOS 18) and PC (Chrome) have it; no fallback |

## 7. Tests

All offline, as today.

- **The page (ticket 09)** — `test_web_list` follows the new markup:
  - the heading's «⋯» with `popovertarget="list-menu"` and the item «Выбрать и удалить несколько» leading to `select=1`; neither in the mode of choosing;
  - the search line: the field, «Найти», the label of `list-filters-open` named «Фильтры» (with «, выбрано N»), the badge with N for each combination of chosen rows;
  - the chips: one per chosen row in the order of 2.4 with its reset address (the search kept); none when nothing is chosen;
  - the counts of every link on a base of mixed kinds and statuses, with and without a search and other rows chosen (3.3); the zero links hidden, a chosen zero and «Все» kept;
  - a row: the name without the kind's icon, «год · статус», a title without a year, the tag, the score, the deal;
  - no «Показано»; the three empty cards with their links («Сбросить фильтры» keeps the search, status «Все»);
  - `/list/results` carries the out-of-band pieces of 3.5; without HTMX it is the page (303, as today);
  - the mode of choosing: the hint line, the check boxes, the bar, the question, the deletion and its report (the existing tests pass on the new markup);
  - `list_filters` on its own (pure): parsing, addresses, counts, the badge, the chips.
- **Releases (ticket 10)**:
  - `list_releases` of each kind against `card_part(...).released` on the same titles (a film before, between and after its dates, an old undated film; a series before its first episode and after; an anime with only a film out; a game on early access, released, cancelled, on no platform) — the same answer; `last_day` of each;
  - the next release: the first piece of the Лента (an exact day, an approximate month, two pieces of one title, a title in the archive: none);
  - `ListOrder.RELEASE`: the three parts and the ties of 4.4;
  - the pill words of 4.5 on a frozen today (31 December and 1 January included);
  - the reads do not grow with the titles (the way `test_tracker_feed` counts them) for 3 and 30 titles;
  - the web: the row «Выход» with its counts, `out=yes|no`, the pill on a row in each order, «По выходу» in the order row and as a chip;
  - the one-rule test: `released` of the card and the list come from one function per kind.
- **Not automated** (no browser in the suite): the look at 375 and 1280 px in both themes, the panel opening and staying open after a press, the chips line scrolling, the popover menu — walked by the ticket's session in the browser pane, then the owner on the test bot.

## 8. Docs

- **`CONTEXT.md`**: «Список» — the filters (Тип, Статус, Выход, Сортировка), their counts, the line of the chosen; a new entry **«Вышло»** (`released`: the card's rule, 4.1; the row «Выход» of the Список) and **«Ближайший выход»** (the first piece of the Лента; the pill at the right of a row of the Список; `TitleSummary.when`); the order «По выходу» (`ListOrder.RELEASE`). «Interface»: the Список's «⋯».
- **`docs/code-map.md`**: the docstrings of `title_list.py`, the new `list_filters.py`, `title_rows.py`, `results.py`, `listing.py`, the new `list_releases.py`, `moment_words.py`, the pollers changed; then `tools\code_map.py`; in «Not Python»: `title_list.html` / `title_list_results.html` (the search card, the panel by a checkbox, the out-of-band pieces) and the drawing `filter`.
- **`docs/coding-standards.md`**: rule 10 — `list_filters` is web code that counts the core's rows (no new import from the core).
- **`docs/tests-map.md`**: the new test modules.
- **`KNOWN_ISSUES.md`**: nothing new. (Three «Dispatch» rows in the owner's list are three titles, not a fault of the page.)

## 9. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 09 | The Список in the new look: «⋯» with «Выбрать и удалить несколько», the search card with «Найти» and the filter icon, the line of the chosen, the panel by a checkbox with counts and hidden zeros, one asking of the core, the rows «год · статус» with the green deal, the mode of choosing, the empty cards | complex | — | 1 (rows of 09), 2 (without the pill and «Выход»), 3 (without `out`), 5, 6 (the rows of 09), the «page» line of 7, 8 (code map, «Список», «Interface») |
| 10 | «Выход» and «По выходу»: «Вышло» by the card's rule, the last and the next release of each title, the order, the date pill on every row | complex | 09 | 1 (rows of 10), 2.5 (Выход, «По выходу»), 2.6 (the pill), 3.1 (`out`, `release`), 4, 6 (the rows of 10), the «Releases» line of 7, 8 («Вышло», «Ближайший выход») |

- 09 alone gives the new page with three rows of filters; 10 adds the fourth row, the order and the pill.
- The description estimated one ticket; two are needed, because 10 adds data to the core (the owner's «Сортировка по выходу» and «Вышло / Не вышло»).

## 10. Decisions taken with the owner

1. **One list** in one card, no blocks by status or kind («Один список»).
2. **The filters behind an icon** (Ф1) **with «Найти» kept**; the icon has no word, it shows the number chosen.
3. **The chosen filters as small chips in one line** — three always fit; with the order too the line scrolls sideways.
4. **A row: the name in bold, «год · статус» under it**; at the right the date, the score and the deal.
5. **«Удалить несколько» moves to «⋯»** at the right of the heading, as «Выбрать и удалить несколько».
6. **Counts on the filters**; **«Показано N тайтлов» goes**.
7. **A link with 0 is hidden.**
8. **A new row «Выход»: «Все · Вышло · Не вышло»**, «Все» by default — to find, among games to play, those already out.
9. **A new order «По выходу»**: the nearest first, an exact date before an approximate one; then the titles already out, the latest first; nothing dated at the end.
10. **The date of the next release at the right of every row, in every order** (Б).
11. **The Steam discount as a green chip.**
