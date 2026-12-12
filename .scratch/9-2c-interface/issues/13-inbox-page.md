# 13: «Входящие» in the new look — date lines, folded items, rows as in the Поиск, all names

Status: in review
Complexity: complex (a page rewritten, new fields of a variant from the core, the look and the card led back to an item)
Blocked by: —

Spec: `../spec-6-inbox.md`. Sections: 1 (the rows of 13), 2, 3, 4, 5, 9, 10, the part «Ticket 13» of 11, 12. Of `../spec-5-search.md`: 3.1, 3.2, 5.2, 5.3 (the rows and «×»). Of `../spec-2-feed.md`: the date lines and the fold box.

Mockup: `../mockups/inbox-chosen.html`, pictures 1–8. Until ticket 15 every thumbnail is the square with the kind's icon, and no picture stands under the text. Until ticket 14 «Убрать» takes the item away for good, without «Вернуть».

Terms: `CONTEXT.md` («Входящие», «Поиск», «Просмотр»). ADRs: 0004, 0010. Standards: rules 2, 5, 6, 10, 12.

## What to do

1. **The core**:
   - the new fields of `VariantRow` in place of `lines`, the statuses with one read for the page (4.1); `VariantRow.text` stays to the letter;
   - `InboxEntry.names` for every item with text, at most 8, without the names of its variants (5);
   - KI-100 (4.4).
2. **`app/web/recent_adds.py`**: the memory of the adds moved out of `search.py` with no change of behaviour.
3. **The page** (`inbox.py`, its templates): the date lines (2), the folded and the unfolded item (3.1, 3.2), the fold and `?open=` (3.3), the rows and their sides (4.2), the names (5), the buttons.
4. **New routes**: `inbox_fold`, `inbox_take_back`.
5. **The look** with `variant` (4.3) and **the card's back link** with `open` (3.3).
6. **`style.css`**: section 9; the old `.inbox-…` rules go.
7. **Docs**: `CONTEXT.md` («Входящие», «Просмотр»), KI-100 in `KNOWN_ISSUES.md`, docstrings and `tools\code_map.py`, «Not Python», `docs/tests-map.md`.

## Done when

- [x] The page opens with every item folded under date lines; a press unfolds one, another press folds it.
- [x] A row of a variant opens the look or the card; «‹ Входящие» returns to the same unfolded item.
- [x] «+» adds and the item stays; «×» takes the title back; «Готово» stands in place of «Убрать» after an add.
- [x] Names are shown with a kind and without; each opens the Поиск with the kind of the item.
- [x] The bot's list of variants is unchanged.
- [x] The tab opens when the source of a variant is not connected (KI-100).
- [x] The tests of spec 11 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 13» of spec section 11.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Входящие» on the phone (the envelope in the bottom bar).
   - The posts stand under «СЕГОДНЯ», «ВЧЕРА» and older days, each in one row: its beginning in bold, under it the kind, what was found and the hour.
2. Press a post.
   - It unfolds: three lines of the text and «Ещё», then «Нашёл в посте» with «+» at the right, then the names, then «Найти», «Убрать», «Пост ↗».
   - Press its top line: it folds.
3. Unfold it again and press the name of a variant (not the «+»).
   - The look opens with «‹ Входящие» at the top. Press it: you are back at the same unfolded post.
4. Press «+».
   - «Добавлено в список: «…»» comes, the row has «✓ В списке» and «×», the button reads «Готово».
   - Press «×»: the title leaves the list, «+» is back.
5. Press one of the names: the Поиск opens with this name and the kind of the post.

«Не так» looks like:
- all posts unfolded at once;
- the post gone after «+»;
- a name opening an empty Поиск;
- the page jumping to its top after «+».
