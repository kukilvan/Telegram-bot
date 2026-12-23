# 05: An outside page closes when the owner comes back

Status: accepted
Complexity: medium
Blocked by: —

Spec: `../spec-2-trailers.md`, sections 1 (the rows of 05), 2, 11 (05), 12. ADRs: 0024, 0020–0022. Standards: rule 12.

## What to do

1. `data-outside` on every outside link of the templates (2.1).
2. `static/outside.js` by 2.2; its address with the fingerprint in `app.py`, the `<script defer>` in `base.html`.
3. For the owner's check only: the ways A and B of 2.3 on two kinds of links.
4. `WEB_HOST=0.0.0.0` in the test `.env` (never print the file), so the phone reaches the test bot at home; the PC's address for the owner. `docs/test-bot.md` says how.
5. By what the phone shows: one way stays; or the fallback (Yandex Browser), checked in the same session; or no script at all, with a note in ADR 0024 and an entry in `KNOWN_ISSUES.md` (2.3).
6. «Открыть в PlayStation Store» on the phone (2.4): write the answer into this ticket; ticket 06 reads it.
7. Rule 12 and its tests; `CONTEXT.md` («Внешняя ссылка», «Приложение со значка»); docstrings, the code map, the tests map.

## Done when

- [x] On the owner's iPhone, in the app from the icon, the page of ZoG with its video is closed after the return, by the cross and by the app switcher; or the fallback works; or the ticket says why neither can.
- [x] In an ordinary tab, on the PC and on the phone, the links open as before and nothing closes.
- [x] Only one way is left in the script.
- [x] The full suite is green but for the two known failures; pyflakes is clean.

## Tests to add

Line 05 of spec section 11.

## Owner check

The iPhone on the home Wi-Fi. The session gives the exact address (`http://192.168.…:8080`).

1. In Yandex Browser open that address and sign in (the password of the test bot). «Поделиться» → «На экран „Домой“» → «Добавить». Open the tracker by the new icon and sign in again.
2. Open the card of Grand Theft Auto VI → «Страница перевода» → play the video at the bottom of the page → the cross at the top left. The tracker is in front, there is no sound, the Dynamic Island is empty.
3. The same once more, but come back by the app switcher (swipe up from the bottom and hold).
4. The card of Hades II → «Открыть в Steam» → the cross. Then «Страница перевода» of any game again: does the page open anew?
5. A game with «Открыть в PlayStation Store»: press it. Does the store open, or the login page of the tracker?
6. In «Входящие» unfold an entry with «Пост ↗», press it and come back.
7. In Yandex Browser in an ordinary tab, and on the PC: «Страница перевода» opens in a new tab, and it stays open when you come back.

«Не так» looks like: the sound goes on; an empty white page instead of the site; the page opens twice; a link that does nothing.

On the NAS after «ОК»: step 2 in the usual icon of the tracker.

## What the phone showed (2026-12-23)

- Checked by the owner: the cross and the app switcher with way A at first, then the cross with way B (the one kept); the switcher was not asked again with B.
- «Страница перевода», the video, the cross and the app switcher: closed, no sound. Way B (`window.open(href)`, then `opener = null`) is the one kept.
- Way A (a blank window, then the address) left an empty page over the tracker behind links that an app takes.
- «Открыть в Steam»: with the script an empty page stayed after the return; without it (the NAS) the return is straight to the tracker. So the stores and «Пост ↗» are left to the link (`data-outside="app"`).
- «Открыть в PlayStation Store» opens the PS App, with no login page: ticket 06 does not change its button for that reason. It leaves an empty page on the return on the NAS too, without any script (KI-108).
