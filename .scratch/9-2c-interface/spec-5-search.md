# Spec 9.2c · 5: the Поиск — the kind under the field, rows that say what they are, «Убрать», a look before adding

Status: accepted

This is group 5 of `description.md` (accepted 2026-12-04), and this file does not repeat it. Three specs supply the rest:
- the frame, `spec-1-frame.md`: its tokens, buttons, fields, notice, icons and page heading are used here unchanged;
- the card, `spec-3-card.md`: the cover, the blocks, the back bar and the status words;
- the Список, `spec-4-list.md`: the rows and the empty cards.

Terms come from `CONTEXT.md`. The ADRs it leans on:
- 0002: the web is the main interface;
- 0004: HTMX and CSS, no frontend of its own;
- 0020: the only script of our own copies the error details, and this spec adds none.

No ADR is contradicted and none is new. The page of the look (section 4) is a plain page with links. «Добавить» and «Убрать» are HTMX forms that also work without HTMX.

**Mockups.** The reference is `mockups/search-chosen.html` («итог выбора»). It shows:
- the phone with films just after an add, games, series, the empty field, nothing found, a source that failed, and the search from «Входящие»;
- the page of the look for a film, a series and a game, and when the source failed;
- the dark theme and the PC.

The variant sheet is kept for the record: `mockups/search-variants.html`. Its kind choices are Т1 «Чипы над полем», Т2 «Чипы под полем», Т3 «Искать везде сразу» and Т4 «Сегменты». Its looks are П1 «Отдельная страница», П2 «Шторка снизу» and П3 «Раскрыть строку».

The menu in the mockups is drawn simplified; **the menu does not change**. Texts in the reference are final unless this file says otherwise. Titles, dates and descriptions are samples. One text differs on purpose: a source that failed keeps today's sentence «Не удалось связаться с TMDb. Попробуйте чуть позже» (`pages.report_source_failure`), not the mockup's «TMDb не ответил…».

**Words.**
- **«Просмотр»** (the look) is the page of a suggestion that is not in the list yet: what the source knows about it, before adding. It is a new word of the owner's wish: «посмотреть описание и картинку до того, как добавлять».
- **«Убрать»** at a row is the undo of an add made a moment ago (5). It is not the «Убрать» of «Входящие», which removes an item.
- **«Добавить» and «Убрать» of a row are round buttons with a drawing**: «+» and «×» (the owner's choice, to give the name and its lines more room). Their words stay as their accessible names and their `title`. «Добавить в список» of the look (4.3) and «Это оно» stay words.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/web/search.py` | the page, the suggestions, «Добавить» answering in place (no move to the card), «Убрать» (5), the memory of the adds (5.2) | 11 |
| `app/web/search_preview.py` (new) | the route of the look (4) | 12 |
| `templates/search.html` | the search card: the line of «Входящие», the field with «Найти», the segments, the kind's note, «Ищу…» (2) | 11 |
| `templates/suggestions.html` | the rows card or the hint card (3), the notice out of band | 11 |
| `templates/search_preview.html` (new) | the back bar, the head card with the cover, the description, «Выход» or «Платформы», «Добавить в список» (4) | 12 |
| `templates/icons.html` | the drawing `plus` (the `cross` of the card is used for «×») | 11 |
| `templates/macros.html` | `title_main` is no longer used by the search; a row of a suggestion is its own macro `suggestion_row` with its side `suggestion_side` (3) | 11 |
| `static/style.css` | the segments, the rows of suggestions, the hint card, the page of the look (6); the old `.search`, `.suggestions`, `.kind-option` rules go | 11, 12 |
| `app/tracker/titles.py` | `look_up` also gives each known suggestion its status and each suggestion the words of a release ahead (3.3) | 11 |
| `app/tracker/sources/tmdb_movies.py` (`Suggestion`) | `status: TitleStatus \| None = None`, `ahead: str = ""` | 11 |
| `app/tracker/results.py` | `AddResult.name` (5.1); `TitlePreview` and `PreviewPart` (4.2) | 11, 12 |
| `app/tracker/moment_words.py` | the words «выйдет …» (3.3) | 11 |
| `app/tracker/previews.py` (new) | what a look holds, from the snapshot of the kind's poller (4.2) | 12 |
| `app/tracker/pollers/base.py`, `movie.py`, `seasonal.py`, `game.py` | `Poller.preview_part(snapshot, today)` (4.2) | 12 |
| `app/tracker/core.py` | `preview(kind, external_id)`; four lines are freed first (4.2) | 12 |
| `app/web/card_blocks.py` | `source_link` takes a `SourceRef`, so the card and the look build the link in one place (4.3) | 12 |

There is no migration and no new package. The NAS needs nothing beyond a rebuild, so `docs/nas-changes.md` gets no entry.

Several things stay as they are:
- the bot, its search of an inbox item and its list of variants;
- the tab «Входящие» (group 6);
- the card;
- the route `/titles` (`add_title`) keeps its name and its fields.

## 2. The page

### 2.1 Order

Under the page heading «Поиск» (frame 4.3: seen on the phone, hidden on the PC) the page shows:
1. **the search card**;
2. under it **one** of these: the rows card (3), the hint card (2.5), or nothing while the field is empty and a request is on.

The notice of a press (frame 3.5) floats over the page, as everywhere.

### 2.2 The search card

From top to bottom:
1. **The line of «Входящие»**, only when the search was opened for an item (`inbox=`). It is a pale box: the accent at 10 % on the card, 12 px corners, 10 12 px padding, 14 px text. It holds the `inbox` drawing at the left and the text **«Из «Входящих»: добавленный тайтл уберёт эту запись. Тайтл уже в списке — «Это оно» уберёт её.»** (today's first sentence and a second one for the new button of 3.2).
2. **The field line**: the frame's search field with the magnifier (`search_field`), the placeholder «Название», and **«Найти»** (the main button, as on the Список) at its right. The visible label «Название — по-русски или по-английски» goes. The field keeps it as its accessible name (`aria-label`).
3. **The segments** «Фильмы · Сериалы · Аниме · Игры» under the field, 10 px below it (2.3).
4. **The kind's note** under the segments, 8 px below, in 13 px `--muted`: today's `search_note` («Аниме лучше искать в «Аниме»: …» while «Сериалы» is chosen, «Игры лучше искать по-английски: …» while «Игры» is). An empty note takes no place, as today.
5. **«Ищу…»** in 14 px `--muted` under the card's content, seen only while a request is on (as today).

### 2.3 The segments

- **One bar of four equal parts** (the owner's «сегменты, но под поиском»). The bar has the `--field` fill, a 1 px `--line` ring, 12 px corners, 3 px padding and is 46 px high. A part is 40 px high, 9 px corners, 15 px weight 500 `--muted`. The chosen part has the `--card` fill, `--text` weight 600 and the light shadow `0 1px 3px rgb(0 0 0 / .15)`. In the dark theme the chosen part has a 1 px `--line` ring instead of the shadow.
- The markup stays today's fieldset of four radio buttons with the legend «Что ищем», which is now visually hidden. A label is the part, and its radio button stays focusable and read aloud. `:has(input:checked)` draws the chosen part, and `:has(input:focus-visible)` draws the focus outline. The touch target is the whole part, 40 px high inside a 46 px bar (the bar's padding makes the 44 px row).
- A press on a part asks the suggestions at once, as a change of the kind does today. The kind of the last search is remembered in the session (`KIND_KEY`), as today.
- The parts never wrap. The longest word, «Сериалы», fits a quarter of a 326 px card.

### 2.4 Text of the field and the request

These stay as today:
- `MIN_QUERY` 2, `MAX_QUERY` 100, `MAX_SUGGESTIONS` 10;
- the delay of 500 ms after the last letter;
- `hx-sync` replacing a stale request;
- Enter or «Найти» without HTMX sending the form to the page, which comes with the suggestions.

### 2.5 The hint card

A card of its own in place of the rows card (16 14 px padding, 15 px `--muted`). It shows one of these:

| When | Text |
|---|---|
| The field is empty | **«Наберите название по-русски или по-английски — подсказки появятся сами.»** (new; it replaces the visible label) |
| One letter | «Наберите хотя бы две буквы» (today's) |
| Nothing found | «Ничего не нашлось по запросу «…». Попробуйте другое название или другой тип» (today's) |
| Games not connected | today's `NOT_CONNECTED`, as a plain muted line |
| The source failed, an unknown kind | the frame's `error_line` (red, with its drawing) and today's sentence |

## 3. The rows

### 3.1 The rows card

One card of rows, laid out as on the Список (spec 4, 2.6): 2 14 px padding, a 1 px `--line` between rows, each row at least 56 px high. A row has two parts:
- **The main part**, a link: the poster 36×54 (6 px corners, the kind's icon in its frame under the picture), then the text column.
- **The side** at the right (3.2): a form or a mark. It is never inside the link.

The text column, one line under another, shows only what there is:
1. **the name**, 16 px weight 600 (no kind's icon before it, as on the Список);
2. **the line** in 14 px `--muted`: the original name when it differs from the name, then « · », then the year or the words of a release ahead (3.3), for example «Dune: Part Two · 2024», «Dune: Part Three · выйдет 18 дек 2026», «2025». With neither, the original name alone. With nothing at all, no line;
3. **the platforms** of a game in 13 px `--muted`: today's `details`, «ПК, PS5, Xbox Series»;
4. **«✓ В списке · <status>»** in 14 px `--accent` weight 600, only for a title in the list. The status is `status_word(kind, status)` of the card («Хочу посмотреть», «Играю», «Посмотрел»).

Long names wrap (`overflow-wrap: anywhere`). The side never shrinks.

### 3.2 Where a row leads, and its side

| The suggestion | The main part leads to | The side |
|---|---|---|
| Not in the list | **its look** (4), the address of 4.1 | **«+»** («Добавить»): a round button 40×40, the `--tint` fill and the `plus` drawing in `--accent`, a form (5.1) |
| Added by this browser from the Поиск less than an hour ago (5.2) | its card | **«×»** («Убрать»): a round button 40×40, transparent, a 1.5 px `--red-text` ring inside and the `cross` drawing in `--red-text` (the frame's delete look), a form (5.3) |
| In the list, otherwise | its card | **«›»**: a muted chevron, part of the link. With `inbox=` of an item that is there: **«Это оно»**, the frame's secondary button, a form to today's `inbox_remove` (its accessible name «Это оно — убрать запись»), in place of the chevron |

- «Это оно» replaces today's «Это оно — убрать запись». That text no longer fits beside a row on a phone, and the line of «Входящие» (2.2) explains it. What the form does stays as today.
- «В списке» (today's link button) goes: the row is the link to the card.
- The card opened from a row says «‹ Поиск» and leads back to the same search (the `Referer`, spec 3).

### 3.3 The data of a row (the core, ticket 11)

`Titles.look_up` serves the web's search and the inbox's alike. It now fills in three things:
- `title_id`, as today;
- **`status`**: the status of the title in the list. It comes from the same read that finds the titles, with one more query of `titles.status` for the ids found (still one session, a number of reads that does not grow with the suggestions).
- **`ahead`**: the words of a release that is still to come by the owner's today. `released` (the date the search answer gives, as precise as the source) is later than today. The zone is read once in that session, rule 2. The words come from `moment_words.release_ahead(released, today)`:

| `released` | `ahead` |
|---|---|
| an exact day after today, this year | «выйдет 18 дек» |
| an exact day of another year | «выйдет 12 мар 2027» |
| a month after this one | «выйдет в янв 2027» |
| a quarter after this one | «выйдет в 1 кв. 2027» |
| a year after this one | «выйдет в 2028» |
| today or before, this month or quarter or year, or no date | «» (the row shows `year`) |

The words after «выйдет» are those of the Список's pill (spec 4, 4.5): `format_short_day`, `format_short_date`, `format_short_month` and `format_short_quarter`. The bot and the inbox ignore the two new fields.

## 4. The look («Просмотр», ticket 12)

### 4.1 The address

`GET /search/preview?kind=<kind>&id=<external id>&q=<query>&inbox=<item>` (route name `search_preview`). `q` and `inbox` only go back with the back bar and the add. An unknown kind, or an id that is no id of any source (`BadExternalId`, the check of `add_title`), gets the message page (frame 6.2) with today's sentences `pages.NO_SUCH_KIND` or `pages.NO_SUCH_NUMBER` and the button «Назад к поиску» (secondary).

- **A title already in the list** (found by its id with the poller's `known_ids`, before any source is asked) is not looked at: the route answers a 303 to its card. A row added a moment ago, or a stale page, leads there. The browser keeps the search as the `Referer`, so the card says «‹ Поиск».
- Otherwise the page asks `tracker.preview(kind, id)`, which asks the source once.

### 4.2 The core

- **`Tracker.preview(kind, external_id) -> TitlePreview | None`**: the facade passes the call to `previews.preview` (a new module, rule 3).
  - It takes the snapshot the add takes, `Poller.snapshot_to_add`, so a game shows the Russian description of Steam as its card will.
  - It returns `None` when the source has nothing at this id.
  - It raises `KeyError` for a kind without a source, `BadExternalId`, `SourceNotConfigured` and `SourceFailed`, as `add_title` does.
  - It stores nothing and records no event.
- **`core.py` stands at 469 of its 470 lines.** Before the new method, ticket 12 frees at least four lines of the facade without moving a rule into it or raising the limit, for example by joining imports or shortening its docstring. If that cannot free four lines, the ticket moves a group of pass-through methods out first, as review 9.1b asked, and says so in its report.
- **`TitlePreview`** (`results.py`) holds:
  - `kind`, `name`, `original_name`, `year`, `genres`, `poster_path` and `overview`, all from the snapshot;
  - `source: SourceRef`: the poller's source key and the external id, with `url` for a game (`GameState.igdb_url`), as the card has it (`cards.SourceRef`);
  - `part: PreviewPart`.
- **`PreviewPart(heading, lines, platforms)`** is what depends on the kind. It comes from **`Poller.preview_part(snapshot, today) -> PreviewPart`**. The base gives `PreviewPart("", (), ())`; no `TitleKind` comparison stands outside the pollers (rule 6). The parts by kind:

| Kind | `heading` | `lines` | `platforms` |
|---|---|---|---|
| Film | «Выход» | «В кино — 16 сентября 2021», «Дома — 22 октября 2021»; a date not known: the line is left out; neither: «Даты выхода пока нет» | — |
| Series | «Выход» | «Сезонов: 2 · продолжается» (TMDb `status`: Returning Series «продолжается», Ended «закончен», Canceled «закрыт», In Production and Planned «готовится», other or none: the count alone); then the last season «Сезон 2 — с 17 ноября 2026», or «— с 2027» when only the year is known, or nothing without a date | — |
| Anime | «Выход» | «Сезонов: 3 · фильмов: 1» (a count of 0 is left out); then the next episode of the schedule «Серия 5 — 12 декабря», or the start of the last season as for a series | — |
| Game | «Платформы» | — | one `(label, detail)` per platform of the tracker, in the card's order and with the card's words (spec 3, 2.6: «ПК», «4 сентября 2025»; no date: «дата неизвестна»), built by the same pure function the card's rows use (rule 5) |

The day words are the card's («16 сентября 2021»: `format_date` of `moment_words`). `today` is the owner's, read once by `previews.preview`.

### 4.3 The page

Like a card (spec 3), with nothing that needs the list:
1. **The back bar** «‹ Поиск» (the card's `back-bar`, sticky), leading to `/search?kind=…&q=…&inbox=…`. The address keeps what the look got, so the same suggestions come back (the source is asked again). There is no «⋯».
2. **The head card** with the blurred cover of the poster (spec 3, 2.3), the large poster, the name (20 px bold), the line «<original> · <year>» as in a row, and the genres (14 px `--muted`, joined by «, »). There is no status pill and no score.
3. **The description card**: the overview, folded with «Ещё» when long (the card's fold, spec 3, 2.5). Under it is **the link to the source**: `card_blocks.source_link`, which now takes the `SourceRef`, with the `external` drawing: «Открыть в TMDb / Shikimori / IGDB». With no overview there is only the link. With neither, there is no card.
4. **The card of the part**, when `heading` is not empty: the heading with its colour mark (the card's colours of «Выход» and «Платформы»). Under it the lines in 15 px `--muted`, or the platform rows (the name in weight 600 at the left, the detail in 14 px `--muted` at the right, a 1 px `--line` between rows, 44 px each).
5. **The actions card**: **«Добавить в список»** (the main button, as wide as the card). It is a plain form to `/titles` with `kind`, `external_id`, `q`, `inbox` and `from=preview` (5.1).

The page has no page heading (it is not a page of the menu, frame 4.3). The menu marks «Поиск» as open.

### 4.4 When the look fails

| Case | The page |
|---|---|
| The source has nothing (`None`) | The back bar and an error card: `pages.not_found(kind)` («TMDb больше не знает этот тайтл. Поищите заново») and «Назад к поиску» |
| The source failed | The back bar and an error card: `report_source_failure(kind, exc, "preview")` and «Назад к поиску» |
| Games not connected | The back bar and a hint card: `NOT_CONNECTED` |

An error card is the hint card of 2.5 with the frame's `error_line`. «Назад к поиску» is the frame's secondary button, as wide as the card, leading where the back bar leads.

## 5. Adding and «Убрать»

### 5.1 «Добавить» (ticket 11)

- **The owner stays on the Поиск** (their choice «Остаться в поиске»). The add itself (`tracker.add_title`), the deletion of the item of «Входящие» and the failures and their sentences stay as today.
- `AddResult` gets **`name`**: the title's name when `created`, and «» otherwise.
- **The notice**, by what happened:
  - **«Добавлено в список: «<name>»»** when it is created;
  - for a title with seasons that can be marked: **«Добавлено в список: «<name>». Сезоны, которые уже посмотрели, отметьте в карточке»**, replacing «Отметьте сезоны, которые уже посмотрели», which belonged to the card;
  - today's **«Этот тайтл уже в списке»** when it is not created.
- **With HTMX** (the row's form) the answer, as one fragment, carries:
  - **the side** of the row in its new state, in place of the form (`hx-target="this"`, as today): «Убрать» when created, «›» or «Это оно» otherwise;
  - out of band, **the line «✓ В списке · <status>»** of that row: each row holds an empty place for it, `id="in-<kind>-<external id>"`, and the status is «Хочу …» of the kind when created, else the title's own (one `title_card` read);
  - out of band, **the notice** (the frame's macro, into a place `#search-notice` before the search card);
  - when an item of «Входящие» was deleted, out of band **the menu** (its badge, as other presses send it) and an empty line of «Входящие».

  The main part of the row keeps leading to the look. The look of a title in the list leads to its card (4.1), so no second piece is needed.
- **Without HTMX**, and from the look (`from=preview`), the answer is a 303 to `/search?kind=…&q=…&inbox=…` with the notice in the session (`pages.notify`). The page comes with the suggestions, and the added row shows «Убрать» by 5.2. An item of «Входящие» that is gone no longer shows its line (`_from_inbox`, as today).
- A failure of the add from the look (the source failed, gone) comes back to the look as today's `_refused` does for its page: the notice in the session and a 303 to the address it came from.

### 5.2 The memory of the adds

- The session (the signed session of the sign-in, `request.session`, like `KIND_KEY`) keeps **`search_added`**: a list of `[title id, the moment as Unix seconds]` of the titles that «Добавить» of the Поиск created in this browser (`created` only, never a title that was in the list already).
- A new entry goes first. At most 20 are kept. An entry older than **one hour** is dropped whenever the list is read or written.
- A row of a title in that list shows «Убрать». Another browser, a title added by the bot or the card, or an hour later, shows the usual «›».

### 5.3 «Убрать» (ticket 11)

- **`POST /search/remove`** (route name `search_remove`) takes `title_id`, `kind`, `external_id`, `q` and `inbox`.
- **There is no question** (the owner's wish: a title added by mistake goes in one press). The protection is 5.2: only a title created from this browser's Поиск within the hour. Anything else is refused with the red line **«Убрать можно только что добавленный тайтл — удалите его в карточке»** in place of the button (`refused.html`). Nothing is deleted.
- If the title is in `search_added`:
  - `tracker.delete_title(title_id)` (today's deletion with its seasons and events);
  - the entry leaves the list;
  - **the notice «Убрано из списка: «<name>»»** (the name from `DeleteResult`, as the card's deletion says it).
  - With HTMX the answer is the side of the row back to «Добавить», out of band the emptied line `in-<kind>-<id>`, and the notice. Without HTMX it is a 303 to the search page with the notice.
- **A title already gone** (deleted elsewhere): the entry leaves the list, the row goes back to «Добавить», and the notice reads «Тайтла уже нет в списке».
- **The item of «Входящие» does not come back**: an add from the item deleted it, and «Убрать» deletes only the title. This is the known price of a mistaken add from «Входящие». The owner sends the post again if needed.

## 6. The style

- **Search card**: the frame's card, 12 px padding; the field line with 8 px gaps; the segments 10 px under it; the note 8 px under them.
- **Rows card**: section 3.1. The side is aligned to the middle of the row, with 12 px between the text column and the side. «+» and «×» are 40×40 circles with a 20 px drawing of a 2.6 px stroke; each is a 44×44 touch target (2 px of padding around the circle). «Это оно» is a secondary button 40 px high, 0 14 px padding.
- **Hint and error cards**: 2.5.
- **The page of the look**: the card's head, blocks and actions (spec 3, 6), with the colour marks of «Выход» and «Платформы».
- **Dark**: the frame's tokens, and the chosen segment with a ring (2.3).
- **The PC**: the same column of 760 px. The segments keep a quarter each (no wider than 120 px a part, the bar at the left of the card). The rows and the look are as on the phone, the look's head as the card's on the PC.
- No style in the markup (rule 12). The old rules go: `.search`, `.kind-switch` and `.kind-option` of the switch, `.suggestions`, `.row-action` where only the search used it, `.inbox-note`. The ticket checks with a search that nothing else uses them.

## 7. Edge cases

| Case | Behaviour |
|---|---|
| The same title in two rows of the source (a film and its cut) | Each row stands for itself. «Добавить» on the second opens the same title (`created=False`): «Этот тайтл уже в списке», the side «›» |
| A press on «Добавить» twice quickly | `hx-disabled-elt` as today; a second request finds the title (`created=False`) |
| A new search while the notice is up | The notice stays until it goes (frame 3.5). The rows of the new search show «Убрать» by 5.2 |
| An anime added by another entry of its chain | `created=False` (the chain is one title, KI-2): «Этот тайтл уже в списке», «›» |
| The look of an anime | Shikimori is asked for the whole chain (several requests, as at adding). It takes a few seconds; the page has no «Загружаю…» (no script; the browser shows its own load) |
| «Добавить в список» on the look | The source is asked again by the add; the look's snapshot is not kept |
| The look of a title already in the list | 303 to its card (4.1) |
| «Убрать» after the owner changed the title in its card within the hour (seasons marked, status) | Deleted all the same, with what was marked: the hour is the limit the owner accepted |
| «Убрать» from another browser, or after the session ended | Refused (5.3); the card deletes |
| The search from «Входящие», an add, then «Убрать» | The title goes, the item stays deleted (5.3) |
| The search from «Входящие» of an item that is gone | No line of «Входящие», no «Это оно» (today's `_from_inbox`) |
| A future `released` this month («2026-12») | Not «ahead» (3.3): the row shows the year |
| A game with no platform the tracker knows | The look shows no card «Платформы» |
| A suggestion without a poster | The kind's icon in the poster frame, as today |
| A very long name with «×» | The name wraps; the button keeps its 40 px |
| A browser without `:has()` | The segments show no chosen part. The owner's phone (iOS 18) and PC (Chrome) have it; no fallback |

## 8. Tests

All offline, as today.

- **The page and the rows (ticket 11)**: `test_web_search` follows the new markup:
  - the search card: the field with its `aria-label`, «Найти», the four segments with the remembered kind checked, the note of «Сериалы» and «Игры», the line of «Входящие» only with an item that is there;
  - the hint card of each case of 2.5;
  - a row: the main link to the look (with `kind`, `id`, `q`, `inbox`) or to the card; the line «<original> · <year>» and «… · выйдет 18 дек 2026»; a name equal to its original (no original, no « · » at the start); the platforms of a game; «✓ В списке · Посмотрел»; the side of each case of 3.2, «Это оно» only with an item;
  - «Добавить» with HTMX: the side «Убрать», the out-of-band line and notice, the seasons notice of a series, «Этот тайтл уже в списке» with «›», the menu out of band after an item was deleted; without HTMX a 303 to the search with the notice; `from=preview` a 303 to the search;
  - `search_added`: the entry of a created title only, the 20 kept, the hour (a frozen clock), a row of another session shows «›»;
  - the buttons «+» and «×»: the drawings `plus` and `cross`, the accessible names and `title` «Добавить» and «Убрать»;
  - «Убрать»: deletes and answers «Добавить» with «Убрано из списка: «…»»; refuses a title not in the list (nothing deleted); a title gone; without HTMX a 303.
- **The core (ticket 11)**: `look_up` gives `status` and `ahead` with a number of reads that does not grow with 3 and 10 suggestions; `release_ahead` for each row of the table of 3.3 on a frozen today (31 December and 1 January included); `AddResult.name`.
- **The look (ticket 12)**:
  - `previews.preview` of each kind on fake sources: the fields, the part of each row of the table of 4.2 (a film with both dates, one, none; a series of each TMDb status; an anime with a schedule and without; a game with dated, undated and unknown platforms); `None`; the failures; nothing stored (the rows of the database are the same before and after);
  - the platform rows of the look and of the card come from one function (`tests/test_tracker_one_rule.py`);
  - the route: the page of each kind; a title in the list → 303 to its card; an unknown kind and a bad id; not found, failed, not connected; the back bar and the form keep `q` and `inbox`;
  - `card_blocks.source_link` with a `SourceRef` (the card's tests still pass);
  - `core.py` within 470 lines (`test_tracker_core_split`).
- **Not automated** (no browser in the suite): the look at 375 and 1280 px in both themes, the segments, the floating notice after an add, the fold of a long description. The ticket's session walks them in the browser pane, then the owner on the test bot.

## 9. Docs

- **`CONTEXT.md`**:
  - «Поиск»: the segments, the rows and their lines, «Добавить» staying on the page, «Убрать» within the hour of this browser, «Это оно»;
  - a new entry **«Просмотр»** (the look: `search_preview`, `TitlePreview`, `PreviewPart`), whose «_Avoid_» is «предпросмотр, карточка» (a card is a title in the list).
- **`docs/code-map.md`**:
  - the docstrings of `search.py`, the new `search_preview.py`, `previews.py`, `titles.py`, `results.py`, `moment_words.py`, the pollers changed and `card_blocks.py`, then `tools\code_map.py`;
  - in «Not Python»: `search.html` (the segments), `suggestions.html` (the rows card, the out-of-band places `in-…` and `#search-notice`), `search_preview.html`.
- **`docs/tests-map.md`**: the new test modules.
- **`KNOWN_ISSUES.md`**: nothing new. The item of «Входящие» that «Убрать» does not bring back is a decision (5.3, 11.6), not a fault.

## 10. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 11 | The Поиск in the new look: the segments under the field, the rows with «<original> · <year>» or «выйдет …», the platforms and «✓ В списке · статус», «+» at the right with no move to the card, «×» within the hour, «Это оно», the hint cards | complex | — | 1 (rows of 11), 2, 3, 5, 6 (without the look), 7 (the rows of 11), the «page and rows» and «core» lines of 8, 9 («Поиск», code map) |
| 12 | The look: `Tracker.preview` with the facade's lines freed, `Poller.preview_part`, the page with the cover, the description, «Выход» or «Платформы», «Открыть в …» and «Добавить в список» that returns to the Поиск | complex | 11 | 1 (rows of 12), 3.2 (the link to the look), 4, 5.1 (`from=preview`), 6 (the look), 7 (the rows of the look), the «look» line of 8, 9 («Просмотр», code map) |

- 11 alone gives the new Поиск. Until 12, the main part of a row not in the list is not a link (a plain block), and the rest works.
- The description estimated one ticket. Two are needed, because the look is new data from the core (the owner's wish «посмотреть описание и картинку до того, как добавлять»).

## 11. Decisions taken with the owner

1. **The kind as segments under the field** («сегменты, но под поиском») over chips above it (Т1), chips under it (Т2), and searching all kinds at once (Т3).
2. **«Добавить» as a round «+» at the right of a row**, not a wide button under it (first a word button, then «+» and «×» to give the name more room).
3. **After «Добавить» the owner stays on the Поиск**; the card does not open.
4. **The row shows** the original name, the year or «выйдет …», a game's platforms, and «✓ В списке · <status>».
5. **A press on a suggestion opens its look** (П1 «Отдельная страница») with the cover, the description, the dates and «Добавить в список». The owner's wish was to see what they add before adding, instead of adding, looking, and deleting.
6. **«Убрать», a round «×», in place of «✓ Добавлено»** after an add, to take a mistaken title back. It has no question, and it stays for an hour in this browser. The item of «Входящие» an add deleted does not come back. (Changed by `spec-6-inbox.md`, 6.3: from ticket 14 on it does.)
7. **«Добавить в список» on the look returns to the Поиск**, with the same suggestions and «Убрать» at the added row.
