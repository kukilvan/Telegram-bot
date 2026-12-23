# Idea 009: the Steam wishlist

Status: taken in by `.scratch/6-6-steam-wishlist/description.md` (where the two differ, the description is right)
Added: 2026-12-15

## Why

- The owner keeps games they want in two places: the wishlist of their Steam account and «Хочу поиграть» of the tracker. A game put in one is missing in the other, and moving it is done by hand, game by game.
- What changes: every game the owner puts in the Steam wishlist reaches the tracker by itself, with its release, price and Russian messages; and a game of the tracker that is not in the wishlist is one press away from it.

## Scenario

Connecting (once):
1. In Steam, «Настройки приватности» of the profile, the owner sets «Сведения об играх» to «Открытые» (the wishlist is shown only then).
2. In the web, Настройки → «Игры», the owner pastes the link of their Steam profile into «Профиль Steam» (`https://steamcommunity.com/id/<name>/`, `https://steamcommunity.com/profiles/<number>/` or the number itself).
3. Under the field: «Вишлист Steam: 147 игр — добавляю…». The games go in the background.
4. A message comes in the bot: «🎮 Вишлист Steam подключён: добавил 130 игр в «Хочу поиграть», 12 уже были в трекере, не нашёл 5: «…», «…»». The Список shows the new games.

Later, from Steam to the tracker:
1. In Steam the owner puts «Hades II» in the wishlist.
2. Within 6 hours a message comes: «🎮 Из вишлиста Steam добавил «Hades II» в «Хочу поиграть»» with «📄 Карточка» and «Убрать».
3. «Убрать» deletes the game from the tracker, and the tracker never adds it again from the wishlist.

From the tracker to Steam:
1. In the Список the owner picks the filter «Нет в вишлисте Steam»: the games of the tracker that have a Steam page and are not in the wishlist.
2. In the card of one of them the owner presses «В желаемое Steam»: the game's page opens in Steam (on the phone, in the Steam app), and there the owner presses «Добавить в желаемое» themselves.
3. After the next check the card says «В вишлисте Steam», and the game leaves the filter.

## Behaviour

Settings, section «Игры»:
- The field «Профиль Steam», empty by default; saved at once like the other groups of fields. A link of the two forms or a number of 17 digits; a name of the form `/id/<name>/` is turned into the number once, at saving. Empty field — the wishlist is not followed, nothing else changes; games already added stay.
- The line under it (the line of what is chosen now under the section's name says the same in short):
  - «Вишлист Steam: 147 игр, проверен сегодня в 14:05»;
  - «Добавляю игры из вишлиста: 40 из 147» while the first add goes;
  - «Steam не показывает вишлист: откройте «Сведения об играх» в настройках приватности Steam»;
  - «Профиль Steam не найден» — the link or the number leads nowhere;
  - «Steam не ответил, попробую через 6 часов» — the last check failed.

The check:
- Every 6 hours, together with the price check, one request for the whole wishlist; and right after the profile is saved.
- A game new in the wishlist (not seen in the previous check) is found in IGDB by its Steam number, as a Steam link sent to the bot is (all new numbers in one request), and added like a game added from the Поиск: status «Хочу поиграть», «играю здесь» on all my platforms where it exists.
- Not added: a game already in the tracker in any status, the Архив included (nothing in it changes); a game the owner deleted from the tracker while it was in the wishlist (remembered by its Steam number).
- Not found in IGDB (a soundtrack, a small game IGDB does not know): named in the message, asked again once a week while it is in the wishlist; no message the second time.
- A game that left the wishlist (bought — Steam takes it out itself — or removed): nothing happens in the tracker, only the mark «В вишлисте Steam» goes.

Messages of the bot:
- The first check after the profile is saved — one message of the result, no message per game: «🎮 Вишлист Steam подключён: добавил <N> игр в «Хочу поиграть», <M> уже были в трекере» and, when any, «, не нашёл <K>: «<name>», …» (the names from Steam, up to 10, then «и ещё <n>»). No buttons.
- Later — a game added: «🎮 Из вишлиста Steam добавил «<name>» в «Хочу поиграть»», buttons «📄 Карточка», «Убрать». Several games of one check — one message with their names; the buttons — the spec decides (one per game or «Карточка» of each).
- The messages follow the delivery rules (summary, work days, quiet hours) like the other events.
- «Убрать» deletes the game as «Удалить» of the card does, without the question, and answers «Убрал «<name>», из вишлиста больше не добавлю».
- The games added from the wishlist give the usual messages from then on (release, discounts, bundles, Russian): their first checks are a reference point, without messages, as for any added game.

The card (web):
- A game with a Steam page, while a profile is set: «В вишлисте Steam» (a small mark) or the button «В желаемое Steam» (`https://store.steampowered.com/app/<steam_id>/`, new tab). Where: the block «Steam»; a game without that block (not in «Хочу поиграть», no «играю здесь» on PC) — the spec places it (the row ПК of «Платформы» is the first candidate).
- No profile set: neither the mark nor the button.

The Список:
- The filter «Нет в вишлисте Steam» (shown only while a profile is set): games of the tracker with a Steam page, not in the wishlist, in «Хочу поиграть». Counted like the other filters.

## What changes in existing behaviour

- «Хочу поиграть» grows by up to 200 games; the price check asks Steam about more games in the same single request (up to 100 apps a request — two or three requests then), and the release, follow-up and Russian checks have more games to go through.
- Deleting a game (the card's «Удалить», «Выбрать и удалить несколько», «Убрать» of the message) that is in the wishlist is remembered, so the check does not bring it back. Adding it again by hand (Поиск, a link to the bot) forgets that.
- The section «Игры» of Settings gets a field; the card and the Список get a mark, a button and a filter.
- No ADR is contradicted. New: ADR 0023 — the tracker only reads the wishlist and never signs in to Steam.

## Data and external services

- Steam, no key, no sign-in (checked 2026-12-15 on public profiles):
  - `GET https://api.steampowered.com/IWishlistService/GetWishlist/v1/?steamid=<number>` → `{"response":{"items":[{"appid":660,"priority":5793,"date_added":1397058887}, …]}}`; a hidden or an empty wishlist both answer `{"response":{}}` (the spec tells them apart, e.g. by `GetWishlistItemCount` or the profile).
  - `https://steamcommunity.com/id/<name>/?xml=1` → `<steamID64>` of a profile link with a name; `<privacyState>`.
  - Adding to the wishlist needs a signed-in session (`IWishlistService/AddToWishlist` answers 401 without one): not used (ADR 0023).
- IGDB: the Steam numbers → games, one request for all new numbers (`external_games.uid = ("660","1800",…) & external_games.external_game_source = 1`), within its pace.
- New data: the profile number (a setting); the last wishlist seen (Steam numbers, the date each was put there); the Steam numbers the owner deleted; the numbers not found and when they were last asked. A migration (0023 or the next free).
- Nothing new in `.env`, nothing for `docs/nas-changes.md`, nothing paid.

## Edge cases

- The profile set, the wishlist hidden or the profile closed: the line in Settings, no message, nothing added or removed.
- The wishlist answers empty while the last check saw games: not believed (a hidden wishlist looks the same); the marks stay as they were, the line says Steam showed nothing. A really emptied wishlist is believed after two such answers in a row — the spec decides.
- Steam or IGDB does not answer: the line in Settings, the log; the check is tried at the next pass; no message.
- 200 games at the first add: in the background, at the pace of IGDB and of Steam's `appdetails` (the Russian name of each game); the web works meanwhile; a restart halfway goes on where it stopped, adding nothing twice.
- The same game twice (the profile saved twice, two checks overlap): added once.
- The profile changed to another one: the first check of the new profile is again a connection (one message of the result); what the old one added stays.
- A wishlist item that is DLC: added as a game of its own when IGDB knows it (ADR 0011).
- A game whose Steam page IGDB maps to a game the tracker already has under another number of its own: it is «already in the tracker».

## Out of scope

- Anything written to Steam by the tracker: adding to or removing from the wishlist, the order (priority) of the wishlist. The owner presses «Добавить в желаемое» in Steam.
- A hidden wishlist (a sign-in to Steam or a Web API key of the owner).
- What the owner owns in Steam (the library), playtime, achievements.
- The wishlists of PlayStation, Xbox, Nintendo, GOG, Epic, Meta.
- Taking a game out of the tracker when it left the wishlist.
- The button «В желаемое Steam» under the bot's messages.

## Decisions

- With the owner:
  - The games of the wishlist are added by themselves, no choosing; the first time all at once, with one message of the result.
  - A new game in the wishlist — a message in the bot; the wishlist is checked every 6 hours.
  - From the tracker to Steam — a button that opens the game's page in Steam; the tracker never signs in to Steam (the risk to the account, a key that expires).
  - The owner opens «Сведения об играх» in Steam's privacy.
  - A game that left the wishlist — nothing.
  - A game the owner deleted from the tracker is not brought back.
  - The button in the card and the filter «Нет в вишлисте Steam» in the Список.
  - The discounts of the new games come as for every game.
  - A stage of its own, 6.6, after 9.2e and before 9.2d.
- By the agent:
  - An empty answer after a full one is not believed at once: a hidden wishlist answers the same, and the marks of 150 games must not flip.
  - A game not found in IGDB is asked again weekly, silently: IGDB learns Steam numbers late.
  - The failures of the check are not messages: the wishlist is a convenience, like ZoG (a line in Settings and the log).
  - The filter only over «Хочу поиграть»: a game being played or finished needs no wishlist.

## Owner check

On the test bot, the owner's own Steam profile:
1. Steam: «Сведения об играх» are «Открытые».
2. Web → Настройки → «Игры» → «Профиль Steam»: paste the profile link. The line says how many games are in the wishlist; within minutes the message «Вишлист Steam подключён…» comes in the test bot, and the Список has the games.
3. Put a new game in the Steam wishlist; the session triggers the check (or wait up to 6 hours): the message «Из вишлиста Steam добавил…» comes; «Карточка» opens it.
4. Press «Убрать» under it; after the next check the game does not come back.
5. Список → «Нет в вишлисте Steam»: a card → «В желаемое Steam» opens the game in Steam; add it there; after the next check the card says «В вишлисте Steam».
6. Clear the field: the mark, the button and the filter are gone; the games stay.

## Tests

- The profile: the two link forms, the number, a name turned into the number (a recorded `?xml=1` answer), wrong input, an empty field.
- The wishlist answer read: items, empty, hidden, an error, a broken answer (recorded answers).
- The check: new numbers → one IGDB request; already in the tracker in each status and in the Архив; deleted by the owner; not found and asked again a week later; the empty answer after a full one; a restart halfway through the first add; nothing twice.
- The messages: the connection result (with and without not found, more than 10 names), one game, several games, «Убрать» and its answer, the delivery rules.
- Deleting from the card, from «Выбрать и удалить несколько» and by «Убрать» is remembered; adding again by hand forgets it.
- The card: the mark, the button and its address, nothing without a profile; the filter of the Список and its count.

## Open questions for the stage

- How to tell a hidden wishlist from an empty one (`GetWishlistItemCount`, the profile's XML, something else) — checked on the owner's real profile.
- The buttons of a message with several games.
- Where the mark and the button stand in a card without the block «Steam».
- Whether the wishlist is also checked at once when the owner opens the filter or a card (so the mark appears sooner than 6 hours after adding in Steam).
- The pace of the first add of 200 games (IGDB, Steam `appdetails`) and how long it takes.
