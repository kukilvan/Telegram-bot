# 14: Closing an item — «Вернуть» for 30 seconds, the memory of choices

Status: in review
Complexity: complex (a migration, a new state every reader of an item must respect, the bot and the web at once)
Blocked by: 13

Spec: `../spec-6-inbox.md`. Sections: 1 (the rows of 14), 6, 7, 10, the part «Ticket 14» of 11, 12.

Mockup: `../mockups/inbox-chosen.html`, picture 4 («Запись убрана · Вернуть»).

Terms: `CONTEXT.md` («Входящие», «Кандидат», «Предложение»). ADRs: 0005, 0010. Standards: rules 1, 5, 6, 7, 9.

## What to do

1. **Migration 0021**: `inbox_items.closed_at` (`ALTER TABLE`, as in 0019) and the table `inbox_choices` (7). `InboxState.REMOVED`.
2. **The core**:
   - one function closes an item for every way of 6.1 and writes its row of the memory in the same write session (`inbox_choices.py`, new);
   - every reader of 6.1 passes a removed item by;
   - `expire` deletes those older than an hour; the cap of 2,000.
3. **The facade**: `restore_inbox_item`; `resolve_inbox(item_id, title_id, query)`.
4. **The tab**: the place «Запись убрана» with «Вернуть» that goes by itself after 30 seconds, the route `inbox_restore`, the date line and the empty card by CSS (6.2).
5. **The Поиск**: «Добавить» and «Это оно» say which title and query closed the item; «×» brings the item back (6.3).
6. **Docs**: `CONTEXT.md` («Входящие», «Память выбора», «Поиск»), docstrings and `tools\code_map.py`, `docs/tests-map.md`.

## Done when

- [x] «Убрать» and «Готово» leave «Запись убрана · Вернуть»; «Вернуть» brings the item back, and the number on the envelope follows; after 30 seconds the place is gone, with the date line of an empty day.
- [x] A removed item is nowhere else: the bot, the badge, the export, the Поиск.
- [x] After an hour it is deleted from the database, its row of the memory stays.
- [x] Every ending leaves one row with the right `ending` and `chosen`; «Вернуть» deletes it.
- [x] «×» of the Поиск after an add from an item brings the item back.
- [x] `core.py` is within 470 lines.
- [x] The tests of spec 11 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 14» of spec section 11.

## Owner check

The session starts the test bot and writes the launch result in one line. It checks the memory itself (a count of rows, no texts in the reply).

1. In «Входящие» unfold a post and press «Убрать».
   - In its place: «Запись убрана» and «Вернуть». The number on the envelope is one less.
2. Press «Вернуть» within 30 seconds: the post is back in its place, the number too.
   - Remove it once more and wait: after 30 seconds «Запись убрана» goes by itself.
3. In another post press «Найти», then «+» at any title: the post leaves «Входящие».
   - Press «×» at the same row: «Убрано из списка: «…». Запись снова во «Входящих»».
   - Open «Входящие»: the post is there.

«Не так» looks like:
- the post does not come back;
- the number on the envelope does not change;
- a removed post is seen again after the page is opened anew.
