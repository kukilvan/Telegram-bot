# 01: The base of the two languages

Status: in review
Complexity: complex
Blocked by: —

Spec: `../spec.md`, sections 1, 2.1–2.3, 3 (the line «Unchanged», 3.2), 7, 8.1, 8.2, 9. ADR 0027. Words: `docs/english-texts.md`.

After this ticket the app can speak English when `.env` says `APP_LANGUAGE=en`, and the first texts do: dates, kinds and statuses. Everything else stays Russian until tickets 02–07. There is no choice in Settings yet.

## What to do

1. `app/language.py` (standard library only, spec 2.2): `Language`, `current()`, `using(language)`, `say(ru, en)`, `Phrase(ru, en)`, `counted(n, one, many)`, `start(database, env_value)` (the row `language` of `settings`, read by `sqlite3` read-only; else `APP_LANGUAGE`; else Russian; a value that is neither — one line in the log, once, and the next step).
2. `APP_LANGUAGE` (`ru` · `en`, any case, outer spaces dropped): `start` is the first thing `app.main.run` does, before the settings are checked.
3. Texts in two languages: `tracker/kinds.py`, `tracker/moment_words.py`, `tracker/release_dates.py` (the forms of `docs/english-texts.md`; the plain English form where Russian needs a case, spec 3.2). A `Phrase` leaves its module through `str()`.
4. `tests/test_two_languages.py` (by reading the code): every Russian string of `app/` stands inside `say` or `Phrase`, in a log call, in a comment, or in a module of the list of data; templates, `copy.js` and the four scripts the same; the second text of a pair is not empty and has no Russian letters (but the names of section 3 of the spec and «Язык»); a `Phrase` name of a module is used only inside an f-string, `str(…)`, `say`, another phrase or a template.
5. The same test holds two lists:
   - **not yet done**: every module, template and script with Russian texts, grouped by the ticket that takes it (the lists of tickets 02–06 below are the start; recount by the code). A file that is in the list and has no Russian text left outside a pair fails the test, so the list cannot lag;
   - **data**, each with its reason beside it: `tracker/candidate_words.py`, `candidates.py`, `name_forms.py`, `text.py`, `offers.py` (rules that read posts and names), `genres.py`, `sources/igdb_genres.py` (genres, part 8.2), `sources/zog_pages.py`, `sources/shikimori_videos.py`, `sources/tmdb_videos.py`, `sources/igdb_games.py` (what is read from the services), `sources/tmdb_series.py` (a season name that is stored), `drive_copies.py` (the folder in Google Drive), `runtime.py`, `healthcheck.py`, `web/server.py`, `web/auth.py`, `web/sessions.py` (words of the log). Look at each string before trusting this list: one that a person reads is a pair, not data.
6. `tools/texts.py [module …]`: the pairs of the named modules as a table — where, Russian, English.
7. A fixture in `tests/conftest.py` that puts Russian back after every test.
8. Docs: `.env.example` (`APP_LANGUAGE`, in Russian and English, with the sentence of spec 2.3); `PROJECT_CONTEXT.md` (the table of `.env`); `docs/nas-changes.md` (the name is not required, nothing to do); `docs/coding-standards.md` (the rule «A text is a pair» with the two tests, and a line about the language in rule 2); `CONTEXT.md` (the term **Язык**: the code now exists); docstrings, the code map, the tests map.

## Done when

- [ ] Without `APP_LANGUAGE` and without the row the app is Russian, and no present test changed.
- [ ] With `en` the dates, kinds and statuses are English on every page and in the bot that shows them.
- [ ] Every order of spec 2.1 and each spoiled value behaves as written; a database that cannot be read gives the language of `.env`.
- [ ] The static tests pass, and fail on a new Russian string outside `say` and `Phrase` (try it once).
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

`language`: the order of 2.1, spoiled values, `using`, `Phrase` in `str()`, f-strings, `+`, `format`, slices and letter case, `counted`; the dates and statuses in both languages; the static tests.

## Owner check

The session sets `APP_LANGUAGE=en` in the PC's `.env` (it stays there until the check of ticket 07) and starts the test bot.

1. `http://localhost:8080` → «Список»: the statuses are English («Want to watch», «Watching», «Completed»), the dates of the release pills are English («15 Dec», «Fri, 15 Jan»).
2. Open any card: its status and dates are English too; headings, buttons and most lines are still Russian — this is expected.
3. The menu and the filter names are still Russian — expected.

An English date or status inside a still Russian line («выйдет 15 December 2026») is expected until tickets 02–05.

«Не так» looks like: a page with an error; a Russian status or month; a date with a lost or doubled word.

Russian is checked after «ОК» and the update on the NAS (it has no `APP_LANGUAGE`): «Список» and a card read as before.

## For the session

`docs/nas-changes.md` gets an entry, so the update after «ОК» stops with exit 2: that is expected (`docs/workflow.md`, «End of a session»). Read the table of `tools/texts.py` for the three modules once more, apart from the code (spec 8.2).
