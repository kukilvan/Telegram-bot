# Spec 9.2c · 8: Настройки — five sections that fold, every change saved at once, the test forms gone

Status: in review

This is group 8 of `description.md` (accepted 2026-12-04), and this file does not repeat it. These specs supply the rest:
- the frame, `spec-1-frame.md`: tokens, fields, buttons, the notice, the error line, the page heading, what it put into Settings (section 5);
- the Архив, `spec-7-archive.md`: the card that folds (the hidden box, the label, the body).

Terms come from `CONTEXT.md`. ADRs it leans on: 0002, 0004 (HTMX and CSS), 0012 (the Google sign-in returns to this PC), 0014 (the sign-ins), 0020 (no new script). None is contradicted and none is new.

**Mockups.** The reference is `mockups/settings-chosen.html` («итог выбора»). The sheet `mockups/settings-variants.html` is kept for the record: А, Б, В of the sections, П1 and П2 of the fields. Texts in the reference are final unless this file says otherwise; numbers, names, the address and the zone labels are samples. The menu is drawn simplified and does not change.

**Words.**
- **«Раздел»** (section): a card of Settings that folds: «Сообщения», «Игры», «Сериалы», «Копии и выгрузка», «Приложение и вход».
- **Group of fields**: the fields saved together by one change (3.1). Not shown to the owner.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `app/tracker/results.py` | `SettingsChange`: each field may be `None`, «not sent»; `SettingsView`: `now` (2.1) in place of `now_line`, `platforms_short` | 18 |
| `app/tracker/settings_store.py` | `save_settings` stores only what was sent (3.2) | 18 |
| `app/tracker/delivery.py` | `now_line` → `now_words`: the moment and the sentence apart (2.1) | 18 |
| `app/web/settings.py` | the page, `settings_save` by group of fields; the old `POST /settings` goes | 18, 19 |
| `app/web/settings_sections.py` (new, pure) | the sections: keys, names, icons, the line under each name (2.3) | 18, 19 |
| `app/web/status_line.py` | the words of the second line of the top card (2.1) | 18 |
| `app/web/settings_test_event.py`, `templates/settings_answer.html` | deleted (6) | 18 |
| `app/bot/tracker_handlers.py` | two texts of link mode (6) | 18 |
| `app/tracker/backup_rows.py`, `drive_rows.py` | `BackupBlock.short` and `.trouble`, the shorter texts (4.4) | 19 |
| `app/web/address_line.py`, `settings_sign_in.py`, `drive_sign_in.py` | the texts of 4.5, the return to an unfolded section | 19 |
| `templates/settings.html`, `settings_saved.html` (new), `settings_copies.html` (new), `icons.html` | the new page, the answer to a change (18), the body of the copies (19), five drawings | 18, 19 |
| `static/style.css` | section 7; the old rules of Settings go | 18, 19 |

No migration, no new package, no new facade method (`core.py` keeps its size). The NAS needs nothing beyond a rebuild, so `docs/nas-changes.md` gets no entry.

## 2. The page

Under the page heading «Настройки», which the PC shows too (as the Список and the Архив do): the top card, then the five sections. No button «Сохранить».

### 2.1 The top card

Always open, with no heading of its own. Three lines:

1. **What a new event would do now**, 16 px weight 600: «<State>: новое придёт <when>».
   - State, judged as today: «Тихие часы», «Рабочий день», «Выходной».
   - When, as today: «сразу», «сводкой в 15:00», «сводкой завтра в 07:30», «сводкой в чт, 17 дек в 15:00».
2. 14 px `--muted`: «Сейчас вс, 13 дек, 12:40 · в списке 48 тайтлов · источники проверены в 12:38».
   - An empty list: «… · в списке пока нет тайтлов», without the third part. Never checked: «… · источники ещё не проверялись». The core does not answer the status: «… · нет данных из базы» with the log line of today.
   - The moment of the check in the words of today (`format_past_moment`).
3. 14 px with a dot: green «Бот подключён к Telegram» or red «Бот не подключён к Telegram». What to do about it says the warning at the top of every page.

The core gives `SettingsView.now` (`NowWords`: `moment` «вс, 13 дек, 12:40», `sentence`). The card is as of the page; a saved change brings it fresh (3.3).

### 2.2 The sections

In this order, **all folded each time the page opens** (the owner's choice; nothing is remembered). Unfolding one does not fold another.

| Key | Name | Icon (new drawing) | Colour |
|---|---|---|---|
| `messages` | Сообщения | `bell` | `--soon` |
| `games` | Игры | `gamepad` | `--mark-steam` |
| `series` | Сериалы | `tv` | `--recent` |
| `copies` | Копии и выгрузка | `database` | `--mark-platforms` |
| `app` | Приложение и вход | `logout` (there already) | `--later` |

- The fold is the hidden check box of the Архив: box, heading with its label, body. It sends nothing and works without HTMX. `autocomplete="off"`, so a reload folds them.
- `/settings?open=<key>` opens the page with that section unfolded; an unknown key counts as none. The app uses it for its own returns (3.4, 4.4); no link of the page shows it.

### 2.3 The line under a name

It says what is chosen now, from what is stored, never from what was typed and refused.

| Section | Line |
|---|---|
| Сообщения | «Вс–Чт сводкой в 15:00 · тихо 21:00–07:30» |
| Игры | «ПК, PS5, Meta Quest · Израиль»: the short labels in the order of the table, then the country |
| Сериалы | «Часть после перерыва в 5 недель» |
| Копии и выгрузка | 4.4 |
| Приложение и вход | 4.5 |

The days: three and more days in a row are joined by a dash, the others by commas («Пн, Ср–Пт», «Пн, Вт», «Пн, Ср, Пт»). The week is a circle: a run over Sunday and Monday is one run and stands first («Вс–Чт», «Сб–Пн»). All seven: «Каждый день сводкой в 15:00». None: «Всегда сразу», without the hour. No quiet hours: «· без тихих часов». A span of hours and a name of a platform never break in the middle.

A line about trouble is `--red-text` (4.4, 4.5), so a folded section says by itself that something is wrong.

## 3. Saving at once

### 3.1 The groups of fields

Each group is a form of its own and is sent whole, with every field as it stands on the page.

| Group | Fields | Sent |
|---|---|---|
| `days` | the seven work days | at a press |
| `hours` | the summary hour, the quiet hours from and until | 700 ms after the last change |
| `zone` | the time zone | at a choice |
| `platforms` | my platforms | at a press |
| `country` | the store country | at a choice |
| `parts` | the break between parts | at a choice |

- **The three hours go together**: a pair of hours is often moved in two steps, and the second step must see the first one as typed.
- **Why the pause**: a time field reports a change at every digit on the PC and at every stop of the wheel on the iPhone. An hour typed less than 700 ms before leaving the page may be lost; nothing else is.
- Enter in a time field sends the group at once (`hx-trigger` has `submit` too).
- Requests wait for one another (`hx-sync`, `queue all` over the whole page), so fast presses are stored in their order and the last answer is the freshest.

### 3.2 The core

`Tracker.save_settings(change)` stores what `change` holds and leaves the rest:
- a field that is `None` is not looked at and not stored. `tz_name=""` still means «the zone of the launch file»;
- the checks and their sentences are those of today, in the order of today;
- the clash of the summary hour with the quiet hours is checked only when one of the three hours is sent, over the stored values of those not sent, **in the write session** (as `_check_and_store` does). Stored hours that clash from old times do not stop a change of the days;
- one transaction, then `after_save` as today. All fields sent: exactly today's behaviour.

So two open tabs no longer overwrite each other's other settings.

### 3.3 The answer

**`POST /settings/save/{group}`** (route `settings_save`; an unknown group is a 404). The group decides which fields are read. The days and the platforms with no box ticked come as empty lists, not as «not sent».

| | Saved | Refused |
|---|---|---|
| the group's slot (the target, under its fields) | empty (the zone: its note, 4.1) | the error line with the core's sentence |
| the top card and the line of the section, out of band | fresh | not sent |
| the notice, out of band | «Сохранено» | taken away, if an earlier one stands |
| the fields | not touched: the owner may be in one | not touched: what was typed stays, nothing is stored |

- HTMX gets a `200` in both cases (it does not show a `4xx`).
- A refused group has a red border on its fields while its slot holds an error line (`:has()`); in `hours` all three have it, since any of them may be moved. The reference draws it on one: the three are binding.
- A later change that passes clears the error and the border.
- An unexpected error: the frame's «Не получилось» with its details in the slot (`guarded_with_refresh`).

### 3.4 Without HTMX

Each form has its button «Сохранить» in `<noscript>`. The answer is a `303` to `/settings?open=<section>` with the notice; a refusal is the page with a `400`, the section unfolded, the fields as typed, the error in the slot.

## 4. Inside the sections

A row: the caption at the left, the value at the right (П1). Hints are few: one short line where the choice is not clear by itself.

### 4.1 Сообщения

- **«Рабочие дни»**: seven round buttons «Пн»…«Вс», the chosen ones filled with the accent. Each is a check box with its label; the full name of the day is its accessible name. Hint: «В рабочий день новое ждёт часа сводки, в выходной приходит сразу».
- **«Час сводки»**: one time field. **«Тихие часы»**: two, with a dash between; accessible names «Тихие часы: с» and «Тихие часы: до». Then the slot of the group and the hint «Одинаковое время — без тихих часов».
- **«Часовой пояс»**: the list of today with its first line. In its slot, when the chosen zone is not that of the launch file: «Журнал бота пишет время по поясу из файла настроек запуска (…)», as today.

### 4.2 Игры

- **«Мои платформы»**: a column of check boxes, the labels of today. Hint: «Сообщения о выходе игр приходят только по этим платформам».
- The last box cannot be taken off: the core refuses («Мои платформы: отметьте хотя бы одну платформу»), the box stays empty on the page, the stored platforms stay in force.
- **«Страна магазинов»**: the list of today. Hint: «Для цен Steam, дат выхода и ссылки на PlayStation Store».

### 4.3 Сериалы

**«Делить сезон после перерыва в»** with a list in place of the number field: «1 неделю», «2 недели», … «52 недели». Hint: «Вторая половина сезона станет отдельной частью. У аниме части берутся из Shikimori».

### 4.4 Копии и выгрузка (ticket 19)

Top to bottom:
1. «Копии базы: 14, последняя — сегодня в 03:10.»; none: «Копий базы пока нет: первая сделается в течение часа.»; «Копии базы не прочитать — подробности в журнале.» («на этом ПК» goes: the app runs on the NAS.)
2. The lines of Google Drive, as today (`DrivePart.line`, `elsewhere`).
3. One hint: «Копия делается сама раз в сутки и перед каждым обновлением базы. Как вернуть базу к копии — docs/backups.md.» With Google Drive connected also `PASSWORD_HINT` as today: it guards from a loss, so it stays whole.
4. The buttons: «Сделать копию сейчас» (secondary), «Подключить Google Drive» (secondary), «Отключить Google Drive» (`danger-outline`), by the rules of today.
5. After a line, «Выгрузка»: «Список (CSV)» and «Всё (JSON)» side by side. Hint: «CSV — таблица для Excel, JSON — все данные. Загрузить их обратно нельзя: данные возвращают из копии базы.»

**The line under the name**, the first that holds:

| When | Line |
|---|---|
| the copies cannot be read | red «Копии базы не прочитать» |
| the last sending to Google Drive failed | red «Копия в Google Drive не ушла» |
| Google Drive is set up without a good password | red «Копия в Google Drive не включится» |
| no copies yet | «Копий пока нет» |
| else | «Последняя — сегодня в 03:10» |

The core decides it: `BackupBlock.short` and `.trouble`.

**A press stays in the section.** «Сделать копию сейчас» and «Отключить Google Drive» are sent by HTMX and no longer boosted: the answer is the fresh body of the section (`settings_copies.html`), its line and the notice of today out of band. While a copy is made the button says «Делаю копию…» and cannot be pressed. Without HTMX, and after Google's return: `303` to `/settings?open=copies`.

### 4.5 Приложение и вход (ticket 19)

1. «Последний вход: …» and «Вход открыт на 3 устройствах.», as today.
2. «Выйти» and «Выйти на всех устройствах», as today. Hint: «“Выйти” — только на этом устройстве. После “Выйти на всех устройствах” пароль нужно ввести заново везде.» (with «» in the text).
3. After a line, **«Адрес приложения»**:

| `APP_URL` | What stands there |
|---|---|
| an address | the address; hint «Его открывают кнопки «Карточка» в сообщениях бота.», then the hint of today about `127.0.0.1` or `WEB_HOST`, if any |
| none | «Не задан (строка APP_URL в .env): кнопки «Карточка» показывают карточку в чате.» |
| malformed | an error line: «Записан с ошибкой (строка APP_URL в .env): <reason>. Пока кнопки «Карточка» показывают карточку в чате.» |

The line under the name: «Вход открыт на 3 устройствах»; with a malformed address red «Адрес приложения записан с ошибкой».

## 5. What ticket 18 leaves for 19

Ticket 18 puts today's blocks «Копии и выгрузка», «Вход» and the address line into their two sections as they are, texts and boosted forms included, with the lines under the names: the copies line shortened to «Последняя — …» comes in 19, until then the name stands alone. A press there still folds the page. This is seen by the owner between the two tickets and is named in the check of 18.

## 6. The test forms go (ticket 18)

The owner does not use «Тестовое событие» and «Проверка правил доставки»:
- Settings loses both forms, their routes, the module, the template and their tests of the page.
- **The core and the bot's chat mode keep them** (`test_samples`, `send_test_event`, `delivery_check`): without `APP_URL` the bot still has the menu button.
- So in link mode (the NAS and the test bot) nothing sends a sample any more. That the bot answers is seen by «📋 Сводка сейчас» and by the top card.
- Two texts of the bot in link mode named the forms and change (an exception to «only the web», for they would lie):
  - the greeting: «… Список, карточки и настройки — в приложении: » (without «тестовое событие»);
  - an old button «🧪 Тестовое событие» left on a phone: «Тестового события больше нет. Проверить, что бот отвечает, можно кнопкой «Сводка сейчас».», without a link, with the menu. `TEST_EVENT_MOVED_TEXT` gets this text, `OPEN_SETTINGS_LINK` goes, `AppLinks.settings` goes if nobody else uses it.

## 7. The style

- The top card: the frame's card, 12 14 px padding, 14 px below.
- A section: the card, 0 14 px padding, 8 px between sections; the heading at least 62 px high: a tile 36×36 with 10 px corners filled with the section's colour and a white 20 px icon, the name 17 px weight 600, the line 14 px `--muted`, the arrow. In the dark theme the tile's icon is `--on-accent`, so it reads on the lighter colours.
- The body: a 1 px `--line` above it and between its rows; a row at least 56 px high; a caption 16 px weight 500; a hint 13 px `--muted`.
- A day: at least 44 px to touch, the circle 42 px; at 320 px the seven share the width. On the PC they stand at the left with 8 px between.
- A field at the right: `--field`, 10 px corners, 44 px high, 16 px type (or the iPhone zooms in). A list is at most 60 % of the row and cuts a long label with «…»; the opened list of the system shows it whole.
- On the phone a button of the sections is as wide as the card; «Список (CSV)» and «Всё (JSON)» share the row. On the PC buttons are as wide as their words.
- The focus of the keyboard shows on the circle of a day and on the heading of a section.
- No style in the markup, no script (rule 12).

## 8. Edge cases

| Case | Behaviour |
|---|---|
| The summary hour set inside the quiet hours | Refused with today's sentence; then the quiet hours moved: all three are sent, saved, the error goes |
| A time field emptied | Refused («…» of today for that field); the stored hour stays in force |
| A refused value, then a reload | The page shows what is stored |
| Three days pressed fast | Three saves in order; each sends all seven boxes, the last one stands |
| No work day | Saved: every day is a day off, «Всегда сразу» |
| Two tabs | Each change touches its own group; the other tab is stale until a reload |
| The zone changed | The top card has the new clock; the rules apply from the next pass of the queue, as today |
| PC taken off my platforms | The price checks end at once, as today (`after_save`) |
| The bot loses Telegram while the page is open | The warning of the frame appears; the third line of the top card changes at the next load or save |
| The session ended, then a press | The frame's: HTMX goes to the login page |
| A stored break, zone or country spoiled by hand | Read as the default, as today |
| A copy takes over a minute to go to Google Drive | The notice of today («ещё отправляется»); the body shows the state of now |
| Settings opened on the phone with Google Drive not connected | `only_here` of today in place of the button |
| An old bookmark or a press of an old page at `POST /settings` | 405, the page «Так не открывается» |

## 9. Tests

All offline.

- **Ticket 18.**
  - The core: each field sent alone stores only itself; nothing sent stores nothing; the clash over stored hours, for each of the three; a stored old clash does not stop the days; refusals in order; all fields sent as before; `after_save` once per save; two changes of different groups in two threads both stand.
  - `now_words`: each state with each «when».
  - `settings_sections` (pure): the days (none, all, one, two, «Вс–Чт», «Сб–Пн», «Пн, Ср, Пт», two runs), no quiet hours, platforms, weeks «1 неделю», «2 недели», «21 неделю», «52 недели».
  - The page: five sections folded, `open` with a key and with garbage, the top card in its states, the fields filled from the store, no test forms, no «Сохранить» outside `<noscript>`.
  - `settings_save`: each group saved and refused, with HTMX (the slot, the pieces, the notice, 200) and without (303, 400); an unknown group; what was typed is not echoed as markup.
  - The bot: both texts of link mode; chat mode unchanged.
  - The sections 4.4 and 4.5 keep their content (the tests of today pass but for the place).
- **Ticket 19.**
  - `short` and `trouble` in each row of the table of 4.4; the shorter texts.
  - The press of a copy and of the disconnection with HTMX (body, line, notice) and without; the return from Google unfolds the section; a failure in the place.
  - The three states of the address, the red line, the hints; the block of the sign-in.
- **Not automated**: the look at 375 and 1280 px in both themes, the wheel of the time field on the iPhone, the 700 ms. The session walks the page in the browser pane on a copy of the test base; the owner on the test bot.

## 10. Docs

- `CONTEXT.md`: «Настройки» (the sections, saved at once: 18); «Тестовое событие» and «Проверка правил доставки» (the bot's chat mode only: 18); «Вход», «Адрес приложения» (where they stand: 19).
- The docstrings of the changed modules, then `tools\code_map.py`; «Not Python» of the code map; `docs/tests-map.md`.
- `docs/coding-standards.md`: where it names the forms of the test event (18).
- `docs/backups.md`, `docs/nas-move.md`: the names of the buttons where they changed (19).
- `KNOWN_ISSUES.md`: nothing new. KI-101 (a boosted form throws the page to its end) loses its forms with 19; its CSS rule stays for the other boosted forms, if the search shows any.

## 11. Tickets

| # | Ticket | Complexity | Blocked by | Sections |
|---|---|---|---|---|
| 18 | Настройки in the new look: the top card, five sections, every change saved at once, the test forms gone | complex | — | 1 (18), 2, 3, 4.1–4.3, 5, 6, 7, 8, 9 (18), 10 (18) |
| 19 | «Копии и выгрузка» and «Приложение и вход»: short texts, red lines, presses that stay in the section | medium | 18 | 1 (19), 2.3, 4.4, 4.5, 7, 8, 9 (19), 10 (19) |

After 19 comes «Ревью 9.2c».

## 12. Decisions taken with the owner

1. **What bothered**: the page is one long wall.
2. **Sections that fold**, with what is chosen written under each name; not all open, not subpages.
3. **Б**: separate cards with a coloured icon, over a coloured dot (А) and one list (В).
4. **П1**: values at the right, the days as circles.
5. **Every change is saved at once**; there is no button.
6. **The top card stays**: when the new comes, the titles and the check of the sources, the bot.
7. **All sections are folded at every opening**; nothing is remembered.
8. **«Тестовое событие» and «Проверка правил доставки» leave the page.**

Decided by the session: the five sections and their order, the three hours saved together, the 700 ms, a list of weeks in place of the number field, red lines on folded sections, the two texts of the bot.
