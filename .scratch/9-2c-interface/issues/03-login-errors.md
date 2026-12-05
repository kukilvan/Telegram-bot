# 03: The login, the error pages, the error details with the copy, the iPhone icon

Status: in review
Complexity: complex (a new module of errors with masking and counts, the 500 handler, a script of our own under a new ADR, the icon made by hand)
Blocked by: 02

Spec: `../spec-1-frame.md`, sections 1 (the rows `login.html`, `message.html`, `failed.html`, `title_gone.html`, `pages.py`, `app.py`, `frame.py` for `/error-check`, `faults.py`, `copy.js`, `apple-touch-icon.png`), 6, 7, 8, the «Login, errors, icon» and «Not automated» lines of 10, the ADR 0020, `CONTEXT.md` («Сведения об ошибке»), rule 12 and `code-map` lines of 11. Edge cases of 9: no JavaScript, no popovers, the clipboard refused, the 500 page failing, a masked message, no frame under `app/`, more than 200 errors, a foreign `HX-Current-URL`, two errors on one page, `/error-check` on the NAS. Mockups:
- `../mockups/frame-chosen.html` — the reference: «Не получилось», the window, the error of a press, the login, «Страница не найдена», «Тайтла нет»;
- `../mockups/frame-icon.html` — the iPhone cut.

The owner's picture: `../icon/source.jpg`. Terms — `CONTEXT.md`. ADRs to read: 0004, **0020** (the script), 0014 (the login). Standards — rules 4 (masking), 10, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **The login page** (6.1): the centred card, «Трекер релизов», the farewell in the card, the error under the field, «Войти» full width, no icon.
2. **The message pages** (6.2, 6.3).
   - `message_page(…, buttons=…)` and the buttons of the table, for the 404, 405, 403, «Тайтла нет» and 503 pages.
   - Signed out, the centred card.
   - The fragments `title_gone.html` and `message.html` with `error_line`.
3. **`faults.py`** (7.2–7.4):
   - the code;
   - `FaultBook` with its key, count, first moment and limit;
   - the text of the details with its zone, request, page, start, count, error, cause and frames, masked and capped;
   - `WebContext` gets the book and `started_at`.
4. **`failed()` and `server_error`** (7.1, 7.5, 7.6):
   - the log line with the code;
   - the page «Не получилось» with the new text, «Обновить» by the order of 7.5, «На Ленту», «Сведения для Claude», the two buttons, the popover with the `<pre>`;
   - the fragment with the error line and the two link buttons;
   - the plain `FAILED` fallback stays.
5. **`copy.js`** (7.7, ADR 0020): the behaviour of 7.7, loaded with `defer` from `base.html`; the answer lines in the page and in the window.
6. **`/error-check`** (7.8) in `frame.py`.
7. **The iPhone icon** (section 8).
   - Make `apple-touch-icon.png` 180×180 from `source.jpg` (the 424×424 square at (476, 173), no transparency) with PowerShell and `System.Drawing`.
   - Show it to the owner in the chat (the image) before the commit.
   - Nothing else of `icons/` or the manifest's icons changes.
8. **Docs.**
   - `CONTEXT.md`: «Сведения об ошибке».
   - `docs/coding-standards.md`: rule 12, with the tests of «no other script, no inline style».
   - The docstring of `faults.py`, then `tools\code_map.py`.
   - `docs/code-map.md`, «Not Python»: `copy.js`, the iPhone icon made from `source.jpg`, the login and message templates.
   - `docs/tests-map.md`.

## Done when

- [ ] The login, «Страница не найдена», «Так не открывается», «Запрос отклонён», «Тайтла нет» and «Вход не настроен» look as the reference and the table of 6.2, signed in and out.
- [ ] `/error-check` shows «Не получилось» with «Обновить», «На Ленту», «Скопировать сведения» and «Показать текст ошибки». The window shows the text of 7.4 with its code, which the log line also has. The copy puts that text on the clipboard in the browser pane (`localhost`).
- [ ] An error of a press shows the short line with the two link buttons, and the window works there too.
- [ ] No key or token in the details (a test with a key in the message and the query).
- [ ] `apple-touch-icon.png` is the owner's icon, 180×180, edge to edge, without transparency; the owner saw it.
- [ ] The tests of the «Login, errors, icon» line of spec section 10 pass; pyflakes clean; code map rebuilt; no module over its limit; the full suite green.

## Tests to add

The «Login, errors, icon» line of spec section 10, and the tests of rule 12.

## Owner check

The session starts the test bot and writes the launch result in one line. In the browser on the PC:

1. Sign out (Настройки → «Выйти») and look at the login page:
   - a card in the middle, «Трекер релизов», the field «Пароль», «Войти».
   - Type a wrong password: under the field, red, «Неверный пароль. До блокировки осталось попыток: …». Then sign in with the right one.
2. Open `http://localhost:8080/nowhere`: «Страница не найдена» and the button «На Ленту». Press it: the Лента opens.
3. Open `http://localhost:8080/error-check`:
   - «Не получилось», the buttons «Обновить» and «На Ленту», below «Сведения для Claude» with «Скопировать сведения» and «Показать текст ошибки».
   - Press «Скопировать сведения»: «Скопировано — вставьте в чат проекта трекера» appears. Paste into this chat (Ctrl+V): the text starts with «Трекер релизов — сведения об ошибке» and holds «Код: …».
   - Press «Показать текст ошибки»: a window over the whole page with the same text; «Закрыть» closes it.

After «ОК» and the update (the NAS):
- on the iPhone over the domain, open `/error-check`, press «Скопировать сведения» and paste into the Claude app;
- remove the app from the iPhone home screen and add it again from Safari («Поделиться» → «На экран „Домой“»): the new icon.

«Не так»: a page without buttons, the error text on the page before pressing «Показать», nothing on the clipboard, a password or key in the text, the old icon on the iPhone after adding the app again.
