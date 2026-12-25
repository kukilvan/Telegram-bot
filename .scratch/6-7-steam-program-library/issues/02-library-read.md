# 02: The library of Steam is read

Status: accepted
Complexity: complex
Blocked by: —

Spec: `../spec.md`, sections 1, 4.1, 4.2, 4.4, 4.5, 6, 7, 8, 9, 10, 12. Mockup: `../mockups/settings.html`. Real answers: `../answers/`. ADRs: 0026 (the key), 0023, 0017, 0020.

After this ticket the tracker reads the library with the owner's key and Settings shows how many games it holds. No game is marked as bought and nothing about prices changes: section 5 and section 4.3 (what the purchase ends) are ticket 03 — before the rule of a bought game the press hook would end nothing.

## What to do

1. `STEAM_API_KEY` → `Settings.steam_api_key` (outer spaces dropped, empty by default).
2. `providers/steam.py`: the key, `owned_games(profile)`, `SteamKeyRefused` (a `SteamError`); the key only in the header `x-webapi-key` (4.1).
3. `sources/steam_library.py`: the answer read strictly, each row of the table of 4.1 (pure); `SteamLibrarySource` with `enabled` (there is a key).
4. Migration 0024 (4.4): `library_count`, `library_read_at`, `library_problem` of `steam_wishlist`; the table `steam_library_games`; down drops them. Out of the exports, in the copies of the database, as the wishlist.
5. `library.py` (`SteamLibrary`): the step of the check and the forgetting without a key (4.2): the library is read first by the check of the wishlist; the next check in 30 minutes or 6 hours; a key that has just appeared makes the check due; nothing is written for another profile; the library goes with the profile; a failure, a refused key and a hidden library keep the games. The log has counts only.
6. The facade gets the field `library_source`, no new method (`core.py` has 436 of 470 lines).
7. The line in Settings (section 6), with HTMX and without.
8. The test of the addresses a page asks by itself (section 7).
9. Docs: `.env.example` (in Russian, where the key is taken); `docs/nas-changes.md` (the new name, not required; the key is a step of the NAS project); `PROJECT_CONTEXT.md` (the row of `STEAM_API_KEY` in the table of `.env`, the row «Steam Store»); `docs/test-bot.md` if it lists the names of `.env`; docstrings, the code map, the tests map.

## Done when

- [ ] Each row of the table of 4.1 does what it says; the key is in no address, log or error text.
- [ ] A failure of the library does not stop the wishlist, nor the other way round.
- [ ] Without a key Steam is not asked, a stored library is forgotten and the pages are as before.
- [ ] Each state of section 6 has its line; no title is added and no message sent.
- [ ] A trigger of a page that is not in the table of section 7 fails the test; no address of the table sets a cookie.
- [ ] Migration 0024 goes up and down; the full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 9: each row of 4.1; the key in the header; the check (order, each failure alone and both, the next moment, the key that appears and goes, another profile during the request); the lines of section 6; section 7; the migration.

## Owner check

`http://localhost:8080`, Настройки → «Игры», the profile set. `STEAM_API_KEY` is already in the PC's `.env`.

1. Under the line of the wishlist: «Библиотека Steam: N игр, проверена сегодня в …», N as the games of the account in Steam (free games are not counted).
2. «Проверить сейчас»: the line stays with a new time.
3. In Steam close «Сведения об играх» for a minute, «Проверить сейчас»: the wishlist says its red line; the library says «Steam не показывает библиотеку…» or keeps its number — the key is of the same account, and either is right. Open them again, «Проверить сейчас»: both are back.
4. Add a letter to the end of the `STEAM_API_KEY` line of `.env`, save, stop and start the bot, «Проверить сейчас»: «Steam не принял ключ…», the wishlist works. Take the letter off, stop, start, «Проверить сейчас»: the number is back.

«Не так» looks like: no line at all; a number far from Steam's; a message from the bot; a changed wishlist line at step 4.

After «ОК» the NAS needs the key: a step of the NAS project (`docs/nas-changes.md`). Until then the real bot works as before.

## For the session

The spec did not check what the key sees of its own account while «Сведения об играх» are closed (section 1, «Not checked»): write down which of the two step 3 showed. Step 4 goes to the owner as full steps in Russian; nothing prints the value of the key.

Result: the owner accepted without step 3, so what the key sees while «Сведения об играх» are closed is not known; both answers are handled and tested. The owner will not close the profile for it and decided the check is not needed (2026-12-25): do not ask again.
