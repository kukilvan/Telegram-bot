# Stage 6.7: the Steam program on the PC, the bought games

Status: in review

Takes in ideas 012 (`docs/ideas/012-steam-links-open-the-program.md`) and 013 (`docs/ideas/013-games-bought-in-steam.md`). Where this file and an idea differ, this file is right. Terms come from `CONTEXT.md`. ADRs it leans on: 0023 (the wishlist is only read), 0011 (an expansion is a game of its own), 0017 (checks on the test bot). One consequence of 0023 is contradicted on purpose: «Nothing new in `.env`; the template of stage 8 needs no Steam key». The spec writes a new ADR for the key; the decision of 0023 itself stays: the tracker only reads and never signs in.

## Goal

- On the PC a press on a Steam link of the card brings up the Steam program, where the owner is signed in, not a page of the browser where they may not be.
- The tracker knows which games the owner already has in Steam: it does not offer them for the wishlist and does not tell of their discounts.

## What the owner will see at the end

- **The card on the PC**: «Открыть в Steam» and «В желаемое Steam» open the game's page in the Steam program. The words and the place of the button stay. On the phone the link is as today.
- **The card of a bought game** (`mockups/card.html`, variant А): «Открыть в Steam» with the green mark «Куплено в Steam» under the links to the stores, in the place of «В вишлисте Steam». No «В желаемое Steam», no block «Steam» with the price.
- **The Список**: a bought game is not in «Нет в вишлисте Steam» and has no mark «−30 %».
- **The bot**: no messages about discounts and bundles of a bought game. Releases, expansions, new games of the series and Russian come as before.
- **Настройки → «Игры»** (`mockups/settings.html`): under the line of the wishlist, the line «Библиотека Steam: 214 игр, проверена сегодня в 14:05». «Проверить сейчас» checks both. A refused key and a hidden library each have a red line of their own. Without the key there is no line, and everything is as today.

The names and numbers in the mockups are examples.

## Decisions of this session

With the owner:
- **On the PC the program only**, no second link «в браузере». On a computer without Steam the press does nothing; accepted.
- **A bought game: discounts and bundles neither told nor shown** (messages, the block «Steam», the mark in the Список).
- **The mark is «Куплено в Steam»** (over «В библиотеке Steam»). Gifts and games by a key are called bought too.
- **No filter «Куплено в Steam»** in the Список.
- No mark by hand for other stores, no sign of a bought game in the rows of the Список: offered, not taken. No further wishes.

Proposed to the owner in chat, no objection:
- A bought game keeps its status: bought is not begun.
- A game of the library that is not in the tracker is not added.
- No message about a purchase.
- KI-111 is fixed in this stage.

By the agent:
- **The key is `STEAM_API_KEY` in `.env`**, as every other key, not a field of Settings: the database and its copies hold no keys. It is optional and masked in the log.
- **The profile is the one of the wishlist** («Профиль Steam»); no second field. Another profile or an empty field: the library is forgotten.
- **The last known library stays** when Steam is silent, refuses the key or hides the library.
- **A game that left the library** (a refund) is an ordinary game again; its first price check is the reference point, as for any game whose prices begin to be checked.
- **«Куплено» wins over «В вишлисте»** if Steam ever gives both.

## What was checked (2026-12-24)

- **The program:** `steam://store/1145350` and `steam://openurl/https://store.steampowered.com/app/1145350/` both opened the page of Hades II in the program from the owner's own browser on the PC (checked by the owner on the mockup). Not checked: the tracker installed as an app on the PC.
- **The library without a key:** `GET https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?steamid=<number>` answers HTTP 401 «Please verify your key= parameter», with a made-up key too. The page of the library (`steamcommunity.com/profiles/<number>/games`, `&xml=1` too) leads to the sign-in. So there is no way without a key.
- **By Valve's documentation** (partner.steamgames.com, `IPlayerService`, «Authentication»): the answer holds the games «if their owned games/game details are visible to you»; free games are left out unless `include_played_free_games`; the key may go in the header `x-webapi-key`, so it need not stand in the address; a user key needs a Steam account, a domain name and the terms accepted. Other sources add that the account must have spent 5 $.
- **Not checked:** an answer with a real key. Nothing here rests on its exact form.

## In scope · out of scope

- In: the link to Steam of the web card, in both its forms; the library read by the key; the mark, the filter «Нет в вишлисте Steam», the prices of a bought game; the line in Settings; KI-111.
- Out: the links under the bot's messages (Telegram takes web addresses only); links to other stores; playtime and achievements; purchases outside Steam; anything written to Steam.
- A migration (0024) for the library last seen. A new `.env` name: `.env.example`, `docs/nas-changes.md`, and a step of the NAS project to set it on the NAS.

## Pulled-in entries and wishes

- **KI-111** (the demo first among the Steam numbers of a game): fixed here. Both halves of the stage rely on the number: the program would open the demo, and a bought game would not be found in the library.
- The wish of review 6.6: a test over every `hx-trigger` of `every` and `load`, that the address a page asks by itself renews no session cookie (`request.session.modified = False`). Taken into the ticket that touches the block of Settings.
- Other open entries do not fit the stage.

## Risks

- **The owner may not get a key** (the account's conditions). Then the links and KI-111 are done alone, and the library waits. The spec session begins with the key.
- **Expansions:** `GetOwnedGames` is thought to list games and not their DLC. An expansion followed as a game of its own would then never be marked as bought, and its discounts would still come. To be checked on the owner's account; if so, a known limit.
- **Family sharing** is thought to be left out as well; such games stay not bought.
- **The library is personal:** the key, the profile's number and the list of games never reach the repo or the log. Recorded answers are made up or stripped.

## Open questions for the spec

- The key: the steps for the owner to get it and put it into `.env` on the PC; then the real answers — a shown library, a hidden one, an empty one, a refused key, an expansion the owner has.
- `steam://store/<id>` or `steam://openurl/<address>`: both work; which one, and does it work from the tracker installed as an app on the PC.
- How to tell the PC from the phone without a script (rule 12): the `User-Agent` on the server, or two links and a media query of the CSS. An iPad calls itself a Mac (KI-72), and a program link there would do nothing.
- The link to the program has no `target="_blank"`, or it leaves an empty tab; how it fits the rule of `data-outside` and its tests.
- A game with several Steam numbers, or an edition with a number of its own in the library: matched by the Steam number alone, or by IGDB too, as the wishlist is.
- Free games the owner has played: with `include_played_free_games` or without.
- KI-111: which games are asked again for their number, and what happens to the price history of the demo's number.
- What «Проверить сейчас» and the line say while both checks run, and when only one of them failed.
- A discount already queued for a game when its purchase is found: it goes with the price snapshot, as after «Начал играть»; confirm it in the code.

## Sessions

About 6 after this one: spec, slicing, 3 tickets (the links and KI-111; the library read, with Settings; the card, the filter and the prices), review.
