# What the sources answer in English (2026-12-26)

Asked live with the test bot's keys for its 222 titles: 187 games, 18 films, 10 series, 7 anime. Names and counts only; no texts of the sources are kept here.

## TMDb (`language=en-US`, one request a title)

- 28 of 28 have an English name and an English description. At the pace of the app (1.5 s apart) they take about 45 s.
- The poster differs from the stored Russian one in 24 of 28.
- Names of seasons other than «Season N» come in English in the same answer (`Limited Series`, `Harry Potter and the Philosopher's Stone`).
- No English text: `title` is then the original in its own letters (`ריסטארט`, a film 1875974), the description is empty. In Russian the same: a Japanese film without a Russian name comes as `仮面ライダーシノビ…`.
- Search: the first page holds the same ids in both languages in 9 of 10 queries looked at (one long answer differs), often in another order; the names in the answer follow the language. «Дюна» in English gives «Dune: Part Three»; «Money Heist» in Russian gives «Бумажный дом», whose original is «La casa de papel», so by the Russian answer the name typed matches nothing.
- Genres of films: 19, of series: 16. Two-part ones: `Action & Adventure`, `Sci-Fi & Fantasy`, `War & Politics`.

## Shikimori (GraphQL)

- `english` is there for all 29 stored entries (seasons, parts, films); one request for all, 0.8 s. Example: `Kusuriya no Hitorigoto 2nd Season` → `The Apothecary Diaries Season 2`.
- Among the 50 most popular announced anime 5 have no `english`, among the running ones 8 of 50: the original (romaji) name stands in.
- `genres { name }` gives the English genre; `Suspense` is «Триллер» in Russian, `Mystery` — «Тайна», `Sci-Fi` — «Фантастика».
- The search by an English name finds the franchise («Attack on Titan», «Frieren», «The Apothecary Diaries»).
- No description is asked for today, in Russian neither.

## IGDB and Steam

- IGDB: 187 of 187 games in one request (10 s with the token); 3 have no `summary`. Four games of the list have a Russian name now; their English one is there.
- Steam `GetItems` with `language=english`: 176 numbers in two requests, 1.5 s, a description for 176 of 176. In Russian 116 of them have a Russian one.
- **Prices do not depend on the language:** in nine stores (IL, US, UA, KZ, DE, PL, BR, RU, GB) every price is written the same in both, and the numbers of the purchase options are the same. Only the names of editions and bundles differ («Набор игр серии Fallout» — «Fallout Franchise Bundle»). So a change of the language breaks neither the price history nor «самая низкая с добавления».

## English posts

`posts.md`: 20 posts written for this stage. The rules of today put the right name first in 0 of 20: they take a whole English sentence for one name. A draft of the rules of section 8 of the spec gives 19 of 20; the last one (post 5) needs the cut of `Season 3` at the end of a name, which the spec has. None of the 25 posts of `tests/fixtures/` is taken for an English one.
