# 05: The tab «Входящие» — the variants with «Добавить», the names of an item without a kind

Status: in review
Complexity: medium (one page with a new fragment and one form, by an accepted mockup)
Blocked by: 04

Spec: `../spec.md`, section 7 (all of it), the `InboxEntry` paragraph of 5.5 (with `VariantRow` above it), 5.2 and 5.3 (what «Добавить» and «Готово — убрать запись» do), the second line of 6.2, the `app/web` row of section 1, the rows of section 8 about «Готово» on the tab, an add from the bot while the tab is open, a deleted title and an old stored offer, the code map and tests map lines of section 9, the «the tab» line of section 10. Mockup: `../mockups/inbox-tab.html` (accepted as drawn; the page's new look is part 9.2c). Terms — `CONTEXT.md`. ADRs to read: 0002, 0004 (no own JavaScript: forms and HTMX). Standards — rules 5, 7, 10, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **The entry** (5.5): `InboxEntry.variants` and `names`; `Inbox.items()` reads «in the list» through `Pollers.reader_of(kind).known_ids` in its read session, one query per kind present.
2. **The names of an item without a kind** (7.3): the searched candidates of 4.1 without the companies, in their normal form, at most 4; no network.
3. **The page** (7.1, 7.2): the fragment `inbox_item.html`, used by `inbox.html` for every item; the block of variants; `POST /inbox/{item}/add/{n}` with HTMX and without; the failures under the row; «Готово — убрать запись»; an item gone — `inbox_removed.html`.
4. **Docs.** `tools\code_map.py`; `docs/code-map.md`, «Not Python (written by hand)»: the new template `inbox_item.html`; `docs/tests-map.md`.

## Done when

- [x] An item with variants shows the block of the mockup: «Добавить», «В списке» as a link to the card, «✅ Добавлено»; an old stored offer too.
- [x] «Добавить» swaps only its item; without HTMX it goes back to the page; each failure of 7.2 shows its line and keeps the button.
- [x] After an add «Убрать» reads «Готово — убрать запись» and deletes the item; a press in the bot after it says «Эта запись уже разобрана.».
- [x] An item with text and no kind shows up to 4 names as links to the Search with `inbox=<id>`; none — no line; the page asks no source.
- [x] «Найти» opens the Search with the item's query (7.4).
- [x] pyflakes clean; code map rebuilt; no module over its limit; the full suite green.

## Tests to add

The «the tab» line of section 10.

## Owner check

The session starts the test bot and writes the launch result in one line. In Telegram, in the **test bot's** chat: forward the Silksong post, press «🎮 Игра», then «Ничего из этого». Then forward the «Ведьмака 4» post and do not answer, send `стоп` and press «🗑 Не сохранять» under the question about it. In the browser, `http://localhost:8080`, «Входящие»:

1. The Silksong item shows «Нашёл в посте:» with small posters. Press «Добавить» on one: the row reads «✅ Добавлено», the other rows stay, the button below reads «Готово — убрать запись». Press it: the item goes, the number in the menu drops.
2. The «Ведьмак» item (no kind) shows «Похоже на названия …» with «Ведьмак 4»; the link opens the Search with this name; the kind is chosen there.

«Не так»: no block of variants, the whole page jumping or reloading at «Добавить», a name in another case, an error page.
