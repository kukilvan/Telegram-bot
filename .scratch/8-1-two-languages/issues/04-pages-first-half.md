# 04: Pages, first half: the frame, the login, Лента, Список, Архив, Поиск

Status: in review
Complexity: medium
Blocked by: 01

Spec: `../spec.md`, sections 3, 3.2 (`copy.js`, the manifest), 6, 7, 8.1, 8.2, 10. ADRs: 0020 (the interface), 0004 and rule 12 (no new script). Words: `docs/english-texts.md`.

After this ticket the frame, the login, «Лента», «Список», «Архив», «Поиск», «Просмотр» and the error pages speak the language of now. The card, «Входящие» and Settings are ticket 05.

## What to do

1. Templates: `base.html` (`<html lang>`, the title, the app name, the manifest of the language), `menu.html`, `macros.html`, `login.html`, `feed.html`, `feed_body.html`, `title_list.html`, `title_list_results.html`, `delete_bar.html`, `delete_confirm.html`, `delete_question.html`, `archive.html`, `archive_results.html`, `search.html`, `search_card.html`, `search_preview.html`, `kind_note.html`, `message.html`, `failed.html`, `refused.html`, `telegram_note.html`, `title_gone.html`. Hidden labels for screen readers included.
2. Modules: `web/app.py`, `hosts.py`, `frame.py`, `pages.py`, `faults.py` (the error details), `menu.py`, `status_line.py`, `feed.py`, `title_list.py`, `title_rows.py`, `filters.py`, `list_filters.py`, `archive.py`, `archive_filters.py`, `archive_groups.py`, `search.py`, `search_preview.py`, `recent_adds.py`, `score_choices.py`, `tracker/preview_parts.py`, `tracker/pollers/game.py` (the word after the name of an expansion). Order by name, search and the merging of genres work on names and stay as they are; genres stay Russian until 8.2.
3. `static/copy.js` holds its four texts in both languages and picks by `document.documentElement.lang`; no new script, no text in attributes.
4. A second file `static/manifest.en.webmanifest` («Release tracker», «Tracker»); the page links the one of its language.
5. **KI-103** (spec 6): the hidden box `list-filters-open` becomes a `<details>` whose `<summary>` is the filter icon; the panel shown by `.search-card:has(#list-filters-open[open])`, always shown on the PC. It stays open while the filters change. If it does not hold on the phone width, KI-103 stays open and says why; the ticket goes on.
6. Long English words wrap or are cut as the Russian ones are; no sideways scroll at 375 px.
7. Take these files out of the list «not yet done»; new words to `docs/english-texts.md`.

## Done when

- [ ] Every page of this ticket, its empty states, notices, popovers and answers to HTMX are English, with no Russian letter but the data of the titles.
- [ ] `<html lang>` follows the language; an installed app keeps its name.
- [ ] Enter and Space open the filter panel on the phone width, a press too; the panel stays open while the filters change; the PC is as before (or KI-103 says why not).
- [ ] No sideways scroll at 375 px in either language.
- [ ] The Russian did not change by a letter; only markup tests of the filter box changed; the full suite is green but for the two known failures.

## Tests to add

The pages, the login, the errors and the answers to a press in English with titles that have English names; `copy.js` in the static test; the manifest of each language; the `<details>` of the filters.

## Owner check

`APP_LANGUAGE=en` is in the PC's `.env`. `http://localhost:8080`.

1. Sign out: the login page is English; a wrong password says so in English.
2. «Feed», «List», «Archive», «Search»: headings, buttons, filters, dates, empty cards are English. The names of the titles and genres stay Russian — expected.
3. In «Search» type a name, open a result not in the list: «Preview» is English.
4. Narrow the browser window to a phone width (or the phone if it reaches the PC): words fit, nothing scrolls sideways. On «List» press Tab to the filter icon, press Enter: the panel opens.
5. The card, «Inbox» and Settings are still partly Russian — expected.

«Не так» looks like: a Russian word of the interface; a word that runs out of its button; a panel that closes when a filter is pressed.

Russian is checked after «ОК» and the update on the NAS: the pages as before, the filter panel opens.

## For the session

Look at every page of this ticket on the phone width and on the PC in English before the owner does. Read the table of `tools/texts.py` once more, apart from the code (spec 8.2).
