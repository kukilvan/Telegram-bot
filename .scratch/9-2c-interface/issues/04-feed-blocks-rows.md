# 04: The Лента in style Р3 — blocks that fold, date lines, rows as cards, the event line of «Недавно»

Status: in review
Complexity: complex (a core change in the rows of «Недавно» with a rule over every message form, a template and stylesheet rewrite by an accepted mockup, many tests to move)
Blocked by: —

Spec: `../spec-2-feed.md`, sections 1 (without the rows of `rough` and `LaterGroup`: they are ticket 05), 2.1–2.3, 3.1, 3.2, 4, 5, 6, the rows of 7 that do not name the cookie or «Позже» groups, the «Core» and «Web of the blocks and rows» lines of 8, and 9. Mockups:
- `../mockups/feed-chosen.html` — the reference (the menu there is the app's; it does not change);
- `../mockups/feed-recent-rows.html` (Н2, К-в) and `../mockups/feed-separation.html` (Р3) — the variants the owner chose from.

Terms — `CONTEXT.md` («Лента»: the blocks are `upcoming`, `later`, `recent`; `part` is a season's part, never a block). ADRs to read: 0004 (HTMX and CSS), 0020 (no new script). Standards — rules 5, 7, 10, 11, 12.

## What to do

Work in this order; each step leaves the suite green.

1. **The event line in the core** (4.3). In `feed_rows`: `event_line(text, names)` by the five steps of 4.3; `RecentRow` gets `event` and loses `headline` and `details`; `_recent_row` builds `event` from the unit's text with the payload's `name` (if any) and the title's name. In `feed_released`: a row from the schedule gets «what · grey reason». Update `test_tracker_feed`, `test_tracker_feed_released`, `test_web_feed_follow_ups` for the new field; add the tests of the table of 4.3.
2. **Words of a day** (3.1, 3.2): `format_weekday_day`, `weekday_name` and `format_short_day` in `moment_words`, with their tests (`format_short_day` is drawn only from ticket 05, but its home and test are here).
3. **The view** (`app/web/feed.py`). Drop `Line.text`/`details`/`when` as they are and give each row what the template draws: the address, the poster, the icon, the name, the line, the pill (3.2: «17:30», the hour of the event; «Позже» keeps today's full or approximate date in its pill until ticket 05), `watched`, `follow`. Each day gets its big and small words (3.1). Each block gets its count (2.2, `titles_word` for «Позже») and whether it is open: the defaults of 2.3, and «Недавно» open in the answer to a press (`_pressed`). Keep the docstring's first sentence the line of the code map.
4. **The templates.** `feed.html` loses the `card` section. `feed_body.html`: the notice, then the three blocks with the markup of 2.2 (box, `h2` with the label, count, `icon("chevron")`, body), the date lines `h3.feed-day` (big and small), the rows `li.feed-row` (4.1–4.4), the empty states of section 6. The fold box has **no `hx-*` attributes yet**: ticket 05 adds them with the route. Add the `chevron` drawing to `icons.html` (`<path d="m6 9 6 6 6-6"/>`).
5. **The style** (section 5). Remove the old feed rules (5.4); add the block, the heading card with its colour strip, the fold by `:checked`, the focus outline, the date lines, the row cards, the side, the pill, the empty card, both themes and reduced motion. The phone rules of `.title-row`/`.row-action` must not reach the feed.
6. **Docs** (section 9): `CONTEXT.md` «Лента» (the fold and the event line; the memory and the groups come with 05); the docstrings, then `.venv\Scripts\python.exe tools\code_map.py`; «Not Python» of `docs/code-map.md` for `feed_body.html` and `chevron`; `docs/tests-map.md`.

## Done when

- [x] The Лента matches `feed-chosen.html` in both themes at 375 and 1280 px, except what ticket 05 adds: «Позже» is one list without date lines, and nothing is remembered (every opening: «Недавно» folded, «Скоро» open, «Позже» folded).
- [x] A press on a block's heading folds and unfolds it, by mouse, by finger and by keyboard (Tab, Space); the chevron turns.
- [x] A row of «Недавно» shows the title's name and one event line, the hour above the secondary button; «В списке» with the check icon.
- [x] «Посмотрел» and «Следить» work as before and the answer shows «Недавно» open.
- [x] The empty states of section 6 (seen with a copy of the base or the tests).
- [x] No sideways scroll at 320 px; no control under 44 px.
- [x] The tests of the «Core» and «Web of the blocks and rows» lines of section 8 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Core» and «Web of the blocks and rows» lines of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line. In the browser on the PC, `http://localhost:8080`, signed in, open «Лента»:

1. Under the heading there are three separate white cards with a colour strip at the left and at the bottom: «Недавно» (violet), «Скоро» (blue), «Позже» (grey). «Скоро» is open, the other two show only their heading and the number («5 за неделю», «7 за 14 дней», «12 тайтлов»).
2. Press the heading «Недавно»: it opens. Each title is its own white card. Above the titles of each day stands a coloured line: «СЕГОДНЯ пт, 5 декабря», «ВЧЕРА …», then the day of the week. In each card — the title's name in bold and, under it, one line of what happened («Вышла серия 5 из 10») without the name repeated; at the right — the hour when the tracker found it.
3. Where there is «Посмотрел» or «Следить», the button is light blue, under the hour. Press «Посмотрел» on a film (if there is one): the button disappears, «Недавно» stays open.
4. Press «Недавно» again: it folds. Reload the page (F5): «Недавно» is folded again — remembering comes with the next ticket.
5. Narrow the window to a phone (or F12 → a phone): the cards fit, nothing sticks out to the right, the buttons are not as wide as the screen.
6. In Windows, turn on the dark theme (Параметры → Персонализация → Цвета → «Тёмный») and reload: the cards are dark with a thin border, the text light.

«Не так»: the titles in one big white card as before, the name repeated in the line under it, a button as wide as the screen on the phone, a page that scrolls sideways.
