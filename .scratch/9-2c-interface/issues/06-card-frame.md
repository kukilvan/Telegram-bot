# 06: The frame of the card — the back bar and «⋯», the cover, the blocks as cards, the actions at the bottom

Status: in review
Complexity: complex (a new layout of the whole card for four kinds, two popovers, a new field of the card from the core)
Blocked by: —

Spec: `../spec-3-card.md`, sections 1, 2.1–2.5, 2.7–2.9, 3.1 (`source` only), 3.2, 3.3 (TMDb and Shikimori; not IGDB), 4.2, 6, 7, the «Frame of the card» line of 8, and 9 (the «Interface» entry of `CONTEXT.md`, the code map). Mockup: `../mockups/card-chosen.html` (the series and the film frames, the menu and the question; the game frames show what 07 adds to the blocks).

Terms — `CONTEXT.md` (statuses, «Карточка», «Архив»). ADRs to read: 0004, 0020. Standards — rules 5, 6, 7, 10, 11, 12.

## What to do

1. **Core.** `TitleCard.source: SourceRef | None` (`cards.SourceRef(key, external_id, url)`), filled in `listing._title_card` from the external id of the kind's own source (3.2). `cards.season_parts(row, tz)` (2.4). `core.py` stays as it is.
2. **Web view** (`card.py`, `card_blocks.py`): the back link's word from `menu.SECTIONS` (2.2); `card_blocks.source_link` for `tmdb_movie`, `tmdb_tv`, `shikimori` (3.3; IGDB is ticket 07); `overview_folds` (2.3.1); `SeasonLine` with `label`, `detail`, `pill`; the «посмотрено M из N» count; the main button of 2.7; the status class and its drawing (4.2; the word stays today's `STATUS_LABELS` until 08); block codes for the colour marks (2.9).
3. **Templates.** `card.html`: the back bar instead of `p.back`. `card_body.html`: `#card` as a plain wrapper; the head card with the cover (2.3); «Сезоны», «Фильмы франшизы», «Выход» as block cards (2.4, 2.5); the game blocks and the follow blocks wrapped as block cards with their dots, their insides unchanged (07 redoes them); the actions card (2.7); the menu and the question popovers (2.8); `details.delete` goes.
4. **Icons** (`icons.html`): `back`, `more`, `external`, `trash`, `bookmark`, `play`, `clock`, `pause`, `cross` (4.2 gives the status drawings; the others in the mockup's look: a left chevron, three dots, a box with an arrow, a bin).
5. **Style** (section 6): the tokens of 2.9 and 4.2 in both theme blocks; the sticky bar, the cover, the head, block cards, rows, check boxes, pills, the actions card, the two popovers; the old card rules go (search first that nothing else uses them).
6. **Docs** (section 9): `CONTEXT.md` «Interface»; the docstrings of `card.py`, `card_blocks.py`, `cards.py`, `listing.py`, then `tools\code_map.py` («Not Python»: `card.html`, `card_body.html`, the new drawings); `docs/tests-map.md`.

## Done when

- [x] Every kind's card (film «Хочу» and «Просмотрено», series, anime, game) draws as the mockup at 375 and 1280 px, light and dark.
- [x] «‹ <page>» names the page of the `Referer` by 2.2; the bar stays at the top while scrolling.
- [x] «⋯» opens the menu; «Открыть в TMDb / Shikimori» opens the title's page in a new tab; «Удалить» opens the question; «Отмена» and a press outside close; «Да, удалить» deletes as today.
- [x] A description over 240 characters is folded with «Ещё».
- [x] Every press of today (marks, scores, «Отметить все вышедшие», status buttons, «Следить», ZoG) still answers with the whole fresh card.
- [x] The tests of the «Frame of the card» line of 8 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Frame of the card» line of spec section 8; update `test_web_card`, `test_web_card_status`, `test_web_card_scores` and the game card tests to the new markup.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. In the browser on the PC, `http://localhost:8080`, signed in, open «Список» and press any series. On top: «‹ Список» at the left and «⋯» at the right; under them the blurred band of the poster with the poster and the name over it; the status in a coloured pill; «Сезоны» as a separate card with «посмотрено M из N»; the buttons in the last card.
2. Scroll down: the line with «‹ Список» and «⋯» stays at the top.
3. Press «⋯»: a small menu «Открыть в TMDb» and «Удалить». Press «Открыть в TMDb»: the series' page on TMDb opens in a new tab. Back on the card, press «⋯» → «Удалить»: the question «Удалить «…» со всеми сезонами и событиями?» with «Да, удалить» and «Отмена». Press «Отмена»: the question closes, nothing is deleted.
4. Open a film from «Лента»: on top «‹ Лента»; the block «Выход» with two rows; press «‹ Лента» — you are back on the Лента.
5. Open an anime: «⋯» shows «Открыть в Shikimori». A long description ends with «Ещё»; press it — the whole text shows.
6. Tick or untick a season and choose a score: the card updates in place, as before.

«Не так»: the old «← Назад» link above one big card; a red «Удалить» at the bottom; the menu does not open or does not close; a season tick reloads the whole page to the top.
