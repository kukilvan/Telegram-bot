# 01: The profile and the reading

Status: in review
Complexity: complex
Blocked by: —

Spec: `../spec.md`, sections 1, 2, 3, 4.1, 4.2 (step 1), 4.3 (the profile changed during a check), 4.5 (another profile, or an empty field), 6, 8, 9, 10, 11. Mockup: `../mockups/settings.html`. Real answers: `../answers/`. ADRs: 0023 (the wishlist is only read), 0017, 0020, 0021.

After this ticket the tracker reads the wishlist and shows how many games it holds. It adds none and sends no message.

## What to do

1. `core_inbox.py`: the class `InboxDoor` with the «Входящие» methods of `core.py`, which `Tracker` inherits (section 2). No caller changes; `test_tracker_core_split.py` covers the new file; the limit stays 470.
2. Migration 0023: both tables of section 8 with every column, in `wishlist_models.py`; down drops them. The docstring of `export_all` says the exports leave them out.
3. `providers/steam.py`: `wishlist`, `wishlist_count`, `profile_page`; redirects only within `steamcommunity.com`.
4. `sources/steam_wishlist.py`: the forms of a profile link (3.1) and the answers (3.2).
5. `secrets_mask`: the two patterns of section 8.
6. `wishlist.py` (`SteamWishlist`) and `wishlist_store.py`: the saving of the profile; the check up to step 1 of 4.2 (rows present and absent, moment, count, next check, problem); one check at a time, as a task the service holds; every write first compares the profile; a failure — 30 minutes, else 6 hours.
7. The scheduler job `check_steam_wishlist_due`, once a minute, without `poll_lock`. The facade: `wishlist_source`, `save_steam_profile`, `steam_wishlist`, `check_steam_wishlist`, `check_steam_wishlist_due`.
8. `wishlist_rows.py` (`WishlistBlock`) and `web/settings_wishlist.py`: the field, the block, the three addresses (6.1), with and without HTMX; the lines of 6.2 but «Добавляю игры…», «IGDB не ответил…» and «…нет ключей IGDB», which come with ticket 02.
9. Until ticket 02 nothing may promise adding:
   - the hint with no profile: «Вставьте ссылку на свой профиль, и трекер будет проверять ваш вишлист Steam. Вишлист должен быть открыт: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»»;
   - while the first read runs, the line under «Игры» says nothing (not «добавляю из вишлиста»).
10. Docs: `CONTEXT.md` («Профиль Steam»), rule 7 of `docs/coding-standards.md`, the row «Steam Store» of `PROJECT_CONTEXT.md`; docstrings, the code map, the tests map.

## Done when

- [ ] Every form of 3.1 is taken and stored as the 17 digits; each refusal of 3.1 stands under the field and the old profile stays.
- [ ] Items, empty, hidden, a contradiction and a broken answer behave as 3.2 says; a failure changes no rows.
- [ ] «Проверить сейчас» pressed twice makes one check; the block renews itself and stops asking when the check ends.
- [ ] No title is added and no event is queued.
- [ ] The log holds no profile number and no profile name.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 10: the forms and the profile page; the answers of 3.2; the check up to step 1 (a new, a gone and a returned number, the profile changed during it, the next check's moment); every line of 6.2 of this ticket, the refusals, with and without HTMX, the asking that stops; the migration up and down.

## Owner check

`http://localhost:8080`, Настройки → «Игры». In Steam «Сведения об играх» are «Открытые».

1. «Профиль Steam»: paste the link of the profile. «Сохранено», then «Вишлист Steam: N игр, проверен сегодня в …», N as in Steam.
2. In Steam close «Сведения об играх» alone (the profile stays open), press «Проверить сейчас»: the red line «Steam не показывает вишлист…».
3. Open them again, «Проверить сейчас»: the number is back.
4. Type `https://example.com` into the field: the refusal under it; after a reload the old link is there.
5. Clear the field: the hint, no button. Paste the link again.

«Не так» looks like: «Вишлист Steam пуст» at step 2; a number unlike Steam's; games added to the Список; a message from the bot.

After «ОК» and the update the owner pastes the link once on the NAS too: it has its own database.

## For the session

Step 2 is the one thing the spec did not check (section 1, «Not checked»). If Steam answers otherwise with the profile open, change 3.2 in this session and save the stripped answer in `../answers/`; nothing of the owner's profile goes into the repo.
