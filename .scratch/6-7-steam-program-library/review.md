# Review 6.7: the Steam program on the PC, the bought games

Status: accepted

## What was reviewed

- Commits `1cb3f24..87efdb6` (review 6.6 accepted → ticket 03 accepted): the spec, tickets 01–03 (`issues/`) against `spec.md`, `description.md` and `docs/coding-standards.md`.
- The `code-review` skill (level high, the stage range), two looks over the whole diff of `app/`, then the spec section by section against the code.
- KI-115, KI-116 and KI-117, left open by the stage, for this review to decide.

## Tests

- At the start: 7904 pass, 3 skipped, 1 failed, a known Windows failure (the other known one passed this time). The fix of F1 was written while this run went on; the run at the end is the one that counts.
- At the end: 7908 pass, 3 skipped, the two known Windows failures (five new tests).
- pyflakes clean; the code map up to date; `core.py` has 439 of its 470 lines, `sources/igdb_games.py` all of its 400.

## Verified by running, not only by reading

- The web alone on a copy of the test base (212 games in the library, 167 in the wishlist) with a slow fake Steam, no bot: all 220 cards — no error, no `None` in the markup, no id twice. Of 186 games 6 are bought: each has the mark, none of them a block «Steam» or «В желаемое Steam»; no card has two of the three words. Every one of the 175 cards with a link to Steam gives both links with the same number.
- The filter «Нет в вишлисте Steam» lists exactly the 7 games whose card has «В желаемое Steam».
- In the browser pane: with a mouse at 1280 px the program link is shown and the web one hidden, in the phone mode at 375 px the other way round, for «Открыть в Steam» and «В желаемое Steam»; no sideways scroll.
- «Проверить сейчас» in Settings: the line of the library stays during the check, a refused key gives its red line and leaves that of the wishlist, the next check brings the number back, and the block stops asking.
- The choice of F1 on the real answer of Steam for the numbers of `answers/getitems-types.json` (no key, nothing of the owner's): 8 records of 8, an app that is no more included, so a number without a record is a fault of the answer; the game is taken wherever there is one.
- The test bot from this branch: «Готово», `/health` ok, `polling since 09:22: 1 passes, 0 titles checked, 0 failed`, no warning or error in the log. Neither the library nor a game with several numbers was due, so this run asked Steam nothing. The first start failed in the build of the image, the second went through (KI-118).
- The real bot on the NAS has the key and reads the library (its log of 2026-12-25), so the step of `docs/nas-changes.md` is done.

## Findings

- **F1** — a game with several Steam numbers could switch to its demo: when Steam answered but left the record of the game out, the missing number counted as «no game», so the poll took the first number of IGDB and did not keep the stored one; the price check began anew and «Куплено в Steam» was lost until a later poll (`sources/steam_numbers.choose`). **Fix now**: a number without a record is «Steam did not say» (spec 3.3); a game named as the record is still taken. Tests: `test_a_number_steam_left_out_of_its_answer_is_not_taken_for_no_game`, `test_a_poll_whose_answer_lacks_the_game_keeps_the_stored_number`; both fail without the fix.
- **F2** — KI-115 (a bought expansion is not known as bought). **Defer**: Steam gives no list of the DLC of an account by the key.
- **F3** — KI-116 (a spoiled state of one game stops the price check and the storing of the library), KI-117 (a test by the real clock). **Defer**: very rare, and the second is of the tests alone.
- **F4** — KI-118 (the first start of the test bot failed in the build of the image). **Defer**: seen once, a second start is enough, and nothing of the NAS.

No finding needs a fix round: the stage is done.

## Not verified

- What the key sees while «Сведения об играх» are closed: the owner decided the check is not needed (ticket 02); both answers have tests.
