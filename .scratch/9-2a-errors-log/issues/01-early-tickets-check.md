# 01: The early tickets — the check list on the NAS, the 17 files closed

Status: in review
Complexity: simple (no code: the owner walks three items, the session writes the files)
Blocked by: —

Spec: `../spec.md`, section 8 (the table and 8.1), the line «A new entry only for a failed item of the check list» of section 11. Terms — `CONTEXT.md`. ADRs to read: 0017 (checks; the NAS runs only `master`). No code, so no code map, no new test; the test bot is not needed.

## What to do

1. Read the running version and health of the NAS (`python E:\NAS\tools\tracker.py status`).
2. Give the owner the check list below, in Russian, in the format of `docs/workflow.md` ("Instructions for the owner"), and wait for the answer to each item. The owner walks it on the NAS: the web by the domain. Every change is undone at once; nothing goes to Telegram. If the owner's own summary hour or quiet hours differ from the ones in item 2, the item uses theirs (an hour inside their quiet hours) and the instruction says so.
3. A failed item: a `KNOWN_ISSUES.md` entry of part 9.2a (entry and index), or, if it takes minutes and no design choice, a fix in this session (then tests, the self-check and the usual check).
4. In each of the 17 files of `.scratch/release-tracker-v2/issues/` — 01, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 15, 16, 18, 27, 28, 29 (not 02) — set `**Status:** accepted (9.2a)` and add one line right under it: how the ticket was closed, from the table of section 8 and the owner's answers. A file whose item failed points to its `KI-<n>` instead. Nothing else in those files changes. A file with no `**Status:**` line gets one under its title.

## The check list (spec 8.1; the owner's words are Russian)

1. **A series** (05, 07, 08, 18). «Список» → a series with at least two released seasons and no checkmark (status «Хочу»). The seasons are those of the series (as on TMDb); a season split into parts, if one of the owner's series has one, says «часть 1», «часть 2». Checkmark on the first season → the status becomes «В процессе». Checkmark off → «Хочу» again. Wrong: no seasons, a season twice, the status does not change or does not come back. No such series in the list — the item is closed by the tests of 05, 07, 08, 18.
2. **«Настройки»** (27). With quiet hours 21:00–7:30 set «Час сводки» to 22:00 and press «Сохранить». A red sentence ending «— сводка не придёт. Сдвиньте час сводки или тихие часы» appears; after reloading the page the hour is the old one (15:00). Wrong: «Сохранено», or 22:00 after the reload.
3. **An anime with films** (10). Open an anime of the list that has films: the block «Фильмы франшизы» lists them with their years; an unreleased one says «— анонсирован». Wrong: no block for a franchise with films.

## Done when

- [x] The owner answered all three items.
- [x] All 17 files carry `**Status:** accepted (9.2a)` with their line, or point to a `KI-<n>`; ticket 02 and every other line of the files are unchanged.
- [x] Every failed item has its `KNOWN_ISSUES.md` entry or its fix.
- [x] Nothing of the owner's titles or of the NAS log is written into the repo.

## Tests to add

None (no code). A fix made for a failed item brings its own test.

## Owner check

The check list above is the check. After it the session retells which ticket was closed by what (real use, the base, the check list, tests) and what failed, if anything. Nothing changes in the app, so after «ОК» there is nothing new to look at on the NAS.
