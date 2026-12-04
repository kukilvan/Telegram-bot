# 03: The search of variants — more candidates, the bridge, expansions, popularity, the ranking (KI-94)

Status: in review
Complexity: complex (external APIs: IGDB and TMDb queries, a request budget, a new ranking)
Blocked by: 02

Spec: `../spec.md`, section 4 (all of it), 2.10 (the «Searched» column), 5.1 (only the fields `expansion` and `weak`, and reading old offers), 5.6 without its KI-87 paragraph, the `offers`, `offer_ranking`, `offer_cards` and `sources/…` rows of section 1, the rows of section 8 about the same record twice, weak variants, an expansion, «Ведьмак 4», a typo in lower case, 6+ variants and the budget, the «Кандидат», rule 7, `KI-94`, code map and tests map lines of section 9, the «`offer_ranking`», «searches on fakes», «IGDB query» and «seven posts» lines of section 10. The sources' real answers: `../answers/sources-2026-12-04.md`. Terms — `CONTEXT.md`. ADRs to read: 0010, 0011 (expansions), 0018 only if platforms are touched. Standards — rules 5, 6, 7, 8, 11.

The cards «Это оно?» stay as they are, one by one with «Да» / «Нет», now up to 5; `heading` and `shown` stay stored until ticket 04.

## What to do

Work in this order; each step leaves the suite green.

1. **What the sources give** (4.4): `INBOX_SEARCH_QUERY` with types 2 and 14, `Titles.search(kind, query, english=False, expansions=False)` (only IGDB reads `expansions`; the web search does not change); `_EXPANSION_TYPES` adds 14 → `EXPANSION`, checked that `igdb_follow_ups` is not changed by it; `Suggestion.popularity` (IGDB `hypes + total_rating_count`, TMDb `popularity`, Shikimori `None`) and `Suggestion.expansion`, both read softly.
2. **`app/tracker/offer_ranking.py` (new)** (4.5–4.7): the match (exact, end, start only without exact; Roman II–XX as Arabic), the weak variant, the order, the noise rule, 3 a candidate, the rounds, at most 5.
3. **The searches** in `offers.py` (4.1–4.3, 4.8): a third of the first weight, at most 4; the companies first, `company_keys` returning `dropped` and `lowered` (`COMPANY_SHARE`); normal form, then as written, then the bridge for a game, then the typo; `MAX_SEARCHES` = 10; the failures as today. `MAX_OFFERS` = 5.
4. **The links** (5.6, KI-94): a Meta store link IGDB does not know — its slug searched as a game at once; nothing found — «Что это?».
5. **The offer** (5.1, `offer_cards.py`): `expansion` and `weak` stored; an old stored offer reads them as false; the card of an expansion says «дополнение».
6. **Docs.** `CONTEXT.md` «Кандидат»: the companies dropped (20+ games) or lowered (1–19); rule 7: the rows of `offers`, `offer_ranking`, `offer_cards`, `sources/igdb_companies`; «one rule — one place»: the Roman numbers live in `offer_ranking`; `KNOWN_ISSUES.md`: KI-94 → `fixed (test: …)`; `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] On fakes built from the saved answers the seven posts give the searched lists of 2.10 and the variants of 4.7, in order.
- [ ] The table of 2.10 holds with the weights after the companies (Team Cherry 1, Facepunch 1.75).
- [ ] The bridge costs two requests, one when the shortened name has no exact record; an analysis never makes more than 10 search requests.
- [ ] A source failing before the first variant fails the analysis; after it, what was found is shown.
- [ ] The web search sends the query it sends today; the follow-up check is unchanged; an added «Sea of Sorrow» is an expansion.
- [ ] A Meta store link IGDB does not know gives variants by its slug without «Что это?».
- [ ] `offers.py` and the other core modules are under their limits; pyflakes clean; code map rebuilt; the full suite green.

## Tests to add

The «`offer_ranking`», «searches on fakes» and «IGDB query» lines of section 10, the «Searched» column of the posts fixture, the Meta slug of 5.6.

## Owner check

The session starts the test bot and writes the launch result in one line. In Telegram, in the **test bot's** chat, forward the posts of `posts.md` once more, one at a time, and press the kind. The bot shows cards «Это оно?» one by one; press «Нет» to see the next (after the last «Нет» the post goes to «Входящие»). Expected, in order (the sources' data of 4 December; a later change of theirs is no fault):

- Silksong, «🎮 Игра»: «Hollow Knight: Silksong», then «… - Sea of Sorrow» with «дополнение»;
- Гарри Поттер, «Сериал»: the series «Гарри Поттер» (2026) first;
- Rust, «Игра»: «Rust» (2018);
- Divinity, «Игра»: «Divinity» (the date not announced), then «Baldur's Gate 3»;
- Dispatch, «Игра»: «Dispatch» of 2025 first;
- Ведьмак 4, «Игра»: «The Witcher IV» (a few seconds of «Ищу…»);
- Глиноликий, «Фильм»: «Клэйфейс».

«Да» adds the title to the test bot's list and ends the post. «Не так»: «не нашёл» for one of these posts, or a studio's or an unrelated game first. The list with posters and several adds are the next ticket.
