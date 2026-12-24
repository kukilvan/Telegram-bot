# Review 6.6: the Steam wishlist

Status: in review

## What was reviewed

- Commits `260f3f1..15fbb71` (description accepted → ticket 04 accepted): the spec, tickets 01–04 (`issues/`) against `spec.md`, `description.md` and `docs/coding-standards.md`.
- The `code-review` skill (level high, the stage range), two looks over the whole diff of `app/`, then the spec section by section against the code. The tests were run; only those of the changed places were read.
- KI-111 to KI-114, left open by the stage, for this review to decide.

## Tests

- At the start: 7748 pass, 3 skipped, 3 failed: the two known Windows failures and `test_inbox_after_restart::test_the_start_sends_the_poster_and_the_list_of_an_item_with_a_link_to_the_owners_chat` (below).
- At the end: 7751 pass, 3 skipped, the two known Windows failures (two new tests).
- pyflakes clean; the code map up to date; `core.py` has 436 of its 470 lines.
- The third failure: the poster had not come in the time the test waits. The PC was busy with other programs (10 minutes for a run of 3), the file passed three times alone, and the stage does not touch that code.

## Verified by running, not only by reading

- The web alone on a copy of the test base (168 games in the wishlist) with a slow fake Steam and IGDB, no bot: the sections and all 220 cards — no error, no `None` in the markup, no id twice. The filter «Нет в вишлисте Steam» lists exactly the 9 games whose card has «В желаемое Steam»; 163 cards have the mark, none has both.
- In the browser pane at 375 px: «Проверить сейчас» → the field cleared while the check runs → a profile that does not exist (the refusal under the field) → the link again: «Читаю вишлист Steam…», «Добавляю игры из вишлиста: 100 из 168», «Вишлист Steam: 168 игр…», then the block stops asking. No sideways scroll, no error in the console.
- The Список with the filter, its chip and the panel; a card with the button and one with the mark; the dark theme on the phone, the light one at 1280 px; «‹» of a card leads back to the Список with the filter.
- F1 was seen on the real core with the fakes of the tests before the fix, and is gone after it.
- The test bot from this branch: «Готово», `/health` ok, `polling since 20:04: 1 passes, 28 titles checked, 0 failed`, no warning or error in the log. The wishlist was not due, so this run did not ask Steam.

## Findings

- **F1** — the same profile cleared and pasted again while a check runs: the old check went on with the new connection, found no games of it and queued «Вишлист Steam подключён, пока он пуст»; the games then came with messages of their own. `wishlist_adding._followed` compared the number of the profile alone. **Fix now**: a state never read is a new connection and ends the old check; test `test_the_same_profile_cleared_and_saved_again_during_a_check_is_connected_once_by_its_own_check`.
- **F2** — the block of the wishlist asks for itself every 2 seconds while a check runs, and each answer renewed the session cookie, so a late one could put back the session from before a press in another tab (its notice lost). The same fault as F1 of review 9.2e. **Fix now**: the answer renews no cookie; test `test_the_block_asking_for_itself_renews_no_cookie`.
- **F3** — KI-111 (a demo first among the Steam numbers of a game). **Defer**: 1 game of 161, only its Steam part is wrong. It fits 6.7, whose links open the program by the same number.
- **F4** — KI-112 (the tests in many processes hung once), KI-113 (a removed button comes back after two quick presses), KI-114 (the address of the PC). **Defer**: none harms the data, and none is of the NAS.

No finding needs a fix round: the stage is done.

## Wishes for later stages

- 6.7: decide KI-111 in its description: ideas 012 and 013 both rely on the Steam number of a game.
- Any address a page asks by itself must set `request.session.modified = False`: this fault has now come three times (9.2c, 9.2e, 6.6). A test over all the `hx-trigger` of `every` and `load` would catch the fourth.
