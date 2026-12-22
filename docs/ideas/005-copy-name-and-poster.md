# Idea 005: copy a title's name by a press, the poster on the full screen

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e)
Added: 2026-12-14

## Why

- The owner takes a title's name elsewhere: to search for it on other sites and to send it to someone. Today the name has to be selected by hand, which is awkward on a phone.
- The poster of the card is small (150×225 on the PC, 100×150 on the phone). The owner wants to look at it large and in good quality.

## Scenario

Copying:
1. The owner opens the card of a title, or the «Просмотр» of a suggestion.
2. They press the name. The notice at the top says «Скопировано: Дюна».
3. They paste it on another site or into a chat: exactly «Дюна», nothing more.
4. They press the original name under it: «Скопировано: Dune».

The poster:
1. On the same two pages the owner presses the large poster.
2. It opens over the whole screen on a dark background, the whole picture fitted to the screen, in the largest size its source has.
3. On the phone they can enlarge it with two fingers.
4. They close it with the cross, by a press anywhere or with Esc, and are on the same page at the same place.

## Behaviour

Copying, in the card and the «Просмотр»:
- Two things can be pressed, each copies itself: the name (`<h1>`) and the original name when the page shows one. The year is never copied: in the «Просмотр» the line is «<original> · <year>», and only the original name in it can be pressed.
- No icon and no new words on the page: it looks as it does now. With a mouse: the hand cursor and a slight highlight of the name under it. With the keyboard: the name takes the focus, Enter and Space copy. A screen reader hears that the press copies (words by the spec).
- Done: the usual floating notice (glossary «Плашка») «Скопировано: <name>». It goes as every notice does and moves nothing. A second press replaces the notice, never adds one.
- Refused by the browser: the notice says «Не скопировалось — выделите название и скопируйте вручную». The name must stay selectable by mouse and finger.

The poster, in the card and the «Просмотр»:
- The large poster can be pressed. With a mouse the cursor shows it; its accessible name is «Открыть постер».
- The window holds the picture and the cross only (accessible name «Закрыть»), over the whole page, the menu included. The picture keeps its proportions and is never cut.
- The picture is the largest file of the source and is asked for only when the window opens. Until it comes, the poster already on the page is shown stretched to the same place, so the window is never empty.
- A title without a poster: the place with the kind's icon cannot be pressed.

## What changes in existing behaviour

- The name, the original name and the large poster of the card and the «Просмотр» do nothing today when pressed; now they do. Nothing else on these pages moves.
- `copy.js` gets its second job. ADR 0020 and rule 12 of `docs/coding-standards.md` ask for an ADR for that: ADR 0021, written with this idea.
- The blurred cover behind the poster stays as it is and is not pressed.

## Data and external services

- No new data, no migration, no key, no `.env` name, nothing for `docs/nas-changes.md`.
- The same picture sites as now (`img-src` already allows them); the browser takes the picture straight from them. Sizes, checked by one request each on 2026-12-14:

| Source | The card now | The largest | Example |
|---|---|---|---|
| TMDb | `w342`, 342×513, 37 KB | `original`, 2000×3000, 0.9 MB (`w780`: 780×1170, 156 KB) | `/pB8BM7pdSp6B6Ih7QZ4DrQ3PmJK.jpg` |
| IGDB | `t_cover_big_2x`, 528×704, 72 KB | `t_original`, 1170×1559, 0.66 MB (`t_1080p`: 811×1080, 157 KB) | `co1wyy` |
| Shikimori | the stored `originalUrl` | the same file: it is the largest already | — |

## Edge cases

- The home address is plain `http`, where `navigator.clipboard` does not exist: the old way of `copy.js` works there. Both ways are checked by hand.
- A name with quotes, «&», an emoji or a very long name is copied as it stands, with no spaces or line breaks around it; a long name in the notice wraps or is cut (the spec).
- The original name equals the name: one name on the page, as now.
- The large file does not load (no network, the size is missing): the stretched small poster stays, no broken-image mark and no error text.
- A press on the card that draws it again (a season, a status): names and poster work in the new card as well.
- Two fingers on the open poster must not count as the press that closes it; after closing the page should not stay enlarged (the spec looks at what an iPhone does).
- The «back» gesture of a phone while the poster is open may leave the card instead of closing the poster: without a script of our own it is the browser's choice. The spec checks it and tells the owner.
- A browser without popovers: the page must stay usable, and the large file must not load by itself.
- Scripts off or not loaded: a press on a name does nothing; the poster still opens.

## Out of scope

- Rows of the Лента, the Список, the Поиск, the Архив and «Входящие»: a press there opens the card or the «Просмотр», as now. Names inside the card (seasons, films of a franchise, sequels) are not copied either.
- The bot: its messages and posters stay.
- A copy icon at the name, the year in the copied text, a button to download the poster or to open its file, the name under the open poster, going from one poster to the next.

## Decisions

With the owner:
- The card and the «Просмотр» only, for both presses (over the rows of the lists too, where it would compete with opening the card).
- Each name copies itself, without the year (over «Дюна 2021» and over the large name only).
- No copy icon (over a pale icon at the name, which the agent proposed); the answer is the notice (over a check mark at the name).
- The open poster has the picture and the cross only (over «Открыть оригинал» and over a caption).
- Now, before 9.2d, in a stage of its own: 9.2d waits for about 50 closed posts. The owner adds more ideas first, then starts the stage.

By the agent:
- The largest file and not a middle one: the owner asked for good quality, and 780 px are fewer than the 1170 an iPhone screen has across. The weight is paid only at a press.
- The poster is an HTML popover without a script, like the menu «⋯» and the window of the error text (ADR 0004, 0020).
- Copying extends `copy.js` and not a second script (ADR 0021): both ways of copying are there already.

## Owner check

On the test bot's web, PC and phone:
1. The card of a film with two names: press each, paste into a chat; the text is exact and the notice names it.
2. The same in the «Просмотр» of a film not in the list; the year is not in the text.
3. The posters of a film, an anime and a game: press, the picture is sharp and whole; close it by the cross, by a press beside it and by Esc.
4. On the phone: enlarge with two fingers, close, the page is as it was.
5. After «ОК», on the NAS: copying by the domain (`https`) and at the home address (`http`).

## Tests

- The address of the largest picture for a TMDb name, an IGDB address, a Shikimori address (moved to the site of the setting) and no poster.
- The card and the «Просмотр»: both names can be pressed and carry exactly the name (special characters escaped); one when they are equal; the year stands outside.
- The poster's button and window are there with a poster and absent without one; the large picture is marked to load late, and a page that was only opened does not ask for it.
- The rows of the five lists have neither.
- Rule 12 as ADR 0021 changes it: still two scripts, no inline script, `copy.js` sends and stores nothing.
- By hand in a browser (the suite has none): copying over `https` and `http`, the refusal text, the popover on an iPhone.

## Open questions for the stage

- How the notice of a copy is shown: today it comes from the server, and HTMX takes it away through `/notice-seen`. It must look and go the same when a script shows it, with no request if possible.
- Whether a button inside `<h1>` stays selectable in Safari and Firefox, or the name is marked another way.
- Whether `loading="lazy"` inside a closed popover really keeps the large file from loading in Chrome, Edge and Safari.
- Whether `t_original` of IGDB is a documented size that every cover has; else `t_1080p`.
