# 10: «Выход» and «По выходу» — what is out, the next release as a date at the right of every row

Status: in review
Complexity: complex (new data from every poller in one read per kind, the same rule as the card's `released`, a new order with three parts, the words of the pill)
Blocked by: 09

Spec: `../spec-4-list.md`, sections 1 (the rows of 10), 2.5 (the row «Выход», «По выходу» in the order row), 2.6 (the date pill), 3.1 (`out`, `order=release`), 4, 6 (the rows that name «Вышло», the pill or «По выходу»), the «Releases» line of 7, 8 («Вышло», «Ближайший выход», «По выходу»). Mockups: `../mockups/list-chosen.html` (the row «Выход», the date pill on every row, «По выходу»).

Terms — `CONTEXT.md` («Список», «Лента», blocks, «Примерная дата», «Мои платформы»). ADRs to read: 0004. Standards — rules 2, 5, 6, 7, 10, 11.

## What to do

1. **One rule of «вышло» per kind** (4.1): the card's `released` of `movie.py`, `seasonal.py` and `game.py` (`game_rows.is_out`) goes through one function per kind, which `list_releases` calls too.
2. **`Poller.list_releases(session, titles, basis)`** (4.2): `Released(out, last_day)` for the titles of the kind in one read; the base answers not out and no day.
3. **`app/tracker/list_releases.py`** (new, pure): the next release from the feed pieces (4.3), the key of «По выходу» (4.4), the words of the pill (4.5, the new short forms in `moment_words`).
4. **`listing._list_titles`**: one `FeedBasis` (the zone read here, rule 2), `list_releases` and `feed` of each kind once for the found titles; `ListOrder.RELEASE`; `TitleSummary.released`, `when`, `when_rough`. `core.py` does not change.
5. **The web**: `out=yes|no` in `list_filters` with its counts and chip; «По выходу» in the order row; `Row.when`, `when_rough` and the pill in `row_tail` on every row.
6. **Docs** (section 8): `CONTEXT.md`; the docstrings of `results.py`, `listing.py`, `list_releases.py`, `moment_words.py`, the pollers, `list_filters.py`, `title_rows.py`, then `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] The row «Выход» «Все · Вышло · Не вышло» with counts; «Вышло» of a title is exactly its card's status buttons showing.
- [ ] «По выходу» orders by 4.4; the date pill stands on every row with a next release, in every order, worded by 4.5.
- [ ] The reads of the list do not grow with the titles.
- [ ] The tests of the «Releases» line of spec 7 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Releases» line of spec section 7.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Список». At the right of the rows of titles that are still to come — a date: blue for an exact day («завтра», «18 дек», «12 мар 2027»), grey for an approximate one («янв 2027», «2028»). The same date as the first one the title has in the Лента.
2. Press the filter icon: a new row «Выход» — «Все · Вышло · Не вышло» with numbers. Press «Игры», «Хочу», then «Вышло»: only games you want to play that are already out. Open one: its card has the button «Начал играть».
3. Press «Не вышло» instead: games not out; their cards have no «Начал играть».
4. In «Сортировка» press «По выходу»: on top what comes out soonest, the exact dates before «янв 2027» of the same month; then the titles already out without anything ahead (the latest first); at the very end those without any date.
5. Close the panel: chips «Игры ×» «Хочу ×» «Не вышло ×» «По выходу ×» — if they do not fit, the line moves sideways with a finger, it does not wrap.

«Не так»: a date at the right that the Лента does not have, «Вышло» on a title whose card has no status buttons, a title out yesterday sorted below one out a year ago.
