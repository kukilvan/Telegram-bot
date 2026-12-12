# Spec 9.2c · 6: «Входящие» — folded items under date lines, the post's picture, every name, «Вернуть», the memory of choices

Status: accepted

This is group 6 of `description.md` (accepted 2026-12-04), and this file does not repeat it. These specs supply the rest:
- the frame, `spec-1-frame.md`: tokens, buttons, notice, icons, page heading;
- the Лента, `spec-2-feed.md`: the date lines and the hidden fold box;
- the card, `spec-3-card.md`: the fold of a long text with «Ещё», the back bar;
- the Поиск, `spec-5-search.md`: the rows with «+», «×», «›», the look («Просмотр»), the memory of the adds.

Terms come from `CONTEXT.md`. ADRs it leans on: 0002, 0004 (HTMX and CSS), 0007 (bot and web in one process), 0010 (posts and names sent to the bot), 0020 (no new script). None is contradicted and none is new.

**Mockups.** The reference is `mockups/inbox-chosen.html` («итог выбора»), eight pictures. The variant sheet `mockups/inbox-variants.html` (В1, В2, В3) is kept for the record. Texts in the reference are final unless this file says otherwise; titles, dates and posts are samples. The menu is drawn simplified and does not change.

**What changed against the description.** The description kept the layout of the mockup of 9.2b. The owner chose a new one here: В2 with items that fold as in В3. The bot changes in one thing the owner does not see in the chat: it keeps the picture of a post.

**Words.**
- **«Запись»** (item) folds and unfolds. Folded it is one row; unfolded it shows all it has.
- **«Картинка поста»** (post picture): the photo of a post, or one frame of its video.
- **«Память выбора»** (choice memory): what the tracker keeps of a closed item, for the later learning. Nothing reads it yet.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/web/inbox.py` | date lines, folded and unfolded item, rows as in the Поиск, «×», the open item in the address (2–5) | 13 |
| `app/web/recent_adds.py` (new) | the memory of the adds (`search_added`), moved out of `search.py`, used by both pages | 13 |
| `app/web/search.py` | uses `recent_adds` (13); tells the core which title closed an item, «×» brings the item back (14) | 13, 14 |
| `app/web/search_preview.py` | the look opened from a variant goes back to «Входящие» (4.3) | 13 |
| `app/web/card.py` | «‹ Входящие» returns to the unfolded item (3.3) | 13 |
| `templates/inbox.html`, `inbox_item.html`, `inbox_removed.html`, `search_preview.html`, `macros.html`; `static/style.css` | the new look; the macros of a suggestion row serve the variants too | 13–15 |
| `app/tracker/offer_cards.py`, `results.py` (`VariantRow`), `inbox.py` | what a row needs (4.1), all names (5) | 13 |
| `app/tracker/pollers/base.py` | KI-100 (4.4) | 13 |
| migration `0021` | `inbox_items.closed_at`, the table `inbox_choices` (6, 7) | 14 |
| `app/tracker/inbox.py`, `inbox_choices.py` (new), `models.py`, `export_all.py`, `core.py` | closing, «Вернуть», the choice memory | 14 |
| migration `0022` | the table `inbox_pictures` (8) | 15 |
| `app/bot/inbox_message.py`, `inbox_handlers.py`, `app/tracker/inbox_pictures.py` (new), `core.py`, `app/web/inbox.py` | the post picture | 15 |

No new package. The NAS needs nothing beyond a rebuild (migrations run by themselves), so `docs/nas-changes.md` gets no entry.

Unchanged: what the bot says and its buttons, the searches of variants and their rules, the 12 hours of waiting, the badge of the menu (only items in «Входящие» count).

## 2. The page

Under the page heading «Входящие», newest arrival first (as today):
- **a date line** above the items that arrived on one day of the owner's clock, in the look of the Лента, with the accent colour;
- **the items of that day**, each a card of its own, 8 px apart.

The words of a date line:

| The day | Big | Small |
|---|---|---|
| today | «Сегодня» | «пт, 11 декабря» |
| yesterday | «Вчера» | «чт, 10 декабря» |
| 2–6 days ago | «Среда» | «9 декабря» |
| older, this year | «3 ноября» | «вт» |
| another year | «3 ноября 2025» | «пн» |

The first three rows are the words of «Недавно» (`feed._recent_words`): one function serves both pages (rule 5). A day after today (the zone of Settings changed) reads as today, as now.

With no items the page shows one muted card: today's «Здесь пусто: всё, что вы присылали боту, разобрано.»

## 3. An item

### 3.1 Folded

Every item is folded when the page opens from the menu. One row, at least 74 px high; the whole row is the touch target. Left to right:
1. **the thumbnail** 54×54, 10 px corners: the post picture cropped to fill, with a small «▶» for a video. With no picture (and until ticket 15 always): a `--field` square with the kind's icon, or the `inbox` drawing when no kind is chosen;
2. **the beginning of the post**, weight 600, at most two lines (CSS clamp); for an item without text today's words «(голосовое без подписи)», muted;
3. under it **one line**, 14 px `--muted`: «<icon> <kind> · <state> · 15:55», or «Тип не выбран · <state> · 15:55»;
4. **the arrow** (`chevron`) at the right.

`<state>` is the first that fits:

| When | Text |
|---|---|
| a variant was added from the item and its title is in the list | «добавлено N» |
| there are variants | «N вариант / варианта / вариантов» |
| no kind is chosen and there are names (5) | «N название / названия / названий» |
| otherwise | the reason in today's words (`INBOX_REASONS`) |

### 3.2 Unfolded

The card grows downwards. Top to bottom, only what there is:
1. **the head line** (a press on it folds the item): the icon and the kind in weight 600 or «Тип не выбран»; a small grey badge with «добавлено N» or the reason; the hour at the right; the arrow turned up;
2. **the text**, 15 px, line breaks kept, three lines and «Ещё» / «Свернуть»: the fold of the card's description (`<details>`). `shorten` and its 4 lines / 300 characters go. «Ещё» stands only under a text that can be longer than three lines: more than three lines of its own or more than 140 characters;
3. **the post picture** (8.3), under the text: the owner's order;
4. **the variants** (4);
5. **the names** (5);
6. **the buttons**, under a thin line, in one row: «Найти» and «Убрать», both secondary and equally wide, then the link «Пост ↗» (a new tab) for a post of a public channel. After an add «Убрать» becomes **«Готово»**, the main button; it does the same. «Найти» is absent for an item with neither text nor kind, as today.

### 3.3 The fold, and coming back

- The fold is the hidden check box of the Лента: the box, its label (both head lines, the style shows one of them), the body. A `<details>` cannot tell the server its state, because HTMX runs with `allowEval: false`.
- A change of the box is sent to **`POST /inbox/{id}/fold`** (route `inbox_fold`, field `open`). It stores nothing. It answers `200` with no body and `HX-Replace-Url`: `/inbox?open=<id>` when unfolded, `/inbox` when folded. The form uses `hx-swap="none"`. Ticket 13 checks in the browser that the HTMX of the app (2.0.4) renews the address then; a `204` would not do, HTMX stops before the address.
- **`GET /inbox?open=<id>`** comes with that item unfolded. A number that is no item of the page counts as none.
- So «‹ Входящие» of a card opened from a row returns to the unfolded item through the `Referer`. `card._back_link` adds `#inbox-<id>` to an address of «Входящие» with `open`, and the browser scrolls there. Several items can be unfolded; the address remembers the last one.
- Without HTMX the fold works (CSS) and is not remembered.

## 4. The variants

### 4.1 The rows

Under the small heading «Нашёл в посте», the rows of the Поиск (spec 5, 3.1), drawn by the same macros:
1. the name, without the kind's icon (it stands in the poster's frame);
2. «дополнение» when it is one, then the original name when it differs, then «выйдет 11 дек 2026» or the year, joined by « · »;
3. the platforms of a game;
4. «✓ В списке · <status>» when the title is in the list.

The heading is «Нашёл» for a name message and «Возможно, вы имели в виду» when every variant comes from a corrected typo: `list_heading` already decides it, the tab shows it without the colon.

`VariantRow.lines`, used only by the tab, is replaced by fields: `original_name`, `expansion`, `when` (`release_ahead`, else the year, else «»), `details`, `status: TitleStatus | None`. The statuses come with one more read for all the items of the page: the number of reads grows neither with items nor with variants. `VariantRow.text`, the bot's, stays to the letter.

### 4.2 The side of a row

| The variant | The row leads to | The side |
|---|---|---|
| Not in the list | its look (4.3) | «+» → `inbox_add` |
| In the list, created in this browser less than an hour ago | its card | «×» → `inbox_take_back` |
| In the list, otherwise | its card | «›» |

- **«+»**: `POST /inbox/{id}/add/{number}`, as today. HTMX gets the item again, unfolded, and out of band the notice «Добавлено в список: «…»» (with the sentence about the seasons, as the Поиск says it) or «Этот тайтл уже в списке». The item stays. A created title goes into `search_added`.
- A failure is today's red line (`ADD_FAILURES`) under its row, the item unfolded.
- **«×»**: `POST /inbox/{id}/take-back/{number}` (route `inbox_take_back`). It deletes the title under the rules of spec 5, 5.3: only a title of `search_added`, no question, the same three sentences (removed, gone already, refused). The row gets «+» again.
- **An added variant counts as added only while its title is in the list.** After «×», or a deletion in the card, the row has «+» and the button reads «Убрать» again. The stored `added` mark is not cleared: a new «+» sets it anyway, and the bot's list keeps its «✅» as today.
- Without HTMX every press is a 303 to `/inbox?open=<id>#inbox-<id>` with the notice.

### 4.3 The look from a variant

`/search/preview?kind=…&id=…&inbox=<item>&variant=<number>`. `variant` says the look was opened from the tab:
- the back bar reads «‹ Входящие», the failure button «Назад ко «Входящим»»; both lead to `/inbox?open=<item>#inbox-<item>`; the menu marks «Входящие»;
- «Добавить в список» is a plain form to `inbox_add` of that variant: the item stays, its row has «×». A failure is said by the notice on the tab;
- a title already in the list leads to its card, as today;
- a `variant` or `inbox` that is no number is ignored: the look behaves as opened from the Поиск.

### 4.4 KI-100

`Poller._known` of a kind without a source must not raise: its variants count as not in the list, «+» says today's «Игры не подключены: нет ключей IGDB в .env.», and the tab opens. `KNOWN_ISSUES.md`: KI-100 → fixed with its test.

## 5. The names

The owner's wish: everything that looks like a name is shown, whether the kind is chosen or not.

- `InboxEntry.names` is filled for **every item with text**: all its candidates in their normal form, the likeliest first, each once, at most **8** (`MAX_NAMES`). Today only items without a kind have names, at most 4, and only those of a third of the first one's weight. The owner's 13 items on the test bot give 2–5 candidates, the 18 samples of idea 001 give 1–7 (counted 2026-12-12).
- The search of the bot keeps its own limits (`offers.searched`): showing more names asks no source.
- A name whose key equals the name or the original name of a variant shown above is left out.
- The heading is «Ещё похоже на название» under variants, «Похоже на название» without them. No names: no heading.
- Each name is a chip 40 px high in a 44 px touch target, wrapping. It opens `/search?kind=<kind>&q=<name>&inbox=<id>`; without a kind the Поиск keeps the kind of the last search, as today. The kind is changed there by the segments.
- «Найти» opens the same search with the item's `query`, as today.

## 6. Closing and «Вернуть» (ticket 14)

### 6.1 What closes an item

- «Убрать» and «Готово» of the tab;
- «Добавить» and «Это оно» of the Поиск with `inbox=`;
- «Готово» and «🗑 Не сохранять» of the bot;
- the 12 hours or a newer post, for a waiting item with an added variant.

Today each deletes the row. Now:
- the item gets the state **`removed`** and `closed_at`, and its row of the choice memory is written in the same write session (7);
- **a removed item is gone for everyone**: the page, the badge, the export, the bot's buttons (`existing` raises `UnknownInboxItem`), the joining of messages, `inbox_unanswered`, the line of the Поиск;
- **an hour after `closed_at`** the minute job `expire` deletes the row for good, its picture with it. The hour is not what the owner sees: «Вернуть» stands for 30 seconds (6.2), and the rest of the hour serves «×» of the Поиск, which lives that long (6.3).

### 6.2 «Вернуть»

- With HTMX «Убрать» and «Готово» put in the place of the item a row 56 px high: **«Запись убрана»** and at the right the link button **«Вернуть»**; out of band the menu with the new number.
- **The place goes by itself after 30 seconds** (the owner's choice), the way the notice goes: HTMX asks `/notice-seen` with `load delay:30s` and deletes it. No script.
- With its last item or place gone, a day hides its date line, and the page shows the empty card: both by CSS (`:has()`, used in the app already); the empty card is always in the markup.
- **`POST /inbox/{id}/restore`** (route `inbox_restore`, core `restore_inbox_item(item_id) -> bool`): the state is `inbox` again with its reason, `closed_at` is cleared, its row of the choice memory is deleted. HTMX gets the item folded, and the menu out of band.
- The server takes «Вернуть» for the whole hour: a phone that slept can show the button longer than 30 seconds, and the press must not fail then. An item past its hour: in the same place «Запись уже не вернуть: прошло больше часа», without a button. An item that is in the tab already is drawn as it is.
- Without HTMX: a 303 to the page with the notice «Запись убрана» and no «Вернуть».
- A title added from the item is not touched by «Убрать», «Готово» or «Вернуть».

### 6.3 «×» of the Поиск brings the item back

**This changes decision 6 of `spec-5-search.md`** («the item of «Входящие» does not come back»), which was the price of the deletion. When «Добавить» of the Поиск closed an item and «×» follows within the hour, `search_remove` with `inbox=` also restores the item, with the menu out of band. The notice reads «Убрано из списка: «…». Запись снова во «Входящих»». A failure to restore goes to the log only.

## 7. The choice memory (ticket 14)

The owner wants the bot to learn from what was chosen. Today a closed item leaves no trace, so there is nothing to learn from. This group only starts to collect; the learning is idea 004 (`docs/ideas/004-inbox-learning.md`), designed later on real posts.

**Table `inbox_choices`**, one row per closed item:

| Column | What |
|---|---|
| `item_id` | the primary key: the number of the item (never reused), no foreign key: the item goes, the row stays |
| `closed_at` | naive UTC |
| `ending` | `added` (a title was added), `this_one` («Это оно»), `removed` («Убрать» without an add), `not_saved` («🗑 Не сохранять») |
| `text`, `bold`, `links`, `forwarded`, `post_url` | as the item had them, so newer rules can find the candidates again |
| `kind` | the kind the owner chose; empty: none |
| `candidates` | JSON, what the rules found at the closing: `[{"name", "weight", "strong"}]`, every one, the likeliest first |
| `offers` | JSON, the variants as the item stored them |
| `chosen` | JSON: `[{"kind", "external_id", "name", "original_name", "from", "query"}]`; `from` is `variant` or `search`, `query` is what was searched in the Поиск; empty when nothing was taken |

- `chosen` of variants: those marked `added` whose title is in the list at the closing, so a title taken back by «×» is not a choice.
- `resolve_inbox(item_id, title_id, query)` of the Поиск says which title and which query closed the item. The form «Это оно» sends `title_id` and `q` to `inbox_remove`; without them it is a plain «Убрать».
- At most **2,000** rows are kept; the oldest go when a new one is written. At the 300–600 characters of the owner's posts that is a few megabytes.
- It is in the copies of the database (the Google Drive copy is encrypted) and not in the CSV/JSON export: it is the app's own working data. No page shows it.
- Closing an item twice (two tabs) writes one row: the second finds no item.

## 8. The post picture (ticket 15)

### 8.1 What the bot keeps

- `inbox_message.picture_of(message)` (pure) gives the file to load, or nothing:

| The message has | The file |
|---|---|
| a photo | the largest size whose longer side is at most 800 px and whose file is at most 500 KB; none fits: the smallest size |
| a video | its `cover` by the same rule; without one its `thumbnail` |
| an animation, a file | its `thumbnail` |
| a sticker, a voice or round message, a link preview | nothing |

- After `take_in` a task of its own loads it (`Bot.download`, 30 s) and gives it to the core. It never delays the pause, «Что это?» or the variants. The task is kept in `running` like the pauses and is cancelled at the stop.
- An album or a comment with its post: **the first picture stored wins**, the later ones change nothing.
- A load that failed is one warning in the log (masked by the formatter: the address holds the token). The item stays without a picture, with no retry. A restart in the middle is the same.
- Pictures are loaded for every post, also one resolved in the chat a minute later: whether an item will reach the tab is not known yet, and the picture goes with its item.

### 8.2 Where it lives

- **Table `inbox_pictures`**: `item_id` (primary key, foreign key to `inbox_items` with `ON DELETE CASCADE`), `content` (BLOB), `width`, `height`, `video` (bool).
- `Tracker.keep_inbox_picture(item_id, picture)`: an item gone, or one that has a picture, changes nothing. Only a JPEG (`FF D8 FF`) of at most 1 MB is stored; anything else is skipped with a log line.
- The page reads only the sizes and `video` (`InboxEntry.picture`), never `content`, with one read for all the items.
- `Tracker.inbox_picture(item_id) -> bytes | None` serves **`GET /inbox/{id}/picture`** (route `inbox_picture`), behind the sign-in, as `image/jpeg`. No item or no picture: a 404 without a page. The app sends `Cache-Control: no-store` with everything behind the sign-in, and the picture keeps that: it is the owner's private post. It is never under `/static`, which is open to anyone.
- The copies of the database grow by the pictures of the items that are there, at most 500 KB each by the rule of 8.1.

### 8.3 How it looks

- Folded: the thumbnail of 3.1.
- Unfolded: as wide as the card, uncropped (`object-fit: contain` on `--field`), at most 260 px high on the phone and 300 px on the PC, 12 px corners, `width` and `height` in the markup so nothing jumps, `loading="lazy"`.
- **A video** is one frame with a round «▶» in the middle. A press opens the post in Telegram in a new tab (the owner's choice over playing it here). A post without a public address: the frame is no link and has no «▶», only the small word «видео» in its corner.
- A photo is no link. `alt`: «Картинка поста», «Кадр видео».
- Items that came before this ticket have no picture.

## 9. The style

- The item card: the frame's card, 0 14 px padding (unfolded 12 px at the bottom), 14 px corners as a row of the Лента. The badge: 12 px weight 600 on `--field`, 2 8 px padding. The small headings «Нашёл в посте», «Похоже на название»: 13 px weight 600 `--muted`.
- The buttons share the row on the phone; on the PC they are as wide as their words, at least 130 px. «Готово» is the main button.
- Dark: the frame's tokens. No style in the markup (rule 12).
- The old rules go: `.inbox-list`, `.inbox-head`, `.inbox-more`, `.inbox-found`, `.inbox-variant`, `.inbox-added` and the rest the new markup does not use.

## 10. Edge cases

| Case | Behaviour |
|---|---|
| A very long post (10,000 characters) | three lines; «Ещё» shows all of it |
| An item with a kind and no text | «Найти» with the kind alone, no names |
| A name message («дюна») with no variants | one chip, the name itself; «Найти» opens the same |
| The same title in two variants | each row reads its own state; after «+» both show «✓ В списке», both «×» |
| «+» on an item removed meanwhile (the bot, another tab) | the empty place and the menu, as today; nothing is added |
| «Убрать» twice quickly | the second finds no item: the same «Запись убрана» |
| «Вернуть» after the bot restarted | works while the button stands: the state is in the database |
| The page opened again within the 30 seconds | no «Вернуть» any more: the place belongs to the page where the press was |
| Two items removed one after another | each place counts its own 30 seconds |
| A copy restored with removed items in it | the first `expire` deletes those older than an hour |
| The row of a variant from another browser or after an hour | «›», no «×» |
| A press on a button inside an unfolded item | does not fold it: the buttons are outside the label |
| The title of a variant deleted in its card | «+» again, the state line counts variants again |
| A picture loaded after the page was opened | seen when the page is opened again |
| Two pictures of an album loaded at once | the first write wins, the second changes nothing |
| A video too large for the bot to load (over 20 MB) | only the frame is loaded, so the size does not matter |
| A page opened before the update, pressed after it | its forms go to the same routes and work |

## 11. Tests

All offline.

- **Ticket 13.**
  - `test_web_inbox`, `test_web_inbox_variants` follow the new markup: the date lines of each row of section 2 on a frozen clock (midnight, 1 January, the owner's zone); the state line of each row of 3.1 with its plurals; the order text, variants, names, buttons; «Ещё» at 140 and 141 characters and at 3 and 4 lines.
  - Everything folded; `?open=` of an item, of a number gone, garbage; `inbox_fold` with both values and its `HX-Replace-Url`.
  - A row of each case of 4.2; «+» with the notice, the seasons, «уже в списке», a failure, without HTMX; «×» allowed, refused, gone.
  - The names with and without a kind, at most 8, none that repeats a variant.
  - The fields of `VariantRow` and the number of reads for 3 and 10 items.
  - The look with `variant`: the back bar, the form, the failures, garbage. `_back_link` with `open`.
  - KI-100: the tab opens on a core without sources.
  - The bot's list is the same to the letter (`test_bot_inbox_list` unchanged).
- **Ticket 14.**
  - Migration 0021 up and down on a filled database.
  - Each ending of 6.1: the state, the row of the memory with its `ending` and `chosen`, the item gone for each reader of 6.1.
  - `restore_inbox_item` within the hour, after it, for an item in the tab; `expire` at 59 and 61 minutes; the cap of 2,000; the place with its `load delay:30s`.
  - «×» of the Поиск restores the item; `chosen` without a title taken back; the export has neither removed items nor the memory.
- **Ticket 15.**
  - Migration 0022 up and down.
  - `picture_of` for each row of 8.1 (sizes 90, 320, 800 and 1280, a large file, a video with and without a cover).
  - The task: stored; an album keeps the first; a failed load leaves one masked log line and the item is answered as before; the stop cancels it.
  - `keep_inbox_picture`: not a JPEG, over 1 MB, an item gone. The item deleted with its picture.
  - The route: the type and the headers, 404, signed out. The markup of a photo, of a video with and without an address, of none.
- `core.py` stays within 470 lines (447 now; three new methods).
- **Not automated**: the look at 375 and 1280 px in both themes, the fold, the return to the item, a real album and a real video from Telegram. The session walks the page in the browser pane on the test bot; the owner sends the posts.

## 12. Docs

- `CONTEXT.md`, each ticket its own part:
  - «Входящие» rewritten: folded items, date lines, names always, «Вернуть» for 30 seconds, the state `removed` and its hour;
  - new entries «Картинка поста» (`picture`, `inbox_pictures`) and «Память выбора» (`inbox choice`, `inbox_choices`);
  - «Поиск»: «×» brings the item back; «Просмотр»: opened from a variant.
- The docstrings of the changed modules, then `tools\code_map.py`; «Not Python» of the code map; `docs/tests-map.md`.
- `KNOWN_ISSUES.md`: KI-100.
- `docs/ideas/004-inbox-learning.md` (written with this spec).

## 13. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 13 | The tab in the new look: date lines, folded items, rows as in the Поиск with «+», «×» and the look, all names, KI-100 | complex | — | 1 (13), 2–5, 9, 10, 11 (13), 12 |
| 14 | Closing: «Вернуть» for 30 seconds, «×» of the Поиск brings the item back, the choice memory | complex | 13 | 1 (14), 6, 7, 10, 11 (14), 12 |
| 15 | The post picture: the bot keeps it, the folded thumbnail, the photo or the video frame under the text | complex | 13, 14 | 1 (15), 3.1, 3.2, 8, 10, 11 (15), 12 |

The description estimated one ticket. Three are needed: «Вернуть», the picture and the memory are the owner's new wishes, and two of them change the database. 14 stands before 15 so that the memory starts to fill earlier.

## 14. Decisions taken with the owner

1. **В2 that folds as В3.** Folded: a small picture at the left, the beginning of the post, one line of facts. Unfolded: the text first, the photo or video under it, then the rest as in В2. All folded when the page opens.
2. **Rows as in the Поиск**: «+», «×», a press opens the look or the card.
3. **Three lines of the text and «Ещё».**
4. **Everything that looks like a name is shown**, with a kind and without; a press opens the Поиск.
5. **A removed item can be brought back for 30 seconds** (the session proposed an hour).
6. **The picture of the post is shown**; a video is a frame that opens the post in Telegram.
7. **The bot will learn from the choices, but later.** Now the app only starts to remember them: there is nothing to learn from yet, and the gain must be measured on real posts.

8. **«×» of the Поиск brings the item back** (6.3, changes spec 5), within the hour «×» lives.
9. **The learning is a part of its own**, 9.2d, after 9.2c (idea 004).
