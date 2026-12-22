# 02: A press on a name copies it; the full-screen poster

Status: in review
Complexity: medium
Blocked by: —

Spec: `../spec-1-card.md`, sections 1 (the rows of 02), 4, 5, 9, 10 (02), 11. Mockup: `../mockups/card.html` (without «Трейлер», which is part 2). ADRs: 0020, 0021. Standards: rules 10, 12.

## What to do

1. The macro `copy_name`, the hidden hint and the hidden notice `#copied` in the card and the «Просмотр» (4.1).
2. The second job of `copy.js` (4.2); its head comment names both jobs and both ADRs.
3. `FULL_SIZE` (5.1); the button on the poster and the window (5.2) in the card and the «Просмотр».
4. `style.css`: the names, the notice, the window, the new tokens in both blocks.
5. Rule 12 and its tests (4.3).
6. Docs: `CONTEXT.md` «Плашка», «Карточка», «Просмотр», «Постер на весь экран»; docstrings, the code map, the tests map.
7. By hand in the browser pane: both ways of copying, the refusal (the clipboard and `execCommand` switched off in the page), a selection by a drag, Enter and Space, the notice going, the poster of a film, an anime and a game, a title without a poster.

## Done when

- [ ] Each name copies exactly itself; the year is never in it.
- [ ] The name can still be selected by hand, and that copies nothing by itself.
- [ ] The notice of a copy goes by itself and asks the server nothing.
- [ ] The large picture is asked for only when the window opens (the network log of the browser pane).
- [ ] A card drawn anew after a press still copies and still opens its poster.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 02 of spec section 10.

## Owner check

On the PC (`http://localhost:8080`), then on the phone after «ОК» (the domain):

1. Open the card of «Дюна: Часть третья» and press its name. The line «Скопировано: Дюна: Часть третья» shows at the top and goes by itself. Paste into any chat: only the name is there.
2. Press the name under it, «Dune: Part Three»: the same with that name.
3. In the Поиск open a film you do not have and press the name with the year: the year is not in the pasted text.
4. Press the poster: it opens on a dark background, whole and sharp. Close it by the cross, by a press beside it, and by Esc.
5. The same with the poster of an anime and of a game.
6. On the phone: enlarge the poster with two fingers and close it. Say whether the page stayed enlarged.
7. On the phone at home, by the home address (`http://…:8080`): a press on a name copies too.

«Не так» looks like: another text in the clipboard, a line that does not go away, a blurred poster after several seconds, a page that jumped.
