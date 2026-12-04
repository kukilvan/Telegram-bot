# 05: A franchise film known by the month or the year — KI-85, migration 0020

Status: in review
Complexity: complex (a migration, a precision through the source, storage, events, messages, Лента and export)
Blocked by: 02

Spec: `../spec.md`, section 7 (7.1 what is kept, 7.2 how it reads, 7.3 events), the «approximate film», «Shikimori drops a film's date» and «copy made before migration 0020» rows of section 9, the «KI-85» line of the tests of section 10, the `CONTEXT.md` and `KNOWN_ISSUES.md` lines of section 11. Terms — `CONTEXT.md` («Примерная дата»). ADRs to read: 0005 (migrations), 0015 (the polling queue). Standards — rules 2, 4, 7, 9, 11. Fixture: `tests/fixtures/shikimori/premiere_precision.json` (a film with `day: null` and one with `month: null` are built on it).

## What to do

Work in this order; each step leaves the suite green. `ReleaseDate` already has `phrase`, `of_day`, `of_period`, `label`, `end` and `text` (9.1d.02), and `Entry.aired` already carries the precision.

1. **The chain (7.1).** `sources/shikimori_chain.FranchiseMovie` gets `aired: ReleaseDate` from `Entry.aired`; `aired_on` stays (the first day of the period: the order of the chain and the history rule). `shikimori_chain.py` is close to the 400-line limit.
2. **Migration 0020 (7.1).** The column `franchise_movies.aired_timing` (text, 16, null): `month` or `year`; null — a day or no date. Data: the Shikimori snapshot of every anime title is due at the moment of the migration (as 0018). Downgrade drops the column. `MovieRecord.aired` gives the `ReleaseDate` (`of_day` / `of_period`, `NOT_ANNOUNCED` without `aired_on`).
3. **Writing (7.1).** `AnimePoller.store_extras` and the sync of films: a film with a date writes `aired_on` and `aired_timing` together; a film with no date keeps both as stored.
4. **How it reads (7.2).** The table of 7.2: the message «анонсирован фильм франшизы» («премьера в марте 2027», «в 2027»); Лента «Позже» — the piece on `aired.end`, `when` = `aired.label`, never in «Скоро», only while `aired.end` is today or later; the query of the Feed reads every unreleased film with a date and filters by `aired.end` in Python; the card line shows the year only, as now; the JSON export `"aired_on": null, "approximate": "2027-03"`.
5. **Events (7.3).** The announcement once per film, its key unchanged. «Вышел фильм франшизы»: the history rule reads the period's end for an approximate film (history when `aired.end` is before the look's day); `happened_at` none for an approximate one. A day that becomes known later sends nothing new.
6. **Docs.** `CONTEXT.md` «Примерная дата»: also the date of a franchise film known by the month or the year; `PROJECT_CONTEXT.md`: migrations up to 0020; `tools\code_map.py`; `docs/tests-map.md`; `KNOWN_ISSUES.md`: KI-85 → `fixed (test: …)` (entry and index).

## Done when

- [ ] From the fixture: a film known by the month and one by the year keep their precision through the source, the base and back.
- [ ] Migration 0020 adds the column, makes the anime snapshots due and touches nothing else; it runs from zero and on a copy of a base; downgrade drops the column.
- [ ] The message, the «Позже» piece (label, on the period's end, not in «Скоро», gone after the period; a film of the current month stays), the export and the card follow the table of 7.2.
- [ ] The history rule by the period's end; no `happened_at` for an approximate film; no second message when the day becomes known.
- [ ] A film whose date Shikimori drops keeps the stored date and precision.
- [ ] pyflakes clean; code map rebuilt; no core module over its limit; the full suite green.

## Tests to add

The «KI-85» line of section 10 in full.

## Owner check

The session starts the test bot (the migration runs at start, a copy of the base goes to `data/backups` first), writes the launch result in one line and says whether the first pass after the start gave any film of the test base a month or a year instead of a day (titles are named only in the chat). In the browser, `http://localhost:8080`: open an anime with films — the block «Фильмы франшизы» shows them with years as before. If such an approximate film exists, the tab «Лента», «Позже», shows it with «март 2027» or «2027», not with a day. «Настройки» → «Скачать всё (JSON)» downloads a file. «Не так»: a film gone from a card, a made-up «1 марта», an error page, red text in `.\logs-bot.ps1`. If there is no such film now, that part is held by the tests.
