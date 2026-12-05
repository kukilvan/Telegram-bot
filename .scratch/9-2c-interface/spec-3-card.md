# Spec 9.2c · 3: the card — a cover on top, a part per card, statuses in words of their own

Status: accepted

Group 3 of `description.md` (accepted 2026-12-05), which this file does not repeat; the frame is `spec-1-frame.md` (its tokens, buttons, fields, icons and popovers are used here as they are), the Лента is `spec-2-feed.md` (its colour marks of blocks and its pills). Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (HTMX and CSS, no frontend of its own), 0020 (the only script of our own copies the error details). No ADR is contradicted and none is new: the menu «⋯» and the question «Удалить» are HTML popovers (`popover`, `popovertarget`), as the error window of the frame already is; the folded description is a `<details>`; the swipe back is the system gesture of the iPhone.

**One change reaches beyond the web, by the owner's choice:** the new words of the statuses stand in the bot's card too (the first line «🎬 Фильм · Хочу посмотреть») and in the CSV and JSON exports (section 5). The description kept the bot out; the owner extended it for this one word, so that the bot and the web never say two names for one status. Nothing else of the bot changes.

**Mockups.** The reference is `mockups/card-chosen.html` («итог выбора»): a series and a game on the phone, the menu «⋯» and the question «Удалить», a watched film in the Архив, a film in «Хочу посмотреть», an anime, the game on the PC, both themes. The menu of the app there is drawn simplified; **it does not change**. Variant sheets, kept for the record: `mockups/card-top.html` (В1 «Постер слева», В2 «Обложка») and `mockups/card-statuses.html` (Н1 «Что я делаю», Н2 «Где тайтл», Н3 «Как сейчас»; the line under the status). Texts in the reference are final unless this file says otherwise; titles, dates and numbers are samples. Two differ on purpose, to keep today's texts of the core: a platform row's second line is today's date text («25 февраля 2022», no «вышла» and no pill, 2.6), and a Russian chip reads «Текст — официально» (the segment of today's line, 2.6), not «Текст: официально».

**The real answer** behind 3.3 (IGDB gives a game's page): `answers/igdb-game-url.json`.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/web/card.py` | the view of sections 2–4: the back bar and its word, the menu and its link, the folded description, the season rows in two lines, the status with its icon, colour and note | 06, 08 |
| `app/web/card_blocks.py` | the source link (3.3); the platform rows in two lines, the short hint; the check moments in the corners; the ZoG form folded | 06, 07 |
| `templates/card.html`, `templates/card_body.html` | the back bar, the cover, the blocks as cards, the actions card, the two popovers | 06, 07 |
| `templates/macros.html` | `follow_block` as a block card with rows (2.6) | 07 |
| `templates/icons.html` | the drawings `back`, `more`, `external`, `trash`, and the six of the statuses (4.2) | 06 |
| `static/style.css` | the old card rules go; the rules of section 6 | 06, 07 |
| `app/tracker/cards.py` | `season_parts` (2.4); the words of the statuses per kind and the filter words (4.1); `TitleCard` gets `status_since`, `source` and `release_note` | 06, 08 |
| `app/tracker/status_notes.py` (new, pure) | the note under the status (4.3) | 08 |
| `app/tracker/kinds.py` | the words of the statuses of each kind (4.1) | 08 |
| `app/tracker/listing.py` | the card takes `status_changed_at` and the external id of its own source | 06, 08 |
| pollers `movie.py`, `seasonal.py`, `game.py`, `game_rows.py` | each fills `release_note` of its `CardPart` (4.3) | 08 |
| `app/tracker/sources/igdb_games.py`, `app/tracker/games.py` | the details query asks `url`; `GameState.igdb_url` (3.3) | 07 |
| `app/tracker/russian.py`, `pollers/game_russian.py` | `RussianView.segments` (2.6); the hint of another status in the new words | 07, 08 |
| `app/web/title_list.py`, `archive.py`, `title_rows.py`, `app/tracker/exports.py`, `export_all.py`, `cards.format_card` | the new words (section 5) | 08 |
| `app/tracker/core.py` | **nothing** (469 of 470 lines): every new name is read from `cards`, `kinds` and the card's own fields | — |

No migration (the status values `want`, `in_progress`… stay; only their words change), no new package, nothing for the NAS beyond a rebuild (`docs/nas-changes.md` gets no entry).

## 2. The page

### 2.1 Order

Top to bottom, on the phone and on the PC alike:

1. **The back bar** (2.2), on the page, not in a card.
2. **The head card** (2.3): the cover, the poster, the name, the original name, the kind line, the status with its note, the score, the description.
3. **The blocks**, each a card of its own (2.4–2.6), in today's order: «Сезоны» (series, anime), «Фильмы франшизы» (anime), «Выход» (film), «Платформы», «Русский язык», «Steam», «Дополнения», «Продолжения» (game; a watched film has «Продолжения» only). A block the card does not have is not drawn.
4. **The actions card** (2.7): the buttons of the status. A card with no status button (a series in the Архив by its marks) has no actions card.

The content column is `max-width: 760px`, centred on the PC; on the phone the page's side padding of the frame. No `.card` wraps the whole: `#card` (the target of every press) is a plain `<div>` around items 2–4 and the popovers, so a press still answers with the whole card.

### 2.2 The back bar

- One row, 48 px high (44 on the PC), **sticky at the top** while the card scrolls (`position: sticky; top: 0`, background `--bg`, under the iPhone's top safe area), so «‹» and «⋯» are always at hand on a long game card.
- At the left a link: the drawing `back` (a chevron to the left) and the **word of the page it leads to**: «Лента», «Список», «Архив», «Поиск», «Входящие». The rule of the target stays as today (`_back_link`): the `Referer` of the same site among the pages of the menu but Настройки; else «Список», and for a title of the archive «Архив». The word is the label of that page's menu section (`menu.SECTIONS`); today's «← Назад» goes.
- At the right the button «⋯» (the drawing `more`, `aria-label="Ещё"`, 44×44): `popovertarget="card-menu"` (2.8).
- **The swipe back** is the system gesture of the iPhone (a finger from the left edge to the right), in Safari and in the installed app; every move to the card and from it is an ordinary link, so the gesture leads where «‹» leads when the card was opened from that page. No script (the owner's choice). The owner checks it on the phone after the update of the NAS.

### 2.3 The head card (В2 «Обложка»)

- **The cover**: a band at the top of the card, 150 px high on the phone and 220 on the PC, with the card's corners at the top: the poster itself (`<img>`, the same address and size as the poster below, `aria-hidden`, `alt=""`) stretched to the band (`object-fit: cover`), blurred (`filter: blur(18px) saturate(1.2)`, scaled 1.2 so the blur has no light edge) and fading into the card's colour at its bottom (a gradient over it). A title without a poster: the band is plain `--tint` (the accent at 14 %).
- **The poster** (`poster` macro, size `CARD_SIZE` as today), 100×150 on the phone and 150×225 on the PC, with a 3 px border of the card's colour and a shadow, overlapping the cover from below-left (it starts 84 px above the band's end on the phone, 130 on the PC). No poster: the kind's icon on the empty poster, as today.
- **Beside the poster**, at its bottom: the name (`<h1>`, 22 px bold, 30 on the PC), the original name when it differs (14 px, muted, as today), the kind line (14 px, muted: «📺 Сериал · 2023 · НФ и Фэнтези, драма», `_kind_line` as today), and for an expansion the parent line («Дополнение к игре «…»» with its link, as today) under it.
- **Under them** (on the PC under the text column, aligned with the name; on the phone the card's full width):
  - **the status** (section 4): a pill with the status's icon and word in its colour; under it the **note** (14 px, muted, 4.3). Until ticket 08 the pill holds today's word and no note;
  - **the score** as today (`score_select`, «Оценка», «По сезонам: …», «среднее по сезонам»);
  - **the description** (2.3.1).
- The line «Статус: …» goes (the pill replaces it).

#### 2.3.1 The description folds

- A description longer than **240 characters** (Python decides: `overview_folds`) is a `<details class="overview">`: its `<summary>` holds the text clamped to three lines (`-webkit-line-clamp: 3`) and the word «Ещё» (accent, 14 px, bold) under it; opened, the clamp goes and the word reads «Свернуть». The summary has no marker (`list-style: none`, `::-webkit-details-marker { display: none }`). A press on the text or the word opens and closes it.
- A shorter description is a plain paragraph. No description (an anime): nothing.
- Every press on the card answers with it folded again (no memory: the owner's choice was only to fold it).

### 2.4 «Сезоны»

- The block card with its heading «Сезоны», the colour mark of seasons (2.9), and at the heading's right in muted 13 px **«посмотрено M из N»**: N the seasons with something out (`can_mark`), M those of them marked. No season out: no count.
- A row per season (`season_rows`, the order of today), 56 px at least, a line between rows:
  - at the left the check box of the mark (24×24, rounded, the accent when checked) — only for a season that can be marked; a season with nothing out keeps the place empty, so the names stand in one column;
  - **two lines**: the season's label in bold («Сезон 3», «Сезон 3, часть 1») and under it, muted 14 px, its detail: the season's own name when it has one, then « · », then its progress («вышло 12 из 12», «вышло 4 из 12, следующая — пн, 12 окт»; the part's line as today) — or for an announced season «анонсирован» (with a date: the date in a pill at the right of the row, in the colour of the block: «8 июля 2027»; an approximate premiere: its label in the pill, «январь 2027», «4 квартал 2026»; no date: «анонсирован, дата не объявлена» and no pill);
  - at the right the score of a marked season (`score_select` without its caption, a compact select: «—», «9», «8+»), as today only for a marked season.
- `cards.season_parts(row, tz) -> SeasonParts(label, detail, pill)` builds the three from the same pieces `season_row_text` uses today (`season_label`, the progress and the announcement); `season_row_text` stays for whatever else reads it.
- **«Отметить все вышедшие»** (when there is a season to mark, as today): a secondary button at the bottom of the block. The closed note of a watched series («Все вышедшие сезоны просмотрены, сериал закрыт. Чтобы вернуть его в список, снимите галочку сезона», today `closed_note`) stands as a muted hint at the bottom of this block. «Сезонов пока нет» as a muted line in the block.

### 2.5 «Фильмы франшизы» and «Выход»

- **«Фильмы франшизы»** (anime): a row per film: its name in bold, its year muted under it; an announced one: «анонсирован» under it (`movie_line` gives the pieces today; `MovieLine` holds `name`, `aired_on`, `released`).
- **«Выход»** (a film, today the bulleted «Премьера в кино: …», «Цифровой релиз: …»): two rows, «В кино» and «Цифровой релиз», each with its date in a pill at the right («17 июля 2026»); a date not announced: the muted line «не объявлен» under the row's name and no pill. The bot keeps `movie_date_lines` as it is.

### 2.6 The blocks of a game (ticket 07)

- **«Платформы»**: the hint becomes **«Галочка — играю здесь»** (the owner: shorten). A row per platform: the check box «играю здесь», the platform in bold and under it, muted, what follows « — » in today's text («25 февраля 2022», «27 марта 2015 (версия для PS4)», «дата не объявлена»): `PlatformRow` gets `label` and `detail` instead of the one `text` (the bot's `platform_lines` joins them with « — » as today). The row of the date outside the country (`outside`) is a row without a box, its hint (`outside_hint`) as a muted line under the rows. The store links stay secondary buttons under the rows. The note of a game on none of the owner's platforms (`platform_note`, with its link to Настройки) stays as the block's only text.
- **«Русский язык»**: the line «Русский: …» becomes **chips**, one per segment of the line, the first letter capitalised: «Текст и озвучка — официально»; «Текст — официально», «Озвучка — народная»; «Нет»; «Официально нет»; «Нет данных» (`russian.Line` gives its segments; `RussianView.segments`). The hint «(ПК) — данные о версии для ПК…» stays a muted line when the line ends with «(ПК)». The **check moments** (`HINT_CHECKED`, «Steam — проверено сегодня в 14:57 · ZoG — проверено 28 ноября в 20:43») leave the hints: the latest of them stands at the heading's right in muted 12 px, without the source and the word «проверено»: «сегодня в 14:57». The other hints stay muted lines under the chips. «Страница перевода» stays a link under them.
- **The form «Страница на ZoG»** (the owner: hide it when the page is found): when a page is set (`can_reject`), the form stands inside `<details class="zog">` whose summary is «Изменить страницу ZoG» (accent, 14 px, bold, 44 px high, a small chevron); inside: the field, «Сохранить» and «Не та игра» as today. The details are open when the last «Сохранить» was refused (`zog.error`), so the error under the field shows. No page set: the form stands open as today, without the details.
- **«Steam»**: the price line (`steam.line`) in 20 px bold; the caption «Цены для страны «Израиль»» muted under it; its « · проверено …» goes to the heading's right as for Russian («в 14:57», «вчера в 10:02»: `SteamView` gets `checked` apart from `caption`). «Самая низкая…» and the bundles as today, in the card.
- **«Дополнения», «Продолжения»** (`follow_block`): the block card; the sentence a muted hint; the check moment of «Дополнения» («Проверяю раз в неделю, последняя проверка — вчера в 15:25») becomes the hint «Проверяю раз в неделю» and the moment «вчера в 15:25» at the heading's right («Дополнений пока нет. Проверяю раз в неделю» when empty). A row per title: the name in bold, its date muted under it; at the right «Следить» (secondary, small) or «В списке» (a link button to its card), as today. The error of a press stays a red line in its block.

### 2.7 The actions card

- One card at the end with the status buttons of today's table (`start_press`, `finish_press`, «Бросил», «Вернуть в список»; the rules of `_view` unchanged).
- The **forward** button is the main one (accent fill): «Начал играть» when it shows, else the finishing one («Посмотрел», «Прошёл»), and «Вернуть в список» in the archive. The others are secondary («Бросил», and «Прошёл» next to «Начал играть»).
- On the phone the buttons share the row equally (`flex: 1`), wrapping when three do not fit; on the PC they stand at their width from the left.
- «Удалить» leaves this card (2.8).

### 2.8 The menu «⋯» and the question «Удалить»

- `<div id="card-menu" class="card-menu" popover>`: a small card in the top layer, fixed under the back bar at the right (`top: calc(env(safe-area-inset-top) + 52px); right: 12px`), 230 px at least, radius 14 px, a shadow (the dark theme: a border), rows of 44 px:
  1. **«Открыть в TMDb»** / «Открыть в Shikimori» / «Открыть в IGDB» — the drawing `external` and the words; a link to the title's page at its source (3.3), `target="_blank" rel="noopener"`. A title without the address (3.3) has no such row.
  2. a thin line;
  3. **«Удалить»** — the drawing `trash`, the words in `--red-text`; a button `popovertarget="delete-question"`.
- `<div id="delete-question" class="delete-question" popover>`: a card centred on the screen (`margin: auto`), 16 px from the sides on the phone, 380 px at most; its `::backdrop` darkens the page (`rgb(0 0 0 / .35)`). Inside: «Удалить «Укрытие» со всеми сезонами и событиями?» (today's question, bold 16 px), and a row of two equal buttons: **«Да, удалить»** (`danger`, the form of today: `POST` to `card_delete`, busy «Удаляю…») and **«Отмена»** (secondary, `popovertarget="delete-question" popovertargetaction="hide"`).
- Opening the question closes the menu (both are `auto` popovers); a press outside either, or Esc, closes it. The answer of «Да, удалить» is today's: to the Список with «Удалено: «…»».
- Without popovers (an old browser) their content stands in the page, as the error window of the frame does: the menu under the back bar, the question under it. Nothing more is done for such browsers.
- Today's `<details class="delete">` at the bottom goes.

### 2.9 The colour marks of blocks

A dot in each heading (10 px, as in the Лента), one token per block, light / dark:

| Block | Token | Light | Dark |
|---|---|---|---|
| «Сезоны», «Выход» | `--mark-seasons` | `#3461e8` | `#7c9cff` |
| «Платформы» | `--mark-platforms` | `#0f9f8f` | `#3cc9b5` |
| «Русский язык» | `--mark-russian` | `#2f9e44` | `#5fd17a` |
| «Steam» | `--mark-steam` | `#4c5bd4` | `#8f9bff` |
| «Дополнения» | `--mark-expansions` | `#8b5cf6` | `#a78bfa` |
| «Продолжения» | `--mark-sequels` | `#e8590c` | `#ff9a5c` |
| «Фильмы франшизы» | `--mark-films` | `#d6336c` | `#f06595` |

The block's pills take its colour (12 % of it as the background), as the pills of the Лента do. Python gives each block its code (`seasons`, `platforms`, …), the template only puts it in the class.

## 3. Data the card gets

### 3.1 `TitleCard` grows

- `status_since: datetime | None` — `titles.status_changed_at` (naive UTC, as stored), for the note of 4.3 (ticket 08).
- `source: SourceRef | None` — the title's own source and its id: `SourceRef(key, external_id, url)`, `key` the source key of the kind's poller (`tmdb_movie`, `tmdb_tv`, `shikimori`, `igdb`), `url` the page a source gave itself (IGDB, 3.3; empty for the others). None: the title has no external id of its own source (cannot happen today; the menu then has no link row) (ticket 06).
- `release_note: str` — from `CardPart` (4.3, ticket 08).
- `overview_folds` is the web's (`len(card.overview) > OVERVIEW_FOLD`, `OVERVIEW_FOLD = 240` in `card.py`).

### 3.2 `listing._title_card`

Reads `status_changed_at` and the external id of the kind's own source in its session (one more select; the poller of the kind knows its key: `self.pollers.of(kind)`'s source key, as `known_ids` uses it). `core.py` does not change.

### 3.3 The address of the source (ticket 06; IGDB ticket 07)

`card_blocks.source_link(request, card) -> Link | None`, in the web (it knows the Shikimori site), by the key — a table, not an `if` on the kind:

| Key | Words | Address |
|---|---|---|
| `tmdb_movie` | «Открыть в TMDb» | `https://www.themoviedb.org/movie/<id>` |
| `tmdb_tv` | «Открыть в TMDb» | `https://www.themoviedb.org/tv/<id>` |
| `shikimori` | «Открыть в Shikimori» | `<the Shikimori site>/animes/<id>` (`shikimori_site`, from SHIKIMORI_BASE_URL, as the posters use it) |
| `igdb` | «Открыть в IGDB» | the `url` IGDB gave (`https://www.igdb.com/games/elden-ring`) |

- **IGDB has no address by number** for a person: the page is `/games/<slug>`. The details query of a game (`GAME_QUERY`) asks one more field, `url` (checked live, `answers/igdb-game-url.json`); `GameState` keeps it as `igdb_url` (stored only when given; an old snapshot has none). The game's snapshot is written at its every check, so every game in the list gets it at its next check. Until then, and if IGDB ever gives none or an address not on `https://www.igdb.com/`, the menu has no «Открыть в IGDB».
- An id the source table does not know (a new key some day): no row.

## 4. Statuses (ticket 08)

### 4.1 The words (Н1 «Что я делаю»)

The statuses, their values and how they change stay exactly as they are. Only the words change, **per kind** (`KindInfo.status_words`: a table in `kinds.py`; the watching kinds share one, the game has its own):

| Status | Film | Series, anime | Game |
|---|---|---|---|
| `want` | Хочу посмотреть | Хочу посмотреть | Хочу поиграть |
| `in_progress` | — | Смотрю | Играю |
| `waiting` | — | Жду новый сезон | — |
| `to_finish` | — | Досмотреть | — |
| `watched` | Посмотрел | Посмотрел | — |
| `completed` | — | — | Прошёл |
| `dropped` | Бросил | Бросил | Бросил |

`cards.status_word(kind, status)` reads the table; a pair the table lacks (a film in `in_progress` cannot happen; a hand-edited base) falls back to the filter word (below), never an error.

**The filter words**, where kinds stand together (the rows of statuses of the Список and the Архив), `cards.FILTER_WORDS`:

| Status | Word |
|---|---|
| `want` | Хочу |
| `in_progress` | Смотрю, играю |
| `waiting` | Жду новый сезон |
| `to_finish` | Досмотреть |
| `watched` | Посмотрел |
| `completed` | Прошёл |
| `dropped` | Бросил |

`STATUS_LABELS` goes; every reader takes one of the two (section 5).

### 4.2 The pill

The status on the card is a pill: the status's drawing (16 px) and its word, in the status's colour, its background that colour at 14 %. Python gives the class (`status-<value>`); the template compares nothing.

| Status | Drawing | Token | Light | Dark |
|---|---|---|---|---|
| `want` | `bookmark` | `--status-want` | `#8b5cf6` | `#a78bfa` |
| `in_progress` | `play` | `--status-progress` | `#0f9f8f` | `#3cc9b5` |
| `waiting` | `clock` | `--status-waiting` | `#3461e8` | `#7c9cff` |
| `to_finish` | `pause` | `--status-finish` | `#e8590c` | `#ff9a5c` |
| `watched`, `completed` | `check` (exists) | `--status-done` | `#2f9e44` | `#5fd17a` |
| `dropped` | `cross` | `--status-dropped` | `#8a909c` | `#9aa1ae` |

The drawings, in the 24×24 grid of `icons.html` (2 px stroke): `bookmark` `M7 4h10v16l-5-4-5 4z`; `play` `M8 5l11 7-11 7z`; `clock` a circle r 8 and `M12 8v4l3 2`; `pause` `M9 5v14M15 5v14`; `cross` `M7 7l10 10M17 7L7 17`. Ticket 06 draws the pill with today's word; ticket 08 changes the word.

### 4.3 The note under the status

`status_notes.note(card, today) -> str` (pure; `today` the owner's date, read where it is used, rule 2). It joins with « · » a **progress part** (by the status, the same for every kind) and the **release part** the poller of the kind gave (`card.release_note`, below). Empty parts are left out; nothing at all: no note.

| Status | Progress part | Release part | Example |
|---|---|---|---|
| `want` | — | yes | «Выйдет в кино 17 июля 2026»; «Вышло 3 сезона · 4 сезон — 8 июля 2027»; «Вышла на ПК 25 февраля 2022» |
| `in_progress` (series, anime) | «Посмотрено M из N сезонов» | yes | «Посмотрено 2 из 3 сезонов · 4 сезон анонсирован, дата не объявлена» |
| `in_progress` (game) | «Начал 3 ноября 2026» | the platforms marked «играю здесь»: «играю на ПК», «играю на ПК и PS5» | «Начал 3 ноября 2026 · играю на ПК» |
| `waiting` | «Все вышедшие посмотрены» | yes | «Все вышедшие посмотрены · 4 сезон — 8 июля 2027» |
| `to_finish` | «Сериал закончен · осталось посмотреть K из N сезонов» | — | «Сериал закончен · осталось посмотреть 1 из 2 сезонов» |
| `watched` | «Посмотрел <date>» | — | «Посмотрел 12 марта 2026» |
| `completed` | «Прошёл <date>» | — | «Прошёл 12 марта 2026» |
| `dropped` | «Бросил <date>» | — | «Бросил 3 ноября 2026» |

- `<date>` is `status_since` in the owner's zone, `format_date` («12 марта 2026»); `status_since` None: the part is left out.
- The word follows N in the genitive: «сезона» after 1, 21, 31 … (not 11), else «сезонов»: «Посмотрено 1 из 1 сезона», «Посмотрено 2 из 3 сезонов», «осталось посмотреть 1 из 21 сезона». «Вышло N сезонов» follows `plural` («Вышел 1 сезон», «Вышло 3 сезона», «Вышло 5 сезонов»; the verb «Вышел» after one).
- For a game in `in_progress` the release part is the poller's «играю на …» (below); in `want` it is its release (below). The pollers decide what they give by the status they are given (`CardPart` is built for the title with its status).

**The release part of each kind** (`CardPart.release_note`, built where the dates are known):

- **Film** (`pollers/movie.py`, from `theatrical_date` and `digital_date`, against the owner's today):
  - the cinema date is after today: «Выйдет в кино 17 июля 2026»;
  - else the digital date is after today: «В кино с 16 декабря 2026 · цифровой релиз 3 марта 2027» (no cinema date: «Цифровой релиз 3 марта 2027»);
  - else the digital date has come: «Можно смотреть дома с 3 марта 2027»;
  - else the cinema date has come: «В кино с 16 декабря 2026 · цифровой релиз не объявлен»;
  - no date: «Дата выхода не объявлена».
  Only for `want`; other statuses: empty.
- **Series, anime** (`pollers/seasonal.py`, from `SeasonsView` and the season rows):
  - `want` begins with «Вышло N сезонов» when N > 0 seasons have something out, then the next of these, `waiting` and `in_progress` only the next:
  - the current season is on air (not `RELEASED`): «N сезон выходит: вышло k из m» (with its part: «N сезон, часть 2 выходит: вышло k из m»; an unknown total: «из ?», as today);
  - else an announced season: «N сезон — 8 июля 2027», «N сезон — в январе 2027» (the approximate phrase), «N сезон анонсирован, дата не объявлена»;
  - else nothing out and nothing announced: «Сезонов пока нет»;
  - else (out, nothing announced): `waiting` — «следующий сезон не анонсирован»; `want`, `in_progress` — nothing more.
  `to_finish` and the archive: empty.
- **Game** (`pollers/game.py` with `game_rows`, from the platform rows the card shows):
  - `in_progress`: «играю на ПК», «играю на ПК и PS5», «играю на ПК, PS5 и Switch» (the platforms marked «играю здесь», in the order of the rows); none marked: empty;
  - `want`, over every platform marked «играю здесь», else over all the rows, each once, the platforms of one date together (changed at the owner's check of ticket 08): what has come, «Вышла на ПК и PS5 25 февраля 2022, на Switch 2 — 28 августа 2026»; then what is ahead, the exact dates first, «выйдет на PS5 20 мая 2027, на ПК — в 2027»; then the ones without a date, «на Switch дата не объявлена»; the three joined with « · »; nothing dated: «Дата выхода не объявлена»; no rows (none of «Мои платформы»): «Нет на ваших платформах»; a cancelled platform is left out;
  - the archive: empty.

The bot's card gets no note (only the word, section 5).

**Before the release a title can only be deleted** (the owner's check of ticket 08): the actions card shows no status button at all — no «Посмотрел», «Начал играть», «Прошёл», «Бросил» — until something of the title is out by the owner's today (`TitleCard.released`): a film's cinema or digital date has come (a film with no date at all and an earlier year counts as out), a game's full release or early access on an exact day on any platform (`game_rows.is_out`), a season of a series or an anime has something out. «Удалить» stays in «⋯». A game is dropped only once started: «Бросил» only in «Играю». The bot's «✅ Посмотрел» waits for the release too.

## 5. The words everywhere (ticket 08)

| Where | Reads |
|---|---|
| the web card's pill | `status_word(kind, status)` |
| a row of the Список (`title_rows`) | `status_word` (the row knows its kind) |
| the rows of statuses of the Список and the Архив | `FILTER_WORDS` |
| the bot's card, its first line («🎬 Фильм · Хочу посмотреть», `format_card`) | `status_word` |
| CSV export, column «Статус» (`exports`, `export_rows`) | `status_word` |
| JSON export, `status_label` (`export_all`) | `status_word` (`status` keeps the value) |
| the hint of a game in another status (`HINT_OTHER_STATUS`) | «Игра не в «Хочу поиграть» и не в «Играю» — русский язык больше не проверяется» |

A text that names a status in Russian beyond these (a docstring may) is found by a search for the old words in `app/` (`«Хочу»`, `«В процессе»`, `«Жду»`, `«Просмотрено»`, `«Пройдено»`); the ones the owner reads change, comments may stay as they are. The bot's buttons («Посмотрел», «Бросил», «Вернуть в список», «Начал играть») and its messages do not change.

## 6. The style

- **Cards**: the frame's card (16 px radius, the light shadow; dark: the border), 14 px apart. Block padding 14 px 16 px.
- **Block heading**: 18 px bold, the dot at the left, the count or the moment at the right (12–13 px, muted, `margin-left: auto`).
- **Rows**: 56 px at least, 12 px between their parts, a 1 px line of `--line` between rows; the name 16 px bold (600), the line under it 14 px muted; long names wrap (`overflow-wrap: anywhere`).
- **Check box** (seasons, platforms): the native `input type=checkbox` drawn 24×24 with `appearance: none` (radius 7 px, a 2 px border of `--muted`, checked: the accent fill and a white tick drawn by a border), the whole row label its touch target (44 px at least).
- **Pills**: as in the Лента (`spec-2-feed.md` 5.3).
- **Buttons**: the frame's (`main`, `secondary`, `danger`), small ones 40 px high in blocks («Следить», the store links, «Отметить все вышедшие»), 44 px in the actions card.
- **The cover** of 2.3; on the PC the head's text column starts after the poster (24 px gap), the status, score and description under it aligned with the name.
- The old card rules of `style.css` (`.card-layout`, `.card-details`, `.status`, `.kind-line`, `.season-list`, `.season-item`, `.dates`, `.delete`, the card's `.actions` …) go; nothing outside the card used them (the ticket checks with a search).
- The menu and the question: section 2.8.

## 7. Edge cases

| Case | Behaviour |
|---|---|
| A title without a poster | The cover is a plain `--tint` band; the poster place shows the kind's icon |
| A poster that fails to load | The cover and the poster are empty pictures over the tint; no broken-image mark (`alt=""`) |
| A very long name («Реинкарнация безработного: История о приключениях в другом мире») | Wraps beside the poster; the head grows downwards |
| A description of exactly 240 characters | Not folded (longer only) |
| A season with a long own name | The detail line wraps; the score stays at the right of the row |
| An announced season with an approximate premiere | The rough label in the pill («январь 2027») |
| A film with no dates | «Выход»: two rows with «не объявлен»; the note «Дата выхода не объявлена» |
| A game on none of the owner's platforms | «Платформы» with the note of today; the note «Нет на ваших платформах» |
| A game in «Хочу поиграть» with two platforms out the same day, marked both | «Вышла на ПК и PS5 25 февраля 2022» — the platforms in the order of the rows, joined «и» (three: «ПК, PS5 и Switch») |
| An old game snapshot without `igdb_url` | No «Открыть в IGDB» until the game's next check; the menu keeps «Удалить» |
| The menu opened, then a press on the card behind (a season mark) | The light dismiss closes the menu first (the press does not go through), as a popover does |
| A press on the card while the question is open | Not possible: the backdrop takes the press and closes the question |
| «Да, удалить» while the title is gone already | Today's answer: the Список with «Этого тайтла уже нет в списке» |
| HTMX answers with the fresh card (any press) | The menu and the question come closed; the description folded; the ZoG details open only after a refused «Сохранить» |
| A title of the Архив opened from the Лента | «‹ Лента» (the `Referer` wins, as today) |
| The card opened by a link from Telegram (no `Referer`) | «‹ Список», or «‹ Архив» for a title of the archive |
| `status_since` older than the title's adding (an old base) | Shown as stored; no check |
| A series in `in_progress` with N = 0 seasons out | Cannot happen (a mark needs a season out); if it did, the progress part is left out |
| A status the kind's table lacks (a hand-edited base) | The filter word, no note's progress part beyond the date rule |
| Old browser without popovers | Menu and question content in the page (2.8) |

## 8. Tests

All automated tests run offline, as today.

- **Frame of the card (ticket 06)** — `test_web_card` and `test_web_card_status` follow the new markup:
  - the back bar: the word by the `Referer` (each of the five pages, a foreign site, none, a title of the archive), the `back` drawing, the «⋯» button with `popovertarget="card-menu"`;
  - the menu: «Открыть в TMDb» with the movie and the tv address, «Открыть в Shikimori» with the site of the settings, no row without an id; «Удалить» opening `delete-question`; the question's text and its form posting to `card_delete`; no `details.delete` left;
  - the head: the cover picture with the poster's address, `aria-hidden`; none without a poster; the pill with today's word and the status class; the description folded over 240 characters, plain at 240;
  - «Сезоны»: the count «посмотрено M из N», none with no season out; each row's label, detail and pill by `season_parts` (a released season, one on air with parts, announced with a date, approximate, without a date); the box only where a season can be marked; the score only with the mark; «Отметить все вышедшие» and the closed note inside the block;
  - «Фильмы франшизы» and «Выход» rows; the actions card: the main button by 2.7 for each kind and status, no actions card when no button;
  - `cards.season_parts` on its own (pure).
  - every press of today still answers with the whole `#card` (the existing tests pass on the new markup).
- **Game blocks (ticket 07)** — `test_web_card_game*` and the tracker tests of the pieces:
  - the short hint; `PlatformRow.label` and `detail`, the bot's line unchanged; the outside row;
  - the Russian chips for each body of `russian.line` (official, fan, both, «нет», «официально нет», «нет данных», «(ПК)» with its hint); the latest check moment at the heading's right, none when not checked;
  - the ZoG form: open without a page; in `details` with a page; the details open after a refused save;
  - Steam: `SteamView.checked` apart from the caption; the bot's line unchanged;
  - «Дополнения»: the hint «Проверяю раз в неделю» and the moment at the right; the rows with «Следить» and «В списке»;
  - IGDB: `GAME_QUERY` asks `url`; `GameState` stores and reads `igdb_url`, an old snapshot without it reads None, an address off `https://www.igdb.com/` is not shown; «Открыть в IGDB» in the menu with it.
- **Statuses (ticket 08)**:
  - `status_word` for every pair of the table of 4.1 and the fallback; `FILTER_WORDS`;
  - `status_notes.note` for every row of 4.3, on a frozen today; the release part of each kind: every case of the film, the seasonal and the game lists, word for word; the plural forms (1, 2, 5, 11, 21 seasons);
  - the web card's pill and note; the rows of the Список and the filters of the Список and the Архив in the new words; the bot's card first line; the CSV and the JSON exports; `HINT_OTHER_STATUS`;
  - a search test: no `STATUS_LABELS` left in `app/`.
- **Not automated** (no browser in the suite): the look at 375 and 1280 px in both themes, the sticky bar, the popovers (open, close by a press outside and by «Отмена»), the folding of the description and of the ZoG form, walked by each ticket's session in the browser pane; the owner checks them on the test bot, and **the swipe from the left edge on the iPhone** in the installed app after the update of the NAS.

## 9. Docs

- **`CONTEXT.md`**:
  - «Statuses and archive» (ticket 08): each status gets its words per kind (4.1) and the filter word; «_Avoid_: смотрю, играю (as separate statuses)» becomes: «Смотрю» and «Играю» are the words of one status, `in_progress`, not two statuses; the entries keep their code names.
  - a new entry **«Пояснение статуса»** (status note, `status_notes.note`, `CardPart.release_note`): the line under the status on the web card, 4.3 (ticket 08).
  - «Interface» (ticket 06): the card's back bar with the word of its page and the menu «⋯» («Открыть в …», «Удалить»).
- **`docs/code-map.md`**: the docstrings of `card.py`, `card_blocks.py`, `cards.py`, `kinds.py`, `listing.py`, `games.py`, `igdb_games.py`, `russian.py`, the pollers changed, the new `status_notes.py`, then `tools\code_map.py`; in «Not Python»: `card.html` / `card_body.html` (the back bar, the cover, the blocks as cards, the actions card, the menu and the question as popovers) and the new drawings of `icons.html`.
- **`docs/tests-map.md`**: the rows of the card's test modules and of any new one.
- **`KNOWN_ISSUES.md`**: nothing new.

## 10. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 06 | The frame of the card: the back bar with its word and «⋯», the menu with «Открыть в TMDb / Shikimori» and «Удалить» with its question, the cover (В2), the pill (today's words, new icons and colours), the folded description, «Сезоны», «Фильмы франшизы» and «Выход» as block cards, the actions card | complex | — | 1, 2.1–2.5, 2.7–2.9, 3.1 (`source`), 3.2, 3.3 (TMDb, Shikimori), 4.2, 6, 7, the «Frame» line of 8, 9 («Interface», code map) |
| 07 | The blocks of a game: platforms in two lines and the short hint, Russian as chips, the ZoG form folded, Steam, «Дополнения» and «Продолжения» as block cards, the check moments in the corners; «Открыть в IGDB» | medium | 06 | 2.6, 3.3 (IGDB), the «Game blocks» line of 8, 9 (code map) |
| 08 | Statuses in the new words (web, bot, exports, filters) and the note under the status | complex | 06 | 3.1 (`status_since`, `release_note`), 4.1, 4.3, 5, the «Statuses» line of 8, 9 («Statuses and archive», «Пояснение статуса») |

- 06 alone already gives the new card for every kind; a game's blocks keep their old insides in the new block cards until 07.
- 07 and 08 touch different files except `card_body.html`, `card.py` and the docs; they go one after the other (07, then 08), each to the NAS after its «ОК».

## 11. Decisions taken with the owner

1. **The top is В2 «Обложка»**: a blurred band of the poster with the poster and the name over it (over В1 «Постер слева»).
2. **Each part is a card of its own**, with its colour dot, as the blocks of the Лента.
3. **The status buttons stay at the bottom**, in the last card.
4. **New words of the statuses, Н1 «Что я делаю»**: «Хочу посмотреть / Хочу поиграть», «Смотрю / Играю», «Жду новый сезон», «Досмотреть», «Посмотрел / Прошёл», «Бросил» (over Н2 «Где тайтл» and keeping today's). The statuses themselves and their rules do not change.
5. **A note under the status** («Все вышедшие посмотрены · 4 сезон — 8 июля 2027»), built from what the app knows.
6. **The new words in the bot too** (its card's first line) and in the exports: one name per status everywhere.
7. **«‹ <page>» in a bar at the top**, and the **system swipe** of the iPhone from the left edge (no script of our own).
8. **A menu «⋯» in the bar** with «Открыть в TMDb / Shikimori / IGDB» and «Удалить»; the red button at the bottom goes.
9. **A long description folds** to three lines with «Ещё».
10. **Shorter**: the platform hint becomes «Галочка — играю здесь»; the «проверено …» lines become a small moment at the right of the heading; the field «Страница на ZoG» hides under «Изменить страницу ZoG» once the page is found.
