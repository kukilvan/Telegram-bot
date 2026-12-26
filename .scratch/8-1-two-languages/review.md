# Review 8.1: the interface, the bot and the scripts in two languages

Status: accepted

## What was reviewed

- Commits `489658d..56a5656` (spec 8.1 accepted → ticket 07 accepted): tickets 01–07 (`issues/`) against `spec.md`, ADR 0027, `docs/english-texts.md` and `docs/coding-standards.md`.
- The `code-review` skill (level high, the stage range), two looks over the diff of `app/`, the scripts and `tools/`, then the spec section by section against the code.
- The pairs of the whole app (1,219 lines of `tools/texts.py`), read beside the code (spec 8.2).

## Tests

- At the start: in four parts at once: three parts gave 6280 passed, 3 skipped and 3 failures — the two known on Windows and KI-119, which shows only when the suite is cut into parts; the fourth part hung in `socket.accept` (KI-112) and was stopped by hand, its files ran only in the run at the end, with the fix.
- At the end: the whole suite, four parts at once, 244 s: 8299 passed, 3 skipped, the same 3 failures (two new tests). The file of KI-119 passes alone.
- pyflakes clean; the code map up to date.

## Verified by running, not only by reading

- **The Russian did not change:** every Russian string of `app/` before and after the stage, compared by a script: the only differences are sentences put together from other pieces, each read; the words are the same.
- **The web alone on a copy of the test base** (222 titles), no bot: every section, the filters, the groupings and all 222 cards in both languages — no error, no `None` in the markup. In English the Russian left is the data of the titles, the posts of «Входящие» and the events of «Недавно» found before ticket 02, as spec 12 says.
- **The switch in the browser pane:** Русский → English and back; the page comes in the new language with its section open and “Saved”.
- **The phone width (375 px):** 238 pages in English and 16 in Russian with every fold open — no sideways scroll, no button or pill cut. The PC width (1280 px): the card, the List, the Archive, the Search and Settings looked at.
- **KI-103:** Enter on the filter icon opens the panel; it stays open after a filter is pressed.
- **The language after a restart:** the choice is read from a base closed cleanly in WAL mode, on Windows and in the container of the bot as its own user.
- **The events:** those stored by the test bot since ticket 02 hold both languages; the sign-ins hold facts only, as spec 4.1 says.
- The four scripts parse in Windows PowerShell 5.1.
- The test bot from this branch: «Готово», `/health` ok, `polling since 08:00: 1 passes, 0 titles checked, 0 failed`, no warning or error in the log; the language in its base is Russian. No title was due, so this run asked the sources nothing.

## Findings

- **F1** — two quick changes of the language could leave the «/» menu of Telegram in the language that was left, and send two messages that say the same: each change told the bot in a task of its own, and requests sent side by side arrive in any order (`app/bot/language_notice.py`). **Fix now**: the changes are told one at a time, and one that a newer change has overtaken is not told. Tests: `test_a_slow_answer_to_a_change_does_not_outlive_the_next_one`, `test_a_change_overtaken_before_its_turn_is_not_told`; both fail without the fix.

No finding needs a fix round: the stage is done.

## Not verified

- Nothing: the message and the menu in Telegram after this fix were the owner's check, accepted with «ОК».
