# 05: The Лента remembers its blocks on each device; «Позже» grouped by month, quarter and year

Status: in review
Complexity: medium (one route with a cookie and a small core change of approximate dates into groups, both with clear rules)
Blocked by: 04

Spec: `../spec-2-feed.md`, sections 1 (the rows of `rough`, `LaterGroup` and `POST /feed/blocks/{block}`), 2.4, 3.2 (the pill of «Позже»), 3.3, the rows of 7 about the cookie and «Позже», the «Memory and «Позже»» line of 8, and 9. Mockup: `../mockups/feed-chosen.html` (the groups of «Позже»: «Декабрь 2026», «Январь 2027», «Март 2027» with a month-only row, «1 квартал 2027», «2027 год»).

Terms — `CONTEXT.md` («Лента»; `part` is a season's part, the blocks are blocks). ADRs to read: 0004. Standards — rules 5, 7, 10, 11, 12.

## What to do

1. **`rough` instead of `when`** (3.3, «Why `rough`»). `Piece.when` and `UpcomingRow.when` become `rough: ReleaseDate | None`; `season_pieces`, `franchise_pieces` and `game_rows.feed_pieces` hand the `ReleaseDate` they hold; `_rows` and `upcoming` key on `rough`. Update the tests that read `when` (`test_tracker_feed`, `test_tracker_game_feed_card`) to `rough` / `rough.label`.
2. **Groups of «Позже»** (3.3). `later_groups` and `LaterGroup(label, year, rows)` in `feed_rows`, with the order of groups and of rows and the words of the table; `Feed.later` holds the groups. `core.py` stays as it is (no new import there).
3. **The web of «Позже».** The date lines from the groups (big `label`, small `year`); the pill «9 янв» (`format_short_day`, added by ticket 04) for an exact row, none for an approximate one; the count «N тайтлов» over the rows of all groups.
4. **The memory** (2.4). `POST /feed/blocks/{block}` in `app/web/feed.py`: `204`, the cookie `feed_blocks` with its value and attributes (`Secure` by `proxy.is_https`), `404` for an unknown block. The reading of the cookie for the page and for every answer that draws the feed; a press keeps «Недавно» open over the cookie. Add to each fold box `hx-post="/feed/blocks/<block>"`, `hx-trigger="change"`, `hx-swap="none"` (2.2).
5. **Docs** (section 9): `CONTEXT.md` «Лента» (the memory per device, the groups of «Позже»); the docstrings of `feed_rows.py`, `game_rows.py` if changed, `app/web/feed.py`, then `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] Fold or unfold a block, reload: it opens as left; another browser keeps its own.
- [ ] A press of «Посмотрел» or «Следить» leaves «Недавно» open and the other blocks as stored.
- [ ] «Позже» shows the groups of the mockup: months with a day pill for exact dates, months without a pill for month-only dates, quarters and years after them in the order of 3.3.
- [ ] Every case of section 7 about the cookie and «Позже» behaves as written.
- [ ] The tests of the «Memory and «Позже»» line of section 8 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Memory and «Позже»» line of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. In the browser on the PC, `http://localhost:8080`, signed in, open «Лента». Open «Позже». The titles stand under lines like «ЯНВАРЬ 2027», «1 КВАРТАЛ 2027», «2027 ГОД»; a title with a known day has the day at the right («9 янв»); one known only by month, quarter or year has nothing at the right.
2. Open «Недавно», fold «Скоро». Reload the page (F5): «Недавно» is open, «Скоро» folded, «Позже» open — as you left them.
3. Close the browser tab and open `http://localhost:8080` again: the same.
4. Open the same address in another browser on the PC (Edge if you use Chrome, or the other way round) and sign in: there the Лента opens as at the first time («Недавно» folded, «Скоро» open, «Позже» folded) — each browser keeps its own. The phone is checked the same way on the NAS after «ОК».

«Не так»: after a reload the blocks are back to «Недавно» folded and «Скоро» open; «Позже» as one long list without month lines; a month-only title with a day at the right.
