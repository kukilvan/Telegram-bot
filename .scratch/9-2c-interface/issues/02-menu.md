# 02: The menu and the frame — bottom and top bar, badge, page heading, Telegram warning, notice, Settings

Status: in review
Complexity: complex (the base template, the menu answered out of band, two routes moved and added, Settings, many pinned tests)
Blocked by: 01

Spec: `../spec-1-frame.md`, sections 1 (the rows `base.html`, `menu.html`, `macros.html` for `notice`, `telegram_note.html`, the six page templates, `settings*`, `menu.py`, `pages.py`, `app.py`, `frame.py`), 3.5, 4.1–4.5, 5, the «Menu and frame» line of 10, the `CONTEXT.md`, rule 10 and `code-map` lines of 11. Edge cases of 9: 320 px, sideways, the installed apps, the keyboard, the warning with a notice, two notices, `/notice-seen` failing, the sign-in ending, no JavaScript, the card, the count unread, more than 99, an old page asking `/status-line`. Mockups:
- `../mockups/frame-chosen.html` — the reference;
- `../mockups/frame-menu-icons.html` — variant И3, the open icon in the bottom bar.

Terms — `CONTEXT.md` («Вход», «Входящие», «Настройки»). ADRs to read: 0004, 0014 (sign-ins: «Выйти»). Standards — rules 5, 10, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **The menu data** (4.1, 4.2).
   - `Section` gets `icon` and `badge`.
   - `with_inbox_count` fills `badge` («3», «99+», nothing for 0 or `None`) and leaves the label alone.
   - Fix the tests that read «Входящие (N)» as a label.
2. **The menu markup and CSS** (4.1, 4.2).
   - One `<nav id="menu">` with words and icons and the visually hidden words and count. It still goes out of band.
   - The bottom bar below 40rem with the safe area and the padding of `main`.
   - The top bar from 40rem with «Трекер».
   - The open item: pill for words, oval for phone icons (И3), pill on the PC.
3. **What leaves the header** (4.5). The phone has no site name. «Выйти» and the status line leave `base.html`.
4. **The page heading** (4.3). Add a template block. The six pages give their word and lose their in-card `<h1>`; the other pages give none.
5. **The Telegram warning** (4.4).
   - Create `frame.py` with `GET /telegram-note`, and move `/status-line` out of `app.py` into it under the new name.
   - Replace `status_line.html` by `telegram_note.html` (only the warning).
   - Put the block at the top of `main` on every signed-in page.
   - In `app.py`'s guard, `/telegram-note` takes the place of `/status-line` in the `401` with `HX-Redirect` answer.
6. **The notice** (3.5).
   - Add the macro `notice(text)` with the attributes of 3.5, used by `base.html`, `card_body.html` and `feed_body.html`.
   - Add `GET /notice-seen` in `frame.py`.
   - The login's farewell stays in its card, unchanged until 03.
7. **Settings** (section 5).
   - Put the status text in «Сейчас»: `pages.status_line` moves to where Settings reads it; `status_line.py` keeps the text.
   - In «Вход», «Выйти» (secondary, `logout` icon, `POST /logout`) beside «Выйти на всех устройствах» (`danger-outline`).
   - The new `HINT`.
8. **Docs.**
   - `CONTEXT.md`: «Меню», «Плашка», and the entry «Вход» (where «Выйти» is).
   - `docs/coding-standards.md`, rule 10 (the routes of `create_web_app`, its check).
   - The docstring of `frame.py`, then `tools\code_map.py`.
   - `docs/code-map.md`, «Not Python»: `base.html`, `menu.html`, `telegram_note.html`, the notice macro.
   - `docs/tests-map.md`.

## Done when

- [ ] On the phone width the menu is the bottom bar of the reference, above the iPhone home bar; on the PC the top bar; the open item as drawn; the badge with «99+» and none at 0.
- [ ] The six pages have the big heading on the phone and none on the PC; the card and the message pages have none.
- [ ] No «Выйти» and no status line in the header; both are in Settings and work.
- [ ] The Telegram warning appears and goes within a minute when the bot loses or gets its connection.
- [ ] A notice floats at the top and goes after 5 s, at a click anywhere or at a scroll, without moving the page.
- [ ] The tests of the «Menu and frame» line of spec section 10 pass; pyflakes clean; code map rebuilt; no module over its limit; the full suite green.

## Tests to add

The «Menu and frame» line of spec section 10.

## Owner check

The session starts the test bot and writes the launch result in one line.

**In the browser on the PC**, `http://localhost:8080`, signed in:
1. At the top: «Трекер», «Лента», «Список», and at the right «Поиск», «Входящие», «Архив», «Настройки» with icons. The open page has a pale blue «таблетка». There is no «Выйти» and no line «В списке … тайтлов».
2. Open «Настройки»:
   - in «Сейчас», the grey line «В списке N тайтлов · последняя проверка источников …»;
   - in «Вход», the buttons «Выйти» and «Выйти на всех устройствах».
   - Press «Сохранить»: the strip «Сохранено» floats at the top and goes by itself in 5 seconds. Press «Сохранить» again and click anywhere at once: the strip goes at the click.
3. Press «Выйти»: the login page opens. Sign in again.
4. Press F12 and pick a phone (or narrow the window):
   - the menu moves to the bottom: «Лента» and «Список» as words, four icons;
   - the open word is a pale «таблетка», the open icon a pale oval;
   - the page has its big heading.

**In Telegram**, the test bot: send the bot any text (it lands in «Входящие» when it finds nothing; the session says which text to send). The red number on the envelope grows by one; «Убрать» the item in «Входящие» and the number drops.

«Не так»: two menus, a menu over the last row of a page, «Выйти» still at the top, a strip that does not go, a page that jumps when the strip goes.
