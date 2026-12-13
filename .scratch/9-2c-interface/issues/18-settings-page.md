# 18: Настройки in the new look — the top card, five sections, every change saved at once, the test forms gone

Status: in review
Complexity: complex (the save of the core becomes partial, the page is rebuilt with out-of-band answers of HTMX, a module with its routes goes)
Blocked by: —

Spec: `../spec-8-settings.md`. Sections: 1 (the rows of 18), 2, 3, 4.1–4.3, 5, 6, 7, 8, the part «Ticket 18» of 9, 10. Of `../spec-7-archive.md`: 4.3 (the hidden box of the fold).

Mockup: `../mockups/settings-chosen.html` (the insides of «Копии и выгрузка» and «Приложение и вход» and the red lines there are ticket 19's).

Terms: `CONTEXT.md` («Настройки», «Рабочие дни», «Тихие часы», «Мои платформы», «Страна магазинов», «Тестовое событие»). ADRs: 0004, 0020. Standards: rules 1, 2, 5, 9, 10, 11, 12.

## What to do

1. **The core**: `SettingsChange` with fields that may be `None`; `save_settings` stores what was sent (3.2); `SettingsView.now` and `platforms_short`.
2. **`settings_sections.py`** (new, pure): the five sections and the lines under their names (2.2, 2.3).
3. **`settings.py`**: the page with `open`, `settings_save` by group; the old `POST /settings` goes.
4. **Templates**: `settings.html` anew, `settings_saved.html`, the drawings `bell`, `gamepad`, `tv`, `database`.
5. **`style.css`**: section 7; the old rules nobody uses go.
6. **The test forms**: the module, the template, the routes and their page tests go; the two texts of the bot in link mode (6).
7. «Копии и выгрузка», «Вход» and the address go into their sections as they are (5).
8. **Docs**: section 10, the parts of 18.

## Done when

- [ ] The page matches the reference at 375 and 1280 px in both themes, but for what is ticket 19's.
- [ ] It opens with every section folded, the chosen values under the names.
- [ ] Each of the six groups is saved by the change itself; the top card and the line of the section change without a reload, the section stays unfolded.
- [ ] A refused value stays in its field with the error under it; nothing is stored.
- [ ] A change of one group never touches another one, also from a second tab.
- [ ] Neither Settings nor the bot's link mode names «Тестовое событие» as something in the app.
- [ ] The tests of spec 9 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 18» of spec section 9.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Настройки» on the phone (the wrench). On top is a card with words like «Рабочий день: новое придёт сводкой в 15:00», under it five folded cards with coloured icons. Under each name of the first three stands what is chosen now.
2. Press «Сообщения»: it unfolds. Press the circle of any day: «Сохранено» appears on top for a moment, the line under «Сообщения» changes.
3. Press the same day again: everything is as before.
4. Set «Час сводки» to 22:00: in a second a red line says that the hour is inside the quiet hours. The line under the name still has the old hour. Set the old hour back: the red line goes, «Сохранено».
5. Unfold «Игры» and tick one more platform: it is in the line under «Игры». Take it off.
6. Open another page and come back to «Настройки»: everything is folded, the values are yours.
7. In Telegram write /start to the test bot: the greeting does not name «тестовое событие».

«Копии и выгрузка» and «Приложение и вход» have their old insides until the next ticket, and a press of a button there folds the page.

«Не так» looks like:
- a change is lost after coming back to the page;
- the section folds, or the page jumps, after a change;
- the page zooms in when you press a time on the iPhone;
- an hour is saved while the wheel still turns.
