# 06: «Трейлер» in the card: films and series; «Обзоры» of a game

Status: in review
Complexity: complex
Blocked by: 05

Spec: `../spec-2-trailers.md`, sections 1 (the rows of 06), 3, 4.1, 4.2, 5, 6, 8, 11 (06), 12; 2.4 if ticket 05 found the login page. Mockup: `../mockups/card.html`. Real answers: `../answers/tmdb-movies.json`, `tmdb-series.json`. ADRs: 0004, 0013. Standards: rules 1, 5, 7, 9, 10.

## What to do

1. The pure `videos` (section 3) and `sources/tmdb_videos` (4.1, 4.2).
2. The requests in `TMDbProvider`, at once; `trailers` and `TRAILERS_PER_REQUEST` of the two TMDb sources (5.2).
3. `trailers.py`: the subject of a title, the season to watch next, the packs, the day in memory, `links` (5.1, 5.2). A source without the method counts as «none».
4. `TitleCard.videos`, `Listing`, `Tracker.trailer_link` (5.3). `core.py` stays within 470 lines.
5. The row of the head card, the fragment `trailer_link.html`, the route `card_trailer` (section 6), the style.
6. If ticket 05 found the login page behind «Открыть в PlayStation Store»: its button in the same way (2.4).
7. Docs: `CONTEXT.md` («Трейлер», «Обзоры», «Карточка»), rule 7, «External services» of `PROJECT_CONTEXT.md`; docstrings, the code map, the tests map.

From ticket 05: a link that an app of the phone takes gets `data-outside="app"`. Check on the iPhone whether «Трейлер» opens the YouTube app; if it does and an empty page stays after the return, mark it so. KI-108: with the owner, whether the address of the store itself (spec 2.4) takes the empty page away.

## Done when

- [ ] «Трейлер» stands in the card of every title and always leads to YouTube.
- [ ] A film and a series with an official trailer open the video itself.
- [ ] «Обзоры» stands only in the card of a game that is out.
- [ ] The card is on the screen before the source is asked; a source that is down changes nothing the owner sees.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 06 of spec section 11.

## Owner check

`http://localhost:8080`, on the PC. After opening a card wait a second before the press.

1. The card of «Дюна: Часть третья» → «Трейлер» under the description: the official trailer opens in a new tab, the card stays in its own.
2. The card of «Во все тяжкие» → «Трейлер»: the search of YouTube with «Во все тяжкие сезон 5 трейлер».
3. The card of «Гангстерленд», no season marked: the trailer of season 1. Mark season 1, wait a second, press again: the trailer of season 2. Take the mark off.
4. The card of Hades II: «Трейлер» and «Обзоры»; both open the search for now, «Обзоры» with «Hades II обзор».
5. The card of The Witcher IV: «Трейлер» alone.
6. On the iPhone, in the icon of ticket 05: the card of «Дюна: Часть третья» → «Трейлер» → play → come back: the video is closed (if YouTube opened in its own app, that app stays, this is right).

«Не так» looks like: the login page of the tracker instead of YouTube; a trailer of another film or season; a card that opens slower than before; a row that jumps.

## Done by the session (2026-12-23)

- `Tracker.trailer_link` gives `None` for a failure and a silence too, not only for a title that is gone: the route answers 204 to all three (spec 6.2).
- On the iPhone «Трейлер» opens the YouTube app and an empty page stayed after the return: both buttons are `data-outside="app"`.
- Item 6: no login page (ticket 05), but KI-108 went away with the store's own address, so the button is done by spec 2.4 for that reason.
