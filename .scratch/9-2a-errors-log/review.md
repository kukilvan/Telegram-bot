# Review 9.2a: known issues of 9.2, a quieter log, the early tickets checked

Status: in review

One session (2026-12-04).

## What was reviewed

- Commits `4d34fa1..579e5bc` (after the accepted slicing): ticket 01 (14ea6da, accepted 666a411), ticket 02 (b9cc879, e640cc8, 6e3d2a8, accepted 3cace59, e73de2f), ticket 03 (429c0f7, ddae268, accepted c05b122), ticket 04 (b6b665d, accepted 5fd1b7c, 63ddc69), ticket 05 (7792a48, accepted 579e5bc); the spec, the five tickets, `CONTEXT.md` («Примерная дата», «Восстановление»).
- Against `docs/coding-standards.md` with the `code-review` skill at effort xhigh over the whole stage diff: each hunk with its enclosing function, removed behaviour (`bot_running`, `SEND_GRACE`, the text made in `LoginReports.record`, the SQL filter `aired_on >= today` of the Feed, `row.aired_on = film.aired_on or row.aired_on`), the callers of every changed function (`format_event`'s two readers, `TelegramPart.close`, `apply`/`run`/`ask_restore`/`main`, `detect_movie_events`, `franchise_pieces`, every reader of `MovieRecord.aired_on` and of `FanLook.by`), Python pitfalls (naive and aware moments, the process zone of the hourly line, `dataclasses` with `init=False`), the rules of `CLAUDE.md`. Rules 2, 4, 7, 9 and 11 hold (module sizes, the facade and the code map by their tests).
- Then a pass for the spec, section by section: the log and the hourly line (1), the stop (2), the login report (3), KI-79 (4), ZoG unreadable while finding (5), the restore guard (6), the franchise films (7), the 17 early tickets (8: every file carries `**Status:** accepted (9.2a)`, ticket 02 untouched), the edge cases (9), the tests named in 10, the docs of 11. No deviation from the spec found beyond the findings below. One known one stays as ticket 02 recorded it: the first hourly line comes at the end of the first pass, a minute after the start or later, not «within a minute» (spec 1.3); `docs/workflow.md` and `docs/nas-move.md` say «up to two minutes».

## Tests

- At the start: 5680 passed, 3 skipped; only the two known Windows failures (`test_app_main::test_the_old_entry_point_says_how_to_start_and_exits_with_1`, `test_runtime::test_the_scheduler_starts_nothing_new_once_the_stop_began`). `pyflakes app tests` clean.
- At the end (after the fixes): 5682 passed (the two new cases of F1), 3 skipped; the same two known Windows failures, nothing new. `pyflakes app tests` clean; the code map unchanged (no first sentence of a docstring changed). The test bot restarted on the fixed code: «Готово», `/health` ok, the hourly line with 0 failed, no warning or error.

## Verified by running

- **The quieter log on the test bot** (started by this session, `.\start-bot.ps1` «Готово», `/health` `{"status":"ok"}`): the whole log of the container is ten lines — the start, «Bot started as …» and, 60 s after «Starting bot…», `polling since 16:20: 1 passes, 0 titles checked, 0 failed, 0 events, 0 failure notices; delivery: 0 sent, 0 failed` in the zone of the log's own times. No «Running job», «executed successfully», «Added job» or any other line of APScheduler; no warning, error or traceback.
- **The restore guard live in Docker** (the image of the stage, a network of its own; the reproduction of KI-92 with `--dns 192.0.2.1`): the bot stopped and the normal name service — `STOPPED`; the bot stopped and a silent name service — `UNKNOWN` after 8.0 s; `apply` then refuses with `BOT_UNKNOWN` word for word, exit 1; with `--bot-stopped` it says `UNKNOWN_TAKEN` first and goes on (to «Файл не найден» for the missing file used here, nothing touched). The bot running and a silent name service — `RUNNING`, and `apply … --bot-stopped` refuses with `BOT_RUNNING`, exit 1: the word never gets past a running bot.
- **Migration 0020 on a copy of the test bot's base** (the real base of 2026-11-28): down to 0019 drops the column, up again adds `aired_timing VARCHAR(16)` null; of the 104 snapshots exactly the 7 Shikimori snapshots of the 7 anime became due, nothing else changed. The base has 6 films, none known by its month or year (one announced without a date), so the Feed and the message have nothing approximate to show: those are held by the tests (`tests/test_tracker_anime_film_dates.py`).
- **The login report through the web, in-process on that copy** (a generated test password, a sender that only records, the zone Europe/Moscow): a right password gives 303 and at once «🔐 Вход в приложение: Windows, Chrome, сегодня в 17:21.…»; a report recorded at 23:50 whose send failed is still pending and at 00:10 goes out as «… вчера в 23:50.…» — KI-82 on the whole chain.
- Not run live here: Telegram itself (the owner's checks of tickets 02–05 did), a real stop with a send held by Telegram (the tests, `tests/test_bot_stop_watch.py`), a broken ZoG layout (the tests, `tests/test_tracker_zog_check.py`), a film known by its month in real data.

## Findings

- **F1 — a login report whose `moment` is no text stops every delivery.** `_message_text` (`app/tracker/delivery_service.py`) words a report and sends its type when it cannot, but it caught only `ValueError`; `parse_moment` of a number raises `TypeError`, which left `_read_queue`, so every delivery pass would fail and no message of any kind would go out. Only the tracker writes that payload, so it takes a bug or a hand-edited row, but the cost is the whole queue. Decision: **fixed now** — `TypeError` is caught too; the test of the spoiled payloads has the cases «a moment that is no ISO text» and «a moment that is no text at all» (`tests/test_tracker_login_report_rules.py`).
- **F2 — a film of an archived anime keeps the made-up first day after migration 0020.** The migration makes the Shikimori snapshot of every anime due, but a polling pass takes only «Хочу», «В процессе» and «Жду»: a film of an anime in «Просмотрено» or «Брошено» keeps `aired_timing` null, and the JSON export gives `"aired_on": "2027-03-01"` without `approximate`. The card shows the year only and the Feed leaves the archive out; the owner's base has no anime in the archive. Decision: **defer `KI-95`**, fix only if met.
- **F3 — the facade's `record_login_report` said «its text made here»** (`app/tracker/core.py`), the text is made at the send since ticket 03. Decision: **fixed now**.
- **F4 — `CONTEXT.md` «Восстановление» named the guard `bot_running`**, replaced by `bot_state` and `--bot-stopped` in ticket 04 (`CLAUDE.md`: code and docs use the words of `CONTEXT.md`). Decision: **fixed now** — the «In code» line names `bot_state`, `BotState` and `--bot-stopped` (`STOPPED_WORD`).
- **F5 — the «Fix in» column of `KNOWN_ISSUES.md` said `9.2` for KI-79, 80 and 92 and `9.2a.05` for KI-85**, `9.2a` for KI-78 and 82. Decision: **fixed now** — `9.2a` for all six.
- **F6 — one line of the docstring of `app/tracker/russian.py` was left unwrapped** (about 190 characters in a paragraph wrapped at 120). Decision: **fixed now**.

No finding needs a fix round: the stage closes once the owner accepts.

## Wishes for later stages

- Stage 8 (or the next change of `docker-compose.yml`, whichever comes first): its comment «the stop takes at most about 31 s: presses 10, jobs 16, sends 5» becomes «at most about 36 s: presses 10, jobs 16, the sends until 35 s» (spec 2: the file is not touched before, a change to it stops the NAS update).
- 9.2b: the open entries of «Входящие» (KI-86, 87, 88, 89, 94) are its own; KI-93 waits for the next IGDB number.
- The first hourly line after an update on the NAS is the new log check of `docs/nas-move.md` section 8: a NAS session reads it as `polling since …` with `failed` 0.
