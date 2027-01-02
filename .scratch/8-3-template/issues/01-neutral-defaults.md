# 01: A new instance starts neutral

Status: in review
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

- [x] Each row of the table of 3.1 gives its country and work days; no `zone.tab` — the last row and a line in the log.
- [x] Migration 0026: nothing in an empty base; the two rows in a base with a title or a setting; a base with its own values keeps them.
- [x] A copy of an existing base shows the same Settings page before and after.
- [x] All 45 countries have both names and regions; the two `.env.example` files have the same names, order and values.
- [x] No line the app writes to the log is Russian (names of titles and quoted texts of a post or a source aside).
- [x] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

The rows of 3.1; old zone names; migration 0026 on the three bases; the 45 countries; the MyAnimeList link in both languages; the comparison of the two `.env.example` files.

## Owner check

The test bot and `http://localhost:8080`.

1. Settings: the country is Израиль and the work days are Sunday to Thursday, as before.
2. The list of countries is long, in alphabetical order. Do not save another one.
3. Choose «English», open the card of an anime: the link says “Open on MyAnimeList” and opens that anime. Go back to «Русский»: Shikimori, as before.

«Не так» looks like: another country or other days; a link that opens another anime.

## Comments

### PlayStation Store, 2027-01-02

The page of one game (concept 10000649, Marvel's Spider-Man: Miles Morales) opened at each address; the language of the page, the currency and the price read from it.

| Store | Countries |
|---|---|
| its own, in the language of the country | `fr-fr` `es-es` `it-it` `nl-nl` `pt-pt` `de-at` `sv-se` `no-no` `fi-fi` `da-dk` `pt-br` (BRL) `es-mx` (MXN) `es-ar` (prices in USD) `ja-jp` `ko-kr` |
| its own, several languages: one taken | `de-ch` (also `fr-ch`, `it-ch`), `nl-be` (also `fr-be`), `en-ca` (also `fr-ca`), `en-ae` and `en-sa` (also Arabic) |
| its own, in English alone | `en-au` `en-nz` `en-in` `en-ie` `en-za` `en-sg` `en-cz` `en-ro` `en-hu` `en-gr` `en-bg` (`cs-cz`, `el-gr`, `bg-bg` are sent to these; `ro-ro` and `hu-hu` to `en-us`) |
| none: every address is sent to `en-us` | Belarus, Armenia, Georgia, Azerbaijan, Uzbekistan — no button, like Russia and Kazakhstan |

The nine of before answer as they did and are unchanged.

### Done: what is worth knowing

- **Regions where the spec left a choice:** the near region of Japan and Korea is Asia; of Brazil North America; of Australia Europe; of New Zealand Australia, then Europe; of India, Singapore and the Gulf Europe. Canada, Mexico and Argentina are as the United States, the rest as Europe.
- **The Sunday week:** Bahrain, Bangladesh, Algeria, Egypt, Israel, Iraq, Jordan, Kuwait, Libya, Maldives, Oman, Palestine, Qatar, Saudi Arabia, Sudan, Syria, Yemen. A country of this list without a store (Egypt) has the store of the United States and its own week.
- **Old names of zones** are compared by a test with the links of `tzdata`: a new old name there fails the test, not the app.
- **Settings before and after**, on copies of the test base (the code of `master`, then this): the same page but for the longer list of countries; also with the two rows taken out and the zone `Europe/Moscow`, where without the migration the country would have become Russia.
- **`.env.example`:** `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` are empty now; the placeholder that stood there read as a key and would have been refused every day.
- **The log:** no Russian string outside a pair is allowed in a log line any more (`tools/texts.py`, rule 13). A full run of the tests with every record watched found only names and words of sources. Two lines held the text shown to the owner; they give the reason in English now.
- **The NAS update will stop with exit 2** (`.env.example` differs); the entry in `docs/nas-changes.md` says nothing has to be done.
- **Present tests changed, and why:** the lines of the log they read; the number of the last migration; the default week and country, now neutral (`conftest.py` gives the tests Israel); the nine countries; the example address; one test of the Steam prices undid the patches of `conftest.py` with its own.
- **MyAnimeList:** the links of all 7 anime of the test base opened, each the page of the same anime.
