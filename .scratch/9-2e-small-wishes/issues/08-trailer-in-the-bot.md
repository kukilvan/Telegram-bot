# 08: «Трейлер» and «Обзоры» in the bot

Status: in review
Complexity: complex
Blocked by: 07

Spec: `../spec-2-trailers.md`, sections 1 (the rows of 08), 3, 5.2, 7, 8, 11 (08), 12. Mockup: `../mockups/bot.html`. Standards: rules 5, 7, 8.

## What to do

1. `video_actions` and the subject of an event by the table of 7.1; `event_actions` does not change.
2. `DeliveryService`: the asking before the messages that go alone (3 s for all, at most 10 titles), the place of the buttons; the summary without them.
3. `VariantRow.trailer`, filled by `InboxAnswers` for the bot's list only (7.2).
4. `inbox_list`: HTML, the escaping, the link, the preview off.
5. For the owner's check: the session queues one announcement of an expansion, one release of a game and one start of a season for titles of the test base, from inside the container, and sends them alone; then the same in «Сводка сейчас».
6. Docs: `CONTEXT.md` («Трейлер», «Обзоры»); docstrings, the code map, the tests map.

## Done when

- [x] Each event of the table has its buttons in the order of 7.1; the summary and the Лента have none.
- [x] A source that is slow or down neither holds a message longer than 3 s nor loses it.
- [x] Each variant of the list has the link «трейлер»; the names with `<`, `&` and quotes are whole.
- [x] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 08 of spec section 11.

## Owner check

Telegram, the test bot, on the phone or the PC. The session has sent the messages of step 1.

1. The announcement of an expansion: «👀 Следить», «📄 Карточка», «🎬 Трейлер»; the trailer is of the expansion, not of its game. The release of a game: also «🔍 Обзоры». The start of a season: the trailer of that season.
2. The summary the session has sent after them: no «Трейлер» and no «Обзоры».
3. Send the bot: `Дюна`, and press «Фильм». In «Нашёл:» each variant ends with «трейлер», a link; press two of them. There is no large picture of a video under the list.
4. Add one variant by its button: it is added as before, and the links are still there.

«Не так» looks like: the trailer of the game instead of its expansion; odd signs like `&amp;` in the names; a list without its buttons; an answer that takes much longer than before.
