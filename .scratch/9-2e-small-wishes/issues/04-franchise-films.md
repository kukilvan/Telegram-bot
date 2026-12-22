# 04: «Фильмы франшизы» lead to their titles; the Поиск opened from a card

Status: accepted
Complexity: medium
Blocked by: 03

Spec: `../spec-1-card.md`, sections 1 (the rows of 04), 6, 7.2, 7.3, 10 (04), 11. Mockup: `../mockups/links.html` («Фильмы франшизы», the Поиск). ADRs: 0004. Standards: rules 5, 6, 7, 10.

## What to do

1. The pure `franchise_films` with `match` (7.2); `MovieLine.title_id` and `status`; the anime poller fills them with one read, only for an anime with films.
2. The rows of the films as links, built in `card_blocks` (7.2).
3. The Поиск with `card=` (7.3): the block of `base.html` for the bar, the form, `Forms.card`, the addresses, `HX-Replace-Url`, «Добавить» and «Убрать»; the «Просмотр» with `q` and `card`.
4. `style.css`: the row and its «›».
5. Docs: `CONTEXT.md` «Карточка», «Поиск»; rule 7 (the pure modules); docstrings, the code map, the tests map.

## Done when

- [x] A film of the franchise that is in the list says «✓ В списке · <status>» and opens its card.
- [x] Any other film opens the Поиск in «Фильмы» with its name and the suggestions there.
- [x] «‹ <name of the anime>» of the Поиск stays through typing, a change of the kind, «+», «×» and a «Просмотр».
- [x] The Поиск opened from the menu has no bar.
- [x] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 04 of spec section 10.

## Owner check

`http://localhost:8080`, on the PC and in a narrow window.

1. Open the card of «Магическая битва». In «Фильмы франшизы» press «Магическая битва 0. Фильм»: the Поиск opens with «Фильмы» chosen, the name in the field and the film under it. At the top: «‹ Магическая битва».
2. Press «+» at the film, then «‹ Магическая битва»: the row now says «✓ В списке · Хочу посмотреть».
3. Press the row again: the card of the film opens. «‹ Магическая битва» leads back, and there «‹» leads to the Список.
4. Open «Созданный в Бездне» and press «Созданный в бездне: Тайна пробуждения. Часть 2»: the Поиск opens and says that nothing was found (TMDb did not have this film on 2026-12-22), and «‹ Созданный в Бездне» leads back.
5. Open the Поиск from the menu: there is no «‹» at the top.

«Не так» looks like: «✓ В списке» at a film you do not have; an empty Поиск; «‹» that vanished after you typed.

## Notes of the session

- A `card` beside `q` stays in the forms and addresses of the Поиск (7.3), so one expectation of ticket 03's test of the «Просмотр» changed.
- The floating notice after «+» covers the bar for a few seconds: the first press removes it, as anywhere in the app.
