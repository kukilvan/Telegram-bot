# 03: A bought game

Status: open
Complexity: medium
Blocked by: 02

Left from ticket 02, by the way of the owner's check: what the line of the library says while «Сведения об играх» are closed (either is right; write it down in ticket 02).

Spec: `../spec.md`, sections 4.3, 5, 8, 9, 10, 12. Mockup: `../mockups/card.html` (variant А). ADRs: 0026, 0023, 0011, 0020.

## What to do

1. One pure rule `game_rows.bought`: the Steam number of the game is in the library as last read, in any status; no number or no library — not bought. One read of the library serves a page or a pass.
2. The card, «Платформы», when the link to Steam is shown: «Открыть в Steam», under the links the green tick and «Куплено в Steam». Bought and in the wishlist — «Куплено в Steam» alone. The mark needs no wishlist that was read.
3. «Можно пожелать» (`can_wish`): no, so neither «В желаемое Steam» nor the filter «Нет в вишлисте Steam».
4. Prices (`reports_prices`, and by it `steam_number`, `priced_games`): no check, no messages of discounts and bundles, no block «Steam» in the web card, no «Цена в Steam» in the bot's card, no «−30 %» in the Список. No «появилась страница в Steam». `pollers/game_prices.py` has 373 of 400 lines.
5. What the purchase ends (4.3): the write session that stores a changed library calls the press hook of the game poller (`Poller.after_marks`, all games): the price snapshot goes with its undelivered messages of Steam; a check waiting for Steam queues nothing (KI-47); a queued release stays, the price history stays.
6. The bot's card gets no mark. Status, dates, releases, expansions, games of the series, Russian, trailers and the adding from the wishlist do not change.
7. Docs: `CONTEXT.md` («Проверка цен», «Цена», «Вишлист Steam»: `can_wish`); docstrings, the code map, the tests map.

## Done when

- [ ] The card, the filter, the price check, the mark of the row and the line of the bot agree on one table of cases.
- [ ] A purchase found takes out a queued discount and bundle and leaves a queued release.
- [ ] A game taken out of the library is an ordinary one again: the first price check is a reference point without messages.
- [ ] Without a key every page is byte for byte as before, but for the second link to Steam of ticket 01.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 9: the purchase found (a queued discount and bundle go, a queued release stays, a price check in flight queues nothing), the refund, the rule by one table of cases; the rows of section 8 about a bought game.

## Owner check

`http://localhost:8080`. The session names in the chat one bought game of the Список.

1. Настройки → «Игры» → «Проверить сейчас».
2. The card of the bought game: «Открыть в Steam» and «✓ Куплено в Steam», no block «Steam» with a price.
3. «Список» → «Вишлист Steam» → «Нет в вишлисте Steam»: the bought game is not there.
4. A game not bought: «В желаемое Steam» and the price as before.

«Не так» looks like: a bought game in the filter or with a price; a message about its discount; a game not bought with the tick.

## For the session

The names of the owner's games stay out of the repo. With no bought game in the status «Хочу поиграть», step 3 has nothing to show: say so and check it by the tests.
