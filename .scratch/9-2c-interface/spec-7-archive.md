# Spec 9.2c · 7: the Архив — seven groupings, groups that fold, the date and the score at the right, the scale 5–10

Status: in review

This is group 7 of `description.md` (accepted 2026-12-04), and this file does not repeat it. These specs supply the rest:
- the frame, `spec-1-frame.md`: tokens, chips, fields, notice, page heading;
- the Лента, `spec-2-feed.md`: the hidden fold box;
- the Список, `spec-4-list.md`: the search card with the filter icon, the line of the chosen and the panel, the counts, the rows;
- «Входящие», `spec-6-inbox.md` 3.3: the fold kept in the address.

Terms come from `CONTEXT.md`. ADRs it leans on: 0002, 0004 (HTMX and CSS), 0020 (no new script). None is contradicted and none is new.

**Mockups.** The reference is `mockups/archive-chosen.html` («итог выбора»). The variant sheet `mockups/archive-variants.html` is kept for the record: А, Б, В of the groups, all seven groupings, С1 and С2 of the row. Texts in the reference are final unless this file says otherwise; titles, dates and scores are samples. The menu is drawn simplified and does not change.

**Words.**
- **«Группировка»** (grouping): how the Архив lays its titles out. There are seven.
- **«Группа»** (group): the titles of one month, score, genre and so on, under one heading that folds.
- **The day** of a title in the archive: the day its status was set, on the owner's clock (`titles.status_changed_at`). The owner accepts that a film seen years ago and marked today stands in this month.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/web/archive.py` | the routes only: the page, the results, the fold (16), the score (17) | 16, 17 |
| `app/web/archive_filters.py` (new, pure) | `Filters` of the Архив, its address, the rows of links with counts, the chips (3) | 16 |
| `app/web/archive_groups.py` (new, pure) | the seven groupings: the groups of a list of titles, their keys, names and order (4) | 16 |
| `app/web/filters.py`, `list_filters.py` | what the Список and the Архив share moves to `filters.py`: `Addresses`, `Chip`, the hiding of zero links; what nobody uses any more goes (`kind_links`, `linker`, `empty_phrase`, `archive_has_titles`) | 16 |
| `app/web/title_rows.py` | `Row` gets the genres line and the day (5); the score button (17) | 16, 17 |
| `templates/archive.html`, `archive_results.html` | the new page | 16, 17 |
| `templates/title_list_parts.html` | renamed `search_card.html`: the panel takes its rows of filters from the page, so both pages use the same macros | 16 |
| `templates/macros.html` | `row_tail`, `title_main` and `search_box` go when the search shows no other use | 16 |
| `static/style.css` | section 8; the old rules of the Архив go | 16, 17 |
| `app/tracker/results.py`, `listing.py` | `TitleSummary.genres`, `.since` (16), `.seasons_score` (17) | 16, 17 |
| `app/tracker/genres.py` | `names_of`: the merged genres of one title in its own order (5) | 16 |
| `app/tracker/core.py` | `genres` goes, and with it the `genre` argument of `list_titles`: the page counts genres from the rows | 16 |
| `app/tracker/scores.py`, `statuses.py`, `app/web/card.py` | the scale 5–10 (7) | 17 |

No migration, no new package. The NAS needs nothing beyond a rebuild, so `docs/nas-changes.md` gets no entry. The bot's messages and the exports do not change.

## 2. The page

Under the page heading «Архив», which the PC shows too (as the Список does), top to bottom:
1. the notice of a press (the frame's);
2. **the search card**, that of the Список: the field «Название», «Найти», the filter icon with its badge, the line of the chosen, the panel (3);
3. **the groupings**: a strip of chips (4.1);
4. **the groups** (4), or an empty card (6).

There is no «⋯» and no «Показано N тайтлов».

## 3. Filters

### 3.1 The address

| Parameter | Values | Default |
|---|---|---|
| `group` | `score`, `genre`, `kind`, `status`, `year`, `name` | by date |
| `kind` | `movie`, `series`, `anime`, `game` | any |
| `genre` | a merged genre, read through the table (`genres.chosen_key`) | any |
| `status` | `watched`, `completed`, `dropped` | any |
| `q` | the search | none |
| `open` | the keys of the unfolded groups, repeated; `-`: none is unfolded (4.3) | by the rule of 4.3 |

A value nobody knows counts as none. `order` of old bookmarks is ignored. The menu leads to `/archive`, so **the Архив always opens by date**.

### 3.2 The panel

- Three rows: **«Тип»**, **«Жанр»**, **«Статус»**. There is no «Сортировка»: the groupings took its place.
- Everything else is spec 4, 2.3–2.5 and 3.3–3.5: the badge and the chips (in the order Тип, Жанр, Статус; the grouping is not a filter and counts in neither), the counts with the other rows as chosen, a zero link hidden unless it is chosen or «Все», a second press resets, the panel always open on the PC, the out-of-band pieces.
- The genres stand in alphabetical order. A title counts under each of its genres.

### 3.3 One asking of the core

`list_titles(statuses=ARCHIVE_STATUSES, order=…, query=q)` once per page. The rows, the counts, the genres and the groups all come from it. The order by grouping: `ARCHIVED` for the date, `NAME` for the alphabet, `SCORE` for the other five.

## 4. The groups

### 4.1 The strip

- The chips of the frame, in this order: **«По дате» · «По оценке» · «По жанру» · «По типу» · «По статусу» · «По году» · «По алфавиту»**. The chosen one is filled, `aria-current="true"`.
- On the phone one line that scrolls sideways, with a fade at the right edge; on the PC it wraps.
- A chip is a link: `hx-get` of `/archive/results` with the grouping changed and the filters and the search kept; the address is pushed. `open` is dropped.
- **The strip does not jump back after a press.** It stands outside `#results`, and an answer replaces its seven links out of band one by one (`id="group-<value>"`), never their container, which keeps its scroll. Ticket 16 checks this in the browser.
- When the page itself loads with a grouping beyond the third (back from a card), the server puts the chosen chip first, so it is seen.

### 4.2 The seven groupings

| Grouping | Groups, in order | Heading | Titles inside |
|---|---|---|---|
| By date | months of the day, the latest first | «Декабрь 2026» | the latest day first |
| By score | points from 10 down, then without a score | «Оценка 9» (9−, 9 and 9+ together), «Без оценки» | the exact score, the highest first |
| By genre | merged genres in alphabetical order, then titles with none | «Фантастика», «Без жанра» | by score |
| By kind | the order of the kinds | «Фильмы», «Сериалы», «Аниме», «Игры» | by score |
| By status | Посмотрел, Прошёл, Бросил | the filter word | by score |
| By year of release | years, the latest first; before 2020 decades; then no year | «2026», «2010-е», «Год неизвестен» | by score |
| By alphabet | digits, Latin, Cyrillic, then names without a letter or a digit | «0–9», «S», «А», «#» | by name |

- «By score» inside a group is the order `ListOrder.SCORE`: the exact score (the exact average of a series), then the later day; titles without a score last.
- The point of a score is the one its label shows: «9−» and «ср. 9−» stand in «Оценка 9».
- **By genre a title stands in every one of its genres.** With a genre chosen in the filter only the group of that genre is shown.
- «Ё» counts as «Е», the case does not matter, and signs before the first letter are passed over («…И правосудие» is in «И»).
- A group without titles is not shown.

### 4.3 The fold

- A group is **a card**: its heading (the name, the number of titles, the arrow) and, unfolded, its rows. The fold is the hidden check box of the Лента: the box, the label, the body.
- **Which groups are unfolded:** those of `open`; without `open` the first one; with a search every one, so that what was found is seen at once. Keys that are no group now are dropped; if none is left, the rule without `open` holds. `open=-` folds all.
- A change of a box is sent to **`POST /archive/fold`** (route `archive_fold`) with the filters in its address and every ticked box (`hx-include="#results .fold"`). It stores nothing and answers `200` with no body and `HX-Replace-Url`: the address with the unfolded groups, without `open` when they are those of the rule. A `204` would not do (spec 6, 3.3).
- So «‹ Архив» of a card opened from a row returns to the same grouping with the same groups unfolded, through the `Referer`. `card._back_link` needs no change.
- A press on a grouping or a filter and every letter of the search drop `open`.
- Without HTMX the fold works (CSS) and is not remembered.

The keys: `2026-12`; `9`, `none`; the key of the genre, `none`; the values of the kind and of the status; `2026`, `2010s`, `none`; the letter, `0-9`, `none`.

## 5. A row

Left to right:
1. **the poster** 36×54 with the kind's icon in the frame under it;
2. **the name**, weight 600, with «дополнение» as the small tag of the Список;
3. under it one line, 14 px `--muted`: **«2024 · фантастика, приключения»**. At most three genres: the merged ones (`genres.names_of`) in the title's own order, with a small first letter unless the second is a capital too («MOBA»). No year or no genres: the other part alone; neither: no line. A long line wraps;
4. **at the right the score and under it the day**, 12 px `--muted`: «30 окт 2026» (`format_short_date`); grouped by date «30 окт», since the heading says the year.

**The status is written only for a dropped title**: «Бросил · 2023 · ролевая, приключения», the word in `--text` weight 600.

- The poster and the text are the link to the card; the right side stands outside it.
- Ticket 16 shows the score as the Список does («9», «ср. 9−», bold), nothing without one. Ticket 17 makes it a button (7.2).
- The Steam discount is not shown: what lies here is played or dropped.

The core gives `TitleSummary.genres` (a tuple, `names_of`) and `TitleSummary.since` (the day on the owner's clock, read in the listing where the zone is already at hand: rule 2).

## 6. Empty states

One card in the place of the groups; the strip of groupings is hidden then.

| When | Text |
|---|---|
| Nothing in the archive | «В архиве пока ничего нет. Сюда попадает просмотренное, пройденное и брошенное.» |
| The search finds nothing | «Ничего не нашлось по запросу «…». Сбросить поиск» |
| The filters leave nothing | «Под этот фильтр ничего не подходит. Сбросить фильтры» (keeps the search and the grouping) |

## 7. The score (ticket 17)

### 7.1 The scale 5–10, everywhere

**The owner's wish: scores from 5 to 10 with «+» and «−», in the whole app.**

- The scale offered: **10, 10−, 9+, 9, 9−, 8+, … 6−, 5+, 5**: 16 steps. «10+» and «5−» do not exist, as «10+» and «1−» did not before.
- It holds for every list of scores: a film, a game, a series or an anime, a season on the card, a row of the Архив.
- The storage does not change: thirds of a point, 5 is 15, 10 is 30.
- **A score below 5 given earlier stays as it is**: it is shown, counted in the averages, ordered, grouped («Оценка 4») and exported. It cannot be given anew. Its list has that score as the last choice, selected, so opening the list changes nothing.
- In `scores`: `LOWEST` (3) and `check` stay for what is stored; new `LOWEST_GIVEN` (15), `SCALE` from 30 to 15 and `check_given`. `set_title_score`, `set_season_score` and `card._score_of` use `check_given`; a value below is refused as one off the scale is today («Такой оценки нет»).

### 7.2 The score in the row

- At the right of every row stands a button: **«Оценить»** (`--tint` fill, `--accent` text) without a score, else **the score** («9+», «ср. 9−») on `--field` with a thin line.
- A press opens the system list of choices. It is a `<select>` laid transparent over the button, at least 44 px high and 16 px type (or the iPhone zooms in): a select of its own would be as wide as its longest choice. The keyboard's focus shows on the button (`:has(:focus-visible)`). Its accessible name is «Оценка: «<name>»».
- The choices are the scale of 7.1 after a first one that takes the owner's score off:

| The title has | The first choice |
|---|---|
| no score | «Оценить», selected |
| an average of its seasons only | «ср. 9−», selected |
| its own score, and an average too | «По сезонам: 9−» |
| its own score, no average | «Без оценки» |

The average comes as `TitleSummary.seasons_score` (the nearest step; None: none).

- A choice is sent at once: **`POST /archive/score/{title_id}`** (route `archive_score`, field `score`, the filters in the address, the ticked boxes included). It calls `set_title_score`.
- **The row goes to its group at once** (the owner's choice): the answer is the whole `#results` with the out-of-band pieces, the groups unfolded as they were. The group the title went to keeps its fold; a group left empty goes away. With a search every group comes unfolded. The address does not change, except that keys now gone leave `open`.
- The notice says what happened, since the row may have gone out of sight: **«Оценка 9+: «Дюна»»**; the score taken off: «Оценка снята: «Дюна»»; the average back: «Средняя по сезонам: «Пацаны»».

| Failure | What the page says |
|---|---|
| the title is gone | fresh results, «Этого тайтла уже нет в списке» |
| the title cannot be scored any more (brought back elsewhere) | fresh results, «Оценку ставят только просмотренному» |
| not a step of the scale | fresh results, «Такой оценки нет» |

- Without HTMX: a 303 to the page with the notice.

## 8. The style

- The strip: 44 px touch targets, 8 px gaps, 10 px above the groups.
- A group: the frame's card, 0 14 px padding, 8 px between groups; the heading 52 px high, the name 17 px weight 600, the number 14 px `--muted`, the arrow at the right; a 1 px `--line` under the heading and between rows.
- A row: at least 70 px high; the right side never shrinks, aligned right, 4 px between the score and the day.
- The score button: 14–15 px weight 600–700, 10 px corners, 4 10 px padding.
- Dark: the frame's tokens. No style in the markup (rule 12).

## 9. Edge cases

| Case | Behaviour |
|---|---|
| One group only | It is the first: unfolded |
| A title brought back and finished again | Stands by its new day |
| A day near midnight | The owner's zone decides the month and the day |
| A composite genre («НФ и Фэнтези») | In both its groups; in the row as two words |
| A title with five genres | Three in the row, all five in the groups |
| A genre in the address the archive no longer has | No filter, as today |
| An old bookmark `?order=name` | By date |
| A series whose average is below 5 from old scores | Shown and grouped as it is; not a choice of its own |
| The same choice again | No request (the list sends only a change) |
| A score set in two tabs | The last one stands; each tab shows fresh results after its own press |
| The last title of «Без оценки» scored | The group goes; if nothing else was unfolded, the first group is |
| The same title in four genres, scored in one | Every copy shows the new score: all results are fresh |
| A hundred and more titles | All groups are in the page; posters load when shown (`loading="lazy"`, as now) |

## 10. Tests

All offline.

- **Ticket 16.**
  - `archive_groups` (pure): each grouping of 4.2 with its headings, keys and order; points at 9−, 9, 9+, 10−; months around midnight and New Year in the owner's zone; 2020 and 2019; «Ё», digits, Latin, a name without letters; a title in several genres; each «none» group last.
  - `archive_filters` (pure): parsing, addresses, counts, zero links, chips, the badge without the grouping; `genre` through the table; `order` ignored.
  - The page: by date with the first group unfolded; each `group`; `open` with keys, garbage, `-`; a search unfolds all; a genre filter with the genre grouping shows one group.
  - `archive_fold`: the address for one, several, none and the default groups.
  - `/archive/results`: the out-of-band pieces, the seven chips apart from their container, the pushed address; without HTMX a 303.
  - The row: three genres, «MOBA», no year, no genres, «Бросил» alone named, «дополнение», the day with and without the year; the link does not hold the right side.
  - The three empty cards without the strip.
  - `TitleSummary.genres` and `.since`; `genres.names_of`. The number of reads does not grow with the titles.
  - The card's «‹ Архив» keeps `group` and `open`.
  - The Список is the same after the move of the shared pieces (its tests pass unchanged, but for imports).
- **Ticket 17.**
  - `scores`: the 16 steps in order; `check` takes 3–30, `check_given` 15–30; labels of old scores.
  - The card: the new choices of a film, a game, a series, a season; an old «4» last and selected; a value below 5 refused with nothing stored.
  - Averages, orders and exports with old scores are unchanged.
  - The row: the four first choices of 7.2; own, average, none; `archive_score` with each notice and each failure, with and without HTMX; the folds kept; a group left empty gone.
- **Not automated**: the look at 375 and 1280 px in both themes, the scroll of the strip, the system list on the phone. The session walks the page in the browser pane on a copy of the test base; the owner on the test bot.

## 11. Docs

- `CONTEXT.md`: «Архив» (the groupings, the fold, the filters, the day: ticket 16); «Жанр» (the row of the Архив shows merged genres: 16); «Оценка» (the scale 5–10, old lower scores, the score in the row: 17); «Список» where it names what both pages share.
- The docstrings of the changed modules, then `tools\code_map.py`; «Not Python» of the code map; `docs/tests-map.md`.
- `docs/coding-standards.md`, rule 10: `archive_filters` and `archive_groups` count and group the core's rows, as `list_filters` does (16).
- `KNOWN_ISSUES.md`: nothing new. KI-103 (Enter on the filter icon) holds for the Архив too: its row gets the page (16).

## 12. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 16 | The Архив in the new look: the search card of the Список, seven groupings, groups that fold and are kept in the address, the new row | complex | — | 1 (16), 2–6, 8, 9, 10 (16), 11 (16) |
| 17 | The scale 5–10 in the whole app and the score in a row of the Архив | medium | 16 | 1 (17), 5, 7, 8, 9, 10 (17), 11 (17) |

The description estimated one ticket. Two are needed: the new scale and the score in the row are the owner's new wishes and touch the card too.

## 13. Decisions taken with the owner

1. **What the Архив is for**: to advise a friend, and to see what was watched lately.
2. **Groups, and many ways to group**: the owner asked for more than score and date; seven were drawn and taken.
3. **Б**: the ways are always seen as a strip, the groups fold; the first one is unfolded.
4. **The Архив always opens by date.**
5. **С2**: the day at the right under the score; genres after the year; the status only for a dropped title.
6. **The score is set and changed in the row**; the row goes to its group at once (the session proposed that it stays).
7. **The scale is 5–10 with «+» and «−» in the whole app.**
8. **The day is the day of the press**; no editing of it.

Proposed by the session, for the owner's «ОК» with this spec: no «5−» (7.1); scores below 5 given earlier stay as they are (7.1).
