# 16: The Архив in the new look — seven groupings, groups that fold, the search card of the Список

Status: in review
Complexity: complex (the page is rebuilt: two new pure modules, the pieces of the Список shared without changing it, folds kept in the address, out-of-band answers of HTMX)
Blocked by: —

Spec: `../spec-7-archive.md`. Sections: 1 (the rows of 16), 2–6, 8, 9, the part «Ticket 16» of 10, 11. Of `../spec-4-list.md`: 2.3–2.5 and 3.3–3.5 (the search card).

Mockup: `../mockups/archive-chosen.html` (the score buttons and the list of scores there are ticket 17's).

Terms: `CONTEXT.md` («Архив», «Жанр», «Оценка», «Список»). ADRs: 0004, 0020. Standards: rules 2, 5, 6, 10, 11, 12.

## What to do

1. **The core**: `TitleSummary.genres` and `.since`; `genres.names_of`; `Tracker.genres` and the `genre` argument of `list_titles` go.
2. **Shared pieces**: `Addresses`, `Chip` and the hiding of zero links to `filters.py`; `title_list_parts.html` → `search_card.html` with the rows of filters given by the page. The Список looks and works as before.
3. **`archive_filters.py`** (new, pure): section 3.
4. **`archive_groups.py`** (new, pure): the seven groupings of 4.2 and the rule of unfolded groups of 4.3.
5. **`archive.py`**: the page, `/archive/results`, `archive_fold`; one asking of the core.
6. **Templates and `style.css`**: the strip, the groups, the row of section 5, the empty cards; the old rules and macros nobody uses go.
7. **Docs**: section 11, the parts of 16.

## Done when

- [ ] The page matches the reference at 375 and 1280 px in both themes (the score as bold text).
- [ ] Each grouping gives the groups of 4.2; the Архив opens by date with the first group unfolded.
- [ ] The strip keeps its scroll after a press (seen in the browser).
- [ ] «‹ Архив» of a card returns to the same grouping with the same groups unfolded.
- [ ] The filters, the counts, the chips and the search work as in the Список; the Список is unchanged.
- [ ] The tests of spec 10 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 16» of spec section 10.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Архив» on the phone. Under the search stands a line of words: «По дате», «По оценке», «По жанру» and so on. «По дате» is blue. Below are cards with months; the first one is unfolded, the rest are folded.
2. Press the heading of another month: it unfolds. Press again: it folds.
3. Look at a row: the name in bold, under it the year and the genres; at the right the score (if there is one) and the day under it. Only a dropped title has the word «Бросил».
4. Press «По жанру», then «Фантастика»: the best scores stand at the top. Move the line of words sideways with a finger and press «По году», «По алфавиту»: the line stays where you moved it.
5. In «По жанру» with «Фантастика» unfolded press a film, then «‹ Архив» at the top: the page is by genre again and «Фантастика» is unfolded.
6. Press the icon with three lines: «Тип», «Жанр», «Статус» with numbers. Press «Фильмы»: only films stay in the groups. Remove the filter by «×» on the small chip.
7. Type «дюна» in the field: the groups with what was found are unfolded.

«Не так» looks like:
- the page does not open by date;
- the line of words jumps back to the start after a press;
- after «‹ Архив» everything is folded again;
- the Список looks different from before.
