# 01: Status buttons only for what is out; a double click on a folding heading

Status: in review
Complexity: complex (the core, the delivery, the bot and the web at once; 123 tests get a release date)
Blocked by: —

Spec: `../spec-1-card.md`, sections 1 (the rows of 01), 2, 3, 10 (01), 11. Idea 011 has the reasons. ADRs: none beyond the spec's. Standards: rules 2, 6, 7, 9, 10.

## What to do

1. `Pollers.released` (2.1); the guard against a broken film in `MoviePoller.list_releases`.
2. `KindInfo.not_out`, `not_out_text`, `NotReleased`, re-exported by `core.py` (at most 470 lines).
3. The guard in `_set_watched`, `_mark_started`, `_mark_dropped` (2.2).
4. `event_actions(released=…)`, the Лента, the delivery (2.3).
5. The words of a refusal in the bot, the card and the Лента (2.4).
6. The four headings in `style.css` (3).
7. The tests that fail by the guard (2.5): give their titles a date that has come.
8. Docs: `CONTEXT.md` «Вышло», rule 7, KI-106, docstrings, the code map, the tests map.

## Done when

- [x] An event of a film not out has no «Посмотрел» in «Недавно» and in the message; of a film that is out it has.
- [x] A press on an old button of a film not out changes nothing and says why, in the bot, in the card and in the Лента.
- [x] A game or a series not out cannot be started, finished or dropped by a direct request.
- [x] A double click on a folding heading of the four pages selects nothing.
- [x] No test was deleted; the full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 01 of spec section 10.

## Owner check

The session prepares the test base while the test bot is stopped: an event «Премьера перенесена» of a film not out («Жена и пёс» or «Аватар 4») and one of a film that is out and still in «Хочу» («Никто»), both undelivered. Then it starts the bot.

1. Telegram, the test bot: two messages came. The one of the film not out has «📄 Карточка» only. The other has «✅ Посмотрел» too.
2. `http://localhost:8080`, the Лента, unfold «Недавно»: the row of the film not out has only the hour. The row of the other film has «Посмотрел».
3. Open the card of the film not out: no status buttons, «Удалить» is in «⋯».
4. Double-click a folding heading, on its name and on its empty part, in the Лента, the Архив, Настройки and «Входящие»: it folds and unfolds, and no text turns blue.

«Не так» looks like: «Посмотрел» under a film that is not out; no «Посмотрел» under a film that is out; blue selected text after a double click.
