# Spec 9.2a: known issues, a quieter log, the early tickets

Status: in review

Built from `.scratch/9-2-real-use/description.md` (accepted 2026-12-04), part 9.2a. Terms come from `CONTEXT.md`. ADRs it leans on: 0005 (SQLite, migrations: one small migration, section 7), 0007 (one process: the stop order of section 2), 0015 (the health check, untouched), 0016 (ZoG: section 5 makes its «every card says unreadable» true for a game whose page is not known yet), 0017 (checks on the test bot; the NAS runs only `master`: section 2 keeps `docker-compose.yml` byte for byte). No ADR is contradicted; no new ADR.

What was read for it (2026-12-04, read-only): the NAS (`tracker.py status`: `5f71ef8`, healthy; the last 100 lines of its log), the test bot's `data/` — a copy of the real `data` made at the move on 2026-11-28 — its base and its `data/logs/bot.log` (the real bot's log of 2026-11-20…28 on the PC). Nothing of them goes into the repo but the counts below.

## 1. The log (owner's «да»)

### 1.1 What leaves

`setup_logging` (`app/utils/logging_config.py`) sets the logger `apscheduler` to `WARNING`. Gone: «Running job …» and «Job … executed successfully» (every 30 s for «планировщик жив», every minute for `poll_due`, `deliver_pending`, `expire_inbox`: 13 lines a minute), and at every start «Adding job tentatively …», «Added job …», «Scheduler started». What stays of APScheduler: its warnings and errors — «Run time of job … was missed», «maximum number of running instances reached», «Job … raised an exception» with the traceback.

Everything else stays as it is: the app's own lines, `httpx` (one line a request, about 80 a day, keys masked), `aiogram`, `uvicorn`. Checked on the real log of 2026-11-20…28: besides the scheduler, the only line that came every minute was «Russian check: N games, 0 failed» of KI-79, which ended by itself (section 4); no other app line repeats each minute.

### 1.2 The hourly line

A new line sums up the polling passes and the deliveries. It is written by a polling pass at its end (inside `poll_lock`): by the **first pass after the start** (covering that pass alone — the self-check of section 1.3 reads it), then by the first pass at least an hour after the previous line. It counts everything since the previous line (since the start for the first one):

```text
polling since 13:33: 60 passes, 12 titles checked, 0 failed, 1 events, 0 failure notices; delivery: 1 sent, 0 failed
```

| Piece | What it counts |
|---|---|
| `since 13:33` | the moment the count began (the start or the previous line), hours and minutes in the zone of the process, as the timestamps of the log |
| `passes` | the polling passes that ended |
| `titles checked`, `failed`, `events`, `failure notices` | the sums of `PollReport.polled`, `failed`, `events`, `notices` |
| `delivery: … sent, … failed` | the sums of `DeliveryReport.delivered` and `failed` of every delivery pass (the job, «Сводка сейчас», the sends at once of the web) |

Level `INFO`, logger `root` like the other lines of the core. Numbers are written as numbers, no plural forms. A pass that failed as a whole (an exception out of `poll_due`) is not counted. The tail since the last line is not written at a stop.

Where: a new module `app/tracker/hour_log.py` — «The hourly line of the log: what the polling passes and the deliveries did since the previous line.» — with `HourLog` (`add_pass(report)`, `add_delivery(report)`, `write_if_due(now)`); one `HourLog` lives in `CoreContext` (`hour_log`), beside `sends`. `Polling.poll_due` adds its report and calls `write_if_due`; `DeliveryService` adds the report of each pass. The clock is `ctx.now()`; the first line is due at once.

### 1.3 The self-check and the guide

The self-check of `docs/workflow.md` (step 3) reads: within a minute of the start a line `polling since …` whose `failed` is 0, with no `polling title … failed` before it. `docs/nas-move.md` changes the same way: its check table (section 8, the log row) and the report template («log (the poll_due line)» → «log (the first `polling since` line)»). The NAS session that updates the app reads `tracker.py status` and the log as before.

## 2. KI-78: a send in progress at a stop

The stop (`Runtime._stop`) gives the started bot presses 10 s (with the web's 5 s at the same time), then the running scheduler jobs 15 s plus 1 s, then the running sends 5 s (`SEND_GRACE`), and closes the session to Telegram. Docker waits 45 s (`stop_grace_period: 45s` in `docker-compose.yml` and in the NAS project's `compose.yaml`, read in the move report) before it kills the process. A send of the delivery job already lives through the jobs' wait (it is shielded, `DeliveryService._send`), so it gets about 21 s; a send of the web (a login report, «Тестовое событие») gets only the last 5 s. aiogram waits for Telegram up to 60 s.

**Change:** the running sends get time **until 35 s after the stop began**, at least 5 s: `SEND_GRACE = 5` becomes `SEND_DEADLINE = 35` (from the start of the stop) and `SEND_FLOOR = 5` in `app/main.py`. `Runtime._stop` notes the moment it began (monotonic) and hands it to the bot part's `close`, which waits `max(SEND_FLOOR, began + SEND_DEADLINE − now)` (`DeliveryService.finish_sends(timeout)` keeps its signature). A stop with nothing running is as fast as now. The worst case stays inside Docker's 45 s: presses 10 + jobs 16 leaves 9 s of the 35 for the sends, and 10 s of margin remain for closing the session and the web.

`docker-compose.yml` is not touched: any change to it stops the NAS update (exit 2 of `tracker.py update`, `docs/nas-update.md`). Its comment («the stop takes at most about 31 s: presses 10, jobs 16, sends 5») becomes «at most about 36 s» at the next change of that file, stage 8 at the latest; until then the constants in `app/main.py` carry the true numbers in their comments.

What remains: a send Telegram holds more than about 35 s can still come twice. KI-78 becomes `fixed (test: …)` for up to 35 s; the entry says that the rest is not fixable inside Docker's stop timeout (a longer one would need a change of both compose files for a case seen never).

## 3. KI-82: a login report sent after midnight

The payload of `web_login` and `web_login_locked` keeps the facts instead of the text: `{"device": "Android, Chrome", "address": "203.0.113.5" | null, "moment": "2026-12-04T21:50:00"}` (`moment` naive UTC in ISO form, as the base keeps moments). `LoginReports.record` stops making the text; the dedup key is the same.

The text is made when the report is read for a send: `DeliveryService` (where it reads the pending entries with the delivery rules) makes it with `login_events.text_of(type, device, moment_in_words(local(moment), local(now)), address)` — the zone of Settings at the send, the clock of the send. So a report of 23:50 sent at 00:10 says «вчера в 23:50». A report queued before the update (a payload with `text` and no `moment`) is sent with its stored text, as now. The sample of «Тестовое событие» does not change.

The new function in `login_events` (pure) takes the payload, the local moment and the local now and returns the text; a payload with neither the facts nor a `text` is a `ValueError` (the entry is no report: the delivery logs it and sends the type, as `format_event` does today for an event without text).

## 4. KI-79: closed, it ended by itself

The cause was the own snapshot of a game from before stage 9.1b, without IGDB's languages (`russian.NOT_ASKED`): such a game stayed due every minute until its own poll. In the copy of 2026-11-28 every game's own snapshot has the key `russian` and every game for Russian has a stored official look; the real log has the line «Russian check: 2 games, 0 failed» a minute until 2026-11-28 12:49 and never after; the NAS log of 2026-12-04 shows no such line. Games added after 9.1b get IGDB's languages at adding, so the case cannot come back, except by a restore of a copy made before 2026-11-21 (then for at most a week, as before).

No code change. KI-79 becomes `won't fix (test: …)`: the test pins the behaviour of an old game (no `russian` key, no Steam page — the card says «Ещё не проверяли — строка появится через минуту-другую», nothing is stored, and the first pass after its own poll stores the look); the ticket names the test it adds or finds. The entry says what ended it and the one way back (the restore of an old copy).

## 5. KI-80: ZoG unreadable while a page is being found

`russian.FanLook` gets a fifth value of `by`: **`UNREADABLE = "unreadable"`** — no page known, and the last try to find one met a layout it could not read. State: `{"page": null, "by": "unreadable"}`; `FanLook.from_state` accepts it (with nothing else), as it accepts `none` and `rejected`.

`GameZog._look`, finding a page (`zog_pages.addresses`), meets an `UnreadablePage`:
- the game had no page (never checked `{}`, `none`, `unreadable`): the new state is `FanLook(None, UNREADABLE)`, stored as any look (next check in a week, `ZOG_INTERVAL`), with the log line once a day as now;
- the game had a page that answered «Ошибка» (renamed on ZoG): as now (`_Keep`): the state stays, the next check in a week; the card keeps the old page's support with no hint.

A state `rejected` is never asked, as now. Pasting a link («Страница на ZoG», `zog_page`) replaces an `unreadable` state like any other.

The card (`GameZog.card_fan`): `by == UNREADABLE` shows `HINT_UNREADABLE` («Страницу на ZoG не удалось прочитать — народный перевод пока неизвестен») in «Хочу» and «В процессе» — where the form to paste a link is — and nothing in other statuses (like «не найдена»). No «ZoG — проверено …» part (no page was read). The line «Русский: …» has no fan part (`FanLook.fan` is None without a page).

News: the first read of a page after an `unreadable` state is a reference point (`fan_news`: the previous look has another page — None), so the layout coming back sends nothing. KI-80 becomes `fixed (test: …)`.

## 6. KI-92: the restore when the name service does not answer

`restore.bot_running() -> bool` becomes **`bot_state() -> BotState`** with three values: `RUNNING` (the name `tracker` resolves, as now), `STOPPED` («no such name», `EAI_NONAME`/`EAI_NODATA`, as now), `UNKNOWN` (any other answer: `EAI_AGAIN` after about 8 s, another `gaierror`, another `OSError`). Today `UNKNOWN` counts as running.

The asking restore and `apply` take a new word, **`--bot-stopped`**: the owner says the bot is stopped, after `docker compose ps` showed no running `tracker`. It counts only for `UNKNOWN`; `RUNNING` refuses whatever the words (a container whose name resolves is there).

| Guard | Without `--bot-stopped` | With `--bot-stopped` |
|---|---|---|
| `RUNNING` | `BOT_RUNNING`, exit 1 (as now) | the same |
| `STOPPED` | the restore goes on (as now) | the same |
| `UNKNOWN` | `BOT_UNKNOWN`, exit 1, nothing changed | the restore goes on, with the line `UNKNOWN_TAKEN` first |

Texts (`app/utils/restore.py`):
- `BOT_UNKNOWN` = «Не удалось узнать, остановлен ли бот: служба имён Docker не ответила (похоже, у NAS нет сети). Проверьте: docker compose ps — если tracker не в списке работающих, запустите восстановление снова, добавив в конце --bot-stopped. Ничего не изменено.»
- `UNKNOWN_TAKEN` = «Служба имён Docker не ответила; бот считается остановленным по вашему слову --bot-stopped.»
- `USAGE` adds: «--bot-stopped — бот остановлен (если служба имён не отвечает)».

The word may stand anywhere among the arguments: `… app.utils.restore --bot-stopped`, `… app.utils.restore data/restore/<file> --bot-stopped`, `… apply <path> --bot-stopped`; `main` takes it out before reading the rest. The asking restore asks the guard twice, as now (before the list and just before the change); the word holds for both. `restore-bot.ps1` always passes `--bot-stopped` to `apply`: it runs `apply` only after `docker compose ps -q tracker` came back empty, which is exactly the owner's check; the guard still refuses `RUNNING`.

Docs: `docs/backups.md` («Without PowerShell (the NAS)»: the text, the check and the word) and `docs/nas-move.md` section 7 (the sentence about KI-92 says what to do now instead of «restore once the network is back»). No `docs/nas-changes.md` entry: nothing on the NAS must change, the word is optional. KI-92 becomes `fixed (test: …)`.

## 7. KI-85: a franchise film known by the month or the year

### 7.1 What is kept

`sources/shikimori_chain.FranchiseMovie` gets **`aired: ReleaseDate`** — the day, the month or the year as Shikimori knows it, taken from `Entry.aired` (which already reads `airedOn { date year month day }`, spec 4.1 of 9.1d); `aired_on` stays (the first day of the period, as now: the order of the chain and the history rule).

**Migration 0020:** the column **`franchise_movies.aired_timing`** (text, 16 characters, null) — `month` or `year` (the values of `EpisodeTiming`) for a film known by its month or year; null — a day, or no date (`aired_on` null). `MovieRecord.aired` gives the `ReleaseDate` (`ReleaseDate.of_day` / `ReleaseDate.of_period(aired_on, timing)`; `NOT_ANNOUNCED` without `aired_on`). Data: the Shikimori snapshot of every anime title is due at the moment of the migration (as 0018), so the first pass after the start rewrites the films. Downgrade drops the column.

Writing (`AnimePoller.store_extras` and the sync of films): a film with a date writes `aired_on` and `aired_timing` together; a film with no date keeps both as stored (today `row.aired_on = film.aired_on or row.aired_on`, now for both columns).

### 7.2 How it reads

| Place | Exact day (as now) | Approximate (new) |
|---|---|---|
| message «анонсирован фильм франшизы» (`message_movie_announced`) | ««…» · премьера: 12 марта 2027» | ««…» · премьера в марте 2027», «… · премьера в 2027» (`ReleaseDate.phrase`) |
| Лента, «Позже» (`AnimePoller.feed`, `feed_rows.franchise_pieces`) | the day | the piece stands on the last day of the period (`aired.end`), `when` = `aired.label` («март 2027», «2027»), never in «Скоро»; only while `aired.end` is today or later — as an approximate premiere of a season (spec 4.5 of 9.1d) |
| card, bot and web (`movie_line`) | «Фильм (2027) — анонсирован» | the same: only the year is shown |
| JSON export, a film | `"aired_on": "2027-03-12"` | `"aired_on": null, "approximate": "2027-03"` (or `"2027"`, `ReleaseDate.text`) |

The query of the Feed reads every unreleased film with a date and filters by `aired.end` in Python (today it filters `aired_on >= today` in SQL, which drops a film of the current month whose first day is past).

### 7.3 Events

- «анонсирован фильм франшизы» as now, once per film (its key does not change); only its text reads the period.
- «вышел фильм франшизы»: the rule «a film already out that shows up in the chain with a day behind the previous look is history» reads the period's **end** for an approximate film: history when `aired.end` is before the look's day; for a day — on or before it, as now. `happened_at` is the day's start for an exact film; for an approximate one none (the moment of the check).
- A film whose day becomes known after an approximate date sends nothing new: the announcement was told once (CONTEXT, «Примерная дата»: no messages for an approximate date; the film's announcement is about the film, not its date).

In the copy of 2026-11-28 one film is announced, without a date: nothing to show at once. KI-85 becomes `fixed (test: …)`.

## 8. The early tickets of `release-tracker-v2`

The 17 files waiting for the owner's check. How each is closed — by the base and the log of real use (the copy of 2026-11-28, the log of 2026-11-20…28), by the owner's answer of 2026-12-04, or by the check list of 8.1:

| Ticket | Closed by |
|---|---|
| 01 test event | the base: 80 test events delivered (2026-10-24…11-20) |
| 03 movie events | the base: «вышел в цифре» delivered 2026-11-17; a date announced, moved, out in cinemas — not met, their tests (`tests/test_tracker_movie_events.py`) |
| 04 «Посмотрел», sequels | the base: 6 movies in «Просмотрено», moved there by «Посмотрел»; a sequel with «Следить» — not met, its tests |
| 05, 07 series seasons, parts | check list, item 1 |
| 06 series events | the owner (episode messages) and the base: 3 episodes, a season ended, a date moved; a new season — not met, its tests |
| 08, 18 checkmarks, «В процессе» | check list, item 1 |
| 09 anime seasons by the chain | the owner (the anime card) |
| 10 anime events | the owner (an announced part, the next episode's date) and the base: 5 anime episodes with their numbers; the films — check list, item 3, their messages by the tests (section 7) |
| 11 delivery rules | the owner (the summary at 15:00, quiet nights, «📋 Сводка сейчас») |
| 12 the menu | the owner |
| 15 «Не удалось проверить» | the base: 14 messages of 8 titles on 2026-10-25, none twice a day for one title and source |
| 16 deletion | the owner (nothing came about a deleted title) and the base: no event of a missing title |
| 27 date moves, rules check | the owner (a moved date kept); the summary hour inside quiet hours — check list, item 2 |
| 28, 29 nothing visible | the log of 2026-11-20…28: no app error, only Telegram's (10 «Failed to fetch updates», network) |

### 8.1 The check list (once, on the NAS: the web by the domain)

Every change is undone at once; nothing goes to Telegram.

1. **A series** (05, 07, 08, 18): open a series with at least two released seasons and no checkmark («Хочу») in «Список». The seasons are those of the series (as on TMDb); a season split into parts, if one of the owner's series has one, says «часть 1», «часть 2». Put the checkmark on the first season: the status becomes «В процессе». Take the checkmark off: the status is «Хочу» again. Wrong: no seasons, a season twice, the status does not change or does not come back. (No such series in the list — the item is closed by the tests of 05, 07, 08, 18.)
2. **Settings** (27): with the quiet hours 21:00–7:30, set the summary hour to 22:00 and press «Сохранить». A red sentence ending «— сводка не придёт. Сдвиньте час сводки или тихие часы» appears and the hour stays 15:00 after reloading the page. Wrong: «Сохранено», or 22:00 after the reload.
3. **An anime with films** (10): open an anime of the list that has films. The block «Фильмы франшизы» lists them with their years; an unreleased one says «— анонсирован». Wrong: no block for a franchise with films.

A failed item becomes a `KNOWN_ISSUES.md` entry of this part (or a fix of a ticket of this part, if it is minutes). When the list passes, every one of the 17 files gets `**Status:** accepted (9.2a)` with one line of how it was closed (the table above); a file whose item failed points to its entry.

## 9. Edge cases

| Case | Behaviour |
|---|---|
| The clock of the container moved back by an hour | the hourly line waits until an hour has passed since the previous line by the clock; no line is lost or doubled |
| A pass that takes longer than a minute | APScheduler skips the next run with a warning (stays in the log); the line counts only the passes that ended |
| A stop during a send that Telegram answers after 20 s | delivered and marked, no repeat (today: repeated after the start when it was a web send) |
| A stop when a web login report starts after the sends were counted | it meets the closed session and fails: stays pending, sent once after the start (late, not twice) |
| A login report waiting over a change of the zone in Settings | its words use the zone at the send |
| A login report queued before the update | sent with its stored text |
| ZoG's layout breaks for a game with a page renamed on ZoG («Ошибка») | the old state stays (section 5) |
| ZoG's layout comes back | the game's page is read, the reference point, no message |
| `--bot-stopped` while the bot runs | `BOT_RUNNING` (the name resolves) |
| `--bot-stopped` with the network fine and the bot stopped | `STOPPED`, no extra line |
| An approximate film whose period has ended, still announced | not in «Позже» (as a season's approximate premiere) |
| An approximate film becoming exact | the Feed and the card follow; no message |
| Shikimori drops a film's date | the stored date and precision stay |
| A restore of a copy made before 2026-11-21 | KI-79 returns for at most a week per old game (section 4) |
| A restore of a copy made before migration 0020 | the migration runs at start, as every migration |

## 10. Tests

Automated (offline, as all tests):
- **log:** after `setup_logging` the logger `apscheduler` is at `WARNING`; `HourLog`: the first line at the first pass, none within the hour, one after it, the counts reset, the delivery counts, the format of the line; `poll_due` adds its report; a failed delivery counts as failed.
- **KI-78:** `close` waits until `began + 35 s` (a fake clock and a send that ends at 20 s: delivered, no warning), at least 5 s when the stop already took 33 s; the worst case of presses 10 + jobs 16 ends the sends' wait by 35 s.
- **KI-82:** a report recorded at 23:50 and sent at 00:10 says «вчера в 23:50»; the zone of Settings at the send is used; an old payload with `text` is sent as stored; the payload holds the facts and no text.
- **KI-79:** the pinned behaviour of section 4.
- **KI-80:** an unreadable page while finding stores `{"page": null, "by": "unreadable"}` with the next check in a week; the card's hint in «Хочу» and none in «Пройдено»; a renamed page with an unreadable search keeps its state; the next readable page is the reference point; `from_state` accepts the new state and refuses it with extra keys.
- **KI-92:** `bot_state` for `EAI_NONAME`, `EAI_AGAIN`, another `OSError`, a resolved name; the table of section 6 for the asking restore and `apply`; the word anywhere among the arguments; `restore-bot.ps1` passes it to `apply` (`tests/test_docker_files.py` reads the script, as for KI-18).
- **KI-85:** a film with `airedOn { day: null }` and one with `month: null` (built on `tests/fixtures/shikimori/premiere_precision.json`, the answer of 9.1c); the migration adds the column and makes the anime snapshots due; the message «премьера в марте 2027» / «в 2027»; the Feed piece on the period's end with its label, not in «Скоро»; a film of the current month stays in «Позже»; the history rule by the period's end; the export.
- The code map (`tools/code_map.py`) for `hour_log`; `docs/tests-map.md` for the new test modules.

Live: the self-check of each ticket on the test bot (with the new log line from ticket 02 on); the owner's check per ticket; the check list of section 8.1 on the NAS.

## 11. Docs, terms, ADR, known issues

- `docs/workflow.md` (the self-check, step 3) and `docs/nas-move.md` (section 8, the template's log line; section 7, KI-92) — tickets 02 and 04.
- `docs/backups.md` — KI-92, ticket 04.
- `CONTEXT.md`, «Примерная дата»: «also the premiere of an anime season or part **or the date of a franchise film** known by the month or the year» — ticket 05.
- `KNOWN_ISSUES.md`: KI-78, 80, 82, 85, 92 → fixed; KI-79 → won't fix; index rows too. A new entry only for a failed item of the check list.
- No new ADR, no `docs/nas-changes.md` entry (no `.env`, compose or Dockerfile change).
- `docker-compose.yml`'s stop comment: left for its next change (section 2), noted as a wish for stage 8.

## 12. Proposed tickets

| # | Ticket | Sections | Complexity | Blocked by |
|---|---|---|---|---|
| 01 | The early tickets: the check list on the NAS, the 17 files closed | 8 | simple | — |
| 02 | The quieter log and the hourly line; the self-check and the guide | 1 | medium | — |
| 03 | The stop gives the sends 35 s (KI-78); the login report worded at the send (KI-82) | 2, 3 | medium | 02 |
| 04 | The restore past a silent name service (KI-92); ZoG unreadable while finding (KI-80); KI-79 closed | 4, 5, 6 | simple | 02 |
| 05 | Franchise films by the month or the year (KI-85), migration 0020 | 7 | medium | 02 |

01 has no code: the owner walks the list on the NAS as it runs now, and the session writes the 17 files. 02 goes before the code tickets because their self-check reads its new line. 03–05 touch different files and can go in any order.
