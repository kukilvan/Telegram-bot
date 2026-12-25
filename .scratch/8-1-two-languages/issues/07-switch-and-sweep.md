# 07: The switch in Settings and the sweep in English

Status: in review
Complexity: medium
Blocked by: 02, 03, 04, 05, 06

Spec: `../spec.md`, sections 2.1, 2.4, 5, 7, 8.1 («The sweep», «The language»), 8.3, 12. ADR 0027. Words: `docs/english-texts.md`.

After this ticket the owner chooses the language in Settings, the bot follows at once, and no text of the app is left in one language. Until now the choice did not exist, so the NAS showed nothing half done.

## What to do

1. Section «Приложение и вход», first field: «Язык · Language» (in English «Language · Язык»), «Русский» and «English» each in its own language always, with the hint of 2.4. A group of its own (`language`), saved by its change. To HTMX — `HX-Redirect` to `/settings?open=app`, the page in the new language with the notice «Сохранено» / «Saved»; without HTMX — the redirect of today. A value not in the list — the error of 2.4.
2. The save writes the row `language` and, after its commit, sets the language of the process.
3. After a change, in the background (spec 5): `set_my_commands`, then one silent message with the new keyboard to the owner's chat, whatever the hour. Telegram silent — a line in the log, nothing queued. The same language again, or a change by `.env` or a restore, sends nothing.
4. The sweep (spec 8.1): with titles that have English names every page, every answer to a press, every button and message of the bot, every sample of «Тестовое событие» and every error in English holds no Russian letter.
5. The list «not yet done» of the static test is empty and goes with its code.
6. Docs: `PROJECT_CONTEXT.md` (8.1 done but for the review), `CONTEXT.md` and `docs/english-texts.md` if the sweep changed a word, `docs/code-map.md`, `docs/tests-map.md`.

## Done when

- [ ] The choice works with and without HTMX, survives a restart and a restored base, and beats `.env`.
- [ ] The bot's message and keyboard come after a change, once; a press on the old keyboard works.
- [ ] A spoiled row: `.env`, else Russian, one line in the log.
- [ ] The sweep passes; the list of the undone is gone.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

The field, the save, the redirect and the error; the message and `set_my_commands` (once, not on the same value, not on a failure of Telegram); the sweep.

## Owner check

The test bot, `http://localhost:8080`.

1. «Settings» → «App and sign-in», «Language · Язык»: choose «Русский». The page comes back in Russian with «Сохранено», the section open.
2. In Telegram a silent message «Теперь я пишу по-русски…», the menu under the chat is Russian.
3. Look through «Лента», «Список», a card, «Входящие», the Settings: everything as before stage 8.1.
4. Choose «English»: the page, the silent message and the menu are English; look through the same pages.
5. Choose «Русский» again.

«Не так» looks like: the page stays in the old language; no message or two; a button of the old menu taken for a title name; a word in the other language.

After «ОК» and the update on the NAS: the field is in Settings, the language stays Russian, the real bot sends nothing.

## For the session

Before the owner's check remove the `APP_LANGUAGE` line of the PC's `.env` and restart, so the test bot's own language is Russian by default. Look at every page in English on the phone width and on the PC (spec 8.2). The next step after this ticket is «Ревью 8.1».
