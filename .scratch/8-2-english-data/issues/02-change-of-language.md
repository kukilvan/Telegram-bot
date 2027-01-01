# 02: The change of the language

Status: in review
Complexity: complex
Blocked by: 01

Spec: `../spec.md`, sections 4, 9, 10 (the pass, the block of Settings, the sweep, the check of the session). ADR 0028. Words: `docs/english-texts.md`.

After this ticket a change of the language translates the whole list: the stored texts at once, the missing ones by a pass in a few minutes, with a line in Settings that says how far it is.

## What to do

1. In the write session of the save: `title_texts.turn` for the new language, then the commit, then the language of the process (4.1). Leave one place there for what a save ends: tickets 03 (sequels) and 04 (messages about Russian) fill it.
2. A language changed by `.env` or a restored base: the pass finds titles in another language at its first run and does the same `turn` first.
3. `tracker/translation.py` (4.2): a job every minute, the first at the start, and at once after a save that changed the language; never two at once; nothing left is one read. The order, the packs and the requests of the table of 4.2; the poll lock held for one pack; each title stored in a write session that looks again. Texts only: no status, mark, score, date, snapshot, time of check, event or message changes.
4. Requests by packs: IGDB and Steam for games (100), Shikimori for anime (at most 50 entries), TMDb for films and series (10, at the pace of polling).
5. Failures (4.2, «When a source fails»): 30 minutes for the source, a line in the log; a title the source no longer knows gets a row with no texts; one unreadable answer makes that title wait; IGDB without keys is not asked and is no failure.
6. Settings (4.3): the new second sentence of the hint and the line under it in its four states, renewed every 3 seconds while there is work, as the block of the wishlist.
7. Docs: `CONTEXT.md` («Язык»), `docs/coding-standards.md` (rule 7: `translation`), docstrings, the code map, the tests map.

## Done when

- [x] A change to English and back gives at once the Russian texts there were, without a request.
- [x] The list in English after the pass: names, descriptions, genres of the Архив, posters of films and series.
- [x] The pass makes no event and no message and moves no date of the next check.
- [x] The edge cases of section 9 about the change (changed back during the pass, two changes, a base from before 0025, a genre chosen in the Архив, half translated, two devices) behave as written.
- [x] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

The pass: packs, the order, a stop in the middle, a failure of each source, one unreadable answer, a deletion and a change of the language while a source answers; no event, no change of a status, a score, a date or a next check. The block of Settings in each state, in both languages. The sweep in English (`tests/test_sweep_english.py`) with a title that has both texts: no Russian name is left.

## Owner check

The test bot, `http://localhost:8080`.

1. «Настройки» → «Приложение и вход», «Язык · Language» → «English». Under the field a line counts: «Names and descriptions: … of … done».
2. Within a few minutes the line says that names and descriptions are in English (perhaps «except N»). Look at «List», a card of a film, an anime and a game, and the «Archive».
3. Choose «Русский»: everything is Russian as before, at once, with no waiting.

«Не так» looks like: the line stands still for more than a few minutes without a red line about a source; a message in Telegram about a title caused by the change; a name that did not come back in Russian.

## For the session

Before the owner's check change to English and back yourself with all titles of the test base (spec 10, «By the session»): note the time of the pass, look at the log, compare the names before and after.

## Done: what is worth knowing

- **Measured on 2027-01-01** with the live sources on a copy of the test base: 222 titles in 45 s (187 games in two packs in about 5 s, 7 anime in one request, 28 films and series one by one); back to Russian in 0.03 s. No Russian letter left in a name, a description, a genre, a season or a film; statuses, scores, snapshots and the count of events the same.
- **Found by that run:** three titles that had no Russian description came back to Russian with the English one. A field the title shows empty is now stored empty («», `[]`) when its columns leave the language, so the way back is exact; a null still means «the source has none, the title kept the other text».
- **A failed call, not the pack:** TMDb is asked title by title and each is stored at once, so its failure loses one. The titles of a failed call go last next time: one the source always fails on does not hold the others.
- **An answer that knows none of several titles is a failure**, not «all are gone»: else one broken answer would close the whole list.
- **While only failed sources are waited for, the block does not ask** (spec: «while there is work»); the red line names the minute, a reload shows what came.
- **Games without the keys of IGDB** are left out of the count; what is stored for them turns all the same.
- **For tickets 03 and 04:** `Translation.change` is the one place for what a change does in the write session of the save; the pass calls it too at its beginning, so a change by `.env` goes the same way.
- The rows of the Архив wrote «science Fiction»: every word of an English genre has a small letter now (`title_rows`).
- **Present tests changed, and why:** the number of the scheduler's jobs (5 → 6); the hint of the language; the fake core of `test_web_settings` (a new block); the table of `test_web_self_asked`; in `test_tracker_title_texts` the byte-for-byte test expects the empty fields stored at the first leaving; the sweep has a film and an anime with names in both languages.
