# 03: The stop gives the sends 35 s; the login report worded at the send — KI-78, KI-82

Status: in review
Complexity: medium (the stop order across two modules; a changed payload with the old one still read)
Blocked by: 02

Spec: `../spec.md`, section 2 (KI-78), section 3 (KI-82), the rows «A stop during a send…», «A stop when a web login report starts…», «A login report waiting over a change of the zone», «A login report queued before the update» of section 9, the «KI-78» and «KI-82» lines of the tests of section 10, the `docs/workflow.md` self-check as ticket 02 wrote it, the `KNOWN_ISSUES.md` line of section 11. Terms — `CONTEXT.md`. ADRs to read: 0007 (the stop order), 0014 (the login). Standards — rules 2, 4, 7, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **KI-78 (2).** `app/main.py`: `SEND_GRACE = 5` becomes `SEND_DEADLINE = 35` (counted from the start of the stop) and `SEND_FLOOR = 5`. `Runtime._stop` (`app/runtime.py`) notes the moment it began (monotonic) and hands it to the bot part's `close`, which waits `max(SEND_FLOOR, began + SEND_DEADLINE − now)`; `DeliveryService.finish_sends(timeout)` keeps its signature. The comments of the constants carry the true numbers (the worst case about 36 s within Docker's 45 s). **`docker-compose.yml` is not touched** (any change to it stops the NAS update). The tests that pin `SEND_GRACE` (`tests/test_bot_stop_watch.py`) follow.
2. **KI-82 (3).** The payload of `web_login` and `web_login_locked` keeps `{"device", "address", "moment"}` (`moment` naive UTC, ISO), no text; `LoginReports.record` stops making it; the dedup key is the same. A new pure function in `login_events` takes the payload, the local moment and the local now and returns the text; a payload with `text` and no `moment` (queued before the update) is sent with its stored text; with neither — `ValueError` (the delivery logs it and sends the type, as `format_event` does for an event without text). `DeliveryService` calls it where it reads the pending entries with the delivery rules: the zone of Settings and the clock of the send. The sample of «Тестовое событие» does not change. Module docstrings of `login_reports` and `login_events` say it.
3. **Docs.** `tools\code_map.py`; `docs/tests-map.md`; `KNOWN_ISSUES.md`: KI-78 → `fixed (test: …)` for sends up to about 35 s, the entry says the rest is not fixable inside Docker's stop timeout; KI-82 → `fixed (test: …)` (entries and index). KI-5's pointer «the rest is KI-78» stays true.

## Done when

- [x] A send that ends 20 s into a stop is delivered and marked, with no warning; a stop that already took 33 s still gives the sends 5 s; with presses 10 s and jobs 16 s the sends' wait ends by 35 s; a stop with nothing running is as fast as before.
- [x] A report recorded at 23:50 and sent at 00:10 says «вчера в 23:50»; the zone of Settings at the send is used.
- [x] The new payload holds the facts and no text; an old payload with `text` is sent as stored.
- [x] `docker-compose.yml` byte for byte as in `master`.
- [x] pyflakes clean; code map rebuilt; no core module over its limit; the full suite green.

## Tests to add

The «KI-78» and «KI-82» lines of section 10: `close` with a fake clock (20 s into the stop; 33 s; the worst case); the report over midnight; the zone changed between recording and sending; the old payload; the payload's keys; a payload with neither facts nor text.

## Owner check

The session starts the test bot and writes the launch result in one line. In the browser on the PC, `http://localhost:8080`: press «Выйти», then sign in again with the web password. The test bot in Telegram sends a login report whose time is «сегодня в …» with the time of your clock. In «Настройки» send «Тестовое событие»: it comes once. «Не так»: no report, two of them, a wrong day or time, red text in `.\logs-bot.ps1`. The stop (the session stops and starts the bot itself) and the day word after midnight cannot be seen by hand: the tests hold them.

## Comments

- 2026-12-04, full suite on the PC: 5635 passed, 3 skipped, 2 known Windows failures (`test_app_main::test_the_old_entry_point_says_how_to_start_and_exits_with_1`, `test_runtime::test_the_scheduler_starts_nothing_new_once_the_stop_began`).
- 2026-12-04, on the test bot: start «Готово», `/health` ok, the `polling since` line with 0 failed, no warning or error; a stop with nothing running took 1.6 s and ended with «остановлено», no red text. The sign-in with the web password (and so the live login report) and «Тестовое событие» are left to the owner's check.
