# Spec 9.2e · 1: the card — status buttons only for what is out, names that copy, the full-screen poster, links between cards

Status: in review

Part 1 of `description.md` (accepted). It takes ideas 011, 005 and 006 (`docs/ideas/`) and KI-106. The scenarios, the reasons and the decisions with the owner stay there; this file gives the exact behaviour, the code places and the tests. Where they differ, this file is right; the differences are listed in section 8.

Terms come from `CONTEXT.md`. ADRs it leans on: 0004 (HTMX and CSS), 0020 and 0021 (`copy.js` copies the error details and the names of a title), 0022 (part 3's script). None is contradicted, none is new.

Mockups: `mockups/card.html`, `mockups/links.html`. Their button «Трейлер» belongs to part 2.

No migration, no key, no `.env` name, nothing for `docs/nas-changes.md`.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/tracker/polling.py` (`Pollers`) | `released(session, titles, now)`: which titles are out (2.1) | 01 |
| `app/tracker/pollers/movie.py` (`list_releases`) | a film whose stored dates cannot be read is not out, with a warning (as a game now) | 01 |
| `app/tracker/kinds.py` | `KindInfo.not_out` and `not_out_text(kind)` (2.2) | 01 |
| `app/tracker/errors.py`, `core.py` | `NotReleased` | 01 |
| `app/tracker/statuses.py` | the three marks refuse a title not out (2.2) | 01 |
| `app/tracker/actions.py`, `feed_rows.py`, `feed.py`, `delivery_service.py` | «Посмотрел» of an event only for a film that is out (2.3) | 01 |
| `app/bot/tracker_handlers.py`, `app/web/card.py`, `app/web/feed.py` | the words of a refusal (2.4) | 01 |
| `static/style.css` | the four folding headings (3) | 01 |
| `static/copy.js`, `templates/macros.html`, `card.html`, `card_body.html`, `search_preview.html` | the names (4) | 02 |
| `app/tracker/posters.py`, the same templates, `style.css` | the full-screen poster (5) | 02 |
| `app/web/way_back.py` (new) | where «‹» of a card leads; taken out of `card.py` (6) | 03, 04 |
| `app/web/pages.py` | `number_of`, moved from `search.py` | 03 |
| `app/web/card_blocks.py`, `search_preview.py`, `search.py` | links of the follow lists, the look opened from a card (6, 7.1) | 03 |
| `app/tracker/franchise_films.py` (new, pure), `cards.py` (`MovieLine`), `pollers/anime.py` | a film of the franchise known in the list (7.2) | 04 |
| `app/web/card_blocks.py`, `card_body.html`, `search.py`, `search.html`, `base.html` | the rows of the films, the Поиск opened from a card (7.2, 7.3) | 04 |

**Size of `card.py`** (question of the description). The limit of rule 7 is for the core; the web has none, and this spec adds none. `card.py` (463 lines) gives away the back link (`BACK_PAGES`, `BackLink`, `_back_link`) to `way_back.py` and the row of a film (`_film_row`) to `card_blocks.py`, and gets less than it gave. `core.py` (462 of 470) gets one name in its imports and one in `__all__`, no method.

## 2. A status button only for what is out (idea 011)

### 2.1. One rule

«Вышло» stays the rule of `Poller.list_releases` (`Released.out`), which the card already follows. New: `Pollers.released(session, titles, now) -> dict[int, bool]`.

- It groups the titles by kind and asks `reader_of(kind).list_releases` once a kind, so the number of reads does not grow with the titles.
- `now` is naive UTC. The basis (the owner's zone, the break between parts, today on the owner's clock) is read inside from `self.settings` (rule 2).
- A kind whose reading fails gives `False` for all its titles, with one warning in the log: a delivery pass or the Лента must not stop because of a button.

No other place decides it: the Лента, the messages and the marks all ask this method.

### 2.2. The core refuses

`_set_watched`, `_mark_started` and `_mark_dropped` (`statuses.py`) ask the rule in their own write session, after their «nothing changes» answers and before `_move`:

| Press | Title | Answer |
|---|---|---|
| any of the three | already in that status (or, for «Начал играть», not in «Хочу») | `ChangeResult(changed=False)`, as now |
| any of the three | not out | `NotReleased(kind)`, nothing written |
| any of the three | out | as now |

- `NotReleased` is an exception, as `CannotScore` is: a press the core refuses. It carries `kind`; `core.py` re-exports it.
- The words live in the table of kinds, `KindInfo.not_out`: «Фильм ещё не вышел», «Сериал ещё не вышел», «Аниме ещё не вышло», «Игра ещё не вышла». `not_out_text(kind)` ends them with « — отметить можно после выхода».
- The season marks, the scores, «играю здесь», «Вернуть в список» and the deletion do not ask the rule.
- A title in the archive whose date moved to the future stays there; «Вернуть в список» works.

### 2.3. The Лента and the messages

- `event_actions(…, *, released: bool = False)`: «✅ Посмотрел» for the four movie events only with `released=True`. The default hides the button: a caller that forgets it offers too little, never too much. The other buttons do not change.
- **The Лента.** `FeedEvent` gets `released`, filled in `FeedReader._events` from one `Pollers.released` for the titles of the events. `_recent_row` passes it on. «Посмотрел» needs the event type, the status «Хочу» and the film out **now**: an old «Премьера перенесена» of a film that is out today has the button.
- **The messages.** `DeliveryService` gets the pollers. `_read_queue` reads the titles of the queue once and returns the name and `released` of each at `moment` (the clock of the pass); `_unit_actions` and `_summary_actions` hand it to `event_actions`. A title that is gone counts as not out.
- A message already sent keeps its buttons.
- The day is the owner's. In a zone west of UTC the message «вышел в кино» can leave some hours before the owner's day begins; it then has no «✅ Посмотрел», and the card gets the button with the new day.

### 2.4. What the owner sees after a refusal

- **Bot:** the pop-up (`callback.answer`) «Фильм ещё не вышел — отметить можно после выхода». The message and all its buttons stay; pressed after the release, the button marks as usual.
- **Card, web:** the card drawn anew with the notice, by the kind: «Игра ещё не вышла — отметить можно после выхода». `_press` catches `NotReleased` beside `CannotScore`.
- **Лента, web:** the feed drawn anew, «Недавно» open, the same notice.
- Without HTMX the notice crosses to the page through the session, as every notice.

### 2.5. The tests in the repo

The guard was tried on 2026-12-22 on the whole suite: 123 tests in 23 files fail, all because their film or game has no release date (most of all `test_web_card_scores.py`, `test_tracker_follow_up_known_issues.py`, `test_tracker_games.py`). The ticket gives such titles a date that has come, in the shared builders of each file where there is one. Only where the scenario itself is a title archived **before** its release (`test_tracker_game_late_release.py`) the test writes the status into the base. No test is deleted and no check is weakened.

## 3. A double click on a folding heading (KI-106)

`user-select: none` and `-webkit-user-select: none` on `.block-head label`, `.group-head label`, `.section-head label` and `.inbox-head`, and on nothing else. What stands under a heading stays selectable. A double click stays two switches.

## 4. A press on a name copies it (idea 005)

### 4.1. The page

- The name in `<h1>` and the original name each stand in a `<span class="copy-name" data-copy-name role="button" tabindex="0" aria-describedby="copy-hint">`. Not a `<button>`: its text cannot be selected in Safari and Firefox, and the name must stay selectable. The macro `copy_name(text)` draws it, with no space or line break inside the span.
- `copy-hint`: one visually hidden sentence «Нажмите, чтобы скопировать» in the page.
- In the «Просмотр» the line «<original> · <year>» becomes the original name in its span, then « · 2021» outside it. The template gets the original name and the year apart; an original name equal to the name is not shown, as now.
- With a mouse: the hand cursor and `background: var(--tint)` under the pointer. With the keyboard: the common focus ring.
- The notice of a copy is in the page from the start, hidden: `<p id="copied" class="notice" role="status" hidden>` with the check icon and an empty `<span>`. It stands in `card.html` and `search_preview.html` outside `#card`, so a card drawn anew does not take it away. `.notice[hidden] { display: none; }`. Without the script it never shows.

### 4.2. The script

The second job of `copy.js` (ADR 0021), in the one `click` listener on the document and one `keydown` listener:

1. A click on `[data-copy-name]`, or Enter or Space on it (`preventDefault`, a held key counts once).
2. A click that ends a selection of text copies nothing: when `getSelection()` is not empty at the click, the press is over. So the name can be selected by a drag or a double click.
3. What is copied is the `textContent` of the span without outer spaces, by the two ways the file has.
4. The old way takes the focus: it returns to the name (`focus({preventScroll: true})`).
5. The notice: «Скопировано: <name>» — or «Не скопировалось — выделите название и скопируйте вручную», with the class `refused`, which hides the check. The name is put in as text (`textContent`), never as markup.
6. The notice hides after 5 s, at the next click anywhere and at the first scroll that begins 300 ms or more after it showed (the old way can move the page by itself). A new press replaces the words and starts the 5 s anew. It asks the server nothing.

A long name wraps in the notice; more than three lines are cut with «…» (`-webkit-line-clamp`).

A server notice still on the page goes by itself at the same click; the notice of the copy stands over it meanwhile (`#copied` comes later in the page).

### 4.3. Rule 12

`docs/coding-standards.md`, rule 12: `copy.js` has two jobs, the error details (ADR 0020) and the names of a title (ADR 0021). Its limits stay: no `eval`, no request, nothing stored, only text of the page. `test_copy_js_does_only_its_one_job` becomes the test of two jobs.

## 5. The full-screen poster (idea 005)

### 5.1. The size

A new `FULL_SIZE` in `posters.py`; `poster_url(stored, FULL_SIZE)` gives the address.

| Source | Size | Measured on 2026-12-22 |
|---|---|---|
| TMDb | `original` | 2000×3000, 0.9 MB |
| IGDB | `t_1080p_2x` | 1620×2160, 90–480 KB (9 covers of the test base) |
| Shikimori | the stored address | its largest already |

**IGDB is not asked for `t_original`** (idea 005 named it). On the same covers `t_original` is mostly a PNG of 0.5–5.5 MB, and for four of the nine it is only 600–831 points wide. `t_1080p_2x` is one size for all; from a small original IGDB enlarges it, so it is no sharper than that original, but no worse. The size answers for all nine; its line in the documentation of IGDB was not found, so if it ever stops, the window shows the small poster (5.2).

### 5.2. The window

- With a poster, the frame of the head card is inside `<button type="button" class="poster-open" popovertarget="full-poster" aria-label="Открыть постер">` (no fill, no padding, `cursor: zoom-in`). Without one, the frame stays as it is, and there is no window.
- The window `<div id="full-poster" class="full-poster" popover aria-label="Постер">` holds **one** button «Закрыть» over the whole window (`popovertargetaction="hide"`); the pictures and the cross are drawn inside it. So the cross and a press anywhere are one thing, without a script; Esc is the browser's.
- Two pictures lie in one place, `object-fit: contain` over the whole window: the poster of the page (already loaded) and over it the large one with `loading="lazy"`, both with an empty `alt`. A large file that does not come leaves the small one, with no broken-picture mark.
- `.full-poster { display: none }` and `.full-poster:popover-open { display: block }`: a browser without popovers never shows the window and never asks for the large file.
- The window is over everything, the menu included: `position: fixed; inset: 0`, no border, `touch-action: pinch-zoom`. The colours are tokens: `--poster-backdrop: rgb(0 0 0 / .92)`, `--poster-cross: rgb(255 255 255 / .18)`, the cross itself `--on-shade`; 44×44 at the top right, inside the safe areas.
- While it is open the page does not scroll (`html:has(.full-poster:popover-open) { overflow: hidden }`); after it, the page is at the same place and the focus is on the poster.
- In the card the window is in `card_body.html`, beside the menu «⋯», so a card drawn anew has a fresh one. In the «Просмотр» it is at the end of the page.

Checked on 2026-12-22 in Chromium with the real `style.css` at 375×812: the large file is asked for only after the press, Esc and a press at the bottom corner close it, the scroll and the focus come back.

### 5.3. What only the iPhone can show

The owner checks them; none has a cure without a script of our own:
- **Two fingers.** The picture enlarges with the page. After closing, the page may stay enlarged until the owner pinches it back.
- **The «back» gesture** with the poster open leaves the card instead of closing the poster (on Android, Chrome closes the poster).
- Whether Safari, too, asks for the large file only at the press.

What the owner finds a nuisance goes to `KNOWN_ISSUES.md`, not into a script.

## 6. The one way back

The question of the description: one way for the cards that part 3 does not have to rebuild. The answer has two halves, both in the new `app/web/way_back.py`.

**A card is named in the address:** `card=<number>`. It is the card from which this page was opened. A link from a card to another card, to a «Просмотр» or to the Поиск carries it. Only the number travels; the name comes from the base (`Tracker.title_card`) and is escaped by the template, so an address can lead nowhere else.

**A section is read from the `Referer`,** as now: the address of the page that held the link, with its filters, search and unfolded groups. The sections do not go into the address, since the Архив and «Входящие» change theirs without drawing their rows again.

**What part 3 must keep:** the address bar always holds the address of the section on the screen (`history`, as `HX-Replace-Url` and the pushed filters do today). Then the browser sends the right `Referer`, however the section was shown, and nothing here changes.

### 6.1. «‹» of a card

`way_back.of_card(request, card)` takes the first line that fits:

| # | The card was opened | «‹» | The memory |
|---|---|---|---|
| 1 | with `card=N`, N is in the list and is not this title | the name of N → `/titles/N` | as it was |
| 2 | by «‹»: the `Referer` is a page of ours whose own query has `card=<this title>` | the remembered section, else line 4 | as it was |
| 3 | from a section (`BACK_PAGES`) | its word → its address, as now | this address is remembered; with a `card=` in it (the Поиск opened from a card) the memory stays as it was |
| 4 | otherwise (a button of the bot, a typed address) | «‹ Список», or «‹ Архив» for a title there | forgotten |

- The memory is one address in the signed session (`card_section`): the last section a card was opened from. An address longer than 300 characters is not remembered.
- So the way «Список with filters → anime → film → ‹ → ‹» ends in the Список **with its filters** (an open question of idea 006).
- No loop: a card reached by «‹» shows a section (line 2), never a card.
- A remembered address is one the app itself read from a `Referer` by line 3, a path of `BACK_PAGES`; it is checked again when it is read.
- N deleted, malformed, or its card not readable (a warning in the log): line 1 does not fit.
- N deleted after the page was opened: the press opens «Тайтла нет», as any link to a title that is gone.
- A press on the card (a season, a score) draws only `#card`; the back bar stays. Its links are drawn anew with the number of this card. A plain form without HTMX comes back to `/titles/<n>` and the back bar then follows line 4: accepted.
- «‹ Входящие» keeps going to its unfolded item (`place_of`, moved here from `inbox.py`; `number_of` moves from `search.py` to `pages.py`, so no module goes round).

### 6.2. The bar

A long name is one line cut with «…» (`.back-link` may shrink, its words `text-overflow: ellipsis`); «⋯» keeps its place. The whole name is in the page for a screen reader. Checked at 375 px.

## 7. The links

### 7.1. «Продолжения», «Дополнения», «В списке», the line of an expansion

- In a row, the name and the date are one link (`<a class="row-text follow-link">`): the name in `--accent`, the date muted (look А). «Следить» or «В списке» at the right stay outside it.
- The title is in the list: its card with `card=<this card>`. It is not: its «Просмотр», `/search/preview?kind=<kind of the card>&id=<id of the row>&card=<this card>`.
- «В списке» and the link of «Дополнение к игре «…»» lead to the same cards as now, with `card=` too.

**The «Просмотр» opened from a card** — `card` is there and `q` is not:
- «‹ <name>» to the card; the menu marks «Список», as on a card.
- «Добавить в список» sends `card` with `from=preview`. Done, or already in the list: a 303 to the card with the usual notice («Добавлено в список: «…»», «Этот тайтл уже в списке»); the row there now says «В списке». Failed: back to this «Просмотр» with the notice, `card` kept.
- The source failed or knows nothing: the error card of today with the button «Назад в карточку».
- A suggestion that is a title of the list: the 303 to its card keeps `card=`.
- N not in the list: `card` is dropped, and the page is as today («‹ Поиск»).

### 7.2. «Фильмы франшизы»

**The row** is one link over its whole width: the name in bold; under it the year and «анонсирован» as now; under that «✓ В списке · <status>» in the words and look of the Поиск (the macro `in_list`); «›» at the right.
- In the list: the card with `card=<this card>`.
- Not in the list: the Поиск, `/search?kind=movie&q=<name>&card=<this card>`, the name cut to 100 characters (`search.cleaned`) and encoded.

**How a film is known in the list** — the pure `franchise_films.match`; the anime poller reads the titles of the kind «фильм» once, and only for an anime that has films:
1. The name is the same by `candidates.name_key`: the film's name against the name or the original name of the title.
2. The years agree:

| The film's year | The title's year | Agree |
|---|---|---|
| known | known | the same, or one apart (a premiere at the end of December) |
| known or not | not known on one side or on both | only if no known year is before this one: an announced film is not an old film of the same name |

3. One title fits: it is the film. Several fit: the one with exactly the same year, if it is the only such; else none.

Asked of TMDb on 2026-12-22 for the six films of the test base: five have the same Russian name and year in both sources; «Созданный в бездне: Тайна пробуждения. Часть 2» is not in TMDb yet. A film that TMDb names in another way has no «✓» and opens the Поиск: the owner sees it there, with «✓ В списке» if it was added.

This year is the owner's. A title in any status counts, the archive included. `MovieLine` gets `title_id` and `status` (None: not in the list). The bot's card and the export do not change.

### 7.3. The Поиск opened from a card

- `card=N` in its address, N in the list: the back bar «‹ <name of N>» at the top of the page, above the heading «Поиск» on the phone (a new block of `base.html` before the heading row). Without `card=` there is no back bar, as now.
- The number goes on as `inbox` does: a hidden field of the search form, `Forms.card`, `search_address`, `preview_address`, the forms of «Добавить» and «Убрать», `HX-Replace-Url`. So it survives typing, a change of the kind, «+» and «×».
- A «Просмотр» opened from this Поиск has both `q` and `card`: it says «‹ Поиск» and goes back, or adds, to the same Поиск, which still says «‹ <name>».
- A card opened from a row says «‹ Поиск» (6.1, line 3).
- **With an item of «Входящие»:** the two never come together from a link of ours. In an address written by hand `inbox` wins and `card` is dropped.
- The press on «Поиск» in the menu opens it without `card`.
- «Фильмы» becomes the remembered kind, as after any search.

## 8. What differs from the ideas

- 005: IGDB's `t_1080p_2x`, not `t_original` (5.1).
- 006: a film one year apart and an announced film with a year still ahead are known in the list (7.2); the idea left both to the spec. The way back keeps the filters of the Список (6.1). The line of an expansion follows the new rule: it costs one parameter.
- 011: a refusal is an exception, not a field of `ChangeResult` (2.2).

## 9. For the other parts

- **Part 2:** the row of «Трейлер» and «Обзоры» is the last thing of `.head-rest`, after the description. A card has at most two popovers more than the ones named here; the ids `full-poster` and `copied` are taken.
- **Part 3:** section 6, «What part 3 must keep»; the listeners of `copy.js` are on the document, so they work on a page put back.

## 10. Tests

| Ticket | Automated |
|---|---|
| 01 | `Pollers.released`: each kind out and not out, a broken film and a broken game not out with a warning, the reads do not grow with the titles. The marks: a film not out («Посмотрел», «Бросил»), a game not out (all three), a series with nothing out («Бросил») raise `NotReleased` and leave the status, the queue and the snapshots as they were; the «nothing changes» answers come first; out — as before. `event_actions`: the four types with and without `released`. The Лента: not out — no button; out — a button also at an older «Премьера перенесена»; out in the cinema with the digital date ahead — a button. A message and a summary: with and without the button; the day of `now=`. The bot: the pop-up, the keyboard untouched. The card and the Лента: the notice with and without HTMX. `test_web_css.py`: both properties on the four headings |
| 02 | Both names are spans with their exact text (quotes, «&», an emoji); one span when the names are equal; the year outside. `#copied` is hidden and outside `#card`. The rows of the five lists have no `data-copy-name`. `copy.js`: two jobs, no `eval`, no request, no storage. `poster_url` with `FULL_SIZE` for TMDb, IGDB, Shikimori on another site and none. The button and the window with a poster, neither without; the large picture is lazy; the ids are unique in the page |
| 03 | Every line of 6.1, with N gone, malformed, equal to the title, and unreadable; the filters after card → card → «‹»; no loop between two cards that link to each other; a name with markup escaped; the old back links unchanged. The links of a row for a title in the list and not. The look with `card`: the bar, the add, an add of a title already there, a failed add, a failed source, the 303 to a card |
| 04 | `franchise_films.match`: every row of the table, case and punctuation, two titles, a title of another kind, the archive. The row's link and its words; the address with «&», quotes and Cyrillic. The Поиск with `card`: the bar, the suggestions, a change of the kind, «+», «×», the look and back; `inbox` with `card`; without `card` no bar |

By hand in a browser, by the session, over `http://localhost` and `http://127.0.0.1` (both count as secure) and the old way with `isSecureContext` switched off for the test: copying, the selection by a drag, the keyboard, the notice, the poster.

By the owner: section «Owner check» of each ticket. On the NAS after «ОК»: copying by the domain and at the home address, where the old way really works.

## 11. Docs

- `CONTEXT.md`: «Вышло» (the status buttons follow it everywhere, the core refuses a mark), «Карточка», «Просмотр», «Поиск» (the back bar, the links), «Плашка» (the notice of a copy), «Постер на весь экран» (in code).
- `docs/coding-standards.md`: rule 7 (`Pollers.released` as the one place of «Вышло»; `franchise_films` among the pure modules), rule 12.
- `KNOWN_ISSUES.md`: KI-106 fixed.
- Docstrings of the changed modules, then `tools\code_map.py`; `docs/tests-map.md`.
- The ideas' status is already «taken in».

## 12. Tickets

| # | Ticket | Complexity | Blocked by |
|---|---|---|---|
| 01 | Status buttons only for what is out; the folding headings (KI-106) | complex | — |
| 02 | A press on a name copies it; the full-screen poster | medium | — |
| 03 | The one way back; links of «Продолжения» and «Дополнения» | complex | — |
| 04 | «Фильмы франшизы» as links; the Поиск opened from a card | medium | 03 |

They are done in this order.
