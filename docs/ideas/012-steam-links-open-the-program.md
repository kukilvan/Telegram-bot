# Idea 012: links to Steam open the Steam program on the PC

Status: taken in by `.scratch/6-7-steam-program-library/description.md` (where the two differ, the description is right)
Added: 2026-12-24

## Why

- The owner asked at the check of ticket 6.6.04 whether a link can open the Steam program on the PC instead of a page in the browser.
- In the browser the owner may not be signed in to Steam; in the program they are, so «Добавить в желаемое» is one press.

## Scenario

1. On the PC the owner opens the card of a game in the web and presses «В желаемое Steam» or «Открыть в Steam».
2. The Steam program comes up on the store page of the game. The browser may first ask whether to open Steam.
3. On the phone nothing changes.

## Behaviour

- On the PC the link to Steam of the card leads into the program (`steam://store/<steam_id>`); on the phone it stays `https://store.steampowered.com/app/<steam_id>/`. The words of the button do not change.

## What changes in existing behaviour

- The link to Steam of the web card on the PC. No new script is wanted (rule 12): a way to tell the PC from the phone without one is for the spec.

## Data and external services

- None. `steam://store/<id>` is Steam's browser protocol (the Valve developer wiki); not yet checked on the owner's PC.

## Edge cases

- A PC without Steam: the press does nothing. The description decides whether a way to the page stays beside it.

## Out of scope

- The buttons under the bot's messages: Telegram takes web addresses only.

## Decisions

- With the owner: record it as an idea (2026-12-24).
- By the agent: a stage of its own with idea 013, after 6.6; nothing of 6.6 is reopened.

## Owner check

- On the PC: a card → «В желаемое Steam» → the Steam program on the game's page. On the phone: as before.

## Tests

- The card's link of both kinds; the bot's links unchanged.

## Open questions for the stage

- Does `steam://store/<id>` work from the owner's browser and from the app from the icon on the PC (try `steam://store/1145350` first)?
- The link in the program only, or with the page in the browser beside it?
- The link of a price message and of the block «Steam», wherever else the web leads to Steam.
