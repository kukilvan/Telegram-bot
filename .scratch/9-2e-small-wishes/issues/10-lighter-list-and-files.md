# 10: The Список is read once; the style, the scripts and the covers are lighter

Status: in review
Complexity: medium
Blocked by: 09

Spec: `../spec-3-sections.md`, sections 2 (the Список, the style), 4, 5, 6, 8, 10 (10), 11. Standards: rules 2, 7, 9, 12.

## What to do

1. `storage.load_seasons_of` reads the episodes as plain columns (4).
2. `Poller.read_seasons`, the optional argument of `feed` and `list_releases`, one asking per kind in `Listing._list_titles` (4).
3. `/static/` with the current fingerprint is kept for a year; `htmx.min.js` by `static_address` (5).
4. `LIST_SIZE.igdb` = `t_cover_small_2x` (6).
5. The time of `/list` and `/` on a copy of the test base before and after, written into this ticket.
6. Docstrings, the code map, the tests map.
7. After «ОК» and the update of the NAS: the measurement of section 8, written under «After» in the spec.

## Measured (2026-12-23, the PC, a copy of the test base: 61 titles)

The web app on the copy (`TestClient`, signed in), the median of 30 answers.

| Page | Before, ms | After, ms |
|---|---|---|
| `/list` | 36 | 26 |
| `/` | 23 | 23 |

The Лента already read the seasons once. What the list (every order) and the feed of the core give on the copy is the same before and after; the two pages differ only in the address of HTMX and the size of the IGDB covers.

## Done when

- [ ] The rows of the Список, their order, pills and counts are those of before.
- [ ] The Список reads the episodes of a kind once.
- [ ] The answer of `/static/style.css?v=<current>` has `immutable`, of an old `v` it has not.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 10 of spec section 10.

## Owner check

`http://localhost:8080`, on the PC.

1. Список: the rows, the dates at the right and the numbers of the filters are the same as before (compare with the real tracker by eye: the test base has other titles, so look for what is empty or odd).
2. Список → «По выходу»: the nearest release is the first.
3. Список → «Игры»: the covers are there and sharp.
4. The Лента: the three blocks as before.

«Не так» looks like: a title without its date or in a wrong place; a page without its style; a blurred cover.
