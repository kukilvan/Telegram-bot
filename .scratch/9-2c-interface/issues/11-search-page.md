# 11: The Поиск in the new look — the segments under the field, rows that say what they are, «+» in place, «×»

Status: in review
Complexity: complex (the page is rebuilt, «Добавить» answers in place with pieces out of band, a new route «Убрать» with a memory in the session, the core gives the status and «выйдет …» of each suggestion)
Blocked by: —

Spec: `../spec-5-search.md`. This ticket needs these sections of it:
- 1 (the rows of 11);
- 2, 3 and 5;
- 6 without the look;
- 7 (the rows that do not name the look);
- the «page and rows» and «core» lines of 8;
- 9 («Поиск», code map).

Mockups: `../mockups/search-chosen.html`, the reference (the page of the look there is ticket 12's).

Terms come from `CONTEXT.md` («Поиск», «Входящие», «Interface»). ADRs to read: 0004 and 0020. Standards: rules 2, 3, 6, 10 and 12.

## What to do

1. **The core.**
   - `Suggestion` gets `status` and `ahead`.
   - `Titles.look_up` fills them in one session (3.3): the statuses of the known ids, and the zone read once.
   - `moment_words.release_ahead(released, today)` (3.3).
   - `AddResult.name` (5.1).
   - `core.py` does not change.
2. **`search.py`**:
   - the page and the fragment;
   - «Добавить» answering in place with HTMX, or a 303 to the search without it and for `from=preview` (5.1);
   - the notices of 5.1;
   - `search_added` in the session (5.2);
   - `POST /search/remove` (5.3).
3. **Templates**:
   - `search.html`: the place `#search-notice`, the search card of 2.2 with the segments and the line of «Входящие»;
   - `suggestions.html`: the rows card or the hint card, each row with its empty place `in-<kind>-<id>`;
   - `macros.html`: `suggestion_row` and `suggestion_side`;
   - `icons.html`: the drawing `plus`.

   Until ticket 12 the main part of a row not in the list is no link.
4. **`style.css`**: section 6 without the look. The old search rules go; a search shows what else used them.
5. **Docs** (section 9):
   - `CONTEXT.md` «Поиск»;
   - the docstrings of `search.py`, `titles.py`, `results.py` and `moment_words.py`, then `tools\code_map.py`;
   - «Not Python» of the code map;
   - `docs/tests-map.md`.

## Done when

- [x] The page matches the reference at 375 and 1280 px in both themes, without the look.
- [x] The segments sit under the field, and a press on one asks at once.
- [x] A row shows its line, platforms and «✓ В списке · статус» by 3.1.
- [x] «+» («Добавить») keeps the page: the side becomes «×» («Убрать»), and the line and the notice come.
- [x] «Убрать» deletes only a title of `search_added`, without a question; anything else is refused.
- [x] The search from «Входящие»: the line, «Это оно», and the item deleted by an add.
- [x] The tests of the «page and rows» and «core» lines of spec 8 pass. pyflakes is clean, the code map is rebuilt, and the full suite is green.

## Tests to add

The «page and rows» and «core» lines of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. On the phone (or a narrow browser window on the PC), open «Поиск» (the magnifier in the bottom bar).
   - At the top is «Поиск».
   - Under it is a card: the field «Название» with «Найти», and under the field one bar «Фильмы · Сериалы · Аниме · Игры» with one part white.
   - Under the card: «Наберите название по-русски или по-английски — подсказки появятся сами.»
2. Choose «Фильмы» and type «дюна».
   - Rows come: the name in bold, under it grey «Dune · 2021». A film not out yet shows «… · выйдет …».
   - At the right of a row is a round blue «+».
   - A film already in your list has a blue line «✓ В списке · <статус>» and «›» instead of the button.
3. Press «+» at a film you do not have.
   - The page stays.
   - At the top «Добавлено в список: «…»» appears for a few seconds.
   - The row gets «✓ В списке · Хочу посмотреть», and its «+» becomes a round «×» with a red ring.
4. Press «×».
   - «Убрано из списка: «…»».
   - The row has «+» again.
   - The film is not in «Список».
5. Choose «Игры» and type «hollow».
   - Under the bar is the grey line about English.
   - The rows show the platforms («ПК, PS5…»).
6. Press a row of a title that is in your list: its card opens, with «‹ Поиск» at the top. Press it to come back.

«Не так» looks like:
- the bar of types above the field;
- a wide button under every row;
- the card opening after «+»;
- «×» asking a question;
- a row without its grey line.
