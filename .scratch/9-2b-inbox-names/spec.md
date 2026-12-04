# Spec 9.2b: «Входящие» — the names found in posts, all variants at once

Status: in review

Built from `description.md` (accepted 2026-12-04). Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (no own JavaScript: the tab's buttons are forms with HTMX), 0005 (SQLite: the variants live in the item's JSON column, no migration), 0010 (rules, no AI, no new key). ADR 0010 names «a card with «Да» / «Нет»» among its consequences; this spec replaces that card with one list of variants — the decision itself (the bot takes posts, rules not AI, «Входящие» on the web) stands, so no ADR is superseded. New: ADR 0019 (the offline dictionary, section 3.4).

What was read for it (2026-12-04): IGDB and TMDb asked with the test bot's keys (`answers/sources-2026-12-04.md`); today's rules and a scratch prototype of section 2 run on the owner's seven posts (`posts.md`) and the 18 samples of idea 001 (`tests/fixtures/inbox_samples.md`).

Two facts change the description's picture:
- **IGDB's `search` does find Russian names** (`alternative_names`): «Ведьмак», «Мор», «Корсары», «Киберпанк 2077» all come back. «Ведьмак 4» fails because «The Witcher IV» has no Russian name yet. So no query of Russian names is added; what is added is the normal form (section 3) and the way from a Russian series name to the English one (4.3).
- **«Sea of Sorrow» is an IGDB record of type 14 (update)**, which the search leaves out today (4.4).

Words: a **variant** is what the owner calls an offer in the list (the code keeps `Offer`); the glossary entry «Предложение» says so (section 9).

## 1. Where the code goes

| Module | What changes | Size after (est.) |
|---|---|---|
| `candidates.py` | the rules of section 2; the links move out | ~330 (366 now) |
| `candidate_links.py` (new) | «The links of sources an inbox item carries, read into typed values (pure).»: `SourceLink`, `source_links`, the jut.su slugs and the Meta store slug (2.9), `STEAM`, `META`, `IMDB` | ~120 |
| `candidate_words.py` | the new lists: tech words, engines, studios (2.6), counting words (2.3), joining words | ~80 |
| `name_forms.py` (new) | «The normal form of a Russian name: «Ведьмака 4» → «Ведьмак 4» by the offline dictionary pymorphy3 (pure).» (section 3) | ~120 |
| `offers.py` | the searches of section 4 (which candidates, which queries, the bridge, the budget) | ~330 (349 now) |
| `offer_ranking.py` (new) | «Which records of a search are variants and in which order (pure): the match, the groups, the popularity, the rounds.» (4.5–4.7) | ~150 |
| `offer_cards.py` | `Offer` gains `added`, `expansion`; the line of a variant (6.2); the card of «Это оно?» goes | ~110 |
| `inbox_answers.py`, `inbox.py`, `results.py` | the list instead of the cards, several adds, «Ничего из этого» / «Готово», the 12 hours, KI-87 (section 5) | — |
| `sources/igdb_games.py`, `tmdb_movies.py`, `tmdb_series.py`, `tmdb_movies.Suggestion` | expansions in the inbox search, popularity (4.4) | — |
| `app/bot/inbox_handlers.py` | the presses; the list itself in a new `app/bot/inbox_list.py` — «The bot's list of variants of an inbox item: the album of posters, the text and its buttons.» | ~280 + ~150 |
| `app/web/inbox.py`, `inbox.html`, new `inbox_item.html` | the block of variants, «Добавить», «Готово — убрать запись», the names of an item without a kind (section 7) | — |
| `core.py` | `answer_offer(item, number, accepted)` becomes `add_offer(item, number)`; new `end_inbox_item(item)` | 468 of 470 |

`core.py` has 6 lines left under its limit of 470 (rule 7): the two methods take 4. A ticket that needs more moves a group out of the facade first. `tests/test_tracker_core_split.py` keeps every other module under 400 lines.

## 2. The candidates

Today's rules stay (spec 4 of 6.4, 7 of 9.1d) except what this section changes. Every number below was picked on the posts and kept the 18 samples of idea 001 exactly as they are (the prototype: the first four candidates of every sample unchanged).

### 2.1 Bold pieces

A bold piece is **a name as a whole** when it has at most 6 words and no other rule (2.2–2.4) finds a shorter name inside it. Such a piece is a candidate with `BOLD` (8), as today: «Baldur's Gate 3», «Divinity», «Игра года», «Rust Engine» (then dropped by 2.6).

Any other bold piece is **split**: it is no candidate itself, and each name another rule finds inside it adds `BOLD_INSIDE` = 4 to that name. «Анонсирован второй сезон Dispatch» gives «Dispatch» +4; «В Divinity будет кастомизация членов ящеров» gives «Divinity» +4; «первого дополнения для Hollow Knight: Silksong.» gives «Hollow Knight: Silksong» +4; «На стримингах … вышел боди-хоррор «Глиноликий»» gives «Глиноликий» +4. A split piece with no name inside gives nothing («не будет долбиться в процессор»).

A middle name (2.4) inside a bold piece now counts (today a bold piece blocks it): «новая Дюна» in bold gives «Дюна» (2 + 4).

### 2.2 Latin runs

- **A full stop ends a run** after a word whose last part (after its last inner dot) has at least 4 letters: «Rust Engine. Facepunch» is «Rust Engine» and «Facepunch»; «S.T.A.L.K.E.R. 2», «Mr. Robot», «itch.io» stay one run.
- **The number after a colon (KI-86)** joins unless a counting word follows it: the piece words of today (серия, сезон, часть, episode…) and `COUNT_WORDS` — день/дня/дней, час, минута, секунда, неделя, месяц, год/лет, раз, место, млн, миллион, тыс, «из», процент, балл, очко, игрок, копия, штука, рубль, доллар, евро, `%` (each as a stem, any ending). «Hades: 2 дня» → «Hades»; «Elden Ring: 10 из 10» → «Elden Ring»; «Fallout: 76 вчера» → «Fallout: 76».
- **A lone «From» after a kind word stays (KI-88)**: «сериала From» → «From» (weight of a Latin run after a kind word); elsewhere «from» goes as today.
- **The subject of a plural verb loses 6** (`SUBJECT_PENALTY`): a Latin run or a middle name followed, after a space (and «уже» or «официально» between), by a word of 3+ letters ending in «-ли», «-лись», «-ют», «-ят», «-ются», «-ятся» — a studio or a person: «Team Cherry показали», «Larian рассказали», «Facepunch заявяют», «Джефф Кили уже начали». A singular verb takes nothing: «Rust переезжает», «Sea of Sorrow выйдет».

### 2.3 Counting and joining words

`COUNT_WORDS` (2.2) and `JOINING_WORDS` (of, the, and, a, an, in, on, at, to, for, vs, de, la, no, и, в, на, с, из, или) live in `candidate_words.py`. Joining words are used by 2.1 only through the other rules; they are listed for 3.2.

### 2.4 Russian names

- **A hyphen goes on (KI-89)**: a capitalised Russian word continues after a hyphen with letters of any case: «Человек-паук», «Санкт-Петербург», «Человека-паука».
- The first word of a sentence stays no middle name (tried and dropped: «Смотрю», «Вышла», «Купил» became names).
- A name after a kind word, a quote and a middle name are as today.

### 2.5 No capital, no name

A candidate with no capital letter (Latin or Cyrillic) and no digit is dropped: «new-engine», «производительность кратно возросла», a quote «вау». Not checked: a name message (the owner may type «ведьмак 3»), the fallback of the first line, a slug.

### 2.6 What is never a title

`STOP_NAMES` grows by three groups (compared by the name key, as now):
- **engines and tech**: Unity, Unreal, Unreal Engine, Vulkan, DirectX, OpenGL, FPS, RTX, DLSS, FSR, XeSS, HDR, VRR, 4K, 8K, QHD, Ray Tracing, PvP, PvE, PvPvE, MMO, RPG, JRPG, ARPG, CRPG, MMORPG, RTS, MOBA, AAA, OST, UI, UX, HD, Early Access, Steam Deck, Next Fest;
- **events**: TGA, E3;
- **studios and publishers** that posts name without a company word, and the spellings IGDB does not know: CD Projekt, CD Projekt RED, CD Project, CD Project RED, Ubisoft, EA, Valve, Bethesda, Capcom, Square Enix, Bandai Namco, Sega, Konami, Warner Bros, Riot, Blizzard, Activision.

**An engine** is any name whose last word is «Engine» (a number may follow): «Rust Engine», «Source Engine 2», «Unreal Engine 5».

A word that is both a studio or an engine and a game («Unity» — Assassin's Creed Unity) is on the list only when posts use it as the engine nearly always; a game's full name still passes («Assassin's Creed Unity» is not «Unity»). A studio named like a game («Rust» is no studio) is not listed: the companies of IGDB (4.2) only lower it.

### 2.7 Hashtags

`#Name` (2+ letters, digits or `_`) is a candidate with `HASHTAG` = 3; capitals inside split it into words and `_` is a space: `#HollowKnightSilksong` → «Hollow Knight Silksong», `#Ведьмак` → «Ведьмак». A hashtag of lower-case letters only drops by 2.5 (`#новости`).

### 2.8 Merging

As today (a name inside a longer one is that longer one), after 2.5 and 2.6: a dropped name merges nothing. With the split of 2.1 the long bold sentences that swallowed names are gone.

### 2.9 The Meta store slug (KI-94)

A Meta store link `/experiences/<slug>/<number>` gives its slug as a candidate with `SLUG` (50), hyphens as spaces («asgards-wrath-2» → «asgards wrath 2»). A link without a slug gives none, as now. Its use: 5.6.

### 2.10 The posts

What the rules give (weights after 4.2; normal forms by section 3):

| Post (kind) | Candidates, the first ones | Searched (4.1) |
|---|---|---|
| 26 Silksong (game) | Hollow Knight: Silksong 14, Sea of Sorrow 6, Team Cherry 1 | Hollow Knight: Silksong, Sea of Sorrow |
| 27 Гарри Поттер (series) | Гарри Поттеру 3, Дамблдору 2, Макгонагалл 2, Снейпу 2, Хагриду 2 | Гарри Поттер, Дамблдор, Макгонагалл, Снейп |
| 28 Rust (game) | Rust 10, Facepunch 1.75 | Rust |
| 29 Divinity (game) | Divinity 36, Baldur's Gate 3 14 (Larian dropped: 22 games) | Divinity, Baldur's Gate 3 |
| 31 Dispatch (game) | Dispatch 14, Роберт Робертсон 2, Аароном Полом 2 | Dispatch |
| 32 Ведьмак 4 (game) | Ведьмака 4 4, Джефф Кили −4 | Ведьмак 4 |
| 34 Глиноликий (movie) | Глиноликий 7, Джеймс Уоткинс 2, Том Рис Харрис 2 | Глиноликий |

These seven posts become the fixture `tests/fixtures/inbox_posts_9_2b.md` (a copy of `posts.md`) with their first candidate and searched list as above.

## 3. The normal form of a Russian name

### 3.1 The tool

The offline dictionary **pymorphy3** (MIT; `pymorphy3`, `pymorphy3-dicts-ru`, `dawg2-python`, and `setuptools`, which it needs on Python 3.12): about 24 MB more in the image, no key, no network. Endings tried in the search lost: every Russian name would cost 2–4 more requests (a TMDb search, an IGDB one) and give false forms that a source sometimes matches. Ticket 02 measures before it builds: the load time on the PC, the memory of the process before and after the load (`docker stats`), and the normal forms of 3.3; a load over 3 s or more than 60 MB of memory comes back to the owner before the ticket goes on.

### 3.2 The rule

`name_forms.normal(name) -> str`, pure for its caller (the dictionary is loaded once, at the first call, and kept; a failure to load goes to the log once and every name stays as written).

1. A name with no Cyrillic word stays as it is.
2. The **head** of the name is its first words up to and including the first noun (pymorphy's `NOUN`, a first name and a surname too), with the adjectives and participles before it, then every next noun in the same case (an apposition: «Гарри Поттеру»), and «и» with a noun in that case («Мастера и Маргариты»). A word the dictionary calls indeclinable (`Fixd`: «Гарри») joins the head in any case. A hyphenated word is one word («Человека-паука»). Digits and Latin words end the head.
3. **No change** when every noun of the head has a nominative reading (the name is in its normal form already: «Игры престолов» may be the plural; «Глиноликий»).
4. **Else** each word of the head goes to the nominative of its own number (`inflect({"nomn"})`, the plural stays plural: «Ходячих мертвецов» → «Ходячие мертвецы»); the words after the head stay as written («Игре престолов» → «Игра престолов»). A word the dictionary cannot inflect stays as written.
5. Each word keeps the case of its first letter as written («Ведьмака» → «Ведьмак»).

### 3.3 Examples (tests on the real dictionary)

«Ведьмака 4» → «Ведьмак 4»; «Ведьмаке» → «Ведьмак»; «Гарри Поттеру» → «Гарри Поттер»; «Человека-паука» → «Человек-паук»; «Аароном Полом» → «Аарон Пол»; «Игре престолов» → «Игра престолов»; «Ходячих мертвецов» → «Ходячие мертвецы»; «Мастера и Маргариты» → «Мастер и Маргарита»; «Майора Грома» → «Майор Гром»; «Глиноликий», «Дюна», «Барби», «Dispatch», «Hollow Knight: Silksong» unchanged. A form the dictionary gets wrong in ticket 02's measurement is written into the test as it comes out, with a comment, and into `KNOWN_ISSUES.md` if it costs a variant.

### 3.4 Where it is used, and ADR 0019

- the search of a candidate (4.3);
- the query of «Найти» (the first candidate in its normal form, `inbox._new_item` and `_join`; computed before the write session opens, so a first load of the dictionary holds no write lock);
- the names of an item without a kind on the web (7.3).

The candidates themselves keep their written form (the weights, merging and the tests of section 2 do not depend on the dictionary).

ADR 0019 «Russian names are put into their normal form by an offline dictionary (pymorphy3)»: context (cases broke the search: «Ведьмака 4», «Гарри Поттеру»), the decision, the options lost (endings tried in searches: requests and false forms; AI: ADR 0010), consequences (about 24 MB in the image, the measured load and memory, a dictionary update comes with `requirements.lock`, a failure to load leaves names as written). Written by ticket 02 with the measured numbers.

## 4. The search of variants

`OfferSearch` keeps its two ways in: `by_kind` (after «Что это?») and `by_links` (links of sources, no question).

### 4.1 Which candidates

1. The companies of IGDB (4.2) are asked first; dropped ones go, lowered ones lose weight; the order is made again.
2. **Searched**: the candidates whose weight is at least a **third** of the first one's (a half today), at most **4** (3 today). A name Steam gave a number IGDB does not know and a name message come first, as today.

### 4.2 Companies

One request for the first 10 Latin candidates, as today (`sources/igdb_companies`). A company with at least 20 games is dropped, as today. **New**: a company with 1–19 games («Team Cherry» 10, «Facepunch Studios» 11) keeps a quarter of its weight (`COMPANY_SHARE` = 0.25): it is searched only when nothing stronger is there. `company_keys` returns both sets (`dropped`, `lowered`).

### 4.3 The queries of a candidate

In order, each only while the candidate has no matched record (4.5) and the budget lasts:
1. **its normal form** (section 3);
2. **as written**, when it differs from the normal form;
3. for a game, **the bridge**: a candidate with a Cyrillic word whose last word is a number (1–99, Arabic or Roman) is searched without that number («Ведьмак»); the first record (in the order of 4.6) one of whose names has exactly the key of the shortened name gives its English name (`original_name`, «The Witcher»); that name with the number («The Witcher 4») is searched, and a record matching it (with numbers, 4.5) is a variant. Two requests; nothing exact at the first — no second.
4. the typo of a name message (5.4 of 6.4, 8.2 of 9.1d), as today, after 1–3.

**The budget** of one analysis: at most **10** search requests (`MAX_SEARCHES`), the typo included; the companies and the lookups of links are not counted. Measured cost of a request: IGDB 0.2–1.1 s, TMDb 0.02–0.2 s. Typical posts take 2–5 requests (Ведьмак 4: four — about 3 s). When the budget ends the rest is not searched, with no log line.

### 4.4 What the sources give

- **IGDB, the inbox search** asks the types of the web search plus **2 (expansion)** and **14 (update)**: `INBOX_SEARCH_QUERY`, `Titles.search(kind, query, english=False, expansions=False)` — only IGDB reads `expansions`; the web search does not change. A record of type 2 or 14 counts only by an exact or an end match (4.5), never by a start match, and its line says «дополнение» (`Suggestion.expansion`). `_EXPANSION_TYPES` adds 14 → `EXPANSION`, so an added «Sea of Sorrow» is an expansion on its card and in the list («дополнение», as the stage 6.3 games); ticket 03 checks that the follow-up check (`igdb_follow_ups`, which reads the `expansions` field of the parent) is not changed by it.
- **Popularity** (`Suggestion.popularity: float | None`): IGDB `hypes + total_rating_count` (a missing field is 0; both fields are added to the suggestion fields), TMDb `popularity`, Shikimori `None` (unknown).

### 4.5 Which records are variants

`offer_ranking.match(name, record)` compares the name with every name of the record (`name`, `original_name`, `other_names`) by the name key, where a lone Roman number II–XX is the same word as its Arabic one («The Witcher IV» = «The Witcher 4»):
- **exact** — a key equal to the name's;
- **end** — a key that ends with the name's after a separator of the record's own name (`:`, ` - `, ` – `, ` — `): «Hollow Knight: Silksong - Sea of Sorrow» for «Sea of Sorrow»;
- **start** — a key that starts with the name's and a space («Гарри Поттер: Волшебники выпечки» for «Гарри Поттер»); counted **only when the answer has no exact record** (today it always counts: «Rust» brought «Rust Rails», «Rust Moon»…).

**The weak variant**: when a candidate's answer has no match at all, its first record is a weak variant if the candidate is the first one, a quote or a whole bold piece («Глиноликий» → «Клэйфейс», TMDb's only record). Weak variants come after all matched ones.

### 4.6 The order of a candidate's records

1. exact, then end, then start;
2. the group of today (5.3 of 6.4): a year of the item, new (from 2 years ago), no date, the rest;
3. more popular first; `None` keeps the source's order;
4. the source's order.

**No noise**: a record of the last group (released over 2 years ago) with popularity 0 is left out when its candidate has another record («Dispatch» 2020 and 2021, «Divinity» 2021 and 2022, «Hollow Knight Silksong» 2021). `None` (Shikimori) is never 0.

At most **3** records a candidate (`PER_CANDIDATE`, 2 today).

### 4.7 The list

The records of the links first (as today), then **rounds**: the first record of each searched candidate in the candidates' order, then the second of each, then the third; then the weak variants in the candidates' order. Each record once (`kind` + `external_id`); at most **5** (`MAX_OFFERS`). A record already in the list keeps its place and is marked (6.2).

What the posts give (from the answers of 2026-12-04):

| Post | Variants |
|---|---|
| 26 | Hollow Knight: Silksong (2025); Hollow Knight: Silksong - Sea of Sorrow (дополнение, 2026) |
| 27 | Гарри Поттер (series, 2026), and what «Дамблдор», «Макгонагалл», «Снейп» match exactly |
| 28 | Rust (2018) |
| 29 | Divinity (date not announced); Baldur's Gate 3 (2023) |
| 31 | Dispatch (2025); Dispatch (no date); Dispatch (no date) |
| 32 | The Witcher IV (выйдет в 2028), by the bridge |
| 34 | Клэйфейс / Clayface (2026), weak |

### 4.8 Failures

As today: a source failing before the first variant fails the analysis (`source_failed`); after it, the failure goes to the log and what was found is shown. A 429 of IGDB is a failure (an `at_once` request is not repeated). No keys of IGDB — `not_connected`.

## 5. The item and its moves

### 5.1 What the item keeps

`inbox_items.offers` (JSON, no migration) holds the variants in their order. Each:

```json
{"kind": "game", "external_id": "381684", "name": "…", "original_name": "…", "released": "2026",
 "details": "ПК, PS5", "poster": "https://…", "expansion": true, "weak": false, "added": false}
```

`added` — the owner added it from this item (in the bot or on the tab); `weak` — 4.5; `expansion` — 4.4. `heading` and `shown` are no longer written (ticket 03 still shows cards one by one and keeps them until ticket 04); reading an old stored offer takes them as absent (`added` false, `expansion` false, `weak` false). Whether a variant's title is in the list is read each time the list is shown (the bot's list, the tab), never stored.

`InboxReason` gains `not_chosen` «не выбрано» (stored as text, 24 characters: no migration).

### 5.2 Adding a variant

`Tracker.add_offer(item_id, number)` (the bot and the tab): the title is added as on the web (`Titles.add_title`); then, in one write session that reads the item again, the variant gets `added` true. The item stays in its state (waiting or «Входящие»). The answer (`InboxReply`): `ADDED` with the title and the list (5.5), `IN_LIST` when the title was in the list already (the variant gets `added` true too: the owner wanted it here), `ADD_FAILED` / `ADD_NOT_CONNECTED` as today, `GONE_FROM_SOURCE` when the source no longer knows the record (`TitleNotFound`; today «Нет» was done instead), `DEAD` for a number the item does not have. An item removed meanwhile: the title is added, the answer is `ADDED` without a list.

### 5.3 Ending an item

`Tracker.end_inbox_item(item_id)` — the last button of the bot's list:
- **something added** («Готово»): the item is deleted; the answer `DONE` with the count of the added variants;
- **nothing added** («Ничего из этого»): the item goes to «Входящие» with `not_chosen` (an item there already only gets the reason); the answer `NOT_CHOSEN`.

The tab's «Готово — убрать запись» is «Убрать» (`forget_inbox_item`): the item is deleted.

### 5.4 The 12 hours and a new post

- `Inbox.expire`: a waiting item older than 12 hours with **an added variant is deleted** silently; one without goes to «Входящие» «без ответа», as today.
- `Inbox.take_in` (a new item): every waiting item with an added variant is deleted; the others go to «Входящие» «без ответа» and are counted for «Предыдущий пост без ответа ушёл во «Входящие».» — a deleted item is not counted.
- An item in «Входящие» stays until «Убрать» / «Готово — убрать запись» or an add on the Search page (as today), with or without added variants.

### 5.5 What the bot gets

`InboxOutcome.OFFER` becomes `VARIANTS`; `InboxReply.offer` (`OfferCard`) becomes `InboxReply.variants: VariantList | None`:

```python
@dataclass(frozen=True)
class VariantRow:            # results.py
    number: int              # 0-based place in the item
    text: str                # the two lines of 6.2, without the number
    button: str              # the name for the button
    poster: str | None       # as the title stores it
    added: bool
    in_list: bool
    title_id: int | None

@dataclass(frozen=True)
class VariantList:
    item_id: int
    heading: str             # «Нашёл в посте:», «Нашёл:», «Возможно, вы имели в виду:»
    rows: tuple[VariantRow, ...]
    any_added: bool
```

The text lines are made by the core (`offer_cards.variant_text`, pure; the today of the owner's zone), the buttons and the album by the bot (`app/bot/inbox_list.py`).

`InboxEntry` (the tab) gets `variants: tuple[VariantRow, ...]` and `names: tuple[str, ...]` (7.3); `Inbox` reads «in the list» through `Pollers.reader_of(kind).known_ids` in the read session of `items()` (one query per kind present).

### 5.6 The links

`by_links` gives the list as `by_kind` does (the variants of the links first). A Meta store link IGDB does not know (KI-94) no longer falls to «Что это?»: its slug (2.9) is searched as a game at once, like the name Steam gives an unknown Steam number; nothing found — «Что это?», as now.

**KI-87**: the end of the pause (`pause_over` → `_finish`) answers nothing (`NOTHING`) for an item that is no longer waiting; its variants are still stored, so the tab shows them. The kind's analysis keeps showing the list of an item a new post moved meanwhile (7.4 of 6.4: the owner pressed the kind).

## 6. The bot

### 6.1 The flow

1. A post (or a name) → «Что это?» with the kinds and «🗑 Не сохранять», as now. Links of a source: no question (5.6).
2. A kind press: the popup «Ищу…» (as now), the buttons of the question go, and the bot shows «печатает…» (`send_chat_action(typing)`, again every 4 s) until it answers. The answer is **two messages**: the album of posters (6.3), then the list (6.2). Nothing found: «Не нашёл — сохранил во «Входящие». Разберите в веб-приложении.»; a source failed / not connected — the texts of today.
3. «Предыдущий пост без ответа ушёл во «Входящие».» starts the list's text (not the album) when the list is the first answer of an item with links.

### 6.2 The list

Text (an example with three variants, the owner's today 2026-12-04):

```text
Нашёл в посте:

1. 🎮 Hollow Knight: Silksong
2025 · ПК, PS5, Xbox Series, Switch 2 · уже в списке

2. 🎮 Hollow Knight: Silksong - Sea of Sorrow
дополнение · выйдет в 2026 · ПК, PS5, Switch 2

3. 🎬 Клэйфейс (Clayface)
2026
```

- Heading: «Нашёл:» for a name message, «Возможно, вы имели в виду:» when every variant comes from a corrected typo, «Нашёл в посте:» otherwise.
- First line of a variant: `<n>. <icon> <name>`, and ` (<original name>)` when its key differs from the name's.
- Second line, the parts that exist joined by « · »: «дополнение»; the date (`released_line` of today: «выйдет 11 декабря 2026», «выйдет в 2028», «дата не объявлена», the year once out); the platforms of a game; «уже в списке» (the title is in the list and was not added from this item); «✅ добавлено» (added from this item).
- Buttons, one per row: `<n>. <name>`; ` · в списке` after a title in the list; `✅ <n>. <name>` once added. The last row: «Ничего из этого» while nothing is added, «Готово» after. Callback data: `inb:<item>:v:<n>` (a variant), `inb:<item>:e` (the last button).

### 6.3 The album

- The variants with a poster, in the list's order, each photo by its address (`poster_url(poster, CARD_SIZE, poster_site)`, as the cards), its caption the variant's number («1», «2»…). Two or more — `send_media_group` (Telegram takes 2–10); one — one photo with its caption; none — no album, the list alone.
- Telegram refusing the album (a poster it cannot fetch fails the whole album) — a warning in the log, the list comes alone. The list never waits on a retry.
- `Chat` (`card_message`) gains `answer_media_group` and `answer_photo`, and `OwnerChat` sends them with `bot.send_media_group` / `send_photo`.
- How Telegram shows the numbers under an album is checked live by the owner in ticket 04 (the captions of several photos); the list's order is the album's in any case.

### 6.4 The presses

Rule 8: the popup at once, the work, then messages.

| Press | Popup | Then |
|---|---|---|
| a variant, can be added | «Добавляю…» | the card «✅ Добавлено в список» (`titles.show`), the question about seasons for a series or an anime (as today); the list's buttons are edited: this one `✅ …`, the last «Готово» |
| a variant whose title is in the list | «Уже в списке» | nothing |
| a variant added already | «Уже добавлено» | nothing |
| a variant the source lost | «Добавляю…» | «Не нашёл этот тайтл в {source} — выберите другой.» |
| add failed / not connected | «Добавляю…» | «Не удалось получить данные из {source}. Нажмите кнопку ещё раз чуть позже.» / «Игры не подключены: нет ключей IGDB в .env.»; the buttons stay |
| «Готово» | — | the list's buttons go; «Готово: добавлен 1 тайтл.» / «Готово: добавлено 2 тайтла.» / «… 5 тайтлов.» (`cards.plural`) |
| «Ничего из этого» | — | the list's buttons go; «Сохранил во «Входящие» — там видны те же варианты и «Найти».» |
| any, item gone | «Эта запись уже разобрана.» | nothing |
| a number the item does not have, data the bot cannot read | «Эта кнопка больше не работает.» | nothing |

The list of an item in «Входящие» (moved by a new post) keeps working: adds and «Ничего из этого» / «Готово» act on it there.

**Old cards** «Это оно?» (`inb:<item>:y:<n>`, `n:<n>`) of an item waiting at the update read as unknown data: «Эта кнопка больше не работает.» The item reaches «Входящие» by its 12 hours, where the tab shows its offers as variants. At most one item waits at a time, so this touches at most one post.

## 7. The tab «Входящие»

Mockup `mockups/inbox-tab.html`, accepted as drawn; the page's look is part 9.2c.

### 7.1 The block of variants

An item with variants shows, between its text and its actions, «Нашёл в посте:» and a row per variant: the small poster (`LIST_SIZE`, the `poster` macro), `<icon> <name>` (with the original name as in 6.2), the second line of 6.2 without «уже в списке» / «✅ добавлено», and on the right:
- «Добавить» — a form `POST /inbox/{item}/add/{n}` (`hx-post`, the whole item is swapped: `hx-target="#inbox-{item}"`, `outerHTML`), the fragment `inbox_item.html` (the same markup the page uses for an item);
- «В списке» — a link to the title's card, for a title in the list not added here;
- «✅ Добавлено» — text, for one added here.

### 7.2 After «Добавить»

The item comes back with that row «✅ Добавлено» and its «Убрать» reading «Готово — убрать запись» (the same form). A failure keeps the row's «Добавить» and puts a line under it: «Не удалось получить данные из {source}. Попробуйте ещё раз чуть позже.», «Игры не подключены: нет ключей IGDB в .env.», «{source} больше не знает этот тайтл.». An item gone: the empty place and the menu with the new number out of band (`inbox_removed.html`). Without HTMX the form goes back to the page.

### 7.3 An item without a kind

An item with text and no kind shows «Похоже на названия (нажмите — откроется Поиск с этим названием, тип выберете там):» and the names as links: the searched candidates of 4.1 without the companies (no network on a page), in their normal form, at most 4; each opens `/search?q=<name>&inbox=<item>` (the Search keeps its kind of the session). No names — no line.

### 7.4 «Найти»

Opens the Search with the item's query: since this stage the first candidate in its normal form (3.4); items stored before keep their query.

## 8. Edge cases

| Case | What happens |
|---|---|
| The same record from a link and a name, or from two candidates | once, at its first place |
| Every variant's title is in the list | the list as usual; «Ничего из этого» moves the item to «Входящие» |
| Nothing but weak variants | the list of them |
| An expansion found by its game's name only | a start match, so only when the game's name has no exact record |
| «Ведьмак 4» with no record «Ведьмак» by exact key | no bridge variant; the list of what else matched, or «не нашёл» |
| A name message in lower case («ведьмак 3») | a candidate (2.5 does not apply); the normal form; the typo rule as today |
| The dictionary fails to load | a log line once; names searched as written; the app works |
| A post with 6+ good variants | the first 5 by 4.7; the rest is reached by «Найти» |
| Album: no poster at all | no album |
| Album: Telegram refuses it | a warning, the list alone |
| A variant pressed twice fast | the second: «Уже добавлено» or «Добавляю…» then «Уже в списке» (the add is idempotent: `IN_LIST`) |
| «Готово» on the tab, then a variant pressed in the bot | «Эта запись уже разобрана.»; nothing is added |
| An add from the bot while the tab is open | the tab shows it at its next load |
| An item with an added variant reaches 12 hours | deleted, silently (no «Входящие») |
| A new post while the previous one has an added variant | the previous one is deleted, no «Предыдущий…» line for it |
| A variant added, then the title deleted from the list | the variant stays «✅ добавлено» / «✅ Добавлено» |
| The budget of 10 searches ends | the rest is not searched; what was found is shown |
| An old stored offer (before the update) on the tab | read with `added` false; shown as a variant |

## 9. Docs

- `CONTEXT.md`: **Кандидат** — the bold split, the companies dropped (20+ games) or lowered (1–19), the normal form; **Предложение** — «a record of a source the bot shows for an inbox item in one list «Нашёл в посте:» (up to 5), with a button each; the owner may add several, «Готово» ends the item; the owner calls it «вариант»» (and «Это оно?» / «Да» / «Нет» go); **Входящие** — the reason `not_chosen` «не выбрано», an item with added variants leaves by «Готово» or its 12 hours; new **Нормальная форма** (normal form): «the name in the nominative, as a source searches it: «Ведьмака 4» → «Ведьмак 4»; In code: `name_forms.normal`».
- `docs/coding-standards.md`, rule 7: the rows of `candidates`, `candidate_links`, `candidate_words`, `name_forms`, `offers`, `offer_ranking`, `offer_cards`, `inbox_answers`, `sources/igdb_companies` follow the modules of section 1; «one rule — one place»: the name key stays `candidates.name_key`, the Roman numbers live in `offer_ranking`.
- `docs/adr/0019-…` (ticket 02).
- `KNOWN_ISSUES.md`: KI-86, 87, 88, 89, 94 → `fixed (test: …)` by the tickets that fix them.
- `docs/code-map.md` by `tools/code_map.py`; `docs/tests-map.md` for new test modules.
- No `docs/nas-changes.md` entry: a new dependency is a rebuild.
- `docs/project-spec.md`: nothing (no later stage changes).

## 10. Tests

Automated:
- the seven posts (fixture of 2.10): the first candidate, the searched list; the 18 samples of idea 001 unchanged;
- each rule of section 2 on a made-up line (bold whole / split, the full stop, counting words, «From», the plural verb, the hyphen, no capital, the stop groups, an engine, hashtags, the Meta slug);
- the normal forms of 3.3 on the real dictionary; a failing load (the loader replaced) leaves names as written;
- `offer_ranking`: the matches (Roman numbers, end, start only without exact), the order, the noise rule, the rounds, 5, the weak variants last;
- the searches on fakes: the third and 4, the companies dropped and lowered, normal form then written, the bridge (two requests, none when the first has no exact key), the budget of 10, failures before and after the first variant;
- the IGDB query with types 2 and 14 for the inbox only, popularity read softly (saved answers of `answers/`);
- the item: `add_offer` (added, in the list, failures, gone), `end_inbox_item` both ways, the 12 hours and a new post with an added variant, KI-87, old stored offers read;
- the bot: the list's text and buttons for every state, the album (2+, 1, none, refused), each press of 6.4, an old card's button, the chat action;
- the tab: the block, «Добавить» with HTMX and without, the failures, «Готово — убрать запись», the names of an item without a kind, «Найти»;
- `test_tracker_core_split`, `test_code_map`, pyflakes.

The owner checks live (the test bot): the seven posts forwarded again with their kinds — each gives the variants of 4.7; a post with several titles — two added, then «Готово»; «Ничего из этого» — the item on the tab with its variants and «Добавить»; the album's numbers as Telegram shows them; a post left without an answer — its names on the tab as links.

## 11. Tickets

| # | Ticket | Spec | Complexity | Blocked by |
|---|---|---|---|---|
| 01 | The candidate rules: bold split, the full stop, KI-86, 88, 89, no capital, the stop groups and engines, the plural verb, hashtags, the Meta slug; `candidate_links.py`; the posts fixture. Owner check: «Найти» of the posts' items on the tab opens the right name (written form) | 1, 2, 9 (rule 7 rows of the candidates) | medium | — |
| 02 | The normal form: pymorphy3 measured, then in `requirements.txt`/`.lock`, `name_forms.py`, ADR 0019, the query of «Найти». Owner check: «Найти» of «Ведьмака 4» and «Гарри Поттеру» opens «Ведьмак 4», «Гарри Поттер» | 3, 7.4 | medium | 01 |
| 03 | The search of variants: 4.1–4.8 (`offer_ranking.py`, the companies lowered, the bridge, IGDB types 2 and 14 and popularity, TMDb popularity, the budget), still shown as today's cards «Это оно?» one by one, up to 5. Owner check: the seven posts give the variants of 4.7 card after card | 4, 5.6 (the Meta slug searched) | complex | 02 |
| 04 | The bot's list: section 5 (the item, several adds, «Готово», «Ничего из этого», the 12 hours, KI-87, `core.py` methods) and section 6 (the album, the list, the presses, the old cards). Owner check: the scenarios of section 10 in Telegram | 5, 6, 8 | complex | 03 |
| 05 | The tab: section 7. Owner check: the tab's block, «Добавить», «Готово — убрать запись», the names of an item without a kind | 7, 8 | medium | 04 |

About 9 sessions in all, as the description estimated (description, spec, slicing, 5 tickets, review).

## 12. Decisions for the owner

1. **The dictionary pymorphy3** (+24 MB in the image, measured in ticket 02 before it goes in; ADR 0019) over endings tried in the search.
2. **Old cards «Это оно?»** waiting at the update answer «Эта кнопка больше не работает.» (at most one post; it reaches the tab with its variants).
3. **A new post closes a previous post that has an added title**, silently, as its 12 hours would.
4. Companies with 1–19 games in IGDB only lose weight; studios IGDB does not know and engines are on a fixed list that grows with real posts.
