# 03: The one way back; the names of «Продолжения» and «Дополнения» lead to their titles

Status: in review
Complexity: complex (the way back of every card is rebuilt; loops and lost filters are easy to make)
Blocked by: —

Spec: `../spec-1-card.md`, sections 1 (the rows of 03), 6, 7.1, 10 (03), 11. Mockup: `../mockups/links.html` («Продолжения», look А). ADRs: 0004, 0022 (what part 3 will do). Standards: rules 5, 10.

## What to do

1. `app/web/way_back.py`: `BACK_PAGES`, `BackLink`, `place_of`, `of_card` with the four lines of 6.1 and the memory `card_section`; the name of a card for a bar. `number_of` moves to `pages.py`.
2. `card.py` uses it and loses the old code.
3. The links of the follow lists, of «В списке» and of the line of an expansion (7.1).
4. The «Просмотр» opened from a card: the bar, the add, the failures, the 303 (7.1). `search.add` takes `card`.
5. `style.css`: the name as a link, the cut name of the bar (6.2).
6. Docs: `CONTEXT.md` «Карточка», «Просмотр»; docstrings, the code map, the tests map.

`card` of the Поиск itself is ticket 04: here a `card` that comes with `q` is not read yet.

## Done when

- [x] A name in a follow list opens the card or the «Просмотр», and «‹ <name>» leads back.
- [x] The Список with filters → a card → another card → «‹» → «‹» ends in the Список with the same filters.
- [x] No sequence of links and «‹» goes round between two cards.
- [x] «Добавить в список» of such a «Просмотр» returns to the card with the notice.
- [x] A card opened from the Лента, the Список, the Поиск, «Входящие» and the Архив has the bar it had.
- [x] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 03 of spec section 10.

## Owner check

`http://localhost:8080`. The session names a watched film with «Продолжения» and a game with «Дополнения» from the test base.

1. In the Список choose a filter, then open the game. In «Дополнения» press a blue name without «В списке»: its page opens, with «‹ <name of the game>» at the top.
2. Press «Добавить в список»: you are back in the card of the game, the line says «Добавлено в список: «…»», the row says «В списке».
3. Press the same name again: now its card opens. «‹ <name of the game>» leads back to the game.
4. Press «‹ Список»: the Список has the filter you chose.
5. The same with a film: a name in «Продолжения», then «‹».
6. Open a card from the Лента and from the Поиск: «‹ Лента» and «‹ Поиск», as before.

«Не так» looks like: «‹» that leads to a wrong page or back and forth between two cards; the filter gone; a long name that pushes «⋯» off the screen.

## Notes of the session

- An address of a section over 300 characters also clears the older one remembered: an older section would be a wrong one.
- Fixed in passing: the card of a failed «Просмотр» had no padding (`.card-page .card` took it away).
