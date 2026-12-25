# 06: The scripts, the restore and the start

Status: in review
Complexity: medium
Blocked by: 01

Spec: `../spec.md`, sections 2.3, 3, 3.1 («да», «токен бота неверного вида»), 7, 8.1, 9. ADR 0017. Words: `docs/english-texts.md`.

After this ticket the scripts, the restore, the start of the container and the report of a failed start speak the language of `APP_LANGUAGE` of `.env` (not the choice in Settings).

## What to do

1. `script-language.ps1` (UTF-8 with BOM): reads `APP_LANGUAGE` from `.env` and gives `Say 'русский' 'English'`; with no `.env` the line about it comes in both languages. `start-bot.ps1`, `stop-bot.ps1`, `logs-bot.ps1`, `restore-bot.ps1` use it. `setup-test-bot.ps1` stays as it is (it does not go into the template).
2. `start-bot.ps1` looks for the log line «токен бота неверного вида»: the line stays Russian (3.1).
3. `utils/restore.py`, `utils/backup.py`: texts in two languages; «да», `yes` and `y` are taken in both, any letter case. One restore never mixes languages: it reads `.env` only.
4. `container_start.py` (the refusals to start), `main.py` (the empty allowlist), `bot/main.py` (run through Docker), `startup_report.py` (the report of a failed start), `config.py` (the reasons of a wrong `APP_URL`).
5. Log lines stay Russian (spec 12, the last point, is for 8.3).
6. `docs/backups.md`: the language of the restore. Take these files out of the list «not yet done»; new words to `docs/english-texts.md`.

## Done when

- [ ] With `APP_LANGUAGE=en` each script, question and refusal is English; without it, and with `ru`, Russian as before.
- [ ] The scripts run in Windows PowerShell 5.1 and in Russian do not spoil letters (BOM).
- [ ] The restore takes «да», «Да», `yes`, `Y`; anything else changes nothing.
- [ ] `start-bot.ps1` still finds the line about the token's form.
- [ ] The full suite is green but for the two known failures; only the tests of the scripts that read their lines changed.

## Tests to add

The script texts by reading the files (every Russian string inside `Say`); the restore questions and `yes`/`y`/«да» in both languages; `container_start` refusals, the report of a failed start, the empty allowlist and the `APP_URL` reasons in English.

## Owner check

`APP_LANGUAGE=en` is in the PC's `.env`. PowerShell, folder `E:\LocalAI\Bionic\Telegram-bot`; the session gives the steps in Russian, one command per block.

1. Stop the bot: the lines are English.
2. Start it: English, ends with «Ready» (the Russian «Готово»).
3. Show the log: the heading of the script is English (the log itself stays Russian); leave with `Ctrl+C`.
4. Run `.\restore-bot.ps1`, read the question, answer `no`: it says in English that nothing changed, and the bot works.

«Не так» looks like: broken letters («Ð…»); a Russian line of a script; an error in red.

Russian is checked by the session on the PC (the scripts are not used on the NAS).

## For the session

Before the owner's check, walk the four steps yourself in both languages. Never let the restore go past the question in a walk-through.
