# Spec 9.2c · 1: the frame — style, menu, notices, login and error pages

Status: accepted

Group 1 of `description.md` (accepted 2026-12-05), which this file does not repeat. Terms come from `CONTEXT.md`. ADRs it leans on: 0002 (the web is the main interface), 0004 (HTMX and CSS, no frontend of its own), 0008 and 0013 (the phone at home over `http` and outside over `https`), 0014 (sign-ins), 0017 (checks on the test bot; the NAS gets only `master`). **New: ADR 0020** (one small script of our own copies the error details, section 7.7) — the owner chose a variant that needs JavaScript after it was named as such, as the description asks; ADR 0004 stands. No ADR is contradicted.

**Mockups.** The reference is `mockups/frame-chosen.html` («итог выбора»): every piece below is drawn there. Two more sheets hold what the reference shows small: `mockups/frame-menu-icons.html` (variant И3, the active icon of the bottom bar) and `mockups/frame-icon.html` (the owner's icon on the iPhone home screen). The variant sheets `frame-fonts.html`, `frame-menu.html`, `frame-controls.html` and `frame-pages.html` are kept for the record. Texts in the mockups are final unless this file says otherwise. The mockups are drawn with plain HTML; the app keeps its own markup and only takes the look.

**Two changes from the description:**
- **The font is the system one** (Ш4, the owner's choice over Golos Text, Onest and Manrope): no font files, nothing new in `/static`.
- **The owner's own icon goes only to the iPhone home screen** (section 8). The browser tab, the top bar, the login page and the installed app on Windows and Android keep what they have, or have no icon.

The frame takes **3 tickets**, not 2 (section 12), so the part is about 23 sessions.

## 1. Where the change lies

Only `app/web/` changes, plus the docs. There is no change in the core, no migration, no new package and nothing for the NAS beyond a rebuild (`docs/nas-changes.md` gets no entry).

| Place | What changes |
|---|---|
| `app/web/static/style.css` | rewritten around the tokens of section 2; the components of section 3; the menu of section 4 |
| `templates/base.html` | the head lines (4.6), the menu in both places, the page heading, the Telegram warning, the notice; no site name on the phone, no «Выйти», no status line |
| `templates/icons.html` (new) | the macro `icon(name)` with the drawings of section 2.6 |
| `templates/menu.html` | words and icons, the badge (4.1, 4.2) |
| `templates/macros.html` | `notice(text)`, `error_line(…)`, the magnifier in `search_box` |
| `templates/status_line.html` → `telegram_note.html` | only the Telegram warning (4.4) |
| `feed.html`, `title_list.html`, `archive.html`, `search.html`, `inbox.html`, `settings.html` | their `<h1>` in the card goes; the page heading comes from `base.html` (4.3) |
| `login.html`, `message.html`, `failed.html`, `title_gone.html` | sections 6 and 7 |
| `settings.html`, `settings_sign_in.py`, `settings.py` | the status text in «Сейчас», «Выйти» in «Вход» (section 5) |
| `menu.py` | `Section` gets `icon` and `badge`; `with_inbox_count` fills the badge and leaves the label alone |
| `pages.py` | the page heading, the buttons of message pages, `failed()` with the error details |
| `app.py` | `/status-line` leaves (to `frame.py`); the 404, 405, 403 and 500 pages get their buttons and details |
| `frame.py` (new) | a router: `GET /telegram-note`, `GET /notice-seen`, `GET /error-check` |
| `faults.py` (new) | the error code, the count since the start, the text of the error details (section 7) |
| `static/copy.js` (new) | the script of ADR 0020 |
| `static/icons/apple-touch-icon.png` | the owner's icon (section 8) |
| `static/manifest.webmanifest` | `background_color` and `theme_color` |

## 2. The style

### 2.1 Tokens

The CSS holds every colour once, as custom properties on `:root`, and redefines them under `@media (prefers-color-scheme: dark)`. The values are the description's, completed:

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--bg` | `#f2f3f6` | `#111318` | the page |
| `--card` | `#ffffff` | `#1b1e25` | cards, chips |
| `--text` | `#16181d` | `#eceef2` | text |
| `--muted` | `#5f6573` | `#9aa1ae` | second lines, hints, labels, menu items that are not open |
| `--line` | `#e3e5ea` | `#2a2e37` | thin lines, the card border in dark |
| `--accent` | `#3461e8` | `#7c9cff` | links, main buttons, the open menu item, focus |
| `--on-accent` | `#ffffff` | `#0f1424` | text on `--accent` (white on the light blue of dark is unreadable) |
| `--tint` | `color-mix(in srgb, var(--accent) 14%, transparent)` | the same formula | secondary buttons, the open menu item, the notice |
| `--bar` | `#ffffff` | `#171a20` | the top bar and the bottom bar |
| `--red` | `#e5484d` | `#e5484d` | the badge, the filled «delete» button |
| `--red-text` | `#cd2b31` | `#ff6369` | error text and the outlined «delete» button (`--red` is too light for small text on white) |
| `--field` | `#f2f3f6` | `#111318` | fields (П1) |
| `--recent`, `--soon`, `--later` | `#8b5cf6`, `#3461e8`, `#8a909c` | `#a78bfa`, `#7c9cff`, `#6f7684` | the colour marks of the Лента; defined now, used by the spec of the Лента |

`color-scheme: light dark` stands on `:root` and in a `<meta name="color-scheme">`, so native controls (selects, checkboxes, scrollbars, the time picker) follow the theme.

### 2.2 Type

- The system font: `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` (as today). It is Segoe UI on Windows, San Francisco on the iPhone and Roboto on Android.
- Body 16 px, line height 1.45. Second lines and hints 14 px; small captions (the counts of the Лента, the badge) 13 and 11 px.
- Weights: 400 for text, 600 for names and buttons, 700 for headings.
- The page heading is 28 px on the phone (4.3). `<h1>` in a card is 22 px, `<h2>` 18 px, `<h3>` 16 px.
- Times and numbers in rows use `font-variant-numeric: tabular-nums`.
- Fields are always at least 16 px, so the iPhone does not zoom in when one is focused.

### 2.3 Cards and the page

- `.card`: `--card` background, 16 px corners, 16 px padding. In light it has the shadow `0 1px 2px rgb(0 0 0 / .06), 0 4px 14px rgb(0 0 0 / .05)` and no border; in dark it has no shadow and a 1 px `--line` border. Cards stand 14 px apart.
- Each page keeps its one card until its own spec splits it into blocks. The frame only restyles `.card`.
- The content is at most 760 px wide (47.5rem), centred, on the PC. On the phone it has 12 px at the sides.
- **The phone layout applies below 40rem** (640 px; the breakpoint of today). A phone held sideways and the installed app on a PC are wider, so they get the PC layout.
- `viewport-fit=cover` (4.6): the header, `main` and the bottom bar add `env(safe-area-inset-left/right)` at their sides, so nothing goes under the notch of an iPhone held sideways.

### 2.4 Rows

The common row of the description, wherever the macros `poster` and `title_main` are used (List, Archive, Search, «Входящие», the follow lists of the card):
- The small poster (`.poster-small`) is 36×54 px with 6 px corners (today it is 56×84). `.poster-large` of the card stays as it is. The picture sizes of `PosterSize` do not change: the browser scales them.
- The name (`.title-name`) is in bold. The other lines of `title_main` (original name, year, details) are 14 px `--muted`.
- A row is at least 56 px high.
- The lines between rows and the inner layout of the feed rows stay as they are; the spec of each page decides them.

### 2.5 Focus, links, motion

- `:focus-visible` gets a 2 px `--accent` outline with a 2 px offset, on every link, button, field and menu item.
- Links are `--accent`, not underlined. On a device with a mouse (`@media (hover: hover)`) they are underlined when the pointer is over them; menu items, buttons and chips never are.
- With `prefers-reduced-motion: reduce` there are no transitions.

### 2.6 Icons

- The icons are SVG drawn in a 24×24 grid with a 2 px stroke of `currentColor`, round caps and joins, and `aria-hidden="true"`. They stand inline in the page through the macro `icon(name)` of `templates/icons.html`; there is no icon font and no picture file.
- The drawings are those of `mockups/frame-chosen.html`: `search` (magnifier), `inbox` (envelope), `archive` (zip file), `settings` (wrench), `check`, `alert` (triangle), `error` (circle with a cross), `refresh`, `copy`, `logout`.
- Two limits of the page's `Content-Security-Policy` (`default-src 'self'`, kept as it is): no `style="…"` attribute and no `<style>` element in the templates, and no `data:` picture in the CSS (no chevron drawn as a background, for example). So a select keeps its native arrow.

## 3. Controls

### 3.1 Buttons (К1)

All buttons are at least 44 px high, 0 18 px padding, 12 px corners, 15 px semibold. The kinds:

| Kind | Look | Class |
|---|---|---|
| Main | `--accent` fill, `--on-accent` text | `button` (the default) |
| Secondary | `--tint` fill, `--accent` text | `button.secondary`, `.button-link` (a link that looks like a button: «Скачать список (CSV)», «Подключить Google Drive», «Найти» of an inbox item, the store links) |
| Delete | transparent, `--red-text` text, a 1.5 px `--red-text` ring inside | `.delete summary`, `button.danger-outline` |
| Confirm delete | `--red` fill, white text | `button.danger` |
| Link | no fill, `--accent` text, 0 8 px padding | `.link-button` (not underlined now) |

- A disabled button has opacity .55 and the `progress` cursor (`hx-disabled-elt` already sets it; the second caption of `busy_button` stays).
- On the phone the buttons of a form are as wide as the screen, as today.
- The frame makes these buttons secondary: «На Ленту» next to «Обновить», «Открыть Список» on «Тайтла нет», «Выйти», «Скопировать сведения» on the page. Every other button stays main until the spec of its page.

### 3.2 Fields (П1)

- `input` of types `password`, `search`, `text`, `time`, `number`, `url`, plus `select` and `textarea`: `--field` fill, a 1.5 px transparent border, 12 px corners, at least 46 px high, 0 14 px padding (a textarea 10 14 px), 16 px `--text`. In dark the fill is the page colour, so a field is a darker well inside its card.
- In focus a field gets an `--accent` border and a 3 px ring of the accent at 22 %.
- `.invalid` (with `aria-invalid="true"`, as today) gets a `--red-text` border instead of the outline of today.
- A label is 14 px `--muted`, weight 500, 6 px above its field. A hint is 14 px `--muted`.
- Checkboxes and radio buttons are 22×22 px with `accent-color: var(--accent)`.
- The `search_box` macro (List, Archive, Search) puts the `search` icon inside the field at the left (44 px padding there), in `--muted`.

### 3.3 Filter rows (Ф1)

- The links of `filter_row` (List, Archive) become chips: at least 44 px high, 0 16 px padding, round ends, `--card` fill with a 1 px `--line` ring inside, 15 px `--text` of weight 500, 8 px apart. The chosen chip (`aria-current="true"`) has an `--accent` fill, `--on-accent` text, weight 600 and no ring.
- On the phone a row stays one line that scrolls sideways inside itself, with the chosen chip first (KI-74, as today).
- **The kind switch of Search** (radio buttons) takes the same look: the label is the chip, the radio button stays in the markup but is visually hidden (still focusable and read aloud). A label with a checked button (`:has(input:checked)`) is the chosen chip, and one with a focused button (`:has(input:focus-visible)`) gets the focus outline.
- `.chip` of «Входящие» (the names of an item without a kind) keeps the chip shape with `--accent` text.

### 3.4 Error lines and the Telegram warning

- **An error line** (`.error`, `role="alert"`) is 14 px `--red-text` with the `error` icon (18 px) before the text and 6 px between them. One macro `error_line(text, link=None)` renders it; every red line of the templates uses it (login, Settings, card, «Входящие», fragments).
- **The Telegram warning** is a block, not a line: a `--red` fill at 13 %, 14 px corners, 12 14 px padding, the `alert` icon in `--red-text` and the text in `--text`. Its text is unchanged (`TELEGRAM_DOWN`). Where it stands: 4.4.

### 3.5 The notice («плашка»)

What the app says after a press (`pages.notify`: «Сохранено», «Добавлено в список. …», «Удалено: «…»», the failure sentences of a press): its texts do not change; its look and life do (Н1 with the owner's wishes).

- **Look.** A strip that floats over the page with the `check` icon in `--accent` before the text. Its fill is `color-mix(in srgb, var(--accent) 14%, var(--card))`, so it is opaque. It has 14 px corners, 12 14 px padding and the shadow `0 6px 24px rgb(0 0 0 / .18)`.
- **Place.** `position: fixed`. On the phone it stands 8 px below the top edge (plus `env(safe-area-inset-top)`), 12 px from the sides. On the PC it stands 8 px under the top bar, centred, `min(720px, 100% - 32px)` wide. It floats so that its going does not move the page.
- **Life.** It goes after 5 seconds, at a touch or click anywhere (itself included), or at the first scroll, whichever comes first. HTMX does it, not a script of ours. The strip carries:
  - `hx-get="/notice-seen"`;
  - `hx-trigger="load delay:5s, click from:document once, scroll from:window once"`;
  - `hx-swap="delete"` and `hx-sync="this:drop"`.

  `GET /notice-seen` (in `frame.py`) answers `200` with an empty body. `204` would not do: HTMX does not swap on it.
- **Where.** One macro `notice(text)` renders it, used by `base.html` (the notice for the next page), `card_body.html` (`card_notice`) and `feed_body.html` (`feed_notice`).
- The farewell of the login page («Вы вышли на всех устройствах. Войдите снова.») is not a floating strip. It stands in the login card (6.1): the page is not signed in, so `/notice-seen` would send it back to the login.

## 4. The menu

### 4.1 One menu, two places

`menu.html` stays one `<nav class="menu" id="menu" aria-label="Разделы">`; CSS places it. It still answers out of band (`hx-swap-oob`) as today, so the badge follows the presses of «Входящие».

Its items, in this order:

| Item | Address | Phone | PC |
|---|---|---|---|
| Лента | `/` | the word | the word |
| Список | `/list` | the word | the word |
| Поиск | `/search` | icon `search` | icon and word |
| Входящие | `/inbox` | icon `inbox` and the badge | icon, word and the badge |
| Архив | `/archive` | icon `archive` | icon and word |
| Настройки | `/settings` | icon `settings` | icon and word |

- `Section` gets `icon` (empty for the two words) and `badge` (section 4.2). The label stays the word. On the phone the word of an icon item is hidden visually, not from screen readers (a `visually-hidden` class), so the item is still named.
- **The open item** (`aria-current="page"`, as today: the card marks «Список») has `--accent` colour on a `--tint` fill. The fill is shaped as a pill around a word, an oval around a phone icon, a pill around a PC item.

**Phone (below 40rem): the bottom bar.**
- Fixed at the bottom, 64 px high plus `env(safe-area-inset-bottom)` below it (the home bar of an iPhone). `--bar` fill with a 1 px `--line` line on top.
- The two words stand at the left, as wide as their text with 14 px padding (decision 8); the four icons share the rest of the bar equally, each at least 44 px wide (about 52 px at 375 px), «Настройки» at the right edge; at 320 px the words give up their padding, not the icons.
- A word is 15 px semibold `--muted`. Open, it gets the pill: 48 px high, 12 px corners, 8 px from the bar's edges, 3 px apart.
- An icon is 24 px `--muted`. Open, it is `--accent` inside an oval 48×32 px with 16 px corners (И3).
- `main` gets bottom padding: the bar plus the safe area plus 16 px, so the last row is never under the bar.

**PC (40rem and wider): the top bar.**
- 64 px high, `--bar` fill, a 1 px `--line` line under it, 0 24 px padding. It is not fixed: it scrolls with the page.
- At the left, «Трекер» in 17 px bold `--text`, a link to `/`, with no icon. Then the two words, then, pushed to the right edge, the four icons with their words.
- Each item is 44 px high, 0 14 px padding, 10 px corners, semibold `--muted`; icons are 20 px. The open item gets the pill (В1).
- No page heading on the PC (4.3).

### 4.2 The badge of «Входящие»

| Waiting items | Badge |
|---|---|
| 1–99 | the number |
| 100 or more | «99+» |
| 0, or the count could not be read (today's `None`) | none |

- **Look:** a `--red` circle, white 11 px bold text, at least 18×18 px, round, with 0 5 px padding. On the phone it has a 2 px ring of `--bar`, at the top right of the envelope; on the PC it stands after the word.
- The badge itself is `aria-hidden`. The item's name for a screen reader is «Входящие (3)», as the label reads today: a visually hidden « (3)» follows the word.
- `with_inbox_count(sections, count)` returns the sections with `badge` filled and the label untouched; Python makes «99+», not the template.

### 4.3 The page heading

- The six pages of the menu (Лента, Список, Поиск, Входящие, Архив, Настройки) get a page heading: an `<h1>` with the word of the menu, outside the card, at the top of `main`.
- It is visible on the phone: 28 px bold, 14 16 6 px padding, on the page colour. On the PC it is hidden visually but kept for screen readers (the owner chose no heading on the PC).
- Their own `<h1>` inside the card goes. Each page names its heading itself (a template block); `base.html` renders the `<h1>` only when the block is not empty.
- Pages outside the menu keep their own `<h1>` in their card and get no page heading: the card of a title (its name), «Удалить» (`delete_confirm.html`), the message pages and the login. On the phone they show the card at the top (`frame-chosen.html`, «Не получилось»).

### 4.4 The Telegram warning on every page

- Every signed-in page carries `<div id="telegram-note">` at the top of `main`, before the content (the notice floats over it). The block holds the warning of 3.4 while the bot is not connected to Telegram, and nothing otherwise.
- It renews itself every 60 seconds: `hx-get="/telegram-note" hx-trigger="every 60s" hx-swap="outerHTML"`. This is today's `/status-line`, moved to `frame.py` and renamed, and it now answers only the warning.
- Without sign-in, `/telegram-note` answers like `/status-line` today (`401` with `HX-Redirect: /login`).
- The template `status_line.html` becomes `telegram_note.html`.

### 4.5 What leaves the header

- The site name «Трекер релизов» (on the PC «Трекер» stays, 4.1; the phone has none).
- The button «Выйти» (to Settings, section 5).
- The line «В списке N тайтлов · последняя проверка источников …» (to Settings, section 5).

### 4.6 The head lines and the manifest

- `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`.
- `<meta name="color-scheme" content="light dark">`.
- `theme-color`: `#f2f3f6` for light and `#111318` for dark (the page colour, which stands behind the status bar on the phone).
- `apple-mobile-web-app-status-bar-style` stays `default`.
- The other head lines stay. `test_web_install.HEAD_LINES` follows.
- `manifest.webmanifest`: `background_color` and `theme_color` become `#f2f3f6`; its icons stay (section 8).

## 5. Settings: the status text and «Выйти»

The look of Settings is the spec of group 8; the frame only moves two things in.

- **«Сейчас».** Under `now_line` stands the status text, 14 px `--muted`: the same text and rules as today's line (`status_text`, «В списке пока нет тайтлов», «… · источники ещё не проверялись», «нет данных из базы» when the core does not answer, with the log line of today). It is read when the page is built and does not renew itself.
- **«Вход».** Two buttons side by side, wrapping on the phone:
  - «Выйти» (secondary, with the `logout` icon): a form `POST /logout`, as the header's button was;
  - «Выйти на всех устройствах» (`danger-outline`), the same form as today.
- `HINT` becomes: «Выйти» — только на этом устройстве. «Выйти на всех устройствах» — на ПК, телефоне и в браузере Telegram; затем на каждом устройстве нужно снова ввести пароль.

## 6. The login page and the message pages

### 6.1 The login page

- No header and no menu: the page is a card, centred, at most 400 px wide, 70 px from the top on the phone and the PC, with 20 px corners and 28 20 24 px padding.
- In the card, in order:
  1. the `<h1>` «Трекер релизов», 22 px, centred (it replaces «Вход»; the `<title>` stays «Вход · Трекер релизов»);
  2. the farewell after «Выйти на всех устройствах», as a tinted note with the `check` icon, in the flow;
  3. the label «Пароль» and the field;
  4. under the field, the error line (3.4): «Неверный пароль. До блокировки осталось попыток: N», the lock sentence, «Вход в приложение не настроен…» — the texts of today;
  5. «Войти», full width.
- No icon (the owner's choice, section 8).

### 6.2 The message pages

- **Signed in:** the menu, and the card at the top of `main`, with its `<h1>`, its text and its buttons in a row (wrapping, full width on the phone).
- **Signed out:** no header, the card centred like the login card, without the form.
- Python passes the buttons (address, caption, kind); the template compares nothing. `message_page(…, link=…)` becomes `message_page(…, buttons=…)`.

| Case | Code | Heading | Text | Buttons |
|---|---|---|---|---|
| no such address | 404 | Страница не найдена | Такого адреса нет. | «На Ленту» (main) |
| a press-only address opened | 405 | Так не открывается | Этот адрес работает только по кнопке на странице | «На Ленту» (main), instead of the link «Открыть Ленту» |
| a request from a foreign page | 403 | Запрос отклонён | Запрос с чужой страницы отклонён | «На Ленту» (main) |
| the title is gone (`title_gone`) | 404 | Тайтла нет | Этого тайтла больше нет в списке | «На Ленту» (main), «Открыть Список» (secondary) |
| an unexpected error | 500 | Не получилось | section 7.5 | «Обновить» (main) when there is an address to renew (7.5), «На Ленту» (secondary; main when there is no «Обновить»), and the error details |
| sign-in not configured | 503 | Вход не настроен | `NOT_CONFIGURED`, as today | none (nothing opens without a password) |

«На Ленту» leads to `/`; for someone signed out that is the login, through the guard as today.

### 6.3 The fragments (answers to HTMX)

- `title_gone.html`: the error line «Этого тайтла больше нет в списке. Открыть Список» (the link as today).
- `message.html`: the error line with its optional link.
- `failed.html`: section 7.6.

## 7. «Не получилось» and the error details

The owner's wish: when an error repeats, they copy what Claude needs to find its cause and send it to the tracker's project in the Claude app.

### 7.1 When

The details come with an **unexpected** error only:
- an exception under the net of `guarded` / `guarded_with_refresh`, which ends in `pages.failed`;
- an exception that reaches the `server_error` handler of `app.py`.

The expected sentences have no details: a source that did not answer, «Тайтла нет», 404, 405, 403, 503, the refusals of a press.

### 7.2 The code

- Every unexpected error gets a code of 4 characters drawn with `secrets.choice` from `23456789ABCDEFGHJKMNPQRSTUVWXYZ` (no 0/O, 1/I/L), e.g. `K7Q2`.
- It goes into the log line, so a session finds the same error in the log:
  - under the net: `web: unexpected error K7Q2 in POST /card/12/status` with the traceback (`logging.exception`, as today plus the code);
  - in `server_error`: the same line without the traceback, because the server writes the traceback after the answer (as today).

### 7.3 The count since the start

- A **fault book** (`faults.FaultBook`, held by `WebContext`) counts the errors by their key: the type of the exception plus the innermost frame under `app/` (`path:line`; the innermost frame of all when none is under `app/`).
- For each key it keeps the count and the moment of the first one. It holds at most 200 keys; the oldest goes first, and a key that went counts anew.
- It lives in the process's memory: a restart empties it. That is fine — «since the start» is what it says.

### 7.4 The text of the details

Plain text, Russian labels, the order and the form fixed:

```text
Трекер релизов — сведения об ошибке
Код: K7Q2
Когда: 05.12.2026 14:32:07 (Europe/Moscow) · 11:32:07 UTC
Запрос: POST /card/12/status — кнопка на странице
Страница: /card/12
Приложение запущено: 05.12.2026 08:32 (Europe/Moscow)
Такая ошибка с запуска: 3-я, первая — 05.12.2026 09:10
Ошибка: KeyError: 'season'
Причина: TimeoutError: timed out
Где:
  app/web/card.py:212, set_status
  app/tracker/core.py:340, set_status
  app/tracker/titles.py:118, _apply
```

- **Когда** — the moment in the process's zone, then in UTC. The zone is named by the `TZ` variable when it is set (in Docker `BOT_TIMEZONE` sets it); otherwise it is written as an offset (`UTC+03:00`). The core is not asked: the error may be the database.
- **Запрос** — method, path and `?query` if any, then the kind:
  - « — кнопка на странице» for a request with `HX-Request`;
  - « — открытие страницы» for another `GET`;
  - « — отправка формы» for anything else.
- **Страница** — only for an HTMX request whose `HX-Current-URL` has the request's own host: that address's path and query. Otherwise the line is absent.
- **Приложение запущено** — when `create_web_app` made the app (`WebContext.started_at`), in the process's zone.
- **Такая ошибка с запуска** — «впервые» for the first one; otherwise «N-я, первая — DD.MM.YYYY HH:MM».
- **Ошибка** — `Type: message`, with the message on one line (line breaks become spaces) and cut at 300 characters with «…».
- **Причина** — the same for `__cause__`, else for `__context__` unless `__suppress_context__`; absent when neither exists.
- **Где** — the frames whose file lies under the project's `app/` folder, as `app/…:line, function`, outermost first, at most the 10 innermost. When no frame is under `app/`, the last 3 frames are shown as `<file name>:line, function`.
- The whole text goes through `mask_secrets` (keys, tokens, `api_key=…`, `Bearer …`), then is cut at 3000 characters.
- Nothing else goes in: no cookies, no headers, no form values, no log lines, no title names beyond what the address and the exception carry.

The version of the app is not in the text. The app does not know its commit (the NAS builds a `master` tarball without `.git`). The session that reads the details asks `python E:\NAS\tools\tracker.py status`, which names the running version and its update times, and «Когда» places the error among them.

### 7.5 The page «Не получилось»

As drawn (`frame-chosen.html`, the first phone of «Не получилось»):
- **Heading:** «Не получилось».
- **Text:** «Попробуйте ещё раз. Если ошибка повторяется — скопируйте сведения о ней и отправьте в проект трекера в приложении Claude.»
- **Buttons:** «Обновить» (main, with the `refresh` icon) and «На Ленту» (secondary). The address of «Обновить», in this order:
  1. the page of the route, for `guarded_with_refresh` (as today);
  2. for an HTMX request, the page it came from (`HX-Current-URL` of the request's own host, path and query);
  3. for a plain `GET`, its own address;
  4. otherwise there is no «Обновить», and «На Ленту» becomes the main button.
- **Under a thin line,** the caption «Сведения для Claude» (14 px `--muted`), then two buttons:
  - «Скопировать сведения» (secondary, `copy` icon): the script of 7.7;
  - «Показать текст ошибки» (link button): opens the window below.
- **The text itself is not on the page** until «Показать текст ошибки» is pressed (the owner's wish).
- **The window** is an HTML popover (`<div id="fault-K7Q2" popover>` opened by `popovertarget`), with no script. It covers the whole screen, the bottom bar included, with the safe areas as padding. It holds:
  - at the top, «Текст ошибки» and the link button «Закрыть» (`popovertargetaction="hide"`); Esc closes it too, as any popover;
  - in the middle, the text of 7.4 in a scrolling `<pre id="fault-K7Q2-text">` of 13 px monospace with line wrapping;
  - at the bottom, «Скопировать сведения» as a full-width main button, and the hint «Если кнопка не сработала: выделите текст пальцем или мышью и скопируйте.»

### 7.6 The error of a press (the fragment)

As drawn (the third phone of «Не получилось»):
- **The error line:** «Не получилось.» and the link «Обновить», whose address follows 7.5 (an HTMX request has its page). Without one the line reads «Не получилось. Попробуйте ещё раз».
- **Under it,** two link buttons of 14 px: «Скопировать сведения» and «Показать текст ошибки». The same popover belongs to the fragment.
- The fragment answers `200`, as today (HTMX 2 does not show a `5xx`).

### 7.7 «Скопировать сведения» (ADR 0020)

`app/web/static/copy.js` is the one script of our own. `base.html` loads it with `defer`, on every page, because a fragment can bring the button anywhere. It works like this:

1. One `click` listener on `document` catches a press on `button[data-copy]`. So buttons that HTMX brings later work too, and the markup holds no inline handler (the CSP forbids those).
2. The text to copy is the `textContent` of the element whose id the button names (`data-copy="fault-K7Q2-text"`, the `<pre>` of the popover, which is in the page even while hidden).
3. **Copying:**
   - in a secure context (outside over `https`, or `localhost`), `navigator.clipboard.writeText`;
   - otherwise (at home over `http://<NAS>:8080`, where that API does not exist), the old way: a temporary off-screen `<textarea>` holding the text, selected and copied with `document.execCommand("copy")`, then removed.
4. **The answer** appears next to the pressed button (`<p class="copy-answer" role="status">`, hidden until then) and stays:
   - success: «✓ Скопировано — вставьте в чат проекта трекера»;
   - failure (both ways refused): «Не скопировалось — нажмите «Показать текст ошибки» и скопируйте текст оттуда».
5. Nothing else: no request, nothing stored, no other element touched, no `eval`.

Without JavaScript the button does nothing and «Показать текст ошибки» still works: the window is plain HTML.

### 7.8 `/error-check`

- `GET /error-check` (in `frame.py`) raises `RuntimeError("Проверка страницы ошибки")` under the net, so it shows the real page «Не получилось» with real details. It counts in the fault book and writes its log line like any error.
- It is signed-in only: the guard closes it like every address. It is not in the menu or on any page.
- It exists to check the page on the test bot and on the NAS (`http://localhost:8080/error-check`, `https://tracker.<domain>/error-check`).

## 8. The iPhone icon

- **`static/icons/apple-touch-icon.png`** (180×180) is made from the owner's picture `.scratch/9-2c-interface/icon/source.jpg` (1376×768; the icon in it is a rounded square of 504×504 at (436, 133) on a light ground with a shadow).
  - The iPhone rounds the corners itself, so the cut is «edge to edge»: the square of 424×424 at (476, 173), which lies inside the rounded corners and the light ring.
  - It is scaled to 180×180 with no transparency (an iPhone fills transparency with black).
  - It is made once on the PC with PowerShell and `System.Drawing` (as the PNGs of 5.4 were made once with Edge), with no new Python package. The session shows the result to the owner before the commit.
- **Everything else stays** (the owner's choice: the icon only on the phone's home screen): `icon.svg`, `favicon-32.png` (the browser tab), and the manifest's `icon-192.png`, `icon-512.png` and `icon-maskable-512.png`. The manifest's icons are what Android and the installed app on Windows show, so those keep the old blue calendar. The top bar and the login have no icon.
- An iPhone keeps the icon it took when the app was added to the home screen. To see the new one, the owner removes the app from the home screen and adds it again from Safari («Поделиться» → «На экран „Домой“»).

## 9. Edge cases

| Case | Behaviour |
|---|---|
| A phone of 320 px | The icons keep 44 px each, the words share what is left; «Список» still fits on one line |
| A phone held sideways (wider than 40rem) | The PC layout: top bar, no page heading; the safe areas pad the sides |
| The installed app on the iPhone | The bottom bar sits above the home bar (`safe-area-inset-bottom`); the status bar stays `default` |
| The installed app on a PC | It is wide, so it has the top bar |
| The on-screen keyboard is open | The fixed bottom bar may hide under it; nothing is done about it |
| The Telegram warning and a notice at once | The warning stands in the flow at the top, the notice floats over it for up to 5 s |
| A notice for the next page and a press's notice within 5 s | The press itself is a click: the first goes, the second floats alone |
| `/notice-seen` fails (no network) | No swap: the strip stays until the next page; nothing else breaks |
| The sign-in ended while a notice is shown | `/notice-seen` answers `401` with `HX-Redirect: /login`, the page goes to the login (as any press would) |
| No JavaScript, or HTMX did not load | The notice stays where it is; «Скопировать сведения» does nothing; «Показать текст ошибки» works |
| A browser without popovers | The window's content shows in the page under the buttons (the attribute is ignored); the text is still there |
| The clipboard refused in both ways | The failure answer of 7.7 |
| The page of the 500 fails to build | The plain text `FAILED` with code 500, as today, without details |
| An exception message holding a key or a token | Masked by `mask_secrets` |
| An exception with no frame under `app/` | «Где» shows the last 3 frames |
| More than 200 different errors since the start | The oldest key goes; it counts anew if it comes back |
| `HX-Current-URL` of another host | Ignored: no «Страница», no «Обновить» from it |
| Two errors on one page | Each has its own code, so its own popover and `<pre>` ids |
| The card of a title | The menu marks «Список» (as today); no page heading; its name is the `<h1>` in the card |
| The inbox count cannot be read | No badge, the page opens (as today) |
| More than 99 items wait | «99+» |
| Dark theme | Native controls are dark through `color-scheme`; the buttons on `--accent` have dark text |
| Reduced motion | No transitions |
| A page open during an update keeps asking `/status-line` | `404`, which HTMX does not swap; a reload brings the new page |
| `/error-check` on the NAS | A deliberate line in the NAS log with its code; the owner opens it only to check |

## 10. Tests

All automated tests run offline, as today.

- **Style and head (ticket 01).**
  - `test_web_install.HEAD_LINES`: the new `theme-color` values, `viewport-fit=cover`, `color-scheme`.
  - The manifest's colours.
  - No template has a `style=` attribute or a `<style>` element.
  - `style.css` defines every token of 2.1 in both themes.
  - The CSP is unchanged.
- **Menu and frame (ticket 02).**
  - The menu holds six items in the order of 4.1: four with an icon, two without. The open item has `aria-current="page"` (the card marks «Список»).
  - The badge: 0 and `None` give none, 3 gives «3», 120 gives «99+». The name reads «Входящие (3)».
  - The out-of-band menu of an «Убрать» in «Входящие» carries the new badge.
  - The page heading stands on the six pages and not on the card, «Удалить», the login or a message page.
  - «Выйти» is on no page but Settings. Settings has the form `POST /logout` and the status text in «Сейчас», with «нет данных из базы» when the core fails.
  - `/telegram-note` answers the warning while the bot is down and an empty block otherwise. Every signed-in page carries the block with its `hx-*` attributes.
  - The notice has the attributes of 3.5 on the page and in the card's and the feed's fragments. `/notice-seen` answers `200` with an empty body, and without sign-in answers like `/status-line` did.
  - `test_web_layout`'s pinned routes of `create_web_app` become `/health`, `/login`, `/logout`.
- **Login, errors, icon (ticket 03).**
  - `faults`: the code's alphabet and length; the key, the count, «впервые» and «N-я, первая — …»; the text of 7.4 on a frozen clock with a known exception: the cause line, the filter of frames (none under `app/` gives the last 3), the masking of `api_key=…` and of a bot token in the message and the query, the caps of 300 and 3000 characters; the book's limit of 200 keys.
  - `failed()`: the page and the fragment carry the code, both buttons, the popover with its `<pre>`, and the log line with the code. «Обновить» follows the order of 7.5: the route, the HTMX page of our host only, a plain `GET`, none for a plain `POST`.
  - `server_error` carries the details.
  - `/error-check` gives the 500 page with details, and without sign-in redirects to the login.
  - The message pages have the buttons of the table of 6.2.
  - The login page has «Трекер релизов», the error under the field, the farewell in the card, and no menu.
  - `copy.js` is served from `/static` as JavaScript, and every page loads it with `defer`. The static folder holds no other script but `htmx.min.js`.
  - `apple-touch-icon.png` is a 180×180 PNG without transparency (the size test exists).
- **Not automated** (no browser in the suite):
  - The look, the bottom bar, the popover and the copy itself are walked by each ticket's session in the browser pane, at 375 and 1280 px in both themes.
  - The owner checks them on the test bot.
  - What only the NAS shows — the phone over `https` (the clipboard API), the phone at home over `http` (the old way of copying), the new icon on the home screen — is checked after «ОК» and the update.

## 11. Docs

- **ADR 0020** (`docs/adr/0020-one-script-of-our-own-copies-the-error-details.md`), written with this spec.
- **`CONTEXT.md`** (the ticket that brings each term):
  - «Меню» (menu: the bottom bar on the phone, the top bar on the PC, the badge of «Входящие»; code `menu`) — ticket 02;
  - «Плашка» (notice: the line after a press that floats and goes; code `notice`; not a Telegram message) — ticket 02;
  - «Сведения об ошибке» (error details: the code, the text for Claude, the window and the copy; code `fault`) — ticket 03;
  - the entry «Вход» says that «Выйти» is in Settings — ticket 02.
- **`docs/coding-standards.md`:**
  - rule 10: `create_web_app` keeps only `/health`, `/login`, `/logout`; the live warning and the notice's address are in `frame.py` — ticket 02;
  - a new rule 12, «Своего JavaScript нет, кроме копирования; стилей в разметке нет», with its reason (the CSP and ADR 0020) and its check (the tests of «no `style=`» and «no other script») — ticket 03.
- **`docs/code-map.md`:** the docstrings of `frame.py` and `faults.py`, then `tools\code_map.py`; in «Not Python», the templates (`icons.html`, `telegram_note.html`, the notice and error macros, `base.html` holding the menu, the page heading, the warning and the notice) and the static files (`style.css` described by its tokens and the 40rem breakpoint, `copy.js`, the iPhone icon made from `source.jpg`) — each ticket for what it adds.
- **`docs/tests-map.md`** for the test modules added.
- **`KNOWN_ISSUES.md`:** nothing new.

## 12. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 01 | The style: tokens, type, cards, buttons, fields, filters, rows, head lines | medium | — | 2, 3.1–3.4, 4.6 |
| 02 | The menu and the frame: bottom and top bar, badge, page heading, Telegram warning, notice, Settings | complex | 01 | 3.5, 4.1–4.5, 5 |
| 03 | The login, the error pages, the error details with the copy, the iPhone icon | complex | 02 | 6, 7, 8 |

- 01 changes the look of every page at once and little markup.
- 02 changes `base.html`, the menu, two routes and Settings.
- 03 builds on 02's `base.html`.
- Each ticket goes to the NAS after its «ОК». Between them the app is whole: after 01 the old menu is in the new colours, after 02 the error pages are plain until 03.

## 13. Decisions taken with the owner

1. The message after a press: a strip at the top (Н1) that goes after 5 seconds, at a touch anywhere or at a scroll. It floats over the page so its going does not move the page.
2. No page heading on the PC; a big heading on the phone.
3. The owner's own icon, only as the app's icon on the phone; the browser and everything else keep theirs or none.
4. The error pages get «На Ленту» and «Обновить»; an unexpected error gets details for Claude: «Скопировать сведения» (a small script of our own, ADR 0020) and «Показать текст ошибки», a window over the whole screen in case the copy breaks. The text is not shown otherwise.
5. The font: the system one (Ш4).
6. The bottom bar: the open word is a pale pill, the open icon a pale oval (И3); the top bar: a pale pill (В1).
7. Buttons with 12 px corners (К1); grey fields (П1); filter chips (Ф1).
8. At the check of ticket 02 (2026-12-05): the words of the bottom bar no longer take half of it — «Список» moves closer to «Лента», and the icons spread wider for the finger. A press of a form that comes back to its page («Сохранить», «Сделать копию сейчас», «Отключить Google Drive» in Settings) does not jump to the top of the page: the form is boosted by HTMX (`hx-boost`, `scrollIntoViewOnBoost` off). The style is asked by an address with its fingerprint (`?v=…`), so a browser never keeps an old sheet after an update.
