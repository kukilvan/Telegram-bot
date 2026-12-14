# Review 9.2c: the interface page by page in one new style

Status: in review

## What was reviewed

- Commits `495bb3b..047382c` (review 9.2b accepted → ticket 19 accepted): tickets 01–19 (`issues/`) against `spec-1-frame.md` … `spec-8-settings.md`, `description.md` and `docs/coding-standards.md`.
- Two passes with the `code-review` skill (level high, the stage range): the correctness and standards angles over the whole diff of `app/`, then each spec section by section against the code. Of the style sheet and the tests only parts were read: the sheet was checked by a script (classes, tokens) and in the browser, the tests by running them.
- KI-102 – KI-105, left open by the tickets, for this review to decide.

## Tests

- At the start: 6886 pass, 3 skipped, the two known Windows failures.
- At the end: 6899 pass, 3 skipped, the same two known Windows failures (13 new cases among the passed).
- pyflakes clean; the code map rebuilt; `core.py` 462 of 470 lines, every other module of the core under 400.

## Verified by running, not only by reading

- The web alone on a copy of the test base with the real sources (no bot): every page, every grouping and filter, each of the cards in the list, the look of each kind, the error pages — no unexpected error, no `None` in the markup, no id twice.
- The layout in the browser pane, every block and fold open: 13 pages at 320 px, 14 at 375 px, 9 at 1280 px, none scrolls sideways; the Лента, the card, the Архив, «Входящие» and Настройки looked at on the phone width.
- F1: the old rule on states made by hand (a year, a month, a date only in Japan); after the fix two real games of IGDB added on the copy — Outlaws (known by the year 1997) and Arcanum Echo (2009, no date for the owner's country) — have their buttons and stand under «Вышло».
- F4 on the real answer of Steam for The Witcher IV (5660540).
- After the fixes, by presses on the same copy: «+» and «×», «Убрать» and «Вернуть» in «Входящие», a score in the Архив, a refused hour in Настройки; the answers of `/notice-seen` and `/telegram-note` carry no cookie.
- The test bot from this branch: «Готово», `/health` ok, `polling since 16:54: … 0 failed`, no error or warning in the log; the Russian check of title 44 (The Witcher IV, KI-104), which failed at every pass before, set its reference point.

## Findings

- **F1** — an old game IGDB knows only by a year or a month («1997», «декабрь 1999»), or has no date of for the owner's country, read as not out: no «Начал играть», «Прошёл», «Бросил» on its card (only «Удалить»), «Не вышло» in the Список, and the note «Выйдет на ПК в 1997». The spec counted exact days only (`spec-3-card.md` 4.3, `spec-4-list.md` 4.1). **Fix now**: an approximate date whose period is over has come (`games.come_by`, for the card and the Список; the messages keep `released_by`), and a game with no date at all is out by an earlier year — the rule an old film already has. This changes the two specs; the owner is told. Tests in `test_tracker_status_notes.py`, `test_tracker_list_releases.py`.
- **F2** — the error details cut the message of an exception at 300 characters before masking it, so a token standing on the cut showed its first part in the text the owner copies. **Fix now**: masked first; test `test_a_token_on_the_cut_of_the_message_is_masked_whole`.
- **F3** — the notice goes at the same click that makes a press, and its answer (`/notice-seen`) sent the session cookie anew; coming after the answer of the press it put back the session from before it (the memory behind «×», the next notice). **Fix now**: `/notice-seen` and `/telegram-note` renew no cookie, as the picture of a post already does; test in `test_web_skeleton.py`.
- **F4** — KI-104, the Russian check of a game fails on a language outside Steam's own list. **Fix now**: such a record is a language that is not Russian; test `test_a_language_outside_steams_own_list_is_one_more_that_is_not_russian`.
- **F5** — «×» forgot the title before deleting it, so after a failed deletion the next press was refused. **Fix now**: forgotten after the deletion; test `test_a_deletion_that_failed_can_be_pressed_again`.
- **F6** — dead code: `season_words.season_row_text` (read by tests alone), the rules `.season-list` and `.invalid` of the sheet. **Fix now**: removed, the tests read `season_parts`.
- **F7** — `CONTEXT.md` named `title_list_parts.html`, renamed by ticket 16. **Fix now**.
- **F8** — a film whose stored dates were spoiled by hand stops the Список and the Архив now too (they read the dates since ticket 10); a game has a guard there. **No change**: what the core stored is read strictly (rule 9), and nothing but the core writes it.
- **F9** — KI-102 (a game in the archive from before 9.2c.07 has no «Открыть в IGDB»), KI-103 (Enter on the filter icon), KI-105 («×» after two adds from one item). **Defer**, fix if met: a missing link, a keyboard on a narrow window, a rare double add; nothing is lost.

No finding needs a fix round: the stage is done.

## Wishes for later stages

- 9.2d: KI-105 touches the row of the choice memory the learning will read; take it in there.
- Not checked here, only on the owner's phone over `https`: the swipe back of the iPhone, the wheel of the time field, the clipboard of «Скопировать сведения».
