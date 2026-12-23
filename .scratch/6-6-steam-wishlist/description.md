# Stage 6.6: the Steam wishlist

Status: in review

Takes in idea 009 (`docs/ideas/009-steam-wishlist.md`). The idea holds the scenarios, texts, edge cases, decisions and tests in detail, and the spec is written from it; this file says what this session added or changed. Where this file and the idea differ, this file is right. Terms come from `CONTEXT.md`. ADRs it leans on: 0023 (the wishlist is only read), 0011 (an expansion is a game of its own), 0017 (checks on the test bot). None is contradicted.

## Goal

The owner keeps the games they want in two places: the wishlist of their Steam account and «Хочу поиграть». After this stage a game put in the wishlist reaches the tracker by itself, with its release, price and Russian messages, and a game of the tracker that is not in the wishlist is one press away from it.

## What the owner will see at the end

- **Настройки → «Игры»: «Профиль Steam»** (`mockups/settings.html`): a field for the link of the profile, under it the line of the wishlist (adding, checked, hidden, an error) and the button «Проверить сейчас».
- **The first read** adds the whole wishlist to «Хочу поиграть» in the background; one message tells the result.
- **A game new in the wishlist** is in the tracker within 6 hours, with the message «Из вишлиста Steam добавил…» and the buttons «Карточка» and «Убрать»; a game taken out by «Убрать» or deleted never comes back by itself (`mockups/bot.html`).
- **The card** (`mockups/card.html`, variant А): among the links to the stores under «Платформы» — «В желаемое Steam» for a game not in the wishlist, or «Открыть в Steam» with the green mark «В вишлисте Steam».
- **The Список** (`mockups/list.html`): the row of filters «Вишлист Steam» with «Нет в вишлисте Steam».

The mockups use the real style of the app; the names and numbers in them are examples. Variants Б in them lost.

## Decisions of this session

With the owner:
- **The place in the card is «Платформы», one button** (variant А, over the block «Steam»). «В желаемое Steam» and «Открыть в Steam» open the same page of the store, so two buttons would say one thing twice; the block «Steam» is missing in many cards.
- **«В желаемое Steam» only for a game in «Хочу поиграть»**, as the filter does. A game in any other status keeps «Открыть в Steam». (The idea showed the button for every game with a Steam page.)
- **«Играю здесь» on all of «Мои платформы»** the game is on, as for a game added from the Поиск; not on ПК alone. So a game on ПК and PS5 tells of both releases.
- **Several new games of one check**: one message, a row of two buttons per game — its card and «Убрать» (variant А).
- **«Проверить сейчас»** in Settings: asks Steam at once, adds what is new and renews the marks. New, not in the idea. It answers the question of the idea whether opening the filter or a card should start a check: it does not.
- **The announcements of expansions and of new games of a series** come for these games as for any other, like the discounts. The first check of each game is a reference point, so nothing old is told.
- No further wishes.

By the agent (named to the owner where they see it):
- **A hidden wishlist is told from an empty one by `GetWishlistItemCount`** (below), so the rule of the idea «an empty answer is believed after two in a row» is not needed: `count: 0` is an empty wishlist and is believed at once, no `count` is a hidden one, and the marks stay as they were.
- **Until a wishlist has been read once** (a hidden one from the start, a wrong link, Steam silent), the card and the Список look as if no profile were set: «Открыть в Steam», no mark, no filter. Otherwise every game would offer «В желаемое Steam» with no ground.

## What was checked with Steam (2026-12-23, without a key)

`GET https://api.steampowered.com/IWishlistService/GetWishlistItemCount/v1/?steamid=<number>`, beside `GetWishlist` of the idea:

| Profile | `GetWishlist` | `GetWishlistItemCount` |
|---|---|---|
| wishlist shown, 15 games | 15 `items` | `{"response":{"count":15}}` |
| wishlist shown, empty | `{"response":{}}` | `{"response":{"count":0}}` |
| profile for friends only (`privacyState` = `friendsonly`) | `{"response":{}}` | `{"response":{}}` |
| a number that is no profile | `{"response":{}}` | `{"response":{}}` |
| not a number | HTTP 400 | HTTP 400 |

- A hidden wishlist and a number of nobody answer alike, so «Профиль Steam не найден» comes from the page of the profile: `https://steamcommunity.com/id/<name>/?xml=1` of a missing name answers `<response><error>…could not be found…`.
- That «Сведения об играх» alone (the profile itself open) gives the same empty answer is assumed, not seen: the spec checks it on the owner's profile, closed and then open.

## In scope · out of scope

- In: what the idea lists, with the changes above; the web at phone and PC width, in both themes; the bot's messages and «Убрать».
- Out: everything under «Out of scope» of the idea, first of all writing to Steam and signing in to it; the learning of «Входящие» (9.2d).
- A migration (0023) for the wishlist last seen, the numbers the owner deleted and the numbers not found. No new key, no `.env` name; nothing expected for `docs/nas-changes.md`.

## Pulled-in entries and wishes

- The wish of review 9.2e: `core.py` has 470 of its 470 lines, so its next facade method first moves a group of methods out. The spec says which group; that is the first ticket or a part of it.
- No open `KNOWN_ISSUES.md` entry fits the stage. KI-93 (the first check of follow-ups after an IGDB number is taken can announce an old game) concerns games in general; its fix still waits until it is met.

## Risks

- **More messages.** 100–200 more games bring discounts, releases and announcements; a big Steam sale can bring dozens of discounts at once. They are folded into one message already (split when too long for Telegram). If it is too much, the owner says so after real use.
- **The first add is slow.** IGDB is asked at most 30 times a minute, one request a game, and the polling shares that pace: 150 games take 5 minutes at best. Steam's `appdetails` (the Russian name of each game) has a limit of its own that was not measured. The spec sets the pace and what happens when Steam refuses.
- **The endpoints are unofficial** (ADR 0023): a failure is a line in Settings and the log, nothing else stops.
- **The owner's profile is personal.** Its link, number and games never go into the repo: recorded answers for the tests are made up or stripped.

## Open questions for the spec

- How the button and the mark behave right after the owner has added a game in Steam: the card says «В желаемое Steam» until the next check or «Проверить сейчас».
- «Убрать» inside a summary: on a work day the message waits for 15:00 and joins the summary, whose buttons are limited to 10 (`MAX_SUMMARY_BUTTONS`). Every added game needs its «Убрать» there, or the message stays out of the summary.
- Many new games of one later check (20 put in the wishlist in one evening): how many rows of buttons one message holds, and what follows.
- «Проверить сейчас» pressed twice, or while the first add or a check of the schedule runs; what the button and the line say meanwhile, and how the line renews itself.
- The pace of the first add, a restart halfway, and the order in which the games are added.
- Where the mark stands on the phone when a game has links to three stores.

## Sessions

About 7 after this one: spec, slicing, about 4 tickets, review. For the spec the owner needs the link of their Steam profile at hand and opens «Сведения об играх» when the session asks for it.
