# Updating the release tracker on the NAS

> Written by the home NAS project (`E:\NAS\.scratch\11-release-tracker\tracker-update-instructions.md`), copied here as it is by stage 7.4 on 2026-11-28. That project owns the text: when its update command changes, the owner brings the new file and a session replaces this one. How this project uses it: `docs/workflow.md`, «End of a session».

From the home NAS project, 2026-11-28, for the release tracker project's workflow. You run one command on the PC; the NAS builds, switches, checks health and goes back to the previous version by itself when the new one fails. Placeholders only: `<NAS>`, `<domain>`, `<user>`, `<alias>` (the SSH host alias is `nas`).

## When to run it

Only after both, in this order:

1. the owner accepted the version with «ОК»;
2. the commit is pushed to `master` of the app's repo.

Never for a ticket branch or an unaccepted commit (the NAS refuses a commit that is not in `master`).

## The command

PowerShell, any folder:

```powershell
python E:\NAS\tools\tracker.py update <commit>
```

- `<commit>`: 7–40 characters `0-9a-f`, newer than the running version.
- Needs plain Python 3.12 and a working `ssh nas` (Windows' OpenSSH with the Windows ssh-agent).
- **Time:** usually 1–5 minutes, the first or an uncached build up to 10. Give the call a **15-minute timeout** or run it in the background.
- While the new version starts, the web answers 502 and the bot is silent for some seconds.
- The output is Russian, UTF-8. Read the last line, `Итог: …`.

## What each exit means, and what to do

| Exit | Last line starts with | Meaning | Do |
|---|---|---|---|
| 0 | `Итог: обновлено до …` | The new version runs and is healthy | Tell the owner; ask them to check the change in Telegram or the web |
| 0 | `Итог: уже на …` | That commit already runs | Nothing |
| 1 | `Итог: не обновлено — …` | The update failed; the previous version runs (or the tracker was never touched). The owner got a 🔴 in Telegram | Read the reason and the lines above it. A fault of the code: fix it, get «ОК», push, run `update` with the new commit. GitHub, the build's downloads or disk space: try later or tell the owner. **If the output says «Новая версия успела изменить базу: копия до изменения — data/backups/…», stop: give the owner that text for a NAS session.** Do not restore anything and do not update again before it |
| 1 | `Итог: трекер не работает — …` | Neither version starts: the tracker is down | Give the owner the whole output **at once**: a session of the NAS project, «Срочная правка» |
| 2 | `Итог: остановлено — нужна сессия проекта NAS …` | `docs/nas-changes.md`, `docker-compose.yml` or `.env.example` differ between the running commit and yours; the diff is printed. Nothing was built, the old version runs | Give the owner the output for a session of the NAS project. That session follows the change and runs `update` itself. Running it again changes nothing |
| 3 | `Итог: отказ — …` | Nothing was done; the reason is in the line | See the table below |
| 4 | `Итог: связь с NAS прервалась — …` | The PC lost the connection; the NAS finishes the run by itself | Do **not** start another `update`. Run `status` until it stops saying `идёт с …`, then act on its result |

Any other ending (`Итог: программа на NAS закончилась без итога …`): run `status` and give the owner both outputs.

### Refusals (exit 3)

| The reason says | Do |
|---|---|
| `NAS не отвечает по SSH` | Check that the PC is at home and `ssh nas` works; otherwise tell the owner |
| `Программа обновления в E:\NAS отличается от принятой в main` | A session of the NAS project is changing the tool. Wait for it; tell the owner |
| `Обновление трекера уже идёт` | Wait, then `status` |
| `Коммита … нет в репозитории`, `не в master` | Push `master` first, or fix the commit |
| `старше работающей версии`, `не продолжает` | The update never goes back. To undo a change, revert it in a new `master` commit and update to that. A database migration is not undone that way: ask the owner |
| `Трекер на NAS остановлен вручную`, `ещё не запущен`, `Пока собирался образ, трекер остановили` | The owner or a NAS session stopped it on purpose. Ask the owner; never start it yourself |
| `Нет папки /volume2/docker/health/tracker` | Tell the owner: a NAS session |
| `нужен коммит` | The argument is not a commit |

## Looking

```powershell
python E:\NAS\tools\tracker.py status
```

Exit 0 only when the tracker runs healthy. Three lines: the running version, the last update and its result, the images on the NAS.

```powershell
python E:\NAS\tools\nas.py logs tracker
```

The last 100 log lines. Add `--follow` only in a terminal where Ctrl+C can be pressed. In Git Bash set `PYTHONIOENCODING=utf-8` first. The log holds outside addresses and personal titles: never copy it into a repo.

## What you never run on your own

- `tracker.py move`, `tracker.py build`, `tracker.py update --dev` and its test options;
- `nas.py stop`, `nas.py start`, and any restore of the database;
- `docker` commands on the NAS, edits of any file there or in `E:\NAS`;
- the bot on the PC with the real token: two bots with one token lose messages.

A new secret value is set by the owner with `python E:\NAS\tools\nas.py env tracker <NAME>` (hidden input); how it takes effect is in `nas-report.md`, «A secret».

## What you do when the NAS copy must follow

A new, renamed or removed `.env` name, a change to `docker-compose.yml` or to the `Dockerfile`'s runtime settings, or a one-off step: add the entry to `docs/nas-changes.md` in the same commit, as your rule says. The update then stops with exit 2, which is expected.
