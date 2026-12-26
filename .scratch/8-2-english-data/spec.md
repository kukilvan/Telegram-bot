# Spec 8.2: English data of the titles, English posts in «Входящие»

Status: in review

Built from `.scratch/8-github-template/description.md` (accepted), part 8.2; section 12 says what this spec adds to it. Words come from `CONTEXT.md` and `docs/english-texts.md`. ADRs: 0028 (new, where the texts are kept), 0027 (one language of the process), 0010 (rules, not AI), 0016 (ZoG), 0017 (checks on the test bot). What the sources answered: `checks.md`; the English posts: `posts.md`.

«The language of now» is the language of the app (`app/language.py`). «The other language» is the second of the two.

## 1. What was checked (2026-12-26)

- For the 222 titles of the test base the sources have an English name for every one and, but for the anime, an English description for nearly all (`checks.md`).
- **By these measures the whole list is translated in one to two minutes**, not in hours as the description feared: 187 games take 2 requests to IGDB and 2 to Steam, all anime one to Shikimori, a film or a series one each to TMDb.
- Steam writes prices the same in both languages, so prices and their history are not touched.
- Posters of TMDb have the name drawn on them: 24 of 28 differ in English.
- The rules of today find the right name in 0 of 20 English posts, a draft of section 8 in 19.
- There is no filter «Русский язык» in the Список or the Архив, though the description names one: nothing to hide there.

## 2. Which texts come in the language of now

| Kind | Name | Second line (original) | Description | Genres | Poster |
|---|---|---|---|---|---|
| Film, series | TMDb in the language | unchanged | TMDb | TMDb | TMDb in the language |
| Anime | English: `english`, else the original (romaji); Russian: `russian`, else the original | unchanged | none, as now | Shikimori `name` / `russian` | unchanged |
| Game | English: the name in IGDB; Russian: as now (IGDB's Russian one, else Steam's) | unchanged | Steam in the language, else `summary` of IGDB | IGDB by our table | unchanged |

- The names of the seasons and of the franchise films of an anime, and names of seasons of a series that are more than «Сезон N», go with the title.
- **When a source has no text in the language:** a name with no letter of the language's own alphabet and no Latin letter («ריסטארט») is none; an empty description is none. The title then keeps the text it had, each field for itself. A title being added has no old one: it takes the original name.
- `igdb_genres` gets the English beside the Russian: `Role-playing (RPG)` is “Role-playing”, `Real Time Strategy (RTS)` “Real-time strategy”, `Turn-based strategy (TBS)` “Turn-based strategy”, `Hack and slash/Beat 'em up` “Hack and slash”, `Platform` “Platformer”, `Quiz/Trivia` “Quiz”, `Card & Board Game` “Card and board game”; the others as IGDB writes them. An unknown one stays as it is.
- **The Архив joins genres in English too:** `Sci-Fi` counts as Science Fiction, `Suspense` as Thriller, `Sport` as Sports, `Action & Adventure` as Action and Adventure, `Sci-Fi & Fantasy` as Science Fiction and Fantasy, `War & Politics` as War and Politics. The Russian table does not change.

The sources are asked in the language of now everywhere: the Поиск, the «Просмотр», adding, polling, links sent to the bot, the Steam wishlist. An adapter reads the language once at the start of a call and uses it for all its requests; its snapshot carries it (`language`).

## 3. Data (migration 0025)

ADR 0028. No text is asked for by the migration.

- `titles.language`: `ru` or `en`, the language the texts of the row are in. All titles of today: `ru`.
- `title_texts`: `title_id` (cascade), `language`, `name`, `overview`, `genres`, `poster_path`; key (`title_id`, `language`). A null is «the source has none». The migration writes a `ru` row for every title from its columns.
- `seasons.names`, `franchise_movies.names`: JSON, language → name; filled from `name` as `{"ru": …}`.

One module `tracker/title_texts.py` writes them all:
- `keep(session, title, texts)`: the row of the language of `texts`; when it is the language of now, also the columns, field by field as in section 2, and `titles.language`;
- `turn(session, language)`: the titles that have a row of `language` get its texts; the others stay;
- `left(session, language)`: the titles whose `language` is another: what is left to translate.

The poll goes on renewing only the poster and the names of seasons and films, through the same module, in the language of its snapshot.

The JSON export keeps its form: names of the language of now. `title_texts` and `names` are not in it (the sources give them again); the docstring of `export_all` says so.

## 4. A change of the language

### 4.1 At once, in the save

In the write session of the save, for the new language: `turn`; what Settings end is ended by the rule of the new language (section 7); the sequel check of every film whose texts were turned is due now (5.2). Then the commit, then the language of the process, as today. The answer of the page is the same: `HX-Redirect`, everything in the new language, the titles that have its texts included.

So **going back to Russian is instant and gives exactly the texts there were.** The first change to English shows the old names, and the pass begins.

A language changed by `.env` or by a restored base: the pass finds titles in another language at its first run after the start and does the same `turn` first.

### 4.2 The pass

`tracker/translation.py`, a job of its own every minute, the first at the start; a save that changed the language starts it at once, beside the answer. Two never run together. Nothing left to do is one read of the database.

- The order: games, anime, films and series; in each the titles outside the archive first, then by number.
- A pack holds the poll lock while it is asked and stored, then lets it go, so polling waits at most about 20 s:

| Kind | A pack | Requests |
|---|---|---|
| Game | 100 | IGDB: name, alternative names, summary, genres, cover by the numbers; Steam: names and descriptions by the Steam numbers of the stored snapshots |
| Anime | as many as have together at most 50 stored entries, at least one title | Shikimori: names and genres by the entries of the parts and films |
| Film, series | 10 | TMDb: one each, at the pace of polling |

- Each title is stored in a write session of its own that looks again: a title deleted meanwhile, or a language changed meanwhile, stores nothing for it (a text in the old language still gets its row).
- It writes texts and nothing else: statuses, marks, scores, dates, snapshots and the time of the next check stay; **no event is made and no message sent.**
- A restart loses at most the pack that was going.
- An anime with more than 50 entries is asked in several requests of one pack.

**When a source fails** (Steam too, for the games with a number): the titles of the pack stay, that source is left alone for 30 minutes, the other kinds go on. A line in the log, no message. A title the source no longer knows gets a row with no texts and is not asked again. An answer about one title that cannot be read: a line in the log, that title waits the same 30 minutes, the rest of the pack is stored. IGDB without keys: the games are not asked; Settings do not call it a failure.

### 4.3 What Settings show

Section «Приложение и вход», under «Язык · Language». The hint changes its second sentence:

«Кнопки и сообщения сменятся сразу, названия и описания тайтлов — сами, за несколько минут» / “Buttons and messages change at once, names and descriptions of titles follow by themselves within minutes”

Under it a line, only while something is left:

| When | Text |
|---|---|
| The pass has work | «Названия и описания: готово 120 из 222» / “Names and descriptions: 120 of 222 done” |
| A source failed | «TMDb не отвечает: ждут 28 тайтлов, повторю в 14:35» / “TMDb does not answer: 28 titles wait, I will try again at 14:35” (a red line; several sources — a line each) |
| It has just ended with the page open | «Названия и описания тайтлов — на русском» / “Names and descriptions of titles are in English” |
| … and some had no text | the same with «, кроме 3: у источника нет перевода» / “, except 3: their source has no translation” |

The block renews itself every 3 seconds while there is work, the way the block of the wishlist does; after the last answer it asks no more. A page opened later shows no line.

## 5. Other places that hold a text of a source

### 5.1 By the language of now at reading

- **Search in the Список and the Архив** finds a title by its name in either language and by the original one.
- **«Недавно»:** the name is cut off an event line by any known name of the title, so “Укрытие — episode 4 of 10 is out” stands under “Silo” as “Episode 4 of 10 is out”.
- **«Фильмы франшизы»** of an anime find the film of the list by the names of both in either language.
- **«Дополнения» and «Продолжения» of a game:** the snapshot of the follow-up check also keeps the name in IGDB (`original`); the card and the messages show that one in English. A snapshot from before shows the name it has until its next weekly check. A name is no reason for a message, as today.

### 5.2 Asked anew

- **«Продолжения» of a film:** the sequel check asks in the language of now, and a change of the language makes it due at once.
- **Steam prices** are asked in the language of now, for the names of editions and bundles; they change with the next price check. Bundles are told apart by their number, so no message comes twice.

### 5.3 «Трейлер»

In English the languages are English, then the original one; in Russian as now (Russian, English, the original). What is remembered for a day is remembered by the language too. Anime and games: no change, their sources do not name a language.

## 6. What does not change

- Messages that wait in the queue and events of «Недавно» keep the name they were found with; only the words around it follow the language (8.1).
- The variants of an entry of «Входящие» keep the names they were found with; their «Просмотр» opens in the language of now.
- Titles known to be in the list are known by their numbers: a search in either language says «В списке».
- Order by name, the CSV, ZoG and the Meta store go by the names as before: the CSV by the name of now, ZoG and the store by the original one.

## 7. «Русский язык» of a game only in Russian

The rule «игра для русского» (`for_russian`) gets a second condition, the language of now. In English:

- the card has no block «Русский язык» and the bot's card no line «Русский: …»; «Страница на ZoG» and «Не та игра» change nothing (a page left open);
- neither Steam's languages nor ZoG are asked; the snapshots stay as they are, with the owner's ZoG pages;
- a change to English withdraws the undelivered messages about Russian, in the save; those of «Недавно» are not shown (they are in the log and come back with Russian);
- «Тестовое событие» offers no samples of Russian.

**Back to Russian** the block is there at once with what was known, and the check goes on. After more than a day in English the first check of each game (Steam's and ZoG's) only records what is there, without messages, like the first one after «Вернуть в список»: else months of news would come in one evening. After a day or less it goes on as if nothing had been. The moments are a row `russian_pause` of the settings table (from, until), not in the export.

## 8. English posts in «Входящие»

### 8.1 Which rules a post gets

By its text, not by the language of the app. A text is **English** when Cyrillic letters are at most a tenth of its letters and it has at least three English service words (the, a, is, are, has, will, of, for, to, in, on, and, with, by, from, it, this, that, as, at…). Everything else goes by the rules of today, **which do not change, nor do their results**: Russian posts, posts of names alone. A name message («Hades II») is one in both.

The cleaning, the links, the slugs, the hashtags, the merging into a longer name, the years, the lists of shops, platforms and engines, the companies of IGDB and what is searched afterwards are shared.

### 8.2 What is a name

- **A run** of words with a capital letter or a digit, joined by a space, `: ` or ` - `. Inside it may stand `of`, `the`, `in the`, `&`; `and` only after a colon («Avatar: Fire and Ash»). A full stop ends a run as now.
- **A capital in the middle of a sentence is part of the name**, whatever the word («Breaking Bad», «The Last of Us»), but for months, days and «I». At the start of a sentence, and anywhere in a **headline**, common words are not: a list of about 150 («New», «Trailer», «Season», «Announced», «Is», «Out», «First»…).
- A headline is a line in capitals throughout, or one of four words or more with three quarters of them capitalised, joining words not counted.
- `The` begins a run only before a capitalised word that is not common.
- Cut off the end of a run: `Season 3`, `Part 2` after such a cut, `Episode 5`, `<Word> Edition`. A possessive in front goes when it is two words or more («Christopher Nolan's The Odyssey»), or one before `The`; «Baldur's Gate 3» stays.
- A quote is a name when all its words but the joining ones are capitalised, at most 8 of them.
- One capitalised word at the start of a sentence is a name only in the first line.
- In a line with a score («Gothic 1 Remake – 9/10») the part before the dash is read.

### 8.3 Weights

| What | Weight |
|---|---|
| A run | 6 |
| … in the first line | +4 |
| … right after a kind word (game, movie, film, series, show, anime, season N of…) | +4 |
| … right before one («the Fallout series») | +2 |
| … after a marker (from, by, like, based on, known for, studio, publisher, starring, directed by, as, at, with, after…) | −5 |
| … before a verb of telling or making («says», «has released», «confirmed»; not «has been …») | −6 |
| … of one word | −1, at the start of a sentence −3 |
| A quote | 10, in the first line +4; after a marker 0.5 |
| A hashtag, a bold piece, a slug, a name found again | as today |

### 8.4 The search

- **TMDb is asked in the language of the post:** «Money Heist» is no name of any record in the Russian answer. When that is not the language of now, the names, genres and posters of the variants found are taken by one more search in the language of now (it counts in the 10 of an analysis; a record it lacks keeps what it has). Shikimori and IGDB give every name in one answer.
- For a post under the rules of today the language is Russian, whatever the app speaks, so its variants stay those of today. A name message is asked in the language of its letters: Cyrillic — Russian, else the language of now.
- The search of a typo is in the other language of the first one.
- The query of «Найти» is the first candidate, as now.

### 8.5 How it is checked

The 20 posts of `posts.md` become a fixture: the expected name first in all 20, a `Not` name never before it. The rules and those posts come from one hand, so the review writes 10 more after the rules are ready and counts: at least 7 of 10, the misses go to `KNOWN_ISSUES.md`.

Known from the start: a title with `and` or another joining word outside a subtitle («Rick and Morty», «Alice in Borderland») is split, unless it stands in quotes, in bold or in a hashtag. The ticket records it as a known issue with a test.

## 9. Edge cases

| Case | What happens |
|---|---|
| The language is changed back while the pass runs | the pack ends, its texts get their rows, the columns are not touched; the new `turn` gave the old texts back already |
| Two changes one after another | each save turns what it has; the pass works for the language of now |
| A title is added while the language changes | its texts are stored in the language they came in; the pass translates it |
| A poll began before the change | its poster and names of seasons go to the row of their language only |
| A season found in English, the language goes back to Russian | its name stays English until the next poll of the title |
| Seasons of an anime are renumbered | the names move with the record of the season |
| A film without a poster in English | the stored one stays |
| A genre is chosen in the Архив, the language changes | the filter finds nothing and is dropped, as a genre that is gone |
| Half of the list is translated | the Архив shows genres of both languages for that minute |
| A title has a description in Russian and none in English | the Russian one stays |
| A base restored from before 0025 | the migration, then `turn`, then the pass |
| `title_texts` has no row for the language the columns are in (written by hand) | nothing breaks: the columns are what is read; the row comes with the next text |
| Settings opened on two devices | both blocks ask for themselves |

## 10. Tests and checks

**Automatic**
- The present tests stay as they are: they run in Russian and prove that nothing changes there. Only tests that count the reads of a page or list the columns may change, each with its reason in the ticket.
- Each adapter on saved real answers in both languages: the texts, the language in the request, the original when there is no text, the snapshot's language.
- `title_texts`: keep, turn, left, field by field; the migration on a copy of an old base; Russian → English → Russian gives the same rows, byte for byte.
- The pass: packs, the order, a stop in the middle, a failure of each source, one unreadable answer, a deletion and a change of the language while a source answers; **no event, no change of a status, a score, a date or a next check.**
- The block of Settings in each state, in both languages.
- Section 5 and section 7, each line in both languages; the pause of a day.
- English posts: 8.5; the fixtures of the Russian posts give today's candidates and variants.
- The sweep in English (`tests/test_sweep_english.py`) with a title that has both texts: no Russian name is left.

**By the session, on the test bot:** the change to English and back with the 222 titles, the time of the pass, the log without errors; the names compared before and after.

**By the owner:** Settings → English: the line counts, the Список, a card and the Архив turn English within minutes; back to Russian: everything as it was, at once. An English post sent to the test bot: the right name first.

## 11. Docs and proposed tickets

Docs: `CONTEXT.md` (the term «Перевод тайтлов», added with this spec; «Язык», «Трейлер», «Русский язык», «Кандидат» by their tickets), `docs/english-texts.md`, `docs/coding-standards.md` (rule 7: the two new modules; «a text of a title is written only by `title_texts`»), `docs/project-spec.md` — no change of the plan. `.env` and the NAS: nothing beyond the rebuild; the migration makes its copy first.

| # | What | Complexity | After |
|---|---|---|---|
| 01 | The texts in both languages: migration 0025, `title_texts`, the sources asked in the language of now, the snapshot's language, genres (the table of IGDB, the joining in the Архив). The owner adds a film, an anime and a game in English | complex | — |
| 02 | The change of the language: `turn` in the save and at the start, the pass, the block of Settings | complex | 01 |
| 03 | The other places: search by either name, «Недавно», films of a franchise, follow-ups, sequels, names of editions and bundles, «Трейлер» | medium | 02 |
| 04 | «Русский язык» only in Russian: the rule, the card, the messages, the samples, the pause | medium | 02 |
| 05 | English posts: the rules, the word lists, the language of the search, the fixture | complex | 01 |

Five tickets and a review: with the spec and the slicing 8 sessions, as the description says. `igdb_games.py` and `shikimori.py` stand at the limit of 400 lines and `candidates.py` at 377: 01 and 05 split first; the English rules are a module of their own (`candidates_english`).

## 12. What this spec adds to the description

- **Posters** come in the language too: on TMDb's the name is drawn. The description did not name them.
- Minutes, not hours; and the way back to Russian needs no request at all.
- Both languages of a name are stored: the open question of the description. The «English» name of an anime is the official one, else the original in Latin letters.
- An anime has no description in English either: the app asks for none in Russian today.
- After more than a day in English the news about Russian in games is not told in a heap.
- **For 8.3:** the link of an anime opens Shikimori, a site in Russian. An English reader would rather have MyAnimeList; its number is stored. The spec of 8.3 decides.
