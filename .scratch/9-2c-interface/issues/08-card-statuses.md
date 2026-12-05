# 08: Statuses in new words everywhere, and the note under the status

Status: in review
Complexity: complex (the words of the statuses in the web, the bot and the exports at once; a new pure module with many cases over three kinds)
Blocked by: 06

Spec: `../spec-3-card.md`, sections 3.1 (`status_since`, `release_note`), 4.1, 4.3, 5, the rows of 7 about statuses and notes, the «Statuses» line of 8, and 9 (`CONTEXT.md` «Statuses and archive», the new entry «Пояснение статуса», the code map). Mockups: `../mockups/card-chosen.html` (the pill and the note on each card), `../mockups/card-statuses.html` (the chosen set Н1 «Что я делаю»; the table of words).

Terms — `CONTEXT.md` («Statuses and archive», «Series and anime», «Мои платформы», «играю здесь»). ADRs to read: none beyond 0004. Standards — rules 2, 5, 6, 7, 10, 11.

## What to do

1. **Words** (4.1). `KindInfo.status_words` in `kinds.py` (the watching kinds share one table, the game its own); `cards.status_word(kind, status)` with the fallback; `cards.FILTER_WORDS`; `STATUS_LABELS` goes.
2. **Every reader** (section 5): the card's pill, `title_rows`, the filters of `title_list` and `archive`, `cards.format_card` (the bot's first line), `exports`, `export_rows`, `export_all`, `HINT_OTHER_STATUS`. Search `app/` for the old words in texts the owner reads.
3. **The note** (4.3). `TitleCard.status_since` (from `status_changed_at`, `listing._title_card`); `CardPart.release_note` from each poller (`movie.py`, `seasonal.py`, `game.py` with `game_rows`), each by the status of the title; `app/tracker/status_notes.py` (pure) with `note(card, today)`; `card.py` reads the owner's today where it uses it (rule 2) and shows the note under the pill.
4. **Docs** (section 9): `CONTEXT.md` «Statuses and archive» (the words per kind and the filter words; «Смотрю», «Играю» as words of one status) and «Пояснение статуса»; the docstrings of `kinds.py`, `cards.py`, `status_notes.py`, the pollers, `title_list.py`, `archive.py`, `title_rows.py`, the export modules where their first sentence changes, then `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [x] The card, the Список (rows and filters), the Архив filters, the bot's card and both exports say the words of 4.1; no `STATUS_LABELS` left.
- [x] Every card shows its note by 4.3 (or none where the table gives nothing).
- [x] The bot's buttons and messages are unchanged.
- [x] The tests of the «Statuses» line of 8 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Statuses» line of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. In the browser on the PC, `http://localhost:8080`, open «Список». The row of filters reads «Без архива · Хочу · Смотрю, играю · Жду новый сезон · Досмотреть · Посмотрел · Прошёл · Бросил · Весь список»; each row of a title says its status in the new words («Хочу посмотреть», «Хочу поиграть», «Жду новый сезон» …).
2. Open a series you wait for: the pill «Жду новый сезон» with a clock, and under it «Все вышедшие посмотрены · 4 сезон — …» (or «следующий сезон не анонсирован»).
3. Open a film not out yet: «Хочу посмотреть» and «Выйдет в кино …». A game in «Хочу»: «Хочу поиграть» and «Вышла на ПК …» or «Выйдет на …». A game you play: «Играю» and «Начал … · играю на ПК».
4. Open «Архив»: the filters «Посмотрел · Прошёл · Бросил»; a title there says «Посмотрел 12 марта 2026» (its date) under the pill.
5. In Telegram, the **test bot** (its menu is «📋 Сводка сейчас» alone: `APP_URL` is set): send it the name of a film that is not in the list and add one of the variants; the card that comes has the new word in its first line («🎬 Фильм · Хочу посмотреть»); its one button is «Открыть в приложении». The session walks this in the code first and writes the exact buttons.
6. Настройки → the CSV export: the column «Статус» has the new words.

«Не так»: «Хочу», «В процессе», «Жду», «Просмотрено» anywhere on the web or in the bot's card; a card without the line under the status where the spec gives one.

## Notes of the session

- `status_notes.note(card, tz)` takes the owner's zone, not today: the release parts are made by the pollers against the owner's today, so the note itself only needs the zone for the day of `status_since`. `card.py` reads the zone where it shows the card (`delivery_rules().tz`, rule 2).
- One case beyond 4.3: a season whose part is complete and whose next part has its date says «3 сезон, часть 2 — 9 января 2027» (otherwise a waiting anime between two parts would read «следующий сезон не анонсирован»).
- `status_notes` joins the pure modules the web may import (rule 10 and `test_web_skeleton`); rule 6 names `status_words` and `FILTER_WORDS` instead of `STATUS_LABELS`.

## The owner's remarks (round 1)

- The rows of filters of the Список and the Архив stand apart (a line between them), each under a small heading: none over the kinds, «Жанры» (the Архив), «Статусы», «Сортировка»; the first link of every row is «Все» («Без архива», «Весь архив», «Все жанры» are gone; «Весь список» stays). A second press on a chosen link puts its row back to «Все» (an order to the first order).
- A game in «Хочу поиграть» names every marked platform in its note, grouped by date (spec 4.3, the game list).
- «Посмотрел», «Начал играть», «Прошёл» are not shown before the release (spec 4.3, «The finish buttons wait for the release»).

## The owner's remarks (round 2)

- Before the release a title has no status button at all, «Бросил» included: it can only be deleted (in «⋯»). A game gets «Бросил» only after «Начал играть» (spec 4.3, «Before the release a title can only be deleted»).
