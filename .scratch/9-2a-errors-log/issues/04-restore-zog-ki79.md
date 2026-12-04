# 04: The restore past a silent name service; ZoG unreadable while finding; KI-79 closed — KI-92, KI-80, KI-79

Status: in review
Complexity: simple (three small separate changes, each fully set out by the spec)
Blocked by: 02

Spec: `../spec.md`, sections 4 (KI-79), 5 (KI-80), 6 (KI-92), the ZoG, `--bot-stopped` and «copy made before 2026-11-21» rows of section 9, the «KI-79», «KI-80» and «KI-92» lines of the tests of section 10, the `docs/backups.md`, `docs/nas-move.md` section 7 and `KNOWN_ISSUES.md` lines of section 11. Terms — `CONTEXT.md`. ADRs to read: 0012 (copies), 0016 (ZoG), 0017 (no `docs/nas-changes.md` entry: nothing on the NAS must change). Standards — rules 2, 4, 7, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **KI-92 (6), `app/utils/restore.py`.** `bot_running() -> bool` becomes `bot_state() -> BotState` (`RUNNING`, `STOPPED`, `UNKNOWN`). The asking restore and `apply` take `--bot-stopped`, anywhere among the arguments (`main` takes it out before reading the rest); it counts only for `UNKNOWN`, `RUNNING` refuses whatever the words; the asking restore asks the guard twice, the word holds for both. Texts `BOT_UNKNOWN`, `UNKNOWN_TAKEN` and the new `USAGE` line exactly as in section 6. Module docstring follows.
2. **`restore-bot.ps1`** always passes `--bot-stopped` to `apply` (it runs it only after `docker compose ps -q tracker` came back empty).
3. **KI-80 (5).** `russian.FanLook` gets `UNREADABLE = "unreadable"` (state `{"page": null, "by": "unreadable"}`, nothing else accepted with it). `GameZog._look`, finding a page and meeting an `UnreadablePage`: a game with no page (`{}`, `none`, `unreadable`) stores it as any look (next check in a week, the log line once a day); a game whose page answered «Ошибка» keeps its state as now; `rejected` is never asked. `GameZog.card_fan`: `HINT_UNREADABLE` in «Хочу» and «В процессе», nothing in other statuses, no «ZoG — проверено …». The first read of a page after it is a reference point (no news); a pasted link replaces it.
4. **KI-79 (4).** No code change. Find or add the test that pins an old game (no `russian` key, no Steam page): the card says «Ещё не проверяли — строка появится через минуту-другую», nothing is stored, the first pass after its own poll stores the look.
5. **Docs.** `docs/backups.md`, «Without PowerShell (the NAS)»: the new text, the check (`docker compose ps`) and the word. `docs/nas-move.md` section 7: the sentence about KI-92 says what to do now. `tools\code_map.py`; `docs/tests-map.md`; `KNOWN_ISSUES.md`: KI-80, KI-92 → `fixed (test: …)`; KI-79 → `won't fix (test: …)`, the entry says what ended it and the one way back (a restore of a copy made before 2026-11-21) (entries and index).

## Done when

- [ ] `bot_state`: a resolved name — `RUNNING`; `EAI_NONAME`/`EAI_NODATA` — `STOPPED`; `EAI_AGAIN`, another `gaierror`, another `OSError` — `UNKNOWN`.
- [ ] The table of section 6 holds for the asking restore and for `apply`; `UNKNOWN` without the word changes nothing and exits 1; with it, `UNKNOWN_TAKEN` comes first.
- [ ] An unreadable page while finding stores the new state with the next check in a week; the card hint in «Хочу» and «В процессе», none in «Пройдено»; a renamed page with an unreadable search keeps its state; the next readable page sends nothing.
- [ ] KI-79's behaviour is pinned by a named test.
- [ ] pyflakes clean; code map rebuilt; no core module over its limit; the full suite green.

## Tests to add

The «KI-79», «KI-80» and «KI-92» lines of section 10, `restore-bot.ps1` passing the word to `apply` in `tests/test_docker_files.py` included.

## Owner check

The session starts the test bot and writes the launch result in one line. This restores the **test bot's** base, not the real one. In the browser, `http://localhost:8080`, «Настройки»: press «Сделать копию сейчас» and note the time in the notice. Then in PowerShell, folder `E:\LocalAI\Bionic\Telegram-bot`:

```powershell
.\restore-bot.ps1
```

Choose the copy with that time and answer «да»: the script stops the bot, restores and starts it, and ends with «Готово: бот работает на копии …». «Не так»: «Восстановление не прошло», a text about «--bot-stopped» or about a running bot, the bot does not come back. The unreadable ZoG page and the silent name service cannot be made by hand: the tests hold them; open any game card with the «Русский» line — it reads as before.
