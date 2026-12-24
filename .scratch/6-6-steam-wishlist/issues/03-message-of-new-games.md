# 03: The message of new games and «Убрать»

Status: in review
Complexity: medium
Blocked by: 02

Spec: `../spec.md`, sections 2 (`take_out_title`), 5.2, 5.4, 5.5, 9, 10, 11. Mockup: `../mockups/bot.html`.

## What to do

1. Several `wishlist_added` waiting together make one message, at most 10 games, the rest in the next ones; a line «• <name>» a game (5.2).
2. `Action` gets `beside`; `actions_markup` makes the rows by it: «📄 <name>», «🗑 Убрать» a game. Other messages look as before.
3. The message is one of its own, never a line of a summary, and keeps the hours of the rules; «Сводка сейчас» sends it so too. `is_report` splits: a login report ignores the hours, both types stand apart from the summary.
4. «🗑 Убрать» and `take_out_title` (5.4): delete and `declined` with the status checked in the write session; the row goes, the answer message; the popups for another status, a game gone, a failure.
5. The sample «Игра из вишлиста Steam» (5.5).
6. Docs: `CONTEXT.md` («Сводка»); docstrings, the code map, the tests map.

## Done when

- [ ] 1 game — the text and the buttons of 5.2; 11 games — two messages, 10 and 1.
- [ ] On a work day the message comes at the summary hour beside the summary, and takes none of its 10 buttons.
- [ ] «Убрать» works only in «Хочу поиграть»; a removed game is not added again.
- [ ] Every other message keeps its buttons as they were.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 10: the folding by 10 and the rows of buttons; apart from the summary on a work day, in the quiet hours and by «Сводка сейчас»; «Убрать» done, not in «Хочу поиграть», gone, failed; the sample; the buttons of the other messages.

## Owner check

The test bot, the profile set.

1. Put two games the tracker does not have into the Steam wishlist. Настройки → «Игры» → «Проверить сейчас».
2. In the bot («📋 Сводка сейчас» if the message is held): one message with two names and two rows «📄 <name>» · «🗑 Убрать».
3. «Убрать» of the first: its row goes, «Убрал «<name>», из вишлиста больше не добавлю».
4. The card of the second: set «Играю», then press its «Убрать» in the message: a popup «Игра уже не в «Хочу поиграть». Удалить её можно в карточке», nothing changes.
5. «Проверить сейчас» again: the removed game does not come back.

«Не так» looks like: the two games as lines of a summary; all four buttons in one column; a game in «Играю» removed.

The sample of «Тестовое событие» shows only without `APP_URL` (chat mode), so tests cover it.
