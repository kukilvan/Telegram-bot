# 01: A new instance starts neutral

Status: open
Complexity: complex
Blocked by: —

Spec: `../spec.md`, sections 3, 12 (the rows of the country and the work days), 13. What was measured: `../checks.md` («Countries», «MyAnimeList»). ADR 0029, 0027. Words: `docs/english-texts.md`.

After this ticket a new instance takes the country of stores and the work days from its time zone, knows 45 countries, and in English opens an anime on MyAnimeList. The owner sees no change in their Settings.

## What to do

1. `tracker/home_country.py` (3.1): zone of the launch file → country by `zone.tab` of `tzdata`, a short table of old names, the short table of countries that work Sunday to Thursday. `platforms.DEFAULT_COUNTRY` and `delivery.DEFAULT_WORKDAYS` become United States and Monday to Friday; a stored value that cannot be read falls back the same way.
2. Migration 0026 (3.1): `store_country = "il"` and `workdays = [6, 0, 1, 2, 3]`, each only when the row is absent and only in a base with a title or any setting.
3. `conftest.py`: the country of the tests stays Israel, as the work days are set there now (13).
4. The table of stores, 9 → 45 (3.2): names in both languages; the IGDB regions of release dates, the nine of today unchanged; «в Европе» / “in Europe”, «в Северной Америке» / “in North America”.
5. PlayStation Store (3.2): the address of each new country checked live, one page of a game each; a country without a store, or leading to another one, shows no button. The answers are written under `## Comments`.
6. English: “Open on MyAnimeList” in the card and «Просмотр» in place of Shikimori (3.3). Russian unchanged.
7. Small things (3.4): the name to Shikimori `release-tracker`; `pyproject.toml` (`release-tracker`, `1.0.0`, MIT); the example address `192.168.1.50` in texts and tests; `.env.example` in English and `.env.example.ru` in Russian, the required four on top, `BOT_TIMEZONE=` empty with what depends on it; an entry in `docs/nas-changes.md`: nothing to do.
8. The Russian lines of the log become English (3.4); tests that read one follow.
9. Docs: `CONTEXT.md` («Страна магазинов», «Рабочие дни»), `docs/english-texts.md`, docstrings, the code map, the tests map.

## Done when

- [ ] Each row of the table of 3.1 gives its country and work days; no `zone.tab` — the last row and a line in the log.
- [ ] Migration 0026: nothing in an empty base; the two rows in a base with a title or a setting; a base with its own values keeps them.
- [ ] A copy of an existing base shows the same Settings page before and after.
- [ ] All 45 countries have both names and regions; the two `.env.example` files have the same names, order and values.
- [ ] No line the app writes to the log is Russian (names of titles and quoted texts of a post or a source aside).
- [ ] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

The rows of 3.1; old zone names; migration 0026 on the three bases; the 45 countries; the MyAnimeList link in both languages; the comparison of the two `.env.example` files.

## Owner check

The test bot and `http://localhost:8080`.

1. Settings: the country is Израиль and the work days are Sunday to Thursday, as before.
2. The list of countries is long, in alphabetical order. Do not save another one.
3. Choose «English», open the card of an anime: the link says “Open on MyAnimeList” and opens that anime. Go back to «Русский»: Shikimori, as before.

«Не так» looks like: another country or other days; a link that opens another anime.
