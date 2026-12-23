# 09: The posters of anime come small from the tracker itself

Status: in review
Complexity: complex
Blocked by: —

Spec: `../spec-3-sections.md`, sections 2 (the posters), 3, 8, 9, 10 (09), 11. ADRs: 0025, 0004, 0013. Standards: rules 4, 7, 10, 11. KI-110, KI-21.

## What to do

1. `pillow` in `requirements.txt` and `requirements.lock` (3.4); into `.venv` too.
2. `app/providers/shikimori_pictures.py`: one picture of Shikimori (3.3).
3. `app/web/small_posters.py`: the route, the shrinking, the memory of results and failures (3.2, 3.3).
4. `picture_address` in `app/web/posters.py`, the global `poster_url` of the templates (3.1); the wiring in `create_web_app` and `app/main.py`, the client closed at the stop.
5. `protect_requests`: `no-store` only where the answer has no `Cache-Control` of its own.
6. Docs of section 11 for this ticket.
7. After «ОК» and the update of the NAS: the measurement of section 8, written under «After» in the spec.

## Done when

- [x] The Лента, the Список, the Архив, the Поиск, «Входящие» and the card show the posters of anime from `/poster/…`; the full-screen poster and the bot — from Shikimori as before.
- [x] Opened again, a section asks for none of them (checked in Edge; the browser pane keeps nothing of a local address, so it loads them each time).
- [x] With Shikimori unreachable the pages open as fast, with icons.
- [x] The image builds and starts; the full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 09 of spec section 10.

## Owner check

`http://localhost:8080`, on the PC.

1. Список → «Аниме»: every row has its poster, as sharp as before.
2. The card of «Ван-Пис»: the poster and the blurred background are there. A press on the poster: the large one, sharp.
3. Поиск → «Аниме» → «Магическая битва»: the suggestions have posters.
4. In the test bot: the card of an anime comes with its poster.

«Не так» looks like: 🎌 in place of a poster that was there; a blurred or squeezed poster; a page that waits.

On the NAS after «ОК», on the iPhone, from the icon: go through all six sections twice; the second time the Лента and the Список come as fast as the others. The same with Wi-Fi off.
