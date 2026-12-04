# 04: The bot's list — the album, all variants at once, several adds, «Готово» (KI-87)

Status: in review
Complexity: complex (the item's states and moves, bot flow and new Telegram calls, the facade)
Blocked by: 03

Spec: `../spec.md`, section 5 (all of it, but of 5.5 not the `InboxEntry` paragraph: ticket 05), section 6 (all of it), the `offer_cards`, `inbox_answers`/`inbox`/`results`, `app/bot` and `core.py` rows of section 1 with the paragraph under the table, the rows of section 8 about every variant in the list, the album, a double press, «Готово», a deleted title, the 12 hours, a new post and an old stored offer, the «Предложение», «Входящие», rule 7, `KI-87`, code map and tests map lines of section 9, the «the item» and «the bot» lines of section 10, decisions 2 and 3 of section 12. Mockup: `../mockups/bot-message.html`, variant C (the spec's texts win). Terms — `CONTEXT.md`. ADRs to read: 0002, 0005 (no migration), 0010. Standards — rules 2, 3, 5, 7, 8, 9, 11.

The tab's block of variants is ticket 05: until then the tab shows these items as today.

## What to do

Work in this order; each step leaves the suite green.

1. **The data** (5.1): the stored variant with `added`; `heading` and `shown` no longer written, old stored offers read; `InboxReason.not_chosen` with its words «не выбрано» in `INBOX_REASONS` (the tab shows the reason).
2. **The moves** (5.2–5.4): `Tracker.add_offer(item_id, number)` in place of `answer_offer`, the new `Tracker.end_inbox_item(item_id)` (`core.py` has 6 lines under its limit: a third method moves a group out of the facade first); several adds from one item; the 12 hours and a new post delete a waiting item with an added variant.
3. **What the bot gets** (5.5, 6.2): `InboxOutcome.VARIANTS`, `VariantRow`, `VariantList`, `offer_cards.variant_text`; the card «Это оно?» goes. **KI-87** (5.6): the end of the pause answers nothing for an item that no longer waits, its variants still stored.
4. **`app/bot/inbox_list.py` (new) and `inbox_handlers.py`** (6.1–6.4): the album (`answer_media_group`, `answer_photo` on `Chat` and `OwnerChat`; a refusal — a warning, the list alone), the list and its buttons, «печатает…» every 4 s, every press of the table of 6.4, the old cards' buttons.
5. **Docs.** `CONTEXT.md`: «Предложение» (the new text of section 9, «Это оно?», «Да» and «Нет» go), «Входящие» (`not_chosen`, how an item with added variants leaves); rule 7: the rows of `offer_cards`, `inbox_answers`; `KNOWN_ISSUES.md`: KI-87 → `fixed (test: …)`; `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] The list's text and buttons are those of 6.2 in every state of a variant (new, in the list, added).
- [ ] Every row of 6.4 holds, an item moved to «Входящие» by a new post included; an old card's button answers «Эта кнопка больше не работает.».
- [ ] The album: two or more posters, one, none, refused — as 6.3; the list never waits for it.
- [ ] «Готово», «Ничего из этого», the 12 hours and a new post do what 5.3 and 5.4 say; an add is idempotent.
- [ ] An item that stopped waiting during the pause's lookups gets no list (KI-87); a kind press still does.
- [ ] `core.py` within 470 lines, the other modules under their limits; pyflakes clean; code map rebuilt; the full suite green.

## Tests to add

The «the item» and «the bot» lines of section 10.

## Owner check

The session starts the test bot and writes the launch result in one line. In Telegram, in the **test bot's** chat:

1. Forward the posts of `posts.md` once more, one at a time, and press the kind. Each gives an album of posters with numbers and then the list «Нашёл в посте:» with the variants of ticket 03's check. Say how the numbers look on the album.
2. On the Silksong or the Divinity post press two variants whose buttons carry no «в списке» (a title added in the previous ticket's check can first be deleted on the web): each brings «✅ Добавлено в список», its button gets «✅», the list stays, the last button reads «Готово». Press a «✅» button again: «Уже добавлено». Press «Готово»: the buttons go, «Готово: добавлено 2 тайтла.».
3. On another post press «Ничего из этого»: «Сохранил во «Входящие» — …», and the item is on the tab «Входящие» with the reason «не выбрано». The variants appear on the tab only with the next ticket.
4. Add one variant of a post, do not press «Готово», forward another post: the first one does not appear in «Входящие», and no «Предыдущий пост без ответа…» comes for it.

«Не так»: cards «Это оно?» one by one, a list without buttons, «Что-то пошло не так», or the first post of item 4 on the tab. That the 12 hours close an item the tests hold.
