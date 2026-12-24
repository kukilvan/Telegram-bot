# Idea 013: the tracker knows the games bought in Steam

Status: taken in by `.scratch/6-7-steam-program-library/description.md` (where the two differ, the description is right)
Added: 2026-12-24

## Why

- The owner, at the check of ticket 6.6.04: games they have in their Steam library stand in «Нет в вишлисте Steam», because a bought game leaves the wishlist. The tracker offers «В желаемое Steam» for a game the owner already has.
- The same games are told about their discounts while they stand in «Хочу поиграть».

## Scenario

1. Once: the owner gets a Steam Web API key and puts it into the settings of the tracker.
2. A game of the library has the mark «Куплено в Steam» in its card instead of «В желаемое Steam», and is not in «Нет в вишлисте Steam».

## Behaviour

- For the description. Proposed with the question: the mark «Куплено в Steam», the game out of the filter, and no discount messages about it.

## What changes in existing behaviour

- The rule «can be wished» (`game_rows.can_wish`) and, if agreed, the price messages.
- ADR 0023 says nothing new goes into `.env` and the template needs no Steam key: a key changes that, so a new ADR. The tracker still only reads and never signs in.

## Data and external services

- `IPlayerService/GetOwnedGames` of the Steam Web API with the owner's key and the number of the profile. Not checked yet (2026-12-24): the Valve wiki refused the fetch; other sources say it answers for a public «Сведения об играх», or for a key of the same account, and leaves out games of family sharing. What an account needs to get a key is not checked either.
- The key is a secret like a password: `.env` on the PC and on the NAS (`docs/nas-changes.md`), masked in the log.

## Edge cases

- No key: everything as today. A refused key, a hidden library, Steam silent: the last known library stays, a line in Settings.

## Out of scope

- Purchases on PlayStation, Switch and Quest (no way to read them was looked for).
- Playtime and achievements.

## Decisions

- With the owner: record it as an idea (2026-12-24).
- By the agent: a stage of its own with idea 012, after 6.6; nothing of 6.6 is reopened.

## Owner check

- A bought game of «Хочу поиграть» shows the mark and leaves the filter.

## Tests

- The answer read (items, hidden, a refused key, a broken answer); the rule with a bought game; no key.

## Open questions for the stage

- The mark and the discounts: as proposed, or otherwise? Should a bought game change its status?
- A mark by hand «Куплено» for other stores: wanted?
- Check the answer of `GetOwnedGames` on the owner's account before the spec.
