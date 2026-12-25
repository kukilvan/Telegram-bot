# 05: Pages, second half: the card, «Входящие», Settings, the copies, the CSV

Status: in review
Complexity: medium
Blocked by: 01, 04

Spec: `../spec.md`, sections 3, 3.2 (CSV), 7, 8.1, 8.2. ADRs: 0020, 0016 (ZoG), 0023, 0026. Words: `docs/english-texts.md`.

After this ticket every page speaks the language of now, the CSV too. Only the scripts and the start are left (06) and the choice in Settings (07).

## What to do

1. **Split first** `tracker/settings_store.py` (398 lines) and any other core module that would pass 400.
2. Templates: `card.html`, `card_body.html`, `trailer_link.html`, `store_link.html` if it has words, `inbox.html`, `inbox_item.html`, `inbox_removed.html`, `settings.html`, `settings_pieces.html`, `settings_saved.html` if it has words, `settings_copies.html`, `settings_wishlist.html`.
3. Web modules: `card.py`, `card_blocks.py`, `inbox.py`, `settings.py`, `settings_sections.py`, `settings_sign_in.py`, `settings_wishlist.py`, `address_line.py`, `drive_sign_in.py` if it has words.
4. Core modules: `status_notes.py`, `game_rows.py`, `price_rows.py`, `pollers/game_russian.py`, `pollers/game_zog.py`, `zog_page.py`, `settings_store.py` and its new parts, `wishlist.py`, `wishlist_rows.py`, `drive_rows.py`, `backup_rows.py`, `export_rows.py`.
5. CSV (3.2): in English the header is Name, Original name, Type, Status, Score, Year, Added, Finished, the separator a comma; the rest as now. The JSON export does not change.
6. The part «Русский язык» of a game is shown and told in English words (spec 7).
7. Take these files out of the list «not yet done» (after this only the scripts and start remain); new words to `docs/english-texts.md`.

## Done when

- [ ] Every block of the card of a film, a series, an anime and a game, «Входящие», each section of Settings with its errors, the wishlist, the library and the copies are English with no Russian letter but data.
- [ ] The CSV is as in point 5 and opens with each value in its column; the Russian one is as before.
- [ ] No sideways scroll at 375 px.
- [ ] The Russian did not change by a letter; the full suite is green but for the two known failures; pyflakes is clean; no core module over 400 lines.

## Tests to add

The card of each kind, «Входящие», the Settings (each group, its error texts, HTMX and not) and the CSV in English.

## Owner check

`APP_LANGUAGE=en` is in the PC's `.env`. `http://localhost:8080`.

1. Open the cards of a film, a series, an anime and a game: every heading, button, date and line is English; the names, descriptions and genres stay Russian — expected.
2. «Inbox»: the items, their buttons and the dates are English.
3. «Settings», each section: the words, the hints, a wrong value (for example the hour of the summary «25:00»), «Saved».
4. «Export» → CSV: opens with English headings and commas; in Excel with Russian settings each row may stand in one column — expected (spec 12).
5. Narrow window: nothing runs out.

«Не так» looks like: a Russian word of the interface; a number or date glued wrongly; a CSV whose values shift.

Russian is checked after «ОК» and the update on the NAS: a card of each kind, Settings and the CSV as before.

## For the session

Read the table of `tools/texts.py` once more, apart from the code (spec 8.2).
