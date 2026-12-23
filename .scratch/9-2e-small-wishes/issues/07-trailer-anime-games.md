# 07: «Трейлер» in the card: anime and games

Status: in review
Complexity: medium
Blocked by: 06

Spec: `../spec-2-trailers.md`, sections 1 (the rows of 07), 4.3, 4.4, 5.2, 11 (07), 12. Real answers: `../answers/shikimori-entries.json`, `igdb-games.json`. Standards: rules 5, 7, 9.

## What to do

1. The pure `sources/shikimori_videos` (4.3) and `sources/igdb_videos` (4.4).
2. The request of the videos in `ShikimoriClient`; the query for `/games` of IGDB, at once.
3. `trailers` and `TRAILERS_PER_REQUEST` of `ShikimoriAnimeSource` and `IgdbGameSource`; without the keys of IGDB nothing is asked.
4. Docs: «External services» of `PROJECT_CONTEXT.md`; docstrings, the code map, the tests map.

## Done when

- [ ] An anime opens the studio's own video of the season to watch next, never a fan's dub.
- [ ] A game opens the trailer by the table of 4.4; with nothing that fits — the search.
- [ ] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 07 of spec section 11.

## Owner check

`http://localhost:8080`, on the PC. After opening a card wait a second before the press.

1. The card of «Магическая битва», the first three seasons marked: «Трейлер» opens the video of season 4 on the channel of TOHO animation.
2. The card of «Ванпанчмен» without marks: the first trailer of season 1.
3. The card of «Ван-Пис»: the search with «Ван-Пис сезон 1 трейлер».
4. The card of Grand Theft Auto VI: «Launch Trailer» of Rockstar Games. The card of Hades II: the trailer of its release.
5. The card of God of War Laufey: the newest trailer of PlayStation.
6. The card of either game «Dispatch» without a date: the search.

«Не так» looks like: a video in Russian by a fan team; a developer's diary or an advertisement instead of the trailer; another season.
