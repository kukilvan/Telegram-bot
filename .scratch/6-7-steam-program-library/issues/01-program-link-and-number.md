# 01: The link that opens the program, the right number of a game with several

Status: in review
Complexity: medium
Blocked by: —

Spec: `../spec.md`, sections 1 (the two last findings), 2, 3, 9, 12. Real answers: `../answers/getitems-types.json`. ADRs: 0023, 0024.

After this ticket «Открыть в Steam» and «В желаемое Steam» of the web card open the Steam program on the PC and the web page on the phone, and a game whose IGDB record has several Steam numbers is followed by the number of the game, not of a demo (KI-111). Nothing about bought games: that is tickets 02 and 03.

## What to do

1. The link (section 2): `platforms.steam_program_url` (`steam://store/<number>`, only for a number of digits); `StoreLink.program` and `StoreLine.program` (empty: one link); `store_link.html` gives both links, classes `in-program` and `in-browser`; the CSS shows the web one, and the program one under `@media (hover: hover) and (pointer: fine)`, the other `display: none`. The program link has no `target`, `rel` or `data-outside`. No new script. The bot, the other stores and the exports do not change.
2. `app/tracker/sources/steam_numbers.py`, pure: the numbers of a record and the choice (3.1). `igdb_games.py` has 390 of 400 lines: `parse_state` takes the chosen number from its caller, the choice does not go there.
3. `SteamProvider.store_items` takes the language, Russian by default.
4. The choice in the poll of a game, in the adding (before `appdetails`) and in the pack of the wishlist (3.2): no extra request when no record has several numbers.
5. A silent Steam (3.3): `GameSnapshot.steam_unsure`; a poll keeps the stored number, with a line in the log and no message; an adding takes the first number of IGDB.
6. A number that changes (3.4): no new code is expected, the tests hold the existing rules.
7. Docs: `CONTEXT.md` («Страница в Steam»: the choice of the number; «Внешняя ссылка»: the program link is none); KI-111 fixed (its entry and its index line); docstrings, the code map, the tests map.

## Done when

- [ ] A number of digits gives both links, anything else the web link alone; the CSS shows exactly one of the two.
- [ ] The bot's card and messages hold no `steam://`.
- [ ] A record with the demo first gets the number of the game; a record with one number or none asks Steam nothing.
- [ ] A changed number empties the price snapshot, its first check is a reference point, and no message comes of the change.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 9: the first three items (the link, the choice of a number, a number that changes).

## Owner check

The session names in the chat one game with a Steam page and the game whose number this ticket changes.

1. PC, the browser, `http://localhost:8080`: the card of the first game → «Открыть в Steam». The Steam program opens on the page of the game; the browser may ask once whether to open it — allow. The tab of the card stays as it was, no empty tab appears.
2. The same from the app installed on the PC, if there is one.
3. The card of the second game → «Открыть в Steam»: the page of the game itself, not of a demo.
4. The phone (`docs/test-bot.md`, «The phone at home», or on the NAS after «ОК»): «Открыть в Steam» opens the page as before.

«Не так» looks like: on the PC the page opens in the browser; on the phone nothing happens at a press; a demo opens.

## For the session

The number changes at a poll of the game: make sure the second game has been polled after the start before the owner looks (nothing opens `data/tracker.db` from Windows while the bot runs, `docs/test-bot.md`). The names of the owner's games stay out of the repo.
