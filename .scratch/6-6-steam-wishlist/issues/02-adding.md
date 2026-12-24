# 02: The games of the wishlist come by themselves

Status: in review
Complexity: complex
Blocked by: 01

Spec: `../spec.md`, sections 2, 4.2 (steps 2–5), 4.3, 4.5 (deleted and added by hand), 5.1, 5.2 (one game), 5.3, 6.2 (the three lines left), 9, 10. Mockups: `../mockups/bot.html`, `settings.html`. Real answers: `../answers/igdb-by-steam-numbers.json`, `getitems-basic.json`. ADRs: 0023, 0011, 0012.

## What to do

1. `sources/igdb_wishlist.py` (pure): the query by Steam numbers and which record a number means (4.2); `igdb_games.py` gets only `snapshots_by_steam`.
2. `providers/steam.py`: `store_items(…, basic=True)` for the Russian name and description.
3. The check, steps 2–5 of 4.2: the rows to look up, packs of 100, the outcomes `listed`, `missed`, `added`; adding by the same function as the Поиск; one game that cannot be stored stops nothing; the first polls spread.
4. Section 4.3: a restart and a failure halfway, IGDB silent (30 minutes), no keys of IGDB (6 hours).
5. Section 4.5: every way of deleting marks the rows `declined`, every way of adding by hand makes them `listed`, each in the same transaction.
6. `wishlist_events.py` (pure): `wishlist_connected` (5.1), `wishlist_added` for one game with «📄 Карточка», `wishlist_missed` (5.3). The delivery rules as for any event; not in «Недавно». Several games, «Убрать» and standing apart from the summary are ticket 03.
7. The lines of 6.2 left: «Добавляю игры из вишлиста: 40 из 147», «IGDB не ответил…», «…нет ключей IGDB»; «добавляю из вишлиста» under «Игры»; the hint of the mockup replaces the one of ticket 01.
8. Docs: docstrings, the code map, the tests map.

## Done when

- [x] A wishlist of 200 games takes two or three requests to IGDB and as many to Steam (a test counts them).
- [x] A stop after any step and the next check add and tell nothing twice.
- [x] A game already in the tracker, in any status or in the Архив, is not changed.
- [x] A game deleted in any way of 4.5 is not added again; added by hand, it is followed again.
- [x] One message of the connection, with the parts of 5.1 that are not zero; a game found later gets the message of 5.2.
- [x] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 10: the choice of a record; the check (first read, new, listed in every status, missed and the week, declined, two numbers of one game, more than 100, a stop after each step, a failure of Steam and of IGDB at each request, one game that cannot be stored, the profile changed during it); the spread; every way of deleting and adding by hand; the texts of 5.1, 5.2 (one game) and 5.3 with 1, 2, 5, 11 and 21.

## Owner check

`http://localhost:8080` and the test bot. The test database is a copy of the real one, so part of the wishlist is in it already.

1. Настройки → «Игры»: paste the profile link if the field is empty, press «Проверить сейчас».
2. In the test bot press «📋 Сводка сейчас» if the message has not come by itself (a work day before 15:00, the quiet hours). One message «🎮 Вишлист Steam подключён: …», no buttons; the numbers add up to the wishlist.
3. «Список»: the new games are in «Хочу поиграть», with Russian names where Steam has them.
4. Delete one of them in its card, press «Проверить сейчас»: it does not come back.

«Не так» looks like: a message per game; two titles of one game; a demo or a soundtrack instead of the game; the deleted game back.

After «ОК» and the update the NAS adds the whole wishlist at its next check (within 6 hours, or «Проверить сейчас»).
