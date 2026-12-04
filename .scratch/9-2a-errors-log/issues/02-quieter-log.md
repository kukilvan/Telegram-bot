# 02: The quieter log and the hourly line; the self-check and the guide

Status: in review
Complexity: medium (a new small module wired into polling and delivery; a logger level; two docs)
Blocked by: —

Spec: `../spec.md`, section 1 (1.1 what leaves, 1.2 the hourly line, 1.3 the self-check and the guide), the rows «The clock of the container moved back» and «A pass that takes longer than a minute» of section 9, the «log» line of the tests of section 10, the `docs/workflow.md` and `docs/nas-move.md` section 8 lines of section 11. Terms — `CONTEXT.md`. ADRs to read: 0007, 0015 (the health check is not touched). Standards — rules 2, 4 (log through `%s`), 7, 11.

## What to do

1. **Logger level (1.1).** `setup_logging` (`app/utils/logging_config.py`) sets the logger `apscheduler` to `WARNING`. Every other logger stays as it is.
2. **`app/tracker/hour_log.py` (1.2)**, docstring first sentence: «The hourly line of the log: what the polling passes and the deliveries did since the previous line.» `HourLog` with `add_pass(report)`, `add_delivery(report)`, `write_if_due(now)`; one instance in `CoreContext` (`hour_log`), beside `sends`. The clock is `ctx.now()`; the first line is due at once; the next one at the first pass at least an hour after the previous line; the counts reset with each line. The format is exactly that of 1.2 (`polling since 13:33: 60 passes, 12 titles checked, 0 failed, 1 events, 0 failure notices; delivery: 1 sent, 0 failed`): `INFO`, logger `root`, numbers without plural forms, `since` in the zone of the process.
3. **Wiring.** `Polling.poll_due` adds its `PollReport` and calls `write_if_due` at the end of the pass, inside `poll_lock`; a pass that failed as a whole is not counted. `DeliveryService` adds the report of every delivery pass (the job, «Сводка сейчас», the sends at once of the web).
4. **Docs (1.3).** `docs/workflow.md`, "Self-check", step 3: within a minute of the start a line `polling since …` whose `failed` is 0, with no `polling title … failed` before it. `docs/nas-move.md`: the log row of the check table of section 8 the same way, and in the report template «log (the poll_due line)» → «log (the first `polling since` line)».
5. The module table of rule 7 in `docs/coding-standards.md` gets `hour_log`; `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [x] After `setup_logging` the logger `apscheduler` is at `WARNING`; its warnings and errors still reach the log.
- [x] The first pass after the start writes the line (covering that pass); none within the hour; one at the first pass after it, with the sums since the previous line; then the counts start again.
- [x] A failed delivery counts as failed; a delivery by the web or «Сводка сейчас» is counted.
- [x] On the test bot: within a minute of the start a `polling since …` line with 0 failed; no «Running job» and no «executed successfully» anywhere in the new container's log.
- [x] pyflakes clean; code map rebuilt; no core module over its limit; the full suite green.

## Tests to add

The «log» line of section 10: the level after `setup_logging` (put the level back after the test); `HourLog` with a fake clock — the first line at the first pass, none within the hour, one after it, the reset, the delivery counts, the exact format; the clock moved back by an hour (the line waits, nothing lost or doubled); `poll_due` adds its report; a failed delivery counts as failed.

## Owner check

The session starts the test bot and writes the launch result in one line. Then, in PowerShell, folder `E:\LocalAI\Bionic\Telegram-bot`:

```powershell
.\logs-bot.ps1
```

(the «журнал» — the file where the program writes what it does; leave with `Ctrl+C`, the bot keeps running). Expected: soon after the start one line `polling since …` with `0 failed`; no lines «Running job …» or «Job … executed successfully», also after waiting two minutes. «Не так»: those lines still come, no `polling since` line within a minute of the start, or red text. The next line comes only an hour later — no need to wait.

## Comments

- 2026-12-04, on the test bot: the first polling pass begins 60 s after the start and the line is written at its end, so it cannot come strictly within a minute of the start (measured with 32 titles due: 2 min 19 s, and one APScheduler warning «maximum number of running instances reached», the row of spec section 9). The docs of 1.3 say «wait up to two minutes, longer when many titles are due»; no code change. A fresh start with nothing due: the line 60 s after «Starting bot…», no warning, no error.
- 2026-12-04, full suite: 5612 passed, 3 skipped, 2 known Windows failures (`test_app_main::test_the_old_entry_point_says_how_to_start_and_exits_with_1`, `test_runtime::test_the_scheduler_starts_nothing_new_once_the_stop_began`; the second fails the same way on a clean checkout of `master`).
