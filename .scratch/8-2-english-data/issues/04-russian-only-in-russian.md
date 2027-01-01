# 04: «Русский язык» of a game only in Russian

Status: in review
Complexity: medium
Blocked by: 02

Spec: `../spec.md`, sections 4.1 (what a save ends), 7, 10. ADR 0027, 0016. Words: `docs/english-texts.md`.

After this ticket the app in English says nothing about Russian in games and asks nobody about it, and coming back to Russian does not bring months of news in one evening.

## What to do

1. The rule «игра для русского» (`for_russian`) takes the language of now as a second condition: neither Steam's languages nor ZoG are asked in English; the snapshots and the owner's ZoG pages stay.
2. In English: no block «Русский язык» on the card, no line «Русский: …» in the bot's card, «Страница на ZoG» and «Не та игра» of a page left open change nothing, «Тестовое событие» offers no samples of Russian, «Недавно» does not show the events about Russian.
3. The save that changes to English withdraws the undelivered messages about Russian, in the same write session.
4. The row `russian_pause` of the settings table (from, until), not in the export; written at each change, by the save and by the change found at the start. After more than a day in English the first check of each game (Steam's and ZoG's) only records, without messages; after a day or less it goes on as before.
5. Docs: `CONTEXT.md` («Русский язык»), docstrings, the code map, the tests map.

## Done when

- [ ] Every line of section 7 holds; in Russian nothing changed.
- [ ] A pause longer than a day makes no message at the first check, the second check tells what is new since the first; a pause of a day or less loses nothing.
- [ ] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

Section 7, each line in both languages; the pause of exactly a day and of more; a restored base and a language from `.env`; the undelivered messages withdrawn and the dedup key free again.

## Owner check

The test bot, `http://localhost:8080`.

1. Open a card of a game in «Хочу» that shows «Русский язык».
2. Choose «English» in Settings and open the same card: the block is gone.
3. Choose «Русский»: the block is back at once with what was known.

«Не так» looks like: the block in English; an empty block or a changed one after coming back.

The pause of more than a day, the bot's card and the samples of «Тестовое событие» (not in the menu while `APP_URL` is set) are not checked by hand: the tests cover them.

## For the session

`tracker/pollers/game_russian.py` has 396 lines of 400: split it first. Where ticket 01 or 02 has moved the sizes, count again.
