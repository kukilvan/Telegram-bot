# Spec 6.6: the Steam wishlist

Status: accepted

Built from `description.md` (accepted) and idea 009; where they differ, the description is right, and where this spec changes either, section 12 says so. Words come from `CONTEXT.md`. ADRs: 0023 (the wishlist is only read), 0011 (an expansion is a game of its own), 0017 (checks on the test bot), 0020–0021 and rule 12 (no new script). None is contradicted, and no new ADR is needed. Saved answers: `answers/`.

## 1. What was checked (2026-12-23)

On the owner's profile, with their consent (about 160 games; nothing of it is in the repo):

| Request | Result |
|---|---|
| `GetWishlist` | the whole wishlist in one answer, 0.4 s; `appid`, `priority`, `date_added` |
| `GetWishlistItemCount` | the same number |
| IGDB `/games`, all the numbers in one request with the fields of `GAME_QUERY` | 3 s, 430 KB; 97 % of the numbers found; the parsed state is the same as by a request of its own per game |
| `IStoreBrowseService/GetItems` with `include_basic_info`, 100 apps a request | 0.5 s; the same Russian name and `short_description` as `appdetails` (11 of 11 compared); the same for the store of the US and of Israel |
| `steamcommunity.com/profiles/<number>/?xml=1`, `/id/<name>/?xml=1` | `<steamID64>`; a missing profile: `200` with `<error>` |
| `/profiles/<number>/wishlist/` | redirects to `https://store.steampowered.com/wishlist/profiles/<number>/` |

What follows:
- **The first add takes seconds, not minutes.** Neither one IGDB request per game nor `appdetails` is needed: two or three requests to IGDB and as many to Steam bring everything for 200 games.
- A number of a game IGDB does not know is mostly a new or a very small game.
- One game of about 160 has two Steam numbers in IGDB, and the first one is its demo, while the wishlist holds the game itself. So a game is matched to the wishlist by its IGDB number too (4.4), and the wrong number itself is KI-111.

**Checked by the owner in ticket 01 (2026-12-24):** «Сведения об играх» closed while the profile stays open answer as a closed profile does: no items and no `count`.

## 2. Modules

| Module | What |
|---|---|
| `app/providers/steam.py` (grows) | `wishlist(profile)`, `wishlist_count(profile)`, `profile_page(path)`; `store_items(…, basic=True)`. Failures are `SteamError` |
| `app/tracker/sources/steam_wishlist.py` (new, pure parsing plus a thin source) | the link of a profile, the answers of 3.1–3.2 |
| `app/tracker/sources/igdb_wishlist.py` (new, pure) | the query by Steam numbers and which record a number means (4.2). `igdb_games.py` has 374 of 400 lines, so it gets only the short method `snapshots_by_steam` |
| `app/tracker/wishlist_models.py` (new) | the two tables of section 8 (`models.py` has 378 of 400 lines) |
| `app/tracker/wishlist_store.py` (new) | the rows in a session of the caller: the marks for the readers, «deleted by the owner», «added by hand» |
| `app/tracker/wishlist.py` (new) | `SteamWishlist`: the saving of the profile, the check, its background run |
| `app/tracker/wishlist_adding.py` (new, ticket 02) | steps 2–5 of the check (4.2): what becomes of the games of a reading |
| `app/tracker/wishlist_events.py` (new, pure) | the types, texts, keys, folding, samples |
| `app/tracker/wishlist_rows.py` (new, pure) | the lines of Settings (`WishlistBlock`) |
| `app/tracker/core_inbox.py` (new) | the methods of «Входящие» moved out of `core.py` (below) |
| `app/web/settings_wishlist.py` (new) | the three addresses of section 6 |

**`core.py`** has 470 of 470 lines. The section «Входящие» (15 methods, about 70 lines) moves to the class `InboxDoor` in `core_inbox.py`, which `Tracker` inherits. No caller changes. The tests of `test_tracker_core_split.py` that read `core.py` (no SQL, hand-overs only, the width of lines) cover the new file too. The limit stays 470.

New in the facade: the field `wishlist_source`, and the methods `save_steam_profile(text)`, `steam_wishlist() -> WishlistBlock`, `check_steam_wishlist()` (the press), `check_steam_wishlist_due()` (the job), `take_out_title(title_id)`.

## 3. Reading Steam

### 3.1 The profile

Accepted, with or without `https://` and `www.`, outer spaces, a query and anything after the name or the number ignored:
- `steamcommunity.com/profiles/<17 digits>`, `steamcommunity.com/id/<name>`;
- `store.steampowered.com/wishlist/profiles/<17 digits>`, `store.steampowered.com/wishlist/id/<name>` (where Steam itself leads from the profile);
- the 17 digits alone.

`<name>`: 2–32 of `A–Z a–z 0–9 _ -`. Only the number or the name goes into our own address, never the owner's text. The page `?xml=1` is asked for both forms; redirects are followed only within `steamcommunity.com`. `<steamID64>` is the number; it is read by a pattern, not by an XML parser (the page is outside text).

Refusals, in the slot under the field; nothing is stored and the old profile stays:

| What | Text |
|---|---|
| not one of the forms | «Профиль Steam: вставьте ссылку вида https://steamcommunity.com/id/… или https://steamcommunity.com/profiles/…» |
| `<error>` | «Профиль Steam не найден, проверьте ссылку» |
| a failure, a timeout, a page with neither | «Steam не ответил, профиль не сохранён. Попробуйте чуть позже» |

### 3.2 The wishlist

`GetWishlist` first. With `items` it is the answer. Without them `GetWishlistItemCount`: `count` 0 is **empty** (believed at once), no `count` is **hidden**, a `count` above 0 is a failure (the two contradict).

Strict reading: `response` is an object, `items` a list of records with a whole positive `appid`; otherwise the whole answer is a failure and nothing changes. A missing or wrong `date_added` is the moment of the check. A repeated `appid` counts once.

## 4. The check

### 4.1 When

- Every 6 hours after a check that worked, **30 minutes** after a failure (as the price check). A hidden wishlist is asked every 6 hours.
- At once after a profile is saved, and by «Проверить сейчас».
- A scheduler job of its own, once a minute (`check_steam_wishlist_due`): one read of the database, and a check when it is due. It is not part of the polling pass and does not take `poll_lock`, so a long pass does not hold it and a bug in it stops nothing else.
- One check at a time (a lock of its own). A save and a press start it as a task the service holds; the page does not wait for it. A stop of the app cuts it at any point; what is left goes on after the start (4.3).

### 4.2 Steps

1. The wishlist is read (3.2). In one write session: each number gets a row or its row is marked present; the rows not in the answer are marked absent; the moment, the count and the next check are stored.
2. The rows to look up: present and new, or present and «not found» asked 7 days ago or more. None: go to 5. Order: the oldest `date_added` first, so the newest wish is on top of «Сначала новые».
3. In packs of 100: IGDB by the numbers (paced, `limit 500`), then Steam's names and descriptions of the pack (`GetItems`, store of the US, Russian). Steam failing here is no failure: the games get the names of IGDB.
   - A record counts for a number only when its `external_games` has an entry of source 1 with exactly that `uid`: the filter of IGDB may match the two conditions on different entries.
   - Several records for one number: one already in the list; else a game itself (`is_game`) before any other type; else the more popular; else the smaller id.
4. Each number of the pack:
   - its game is in the tracker in any status, the Архив included → `listed`; nothing in the title changes;
   - no record → `missed`, with the moment asked;
   - else the game is added as from the Поиск (`Titles`, the same function: «Хочу поиграть», «играю здесь» on all of «Мои платформы» it is on, the snapshot as the reference point) → `added`. Two numbers of one game add it once.
   - An error in storing one game goes to the log with its traceback; the number is `missed` and is tried again in a week. The rest go on.
5. In one write session: the messages of section 5 are queued for the rows not told yet, and they become told.

**The first checks are spread.** 150 games added in one minute would be polled in one minute ever after (5 minutes of a pass at the pace of IGDB). So the first poll of the k-th game of a run is k minutes earlier than its interval says, at most half of the interval. The checks of expansions (10 a pass) and of ZoG (2 a pass) are limited already.

### 4.3 A restart, a failure halfway

- Everything is in the rows: new ones are looked up by the next check, added but untold ones are told by it. Nothing is added or told twice.
- The check stays due from the reading to its end, so one cut by a stop goes on at the first beat after the start, not in 6 hours (ticket 02).
- IGDB fails: what was added stays, the next check is in 30 minutes. The message of the connection waits until every number has been looked up, so there is one; a later check tells at once what it did add.
- No keys of IGDB: the wishlist is read and the marks work, nothing is added; the line says so (6.2); next check in 6 hours.
- The profile was changed or cleared while a check ran: each write first compares the profile of the state with the one the check began with; another one ends the check without writing, and the check of the new profile begins.

### 4.4 Whether a game is in the wishlist

A game is in the wishlist when a present row has its Steam number (`GameState.steam_id`) or its IGDB number. One read of the rows serves a page (`wishlist_store.marks`). Until a wishlist has been read once for the saved profile there are no marks at all: the card and the Список look as without a profile. A later hidden wishlist or a failure leaves the marks as they were.

### 4.5 Deleted and added by hand

- **Deleting** a game in any way («Удалить» of the card, «Выбрать и удалить несколько», the bot, «×» of the Поиск, «Убрать») marks its rows `declined`, in the same transaction, whether the game is still in the wishlist or has left it. A `declined` number is never added by a check, also after it left the wishlist and came back.
- **Adding** it by hand (the Поиск, a link to the bot, «Следить») makes its rows `listed` in the same transaction: the decline is forgotten.
- **Another profile, or an empty field**: every row but the `declined` ones goes, and so does the state. The games stay. A profile set again is a new connection with its message. A game deleted while no profile is set is not remembered.

## 5. The messages

### 5.1 The connection

Once, when every number of the first read has been looked up. Type `wishlist_connected`, no title, no buttons; the ordinary delivery rules, a line of a summary like any other. The text is «🎮 Вишлист Steam подключён: » and the parts that are not zero, joined by commas, in this order:

| Part | 1 | many |
|---|---|---|
| added | добавил 1 игру в «Хочу поиграть» | добавил 130 игр в «Хочу поиграть» |
| in the tracker already | 1 уже была в трекере | 12 уже были в трекере |
| deleted by the owner before | 1 не вернул: вы её удаляли | 3 не вернул: вы их удаляли |
| not found | не нашёл 1: «…» | не нашёл 5: «…», «…» (the names of Steam, 10 at most, then «и ещё N») |

An empty wishlist: «🎮 Вишлист Steam подключён, пока он пуст. Игры, которые вы в него положите, добавлю сам».

### 5.2 New games later

Type `wishlist_added`, one event a game with its title number (deleting the game before the delivery takes the event out).

- One game: «🎮 Из вишлиста Steam добавил «Hades II» в «Хочу поиграть»», one row of buttons: «📄 Карточка», «🗑 Убрать».
- Several waiting together: «🎮 Из вишлиста Steam добавил в «Хочу поиграть»:» and a line «• <name>» a game; a row of buttons a game: «📄 <name>» (cut at 30 characters as today), «🗑 Убрать». **At most 10 games a message**, the rest in the next ones.

**The message is always one of its own, never a line of a summary**: it keeps the hours of the rules (on a work day it comes at 15:00, right before the summary; after the quiet hours in the morning), but its buttons do not compete for the 10 of a summary. «Сводка сейчас» sends it the same way. In code the test `is_report` splits: a login report ignores the hours, both types stand apart from the summary.

No trailer button. The event is not shown in «Недавно» of the Лента: nothing came out.

`Action` gets the field `beside` (stands in the row of the previous button); `actions_markup` makes the rows by it. All other messages look as before.

### 5.3 New games not found later

Type `wishlist_missed`, no title, no buttons, one a check, the first time only:
- «🎮 В вишлисте Steam появилась «Tiny Farm», но в IGDB её пока нет. Буду искать раз в неделю и добавлю, когда найду»;
- «🎮 В вишлисте Steam появились игры, которых пока нет в IGDB: «…», «…». Буду искать раз в неделю и добавлю, когда найду» (10 names at most, then «и ещё N»).

A name Steam did not give is «игра № <number>». Found in a later week, the game is added with the message of 5.2.

### 5.4 «Убрать»

A press deletes the game without a question and marks it `declined`. The row of its two buttons goes, the other rows stay, and a message says: «Убрал «Hades II», из вишлиста больше не добавлю».

**It works only while the game is in «Хочу поиграть»**: an old message must not delete a game with progress and a score in one press. Otherwise a popup, and nothing changes: «Игра уже не в «Хочу поиграть». Удалить её можно в карточке». The status is checked in the write session of the deletion.

A game gone already: the popup «Этого тайтла больше нет в списке.», the row goes. A failure: «Не удалось убрать. Попробуйте ещё раз.», the buttons stay.

### 5.5 Samples

«Тестовое событие» (chat mode) gets «Игра из вишлиста Steam»; as every sample it has no title and so no buttons.

## 6. Settings

`mockups/settings.html`. The group stands last in «Игры»: the field «Профиль Steam» (`type=text`, `inputmode=url`, placeholder «Ссылка на профиль»), its slot, then the block `#steam-wishlist`: the line, the hint, the button.

### 6.1 Addresses

- `POST /settings/steam-profile`: the field, sent by its change like the other groups. The answer is that of `settings_saved.html` (the refusal in the slot, or the notice «Сохранено», the top card and the line of the section) and the block out of band. An unchanged profile starts nothing. An empty field stops the following.
- `POST /settings/steam-wishlist/check`: «Проверить сейчас». Starts a check, or joins the one that runs: a second press never makes a second one. Answers with the block.
- `GET /settings/steam-wishlist`: the block and, out of band, the line of the section. While a check runs, the block asks for itself every 2 seconds; the answer after the end has no such request, so the asking stops.

Without HTMX each `POST` is a `303` to the page with «Игры» unfolded; a refusal is the page with `400` and the typed text. After a reload the field shows `https://steamcommunity.com/profiles/<number>/`.

### 6.2 The lines

| State | The line of the block | In the line under «Игры» |
|---|---|---|
| no profile | the hint of the mockup («Вставьте ссылку на свой профиль, и игры из вишлиста…»), no button | nothing |
| a check runs, nothing read yet | «Читаю вишлист Steam…» | «добавляю из вишлиста» |
| the first add runs | «Добавляю игры из вишлиста: 40 из 147» | «добавляю из вишлиста» |
| a later check runs | «Проверяю вишлист Steam…» | «вишлист: 147» |
| read | «Вишлист Steam: 147 игр, проверен сегодня в 14:05» | «вишлист: 147» |
| read, empty | «Вишлист Steam пуст, проверен сегодня в 14:05» | «вишлист пуст» |
| hidden | red: «Steam не показывает вишлист. Откройте его: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»» | red, alone: «Steam не показывает вишлист» |
| Steam failed | «Steam не ответил, попробую ещё раз через полчаса» | as the last read; before any: nothing |
| IGDB failed | «IGDB не ответил: осталось добавить 107 игр, попробую ещё раз через полчаса»; when only the weekly look for the games not found failed — «IGDB не ответил, попробую ещё раз через полчаса» (ticket 02) | «вишлист: 147» |
| no keys of IGDB | «Вишлист Steam: 147 игр. Добавлять их не могу: игры не подключены (нет ключей IGDB)» | «вишлист: 147» |

Under every line but the first: the hint «Проверяю каждые 6 часов» and the button «Проверить сейчас», which is disabled while a check runs. The number is the count of the wishlist in Steam, not of the added games.

## 7. The card and the Список

**One rule** (pure, in `game_rows`): a game **can be wished** when the marks exist (4.4), it is in «Хочу поиграть», the card has its link to Steam (IGDB gave the Steam number and ПК is among «Мои платформы») and it is not in the wishlist. The button and the filter both ask it, so the filter lists exactly the cards with the button.

**The card, «Платформы»** (`mockups/card.html`, variant А):
- can be wished: the link to Steam reads «В желаемое Steam»; the same address, place and behaviour (`data-outside="app"`);
- in the wishlist, in any status, with the link to Steam shown: «Открыть в Steam», and under the list of links, on a line of its own, the green tick and «В вишлисте Steam». A line of its own does not depend on how many stores wrap on the phone;
- else as today.

The bot's card does not change. After the owner has added the game in Steam, the card says «В желаемое Steam» until the next check or «Проверить сейчас»: the tracker is not told of the press in Steam.

**The Список** (`mockups/list.html`): the row «Вишлист Steam» after «Выход», before «Сортировка»: «Все» and «Нет в вишлисте Steam» with its count, the chip «Нет в вишлисте Steam», the address `wishlist=no`. It is counted and reset as the other rows. **The whole row is hidden when its second link would be** (no game can be wished among the found) and it is not chosen; so it needs no extra question to the core. The filter is kept by the search, the mode of choosing and the deletion, as the others. In code: `TitleSummary.can_wish`, `Poller.list_wishable`.

## 8. Data

Migration 0023, two tables; nothing existing changes; down drops them.

`steam_wishlist` (at most one row; no row: no profile):

| Column | |
|---|---|
| `id` | always 1 |
| `profile` | the 17 digits, text |
| `count` | the wishlist as last read; null: never read |
| `read_at` | the last reading that worked |
| `connected_at` | the message of 5.1 was queued; null: the first add is not over |
| `next_check_at` | |
| `problem` | `hidden`, `steam`, `igdb`, `no_keys`; null: none |

`steam_wishlist_games`:

| Column | |
|---|---|
| `appid` | text, the primary key |
| `wished_at` | `date_added` |
| `present` | in the wishlist as last read |
| `outcome` | null (new), `added`, `listed`, `missed`, `declined` |
| `told` | its message was queued, or it needs none |
| `igdb_id` | text, null until found |
| `name` | Steam's, for the messages about `missed` |
| `asked_at` | when IGDB was last asked |

No foreign key to `titles`: a `declined` row outlives its title. The tables are the app's working state: the exports leave them out (the docstring of `export_all` says so), the copies of the database hold them. The log names numbers of games and counts, never the profile. `httpx` logs whole addresses, so `secrets_mask` gets two more patterns: a profile number (`7656119` and ten digits) and the name after `steamcommunity.com/id/`.

Nothing in `.env`, no new dependency, no entry in `docs/nas-changes.md`.

## 9. Edge cases

| Case | What happens |
|---|---|
| The wishlist is hidden from the start | the red line; no message; no marks |
| Hidden later | the red line; the marks and the games stay |
| Emptied | believed at once: the marks go, the games stay |
| A game bought (Steam takes it out) | only its mark goes |
| A game of the Архив in the wishlist | `listed`; the card has the mark |
| An expansion in the wishlist | added as a game of its own (ADR 0011) |
| A game of the wishlist not on «Мои платформы» | added; no «играю здесь» on them, as from the Поиск |
| The owner adds a game by hand during the check | the write session decides: `listed`, no second title |
| The owner deletes a game just added, before the message | `declined`; the event goes with the title; the connection does not count it as added |
| A game added, then the profile cleared, before its message goes out | the message goes: the game is in the list |
| IGDB finds a missed game after months | added, with the message of 5.2 |
| IGDB changes the Steam number of a game | the mark holds by the IGDB number |
| 20 games in one evening | two messages of 10 |
| «Проверить сейчас» while a check runs, or twice | one check; the block shows its state |
| A copy of an old database restored | its rows come with it; the next check adds what is new since |
| The clock of `next_check_at` missed while the app was off | the check runs in the first minute |

## 10. Tests

Automated, offline, on `answers/` and fakes:
- the forms of 3.1 and what is refused; the page with a number, with an error, with neither; a redirect elsewhere;
- the answers of 3.2: items, empty, hidden, a contradiction, each broken shape;
- the choice of a record: an exact `uid` of source 1, several records, a number of another store;
- the check: the first read, new, listed in every status, missed and the week, declined, two numbers of one game, more than 100, a stop after each step and the next check, a failure of Steam and of IGDB at each request, one game that cannot be stored, the profile changed during a check;
- the spread of the first polls; the number of requests for 200 games;
- every way of deleting and of adding by hand (4.5);
- the texts of section 5 with 1, 2, 5, 11 and 21; the folding by 10; the rows of buttons; apart from the summary on a work day, in the quiet hours and by «Сводка сейчас»; not in «Недавно»; the other messages keep their buttons;
- «Убрать»: done, not in «Хочу поиграть», gone, failed;
- Settings: every line of 6.2, the refusals, with HTMX and without, the asking that stops;
- the card and the filter by one table of cases for the one rule; without a profile both pages are byte for byte as before;
- the migration up and down; `test_tracker_core_split`, `test_code_map`, pyflakes.

The owner checks live on the test bot: the closed and then the open wishlist; the first add of the whole wishlist; a new game put in Steam and «Проверить сейчас»; «Убрать» and one more check; the filter, a card, «В желаемое Steam» on the phone, the mark after the check; the cleared field.

## 11. Docs

- `CONTEXT.md`: **Вишлист Steam** — «Проверить сейчас», 30 minutes after a failure, the names in code (done in this session); **Список** — the row «Вишлист Steam»; **Карточка** — the button and the mark; **Сводка** — the message that stands apart; new **Профиль Steam** (`steam profile`).
- `docs/coding-standards.md`, rule 7: the rows of the new modules, `core_inbox` beside the facade.
- `KNOWN_ISSUES.md`: KI-111 (this session).
- `PROJECT_CONTEXT.md`, the row «Steam Store»: the wishlist and the profile page.
- The code map by its tool; `docs/tests-map.md`.

## 12. What this spec changes

Against the description and the idea:
1. **The first add takes under a minute** instead of 5 minutes and more (section 1).
2. **After a failure the next try is in 30 minutes**, not in 6 hours, as for the prices.
3. **The message about new games never joins the summary**; it comes beside it (5.2).
4. **At most 10 games a message** (5.2).
5. **«Убрать» works only in «Хочу поиграть»** (5.4).
6. **A deleted game is remembered also after it left the wishlist** (4.5); otherwise «больше не добавлю» would not be true.
7. **The button and the filter need ПК among «Мои платформы»**, as the link to Steam does today (section 7).
8. A new game IGDB does not know has a message of its own (5.3); the idea only said «named in the message».

## 13. Tickets

| # | Ticket | Spec | Complexity | Blocked by |
|---|---|---|---|---|
| 01 | The profile and the reading: `core_inbox.py`, the migration, the provider and the adapter, the job, the field, the lines and «Проверить сейчас». Nothing is added yet, and the hint does not promise it. Owner check: the line with the number of games; the wishlist closed, then open; a wrong link; an empty field | 1, 2, 3, 4.1, 4.2 (step 1), 6, 8 | complex | — |
| 02 | The adding: packs of IGDB and Steam, the outcomes, the spread, a restart, the deleted and the added by hand, the messages 5.1, 5.3 and 5.2 for one game with «Карточка». Owner check: the whole wishlist comes with one message; a game deleted in its card does not come back | 4, 5.1, 5.3, 9 | complex | 01 |
| 03 | The message of new games: several in one, by 10, rows of buttons, apart from the summary, «Убрать», the sample. Owner check: two games put in Steam, «Проверить сейчас», the message, «Убрать» | 5.2, 5.4, 5.5 | medium | 02 |
| 04 | The card and the Список: the one rule, «В желаемое Steam», the mark, the filter; both themes, phone and PC. Owner check: the filter, a card, the button on the phone, the mark after the check | 4.4, 7 | medium | 02 |

After 01 the NAS shows the number of games and adds none; after 02 its next check adds them all with the message of the connection. Sessions left after this one: 6 (slicing, 4 tickets, review).
