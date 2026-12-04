# Stage 9.2b: «Входящие» — the names found in posts, all variants at once

Status: in review

Part b of `.scratch/9-2-real-use/description.md` (accepted 2026-12-04); this file is the source of truth for the part. Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (no own JavaScript: the tab's new buttons are forms and HTMX), 0010 (the bot takes posts and names; rules, not AI — it stays: no AI, no new key), 0005 (SQLite: the item keeps its variants). No ADR is contradicted. A Russian dictionary as a new dependency (open question 1) is a choice the spec records; if taken, it gets an ADR of its own.

## Goal

After a week of real use the owner says the recognition of «Входящие» is weak: it misses titles even in the simplest posts, where the only English word is the game's name. Ten real posts forwarded to the test bot in this session confirm it: seven of them ended in «Входящие» «не нашёл». The part makes the bot find the names a person sees at once, in any case and in Russian too, and show every likely title at once, so the owner taps the right one instead of answering «Нет» card after card. The «Входящие» tab gets the same variants.

## What the owner's posts showed

The posts: `posts.md` (verbatim, with the bold pieces Telegram marked). Each was run through today's rules (`candidates`, `offers.searched`) and the right names were asked of the sources (IGDB, TMDb) from the test bot's container:

| Post (kind chosen) | Should give | Today's searched candidates | Why it failed |
|---|---|---|---|
| ⚡️Анонсирован второй сезон **Dispatch** (game) | Dispatch | «Анонсирован второй сезон Dispatch» | the bold first line is one candidate, and «merging into a longer name» swallows «Dispatch» |
| В **Divinity** будет кастомизация… (game) | Divinity | Larian, Baldur's Gate 3, the bold first line | the same; the studio comes first |
| ‼️**Rust** переезжает на новый движок (game) | Rust | Unity, new-engine, FPS | «Rust» is merged into the bold «Rust Engine. Facepunch» (joined across a full stop); an engine, a Steam branch and «FPS» count as names |
| Трейлер дополнения для **Hollow Knight: Silksong** … **Sea of Sorrow** (game) | Silksong, its expansion Sea of Sorrow | Team Cherry, «первого дополнения для Hollow Knight: Silksong», Sea of Sorrow | the studio first; the name is inside a bold piece with Russian words |
| «**Ведьмака 4**» покажут на TGA (game) | Ведьмак 4 (The Witcher IV) | CD Project RED, «Ведьмака 4» | the case; and the game search of IGDB never looks at Russian names |
| Постеры сериала по «**Гарри Поттеру**» (series) | Гарри Поттер (2026) | «Гарри Поттеру» | the case: TMDb finds nothing for «Гарри Поттеру», the series for «Гарри Поттер» |
| Вышел боди-хоррор «**Глиноликий**» (movie) | Глиноликий | the bold first line | the bold line swallows the quoted name; TMDb finds the film for «Глиноликий», but calls it «Клэйфейс», so the name key would not match it either |

What the sources answered (2026-12-04): IGDB finds Dispatch (the 2025 game is the 4th of five «Dispatch»), Divinity (the announced one has no year), Rust (2018) and Hollow Knight: Silksong; it finds nothing for «Ведьмак 4», «Sea of Sorrow» or «Team Cherry». IGDB keeps Russian names of many games in `alternative_names` («Ведьмак 3: Дикая охота», «Мор. Утопия», «Корсары: Проклятие Дальних Морей»), which its `search` does not use; a query `where alternative_names.name ~ *"…"*` finds them. The Steam store search does not know Russian names. TMDb searches Russian names in the normal case only.

The causes, by weight:

1. **A bold line or a long bold piece becomes one long candidate**, and the merge into a longer name drops the real name inside it. This is behind every «one English word» failure the owner met.
2. **Names of studios, engines, services and tech words win over titles** (Team Cherry, Larian, Facepunch, CD Project RED, Unity, Vulkan, FPS, a Steam branch name). Only IGDB companies with at least 20 games are dropped today.
3. **Another case** («Ведьмака», «Гарри Поттеру»).
4. **Russian names of games** are not searched in IGDB's Russian names.
5. **A source names the title differently** («Глиноликий» → «Клэйфейс»): only the first candidate may give an offer without a name match, so the others are lost.
6. **Only one card at a time, at most 3**: the owner answers «Нет» to each before the next.

## What the owner will see at the end

Mockups: `mockups/bot-message.html` (the owner chose variant **C**) and `mockups/inbox-tab.html` (accepted as drawn). Texts there are drafts; the spec fixes them.

### In the bot

1. The owner forwards a post (or sends a name). The bot asks «Что это?» with the kind buttons and «🗑 Не сохранять», **as now** (the owner's choice: the question stays). A link of a source still needs no question.
2. After the kind, the bot answers with **two messages**:
   - an **album of posters** of the variants, each numbered (Telegram allows no buttons under an album);
   - a message «Нашёл в посте:» with up to **5** variants (the owner's choice), each a line: number, kind emoji, name, then a short line — year or «выйдет …» with its precision, platforms for a game, «дополнение» for an expansion, «уже в списке» for a title already in the list. Under it one button per variant with its number and name, then «Ничего из этого».
3. A press on a variant adds it as «Да» does today: the card «✅ Добавлено в список» with its poster and «Карточка» comes, and the pressed button becomes «✅ 1. …». **The list stays**: the owner may add another title of the same post (the owner's wish). «Ничего из этого» becomes «Готово» after the first add. A variant already in the list is marked and opens nothing new.
4. «Готово» ends the item («Готово: добавлен 1 тайтл.»). «Ничего из этого» with nothing added moves the item to «Входящие» with its variants («Сохранил во «Входящие» — там видны те же варианты и «Найти».»). An item with something added and no «Готово» is closed on its own at the end of the 12 hours (`WAIT_FOR`), and does not go to «Входящие» (the owner's choice: the item leaves by «Готово»).
5. One variant found: the same two messages with one line and one button (the album is then the one poster). Nothing found: «Не нашёл — сохранил во «Входящие».», as now.
6. A posters album that cannot be sent (no poster at all, Telegram refuses one) never stops the list: the list comes alone.

### In the «Входящие» tab

1. An item with a kind and variants shows the block «Нашёл в посте:» — a row per variant with a small poster, the name, the short line and «Добавить» («В списке» for a title in the list).
2. After «Добавить» the row says «✅ Добавлено», the other rows stay, and the item gets «Готово — убрать запись»; the item stays in the tab until then (the same rule as the bot).
3. An item without a kind (the question had no answer) shows the names found in it as links («Похоже на названия»): each opens the Search with that name; the kind is chosen there.
4. «Найти» opens the Search with the first name in its normal form («Ведьмак 4», not «Ведьмака 4» or the first 60 characters of the post).
5. The rest of the page is as now; its new look is part 9.2c.

### The recognition (the bot, the tab and «Найти» alike)

- Every name-like piece of a post is a candidate: Latin runs (as now), names in quotes, after a kind word, bold pieces, capitalised Russian names anywhere (with a hyphen inside: «Человек-паук», KI-89), hashtags, the slug of a link (a Meta store link too, KI-94).
- A bold piece or a line is split into its names: a long bold line no longer hides the name inside it; a bold piece never joins across a full stop.
- A name in another case is searched in its normal form: «в «Ведьмаке»» → «Ведьмак», «по «Гарри Поттеру»» → «Гарри Поттер», «про Человека-паука» → «Человек-паук».
- A Russian name of a game is searched in IGDB's Russian names too.
- Names of companies (studios, publishers), engines, services and common tech words are no titles: they drop before the search or count least.
- A variant is shown only when a source found it by an exact or a close name, or the source's top record for a quoted or bold name (the «Клэйфейс» case); the variants of all candidates are ranked together, at most 5, each record once.
- A Meta store link IGDB does not know: its slug is the name, and the kind is game without «Что это?» (KI-94).

## In scope

- The candidate rules (`app/tracker/candidates.py`, `candidate_words.py`): bold lines and pieces split into names, no merge across a full stop, the stop words of studios, engines, services and tech, Russian names anywhere, hyphens, hashtags, KI-86, 88, 89.
- The normal form of Russian names (the tool: open question 1) and the search of IGDB's Russian names.
- The offers (`app/tracker/offers.py`, `offer_cards.py`): up to 5 variants ranked together, a renamed record of a quoted or bold name, several adds from one item, «Готово», the end at 12 hours with something added.
- The bot (`app/bot/inbox_handlers.py`): the album of posters, the list message, its buttons and their changes; KI-87 (an item no longer waiting gets no list).
- The tab (`app/web/inbox.py`, `inbox.html`): the block of variants with «Добавить», «Готово — убрать запись», the names of an item without a kind, «Найти» by the normal form.
- `CONTEXT.md`: «Предложение» and «Кандидат» follow the new flow (one list of variants instead of cards «Это оно?»).
- The posts of `posts.md` and the examples of `docs/ideas/001-telegram-inbox-examples.md` become test cases of the rules.

## Out of scope

- AI or any service with a key (ADR 0010).
- Guessing the kind without the question (the owner kept «Что это?»).
- The new look of the tab and of the bot messages beyond the list itself (part 9.2c).
- Splitting `pollers/game_follow_ups.py` (review 9.1d's wish waits for a change of that module; this part does not touch it).
- Searching every kind at once.

## Pulled-in entries and wishes

| KI | What | Here |
|---|---|---|
| KI-86 | A number after a colon joins a Latin name before a counting word («Hades: 2 дня») | the number joins only when no Russian counting word follows (spec picks the rule on the posts) |
| KI-87 | An item moved to «Входящие» during its lookups still gets its card | the list path answers nothing for an item that no longer waits |
| KI-88 | The series «From» alone is no candidate | a lone «From» after a kind word stays |
| KI-89 | «Человек-паук» cut at the hyphen | a Russian word goes on after a hyphen |
| KI-94 | A Meta store link IGDB does not know asks «Что это?» | its slug is the name; the kind is game |

- Not pulled in: KI-93 (waits for the next IGDB platform number), KI-95 (anime film after migration 0020, if met).
- Wishes of earlier reviews: `core.py` is at 464 of 500 lines — a ticket that adds facade methods moves a group out first if it would pass 500 (review 9.1b); `candidates.py` (366) and `offers.py` (349) are near the 400 lines of rule 7: the spec plans where new rules live (e.g. a module for the normal form, one for the list of variants).

## Decisions taken with the owner

1. «Что это?» stays before the search (over guessing the kind, or searching every kind).
2. At most 5 variants in one message.
3. The bot's list is variant C: an album of numbered posters, then the list message with one button per variant (over a list with buttons only, or number buttons).
4. Several titles can be added from one post; the item leaves by «Готово» (in the bot and the tab), or is closed at the end of its 12 hours when something was added.
5. The «Входящие» tab shows the variants with «Добавить», and the names of an item without a kind as links to the Search (as drawn).
6. The owner's failed posts were forwarded to the test bot in this session (`posts.md`).

## Open questions for the spec

1. The tool for the normal form: an offline Russian dictionary (`pymorphy3` with its dictionaries, about 10 MB in the image, no key) checked by the search, or endings tried in the search (more requests; TMDb is paced at 1.5 s a request). The size of the image and the start time on the NAS are measured; a dictionary taken gets an ADR.
2. The list of stop words for studios, engines, services and tech: a fixed list, IGDB companies with fewer games, or both; how a studio name that is also a game («Unity», «Rust») is kept.
3. How bold pieces and lines are split, and the weights after the split, on `posts.md` and the examples of idea 001.
4. The order of the 5 variants across candidates (candidate weight, match quality, new first, popularity); a «Dispatch» with five records of the same name.
5. How many requests one item may make (candidates × sources, the companies, IGDB's Russian names) and the time to the answer; «Ищу…» while it runs.
6. The album: posters of IGDB, TMDb and Shikimori as Telegram fetches them; what one bad poster does to the album; the numbers on the posters (a caption of each photo).
7. What the item keeps (its variants and which were added) and how the tab and the bot share it; a migration if a column is needed.
8. The text of every message and button, and what an old card «Это оно?» of an item waiting at the update does (it keeps working, or says the button no longer works).

## Sessions (est.)

Description 1 (this), spec 1, slicing 1, tickets about 5 (the rules; the normal form and Russian names of games; the variants and several adds; the bot's album and list; the tab), review 1 — about 9 (the stage description estimated 7–8).
