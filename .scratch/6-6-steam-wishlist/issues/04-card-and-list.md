# 04: «В желаемое Steam», the mark and the filter

Status: in review
Complexity: medium
Blocked by: 02

Spec: `../spec.md`, sections 4.4, 7, 9, 10, 11. Mockups: `../mockups/card.html` (variant А), `list.html`. ADRs: 0023, 0020, 0021.

## What to do

1. `wishlist_store.marks`: one read of the rows serves a page; none until a wishlist was read once for the saved profile (4.4).
2. One pure rule «can be wished» in `game_rows`, asked by the card and the filter (section 7); `TitleSummary.can_wish`, `Poller.list_wishable`.
3. The card, «Платформы»: «В желаемое Steam», or «Открыть в Steam» with the line «✓ В вишлисте Steam» under the links.
4. The Список: the row «Вишлист Steam» after «Выход», «Все» and «Нет в вишлисте Steam» with its count, the chip, `wishlist=no`; hidden when nothing can be wished and it is not chosen; kept by the search, the choosing and the deletion.
5. No new script. Docs: `CONTEXT.md` («Список», «Карточка»); docstrings, the code map, the tests map.

## Done when

- [ ] The filter lists exactly the games whose card has «В желаемое Steam».
- [ ] Without a profile the card and the Список are byte for byte as before.
- [ ] A hidden wishlist or a failure after a read leaves the marks as they were.
- [ ] Both themes, phone and PC width.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Section 10: the card and the filter by one table of cases for the rule; the marks by the Steam number and by the IGDB number; both pages without a profile.

## Owner check

`http://localhost:8080`, the profile set and read.

1. «Список» → «Вишлист Steam» → «Нет в вишлисте Steam»: only games of «Хочу поиграть» with a Steam page that the wishlist lacks.
2. Open one of them → «В желаемое Steam»: its page in Steam opens. Press «Добавить в желаемое» there.
3. Настройки → «Игры» → «Проверить сейчас». The card now says «Открыть в Steam» and «✓ В вишлисте Steam»; the game has left the filter.
4. The card of a game of the wishlist has the mark in any status.
5. On the phone (over the home Wi-Fi, `docs/test-bot.md`, «The phone at home», or on the NAS after «ОК»): «В желаемое Steam» opens Steam, and no empty page is left after coming back.
6. Clear «Профиль Steam»: the mark, the button and the filter are gone, the games stay. Paste the link again.

«Не так» looks like: a game of the wishlist in the filter; the button for a game without ПК in «Мои платформы»; the filter's count unlike its list.
