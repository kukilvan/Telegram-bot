# Spec 6.7: the Steam program on the PC, the bought games

Status: accepted

Built from `description.md` (accepted); section 11 says what this spec adds to it. Words come from `CONTEXT.md`. ADRs: 0026 (new, the key), 0023 (the tracker only reads and never signs in: kept, only its line «Nothing new in `.env`» is replaced by 0026), 0011 (an expansion is a game of its own), 0017 (checks on the test bot), 0024 and rule 12 (no new script). Saved answers: `answers/`.

## 1. What was checked (2026-12-24)

**The library**, with the owner's key and profile (nothing of them is in the repo):

| Request | Result |
|---|---|
| `GetOwnedGames`, the key in the header `x-webapi-key` | HTTP 200, 0.5 s, 43 KB: `response.game_count` and as many records in `response.games`, each with `appid`; 212 games, no repeats |
| with `include_played_free_games` | 7 more: free games and two launchers |
| with `skip_unvetted_apps=false` | the same 212 |
| a profile the key does not see | HTTP 200, `{"response":{}}` |
| a made-up key, no key | HTTP 401, HTML |

- **The Steam number alone is enough.** 6 of the 186 games of the test bot are bought by their number. The records of IGDB for the whole library give the same 6, the records of editions none more.
- **No DLC in the answer:** of 221 apps none has the `type` 4. So a bought expansion is not seen (KI-115).
- No game is both in the library and in the wishlist.

**Several Steam numbers of a game (KI-111):** 79 of 6000 popular records of IGDB have more than one. With the rule of 3.1 every one of them gets a game; 19 get another number than today. The order of IGDB is not to be relied on: the one such game of the owner's list has its demo second now, and by spec 6.6 it stood first a day before.

**The PC and the phone:** `(hover: hover) and (pointer: fine)` is true in the browser pane on the PC and false in its phone mode.

**Not checked:** an open library with no games (`game_count` 0 is expected); whether a key sees the library of its own account while «Сведения об играх» are closed (either answer is handled); a program link in the tracker installed as an app on the PC. The last two are in the owner's checks.

## 2. The link to Steam on the PC

- The web card gives the store link of Steam twice, one beside the other: `steam://store/<number>` and today's `https://store.steampowered.com/app/<number>/`. The words, the icon and the place are the same for both («Открыть в Steam», «В желаемое Steam»).
- The CSS shows one: the program link under `@media (hover: hover) and (pointer: fine)`, else the web link. The other has `display: none`, so the keyboard and a screen reader do not meet it. The default, outside the media query, is the web link: a browser that knows no such query gets what works everywhere.
- Why not the `User-Agent`: an iPad calls itself a Mac (KI-72), and a phone asked for «the version for the PC» does too. Their main pointer is a finger in both cases.
- The program link has no `target`, no `rel` and no `data-outside`: a new tab would stay empty, and `outside.js` must leave it alone. The page stays where it is. Its address is not an outside page, so the rule of `data-outside` holds as written.
- `steam://store/<number>` and not `steam://openurl/…`: both work, the first is shorter and does not repeat the web address.
- The number goes into the program address only when it is digits; otherwise the web link alone, for the PC too.
- Unchanged: the links of the bot (messages, its card), the links to other stores, the exports.

In code: `platforms.steam_program_url`; `StoreLink.program` and `StoreLine.program` (empty: one link); `store_link.html`; the classes `in-program` and `in-browser`.

A PC without Steam: the press does nothing (accepted in the description). The browser may ask once whether to open Steam.

## 3. The number of a game with several (KI-111)

### 3.1 The rule

The Steam numbers of a record of IGDB: its `external_games` of source 1 whose `uid` is digits, in the order of IGDB, without repeats. None or one: as today, and Steam is asked nothing. Several: `GetItems` (`include_basic_info`, **English**, the US store) says what each is, and the number is

1. among those Steam calls a game (`success` 1, `type` 0): the first whose name is the name of the record (`candidates.name_key` of both);
2. else the first of them;
3. else (none is a game) the first number of IGDB, as today.

A record is found by `appid`, or by `id` when `appid` is 0 (`answers/getitems-types.json`).

### 3.2 Where

- A pure module `app/tracker/sources/steam_numbers.py`: the numbers of a record, the choice. `igdb_games.py` has 390 of 400 lines, so the choice does not go there; `parse_state` gets the chosen number from its caller.
- `SteamProvider.store_items` gets the language as an argument, Russian by default.
- **The poll of a game** (`snapshot`): one more request to Steam for each game with several numbers (1 of 186 now), at every poll. Nothing is remembered between polls.
- **Adding** (`snapshot_to_add`): the choice comes before `appdetails`, so the Russian name and description are those of the game, not of the demo.
- **The wishlist** (`snapshots_by_steam`): the numbers of all the records of the pack that have several are asked together, 100 a request; none — no request.
- The search, the look by a link and the follow-up check use no Steam number: unchanged.

### 3.3 When Steam does not answer

`GameSnapshot.steam_unsure` is set and the number is the first of IGDB. The same when the answer has no record of one of the numbers and none of the others is a game named as the record (review 6.7).
- At a poll: the stored number stays when there is one, so prices do not start anew for a silent Steam. The poll itself has worked; a line in the log, no message.
- At adding: the first number of IGDB, put right by the next poll.

### 3.4 A number that changes

Nothing new is written for it; the existing rules do the rest, and tests hold them:
- the prices: the snapshot looked at another number, so it is emptied and its next check is a reference point without messages; the records of the old number stay in the history and are not counted in «самая низкая с добавления»;
- the languages: the first check of another page records only;
- «появилась страница в Steam» does not come: the game had a number.

A game followed by a wrong number is put right by its next ordinary poll. No migration, no special pass.

## 4. Reading the library

### 4.1 The request

`GET https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?steamid=<profile>`, the key in the header `x-webapi-key` and never in the address (`httpx` logs addresses; the number of the profile is masked there already). No `include_played_free_games`: a free game is not bought, and it has no discounts.

`STEAM_API_KEY` in `.env` → `Settings.steam_api_key`, outer spaces dropped, empty by default. Its name holds `KEY`, so `secrets_mask` hides its value everywhere.

| Answer | Means |
|---|---|
| `games` with records | the library; the count is the number of records, a repeated `appid` counts once |
| `game_count` 0, no `games` | empty, believed at once |
| neither `game_count` nor `games` | **hidden** |
| HTTP 401 or 403 | **the key is refused** |
| anything else: another status, a timeout, no JSON, `response` no object, `games` no list, a record without a whole positive `appid`, `game_count` above 0 without `games` | a failure of Steam |

The reading is strict, as of the wishlist: an answer that cannot be read is a failure and changes nothing.

### 4.2 The check

**The library has no check of its own: the check of the wishlist reads it first**, then goes on as today. So «Проверить сейчас», a saved profile, the 6 hours and the job need nothing new, and there is one «running» for the page.

- The library is one step: ask, then one write session that first compares the profile (`wishlist_store.followed`). Another profile: nothing is written.
- A failure or a bug of the library never stops the wishlist, and the other way round.
- **The next check** is in 30 minutes when either ended with a failure of a service or a refused key, else in 6 hours (hidden too).
- **A key that has just appeared**: with a profile, a key and a library neither read nor failed, the check is due at the first beat after the start.
- **No key**: Steam is not asked. A library stored earlier is forgotten at the first beat, so everything is as without the stage.
- **Another profile or an empty field**: the library goes with the state of the wishlist, in the same write session.
- **A failure, a refused key, a hidden library**: the games last read stay, only the problem is stored.

### 4.3 What the purchase ends

When the games of the library differ from the stored ones, the write session that stores them calls the press hook of the game poller (`Poller.after_marks`, all games). For a bought game that is the end known from «Начал играть»: its price snapshot goes with its undelivered messages of Steam (`price_events.TYPES`: the discount, the bundle, the page). So **a discount already queued is taken out together with the purchase found**, and a price check that is waiting for Steam at that moment queues nothing (KI-47). The price history stays.

### 4.4 Data

Migration 0024; down drops what it added.
- `steam_wishlist` gets three columns, all null at first: `library_count`, `library_read_at` (the last reading that worked), `library_problem` (`hidden`, `key`, `steam`).
- `steam_library_games`: `appid`, text, the primary key. The library as last read, replaced whole by each reading that differs.

Working state, as the wishlist: out of the exports, in the copies of the database. The log has counts only: «steam library: 212 games, 3 new, 0 gone».

### 4.5 Modules

| Module | What |
|---|---|
| `app/providers/steam.py` (grows) | the key, `owned_games(profile)`, `SteamKeyRefused` (a `SteamError`) |
| `app/tracker/sources/steam_library.py` (new) | the answer read strictly (pure), `SteamLibrarySource` with `enabled` (there is a key) |
| `app/tracker/library.py` (new) | `SteamLibrary`: the step of the check, the forgetting without a key |
| `app/tracker/wishlist.py`, `wishlist_store.py`, `wishlist_models.py`, `wishlist_rows.py` (grow) | the call of the step, the rows, the columns, the line |

The facade gets the field `library_source`; no new method.

## 5. A bought game

**One rule** (pure, `game_rows.bought`): the Steam number of the game (`GameState.steam_id`) is in the library as last read, in any status. No number, no library: not bought. One read of the library serves a page or a pass.

| Where | A bought game |
|---|---|
| The card, «Платформы» | when the link to Steam is shown (ПК among «Мои платформы»): «Открыть в Steam», and under the links the green tick and «Куплено в Steam», in the place and the look of «В вишлисте Steam» (`mockups/card.html`, variant А) |
| «Можно пожелать» (`can_wish`) | no: neither «В желаемое Steam» nor the filter «Нет в вишлисте Steam» |
| Both in the library and in the wishlist | «Куплено в Steam» alone |
| Prices (`reports_prices`, and by it `steam_number`, `priced_games`) | not told: no check, no messages of discounts and bundles, no block «Steam» in the web card, no line «Цена в Steam» in the bot's card, no «−30 %» in the Список |
| «Появилась страница в Steam» | does not come: it announces prices |
| Status, dates, releases, expansions, games of the series, Russian, trailers | as before |
| The adding from the wishlist | as before |

- The mark does not need a wishlist that was read: with a hidden wishlist and a shown library it is there.
- A bought game taken out of the library (a refund) is an ordinary game again: the next pass makes its price snapshot, and the first check is a reference point without messages.
- A game added when it is bought already has the mark at once; its prices never begin.
- The bot's card gets no mark (as with the wishlist).

## 6. Settings

`mockups/settings.html`. A line of its own right under the line of the wishlist, inside `#steam-wishlist`, over the hint and the button. The first row that fits:

| State | The line |
|---|---|
| no profile, or no key | none |
| never read, no problem | «Читаю библиотеку Steam…» |
| the key refused | red: «Steam не принял ключ. Проверьте STEAM_API_KEY в файле .env» |
| hidden | red: «Steam не показывает библиотеку. Откройте её: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»» |
| Steam failed | «Steam не отдал библиотеку, попробую ещё раз через полчаса» |
| read, empty | «Библиотека Steam пуста, проверена сегодня в 14:05» |
| read | «Библиотека Steam: 214 игр, проверена сегодня в 14:05» |

- While a later check runs the line stays as it was; that a check runs is said by the line of the wishlist and the waiting button. Each line has its own problem: one red line does not touch the other.
- «Never read, no problem» counts as a running check for the page (it asks again every 2 seconds), as for the wishlist: the job begins within a minute.
- The line under the name «Игры» does not change (`mockups/settings.html`): neither the count nor a trouble of the library is there.
- Both hidden: two red lines. They name the same switch of Steam, but each is true on its own.

## 7. The addresses a page asks by itself

The wish of review 6.6. A test goes over every `hx-trigger` with `every` or `load` in the templates and holds a table: the place → the address. A trigger that is not in the table fails the test, and for each address the answer to a signed-in browser has no `Set-Cookie`. Now they are five: «Трейлер», the link to PlayStation Store, the notice (`/notice-seen`, two places), the note of Telegram, the block of the wishlist.

## 8. Edge cases

| Case | What happens |
|---|---|
| The key belongs to another account than the profile | works while «Сведения об играх» of the profile are open, else hidden |
| The key revoked in Steam | refused: the red line, the marks stay |
| A new key in `.env` after a refused one | the start of the bot reads it; the check comes in 30 minutes at most, or by «Проверить сейчас» |
| A bought expansion followed as a game of its own | not seen: its prices are told as before (KI-115) |
| A game of family sharing | not bought |
| A free game | not bought; «В желаемое Steam» stays as today |
| A bought edition with a number of its own that IGDB does not give to the game | not seen; none among the owner's games |
| Two releases of one game with one name (two numbers, both games) | the first of IGDB; the purchase of the other one is not seen |
| The library is suddenly empty | believed: the marks go, prices begin with reference points, so no flood of messages |
| The profile cleared and saved again during a check | the library of the same profile is true for the new connection; it is stored |
| A stop of the app between the library and the wishlist | the check is still due and begins anew at the start |
| An old copy of the database restored | its library comes with it; the next check puts it right |
| The state of a game cannot be read | not wished and not marked, with the warning of today |

## 9. Tests

Automated, offline, on `answers/` and fakes:
- the link: both addresses with a number, one without digits; no `target` and no `data-outside` on `steam://`; the CSS shows exactly one in each case; the bot's card and messages have no `steam://`;
- the choice of a number: one, none, a demo first, an additional app first, two games by the name, two games without the name, no game at all, `appid` 0, garbage in `external_games`; the number of requests; Steam silent at a poll and at adding; the numbers of a pack of the wishlist;
- a number that changes: the prices, the history, the languages, no message;
- each row of the table 4.1; the key in the header, not in the address, not in the log, not in the text of an error;
- the check: the order, each failure alone and both, the next moment, the key that appears and goes, another profile during the request, nothing written then;
- the purchase found: a queued discount and bundle go, a queued release stays, a price check in flight queues nothing; the refund;
- the rule by one table of cases for the card, the filter, the price check, the mark of the row and the line of the bot; without a key every page is byte for byte as before, but for the second link to Steam;
- the lines of section 6, with HTMX and without;
- section 7; the migration up and down; `test_tracker_core_split`, `test_code_map`, pyflakes.

The owner checks live: section 10.

## 10. Tickets

| # | Ticket | Spec | Complexity | Blocked by |
|---|---|---|---|---|
| 01 | The link that opens the program and the right number of a game with several. Owner check: a card on the PC in the browser and in the installed app, if there is one; the same card on the phone | 2, 3 | medium | — |
| 02 | The library read: the key, the migration, the step of the check, the line in Settings, the test of section 7; `.env.example`, `docs/nas-changes.md`. Owner check: the line with the number of games; «Проверить сейчас»; «Сведения об играх» closed for a minute, then open; a spoiled key | 4, 6, 7 | complex | — |
| 03 | The bought game: the mark, the filter, the prices. Owner check: the card of a bought game, the filter without it, a game not bought as before | 5 | medium | 02 |

After 02 the NAS needs the key: a step of the NAS project (`docs/nas-changes.md`). Until then the real bot works as today. Sessions left after this one: 5 (slicing, 3 tickets, review).

## 11. What this spec adds to the description

1. The program link is chosen by the kind of pointer, not by the `User-Agent` (section 2).
2. A game with several Steam numbers is chosen by the name too: demos are not the only wrong ones, there are betas, prologues and additional apps (3.1).
3. The library has no timer of its own and is read with the wishlist; after a failure of one both are read again in 30 minutes (4.2).
4. Free games are not bought (4.1).
5. «Появилась страница в Steam» does not come for a bought game (section 5).
6. The library is found by the Steam number alone, without IGDB (section 1).

## 12. Docs

- This session: ADR 0026; `CONTEXT.md` — **Библиотека Steam**, **Куплено в Steam**; `KNOWN_ISSUES.md` — KI-115, the way of KI-111.
- Ticket 01: `CONTEXT.md` — **Страница в Steam** (the choice of the number), **Внешняя ссылка** (the program link is none); KI-111 fixed.
- Ticket 02: `.env.example`, `docs/nas-changes.md`, the table of `.env` and the row «Steam Store» of `PROJECT_CONTEXT.md`, `docs/test-bot.md` if it lists the names of `.env`.
- Ticket 03: `CONTEXT.md` — **Проверка цен**, **Цена**, **Вишлист Steam** (`can_wish`).
- Each: rule 7 of `docs/coding-standards.md` for its modules, the code map by its tool, `docs/tests-map.md`.
