# 09: The Список in the new look — the search card, filters behind an icon with counts, rows «год · статус», «⋯»

Status: in review
Complexity: complex (the page is rebuilt: a new web module of filters and counts, the panel by a CSS checkbox, out-of-band answers of HTMX, the mode of choosing kept)
Blocked by: —

Spec: `../spec-4-list.md`, sections 1 (the rows of 09), 2 (without the date pill and the row «Выход»), 3 (without `out` and `release`), 5, 6 (the rows that do not name «Вышло», the pill or «По выходу»), the «The page» line of 7, 8 (code map, «Список», «Interface»). Mockups: `../mockups/list-chosen.html` (the reference; the date pills and the row «Выход» there are ticket 10's).

Terms — `CONTEXT.md` («Список», «Interface», «Statuses and archive»). ADRs to read: 0004, 0020. Standards — rules 6, 10, 11, 12.

## What to do

1. **`app/web/list_filters.py`** (new, pure web): `Filters` (from `title_list.py`), its address, the rows of links with their counts (3.3) and the zero links hidden (2.5), the chips of the chosen with their reset addresses (2.4), the badge (3.4), the rows to show — all from one list of `TitleSummary` (3.2). `Link` gets `count: int | None`.
2. **`title_list.py`**: the routes only; the page and `/list/results` ask `list_titles(query=q, order=order)` once (3.2); every answer of `/list/results` carries the out-of-band pieces (3.5).
3. **Templates**: `base.html` — the block `heading_side` and the class that keeps the heading row seen on the PC (2.2); `title_list.html` — «⋯» and the popover `#list-menu`, the search card with the checkbox `list-filters-open`, the field, «Найти», the icon with its badge, the line of the chosen, the panel; `title_list_results.html` — the rows card, the empty cards, the mode of choosing (hint line, check boxes, the bar card); `macros.html` — `filter_row` with counts, `row_tail` (score, deal; the pill is ticket 10's), `title_main` without the kind's icon before the name; `icons.html` — `filter`.
4. **`title_rows.py`**: the line under the name «год · статус» (2.6).
5. **`style.css`**: section 5; the old `.shown` and list row rules go (a search shows what else used them — the Архив keeps its look).
6. **Docs** (section 8): `CONTEXT.md` «Список» and «Interface»; the docstrings of `title_list.py`, `list_filters.py`, `title_rows.py`, then `tools\code_map.py`; «Not Python» of the code map; rule 10 in `docs/coding-standards.md`; `docs/tests-map.md`.

## Done when

- [ ] The page matches the reference at 375 and 1280 px in both themes, without the date pill and the row «Выход».
- [ ] The panel opens by the icon without a script and stays open after a press inside it; the PC shows it always.
- [ ] Counts and hidden zeros by 3.3 and 2.5; the badge and the chips by 3.4; a chip resets its row.
- [ ] «Выбрать и удалить несколько» in «⋯» leads to the mode of choosing; the deletion works as today.
- [ ] No «Показано»; the three empty cards.
- [ ] The tests of the «The page» line of spec 7 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «The page» line of spec section 7.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. On the phone (or the browser on the PC made narrow), open «Список». At the top «Список» and «⋯» at the right; under it a card: the field «Название», the button «Найти» and a square icon with three lines. No line «Показано N тайтлов». Each row: the poster, the name in bold (no small icon before it), under it grey «2026 · Хочу посмотреть»; at the right only the score and a green «−45 %» where there is a discount.
2. Press the icon: three rows open (the fourth, «Выход», comes with ticket 10): «Тип», «Статус», «Сортировка», each word with a number («Хочу 31»). Press «Игры»: the panel stays open, the numbers change, «Жду новый сезон», «Досмотреть», «Посмотрел», «Бросил» disappear. Press «Хочу».
3. Press the icon again to close the panel: under the field two small chips «Игры ×» «Хочу ×» in one line; the icon is blue with «2». Press «×» on «Хочу»: only games remain, of every status.
4. Type «ведьм» in the field: the list and the numbers follow the letters.
5. Press «⋯» → «Выбрать и удалить несколько»: squares at the left of the rows, the line «Отметьте тайтлы, которые удалить», under the list «Удалить выбранные (0)» and «Отмена». Tick one, then «Отмена» (do not delete).
6. On the PC (wide window): the rows of filters are always open, no icon, no chips; «Список» and «⋯» are seen above the card.

«Не так»: the filters overlapping the list, chips in two lines, a press in the open panel closing it, «Показано» anywhere, a row without «год · статус».
