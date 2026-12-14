# 19: «Копии и выгрузка» and «Приложение и вход» — short texts, red lines, presses that stay in the section

Status: in review
Complexity: medium (texts in pure modules and two presses answered in place, by a clear spec)
Blocked by: 18

Spec: `../spec-8-settings.md`. Sections: 1 (the rows of 19), 2.3, 4.4, 4.5, 7, 8, the part «Ticket 19» of 9, 10.

Mockup: `../mockups/settings-chosen.html`: «Сериалы и копии», «Приложение и вход», «Что-то сломалось».

Terms: `CONTEXT.md` («Копия базы», «Копия в Google Drive», «Выгрузка», «Вход», «Адрес приложения»). ADRs: 0004, 0012, 0014. Standards: rules 5, 8, 10, 11, 12.

## What to do

1. **`backup_rows.py`, `drive_rows.py`**: the texts of 4.4; `BackupBlock.short` and `.trouble`.
2. **`settings_copies.html`** (new) and the two presses, «Сделать копию сейчас» and «Отключить Google Drive», answered in the section; the return from Google to `/settings?open=copies`.
3. **`address_line.py`, `settings_sign_in.py`**: the texts of 4.5, the red line of a malformed address.
4. **`settings_sections.py`**: the lines of both sections.
5. **`style.css`**: the buttons of both sections; the old rules go.
6. **Docs**: section 10, the parts of 19.

## Done when

- [x] Both sections match the reference at 375 and 1280 px in both themes.
- [x] «Сделать копию сейчас» leaves the section unfolded, and its line and the number of copies are fresh.
- [x] Each trouble of 4.4 and 4.5 is seen in red on the folded section.
- [x] Everything works without HTMX.
- [x] The tests of spec 9 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 19» of spec section 9.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Настройки» on the phone. Under «Копии и выгрузка» stands when the last copy was made, under «Приложение и вход» on how many devices the sign-in is open.
2. Unfold «Копии и выгрузка» and press «Сделать копию сейчас»: a line on top says «Копия сделана…», the section stays unfolded, the number of copies grows by one (while there are fewer than ten made by hand).
3. Press «Список (CSV)»: a file is downloaded.
4. Unfold «Приложение и вход»: the last login, two buttons, the address of the app.
5. Press «Выйти»: the login page. Sign in again.

«Не так» looks like:
- the page folds or jumps after «Сделать копию сейчас»;
- a red line under a name while everything works;
- no «Выйти» in «Приложение и вход».
