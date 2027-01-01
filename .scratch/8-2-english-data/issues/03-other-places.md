# 03: The other places that hold a text of a source

Status: in review
Complexity: medium
Blocked by: 02

Spec: `../spec.md`, sections 4.1 (the sequel check), 5, 6, 10. ADR 0028, 0027. Words: `docs/english-texts.md`.

After this ticket the places beside the title itself follow the language too: search, «Недавно», the films of a franchise, expansions and sequels, names of editions, «Трейлер».

## What to do

1. Search in the Список and the Архив finds a title by either name and by the original one.
2. «Недавно»: the name is cut off an event line by any known name of the title.
3. «Фильмы франшизы» of an anime: the film of the list is found by the names of both in either language.
4. «Дополнения» and «Продолжения» of a game: the snapshot of the follow-up check also keeps the name in IGDB (`original`), shown in English on the card and in the messages. A snapshot from before shows what it has; a name alone is no reason for a message.
5. «Продолжения» of a film: asked in the language of now; in the save that changes the language, the check of every film whose texts were turned is due now.
6. Steam prices are asked in the language of now (names of editions and bundles). Bundles are told apart by their number: no message comes twice.
7. «Трейлер» (5.3): in English the languages are English, then the original; the answers remembered for a day are remembered by the language too.
8. Docs: `CONTEXT.md` («Трейлер»), docstrings, the code map, the tests map.

## Done when

- [ ] Each line of section 5 holds in both languages.
- [ ] Section 6 stays as written: queued messages and events keep their names, variants of «Входящие» keep theirs, order, CSV, ZoG and the Meta store go by the names as before.
- [ ] A change of the language sends no message again (bundles, follow-ups, sequels).
- [ ] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

Section 5, each line in both languages; a follow-up snapshot from before without `original`; a bundle whose name changed with the language makes no event; the trailer cache by language. The sweep in English with a film of a franchise, a game with expansions and an event line in «Recent».

## Owner check

The test bot, `http://localhost:8080`, the language «English» (let the line in Settings finish).

1. «List»: type a Russian name of a title of yours — it is found, shown in English.
2. «Feed», «Recent»: a line stands under the English name and does not repeat it.
3. A card of a film or series: «Trailer» opens a video in English where there is one.
4. Back to «Русский»: search by an English name finds the title too.

«Не так» looks like: a title not found by one of its names; a line that repeats the name it stands under; a message in Telegram about an old expansion or bundle after the change.

## For the session

`tracker/pollers/game_prices.py` (385) and `tracker/series_events.py` (391) are near the limit of 400 lines.

## Done

- Present tests changed: `test_tracker_trailers` (one line) — the memory of trailers is keyed by language and ask, the test looks inside it; `test_sweep_english` — the three things the ticket names, so three titles are translated, not two.
- Beyond the list: the answer of a sequel check that began before a change of the language is looked at again at once.
