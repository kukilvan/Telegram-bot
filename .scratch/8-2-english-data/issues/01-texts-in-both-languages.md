# 01: The texts in both languages

Status: in review
Complexity: complex
Blocked by: —

Spec: `../spec.md`, sections 2, 3, 9, 10 (the adapters, `title_texts`). What the sources answered: `../checks.md`. ADR 0028, 0027, 0016. Words: `docs/english-texts.md`.

After this ticket a title keeps its texts by language, and every source is asked in the language of now: with English chosen, what is added or searched for comes in English. The titles already in the list do not change (the change of the language is ticket 02).

## What to do

1. Split first: `tracker/sources/igdb_games.py` and `providers/shikimori.py` are at the limit of 400 lines. No change of behaviour in the split.
2. Migration 0025 (section 3): `titles.language`, the table `title_texts`, `seasons.names`, `franchise_movies.names`, filled from the columns. No source is asked.
3. `tracker/title_texts.py`: `keep`, `turn`, `left` (section 3). The one place that writes a text of a title: adding (the Поиск, «Входящие», the Steam wishlist) and the poll (poster, names of seasons and films, in the language of its snapshot) go through it. `turn` and `left` are written and tested here, called from ticket 02.
4. Every adapter reads the language once at the start of a call, asks in it, and puts it into its snapshot (`language`): TMDb (films, series), Shikimori, IGDB with Steam's descriptions, the look «Просмотр», the links sent to the bot (section 2, the table and its lines).
5. No text in the language (section 2): a name with neither a letter of the language's alphabet nor a Latin one is none, an empty description is none; the title keeps what it had, field by field; a title being added takes the original name.
6. Genres: the English beside the Russian in `igdb_genres` (the list of section 2); the Архив joins the English spellings (section 2, last line of the genres). In `tests/test_two_languages.py` the reasons of `genres.py` and `sources/igdb_genres.py` in the list of data still say «part 8.2»: bring them up to date.
7. The JSON export keeps its form; the docstring of `export_all` says that `title_texts` and `names` are not in it.
8. Docs: `docs/coding-standards.md` (rule 7: `title_texts`, «a text of a title is written only by it»), `docs/english-texts.md` (the genre words), `PROJECT_CONTEXT.md` (migrations up to 0025), docstrings, the code map, the tests map.

## Done when

- [x] The migration on a copy of an old base fills `ru` rows and the names; the app starts and reads as before.
- [x] In Russian every source is asked and stores exactly as before: the present tests pass unchanged (but the ones that count reads or list columns, each with its reason here).
- [x] With English, a film, a series, an anime and a game found and added come with English name, description (not the anime) and genres; a film and a series with the English poster.
- [x] The edge cases of section 9 about one title (added while the language changes, a poll begun before, a season found in English, seasons renumbered, no poster, no description, a missing row) behave as written.
- [x] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

Each adapter on saved real answers in both languages: the texts, the language in the request, the original when there is no text, the snapshot's language. `title_texts`: `keep`, `turn`, `left` field by field; Russian → English → Russian gives the same rows, byte for byte. The migration on a copy of an old base. The genres of IGDB in both languages and the joining of the Архив.

## Owner check

The test bot, `http://localhost:8080`.

1. «Настройки» → «Приложение и вход», «Язык · Language» → «English».
2. «Search»: add a film, an anime and a game that are not in your list. Their rows and cards show English names, descriptions (the anime has none) and genres.
3. The titles that were there before still have Russian names — expected until ticket 02.
4. Choose «Русский» again. The three new titles stay English — expected until ticket 02.

«Не так» looks like: an added title with a Russian name or description; an error instead of the search results; a title of the list whose name or description changed.

## For the session

`tracker/models.py` has 378 lines: the new table may need a module of its own, as `wishlist_models.py`. Sizes are of 2026-12-26.

## Done: what is worth knowing

- **Present tests changed, and why:** the ones that name the newest migration (0024 → 0025); `test_two_languages` (the reasons of the list of data, `igdb_games` → `igdb_records`); `test_tracker_genres_table` (it lists the whole table of synonyms); the stand-in of Steam in `test_igdb_game_source` takes the language it is now asked in.
- **A name with no letters at all («1917») is a name** in every language; the spec's wording would call it none.
- **A poll in a language the title is not in yet** keeps the names of seasons and films for later, but not the poster: a row with a poster alone would pass for a translation, and `turn` would call the title translated.
- **An added title with no text of its own** (a film TMDb has only in Hebrew) shows the original name, its row says null.
- **For ticket 02:** `keep` with empty texts is «the source no longer knows it»; `left` gives the titles, the order is the pass's. A film's «Продолжения» still ask in Russian (ticket 03, spec 5.2).
- `providers/shikimori.py` was split too: `shikimori_franchise.py` holds the franchise counting of the first bot, which nothing in the app calls any more.
