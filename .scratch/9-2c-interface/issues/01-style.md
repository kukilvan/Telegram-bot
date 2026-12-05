# 01: The style — tokens, type, cards, buttons, fields, filters, rows, head lines

Status: in review
Complexity: medium (one stylesheet rewritten and small markup touches, by an accepted mockup; many pages to walk)
Blocked by: —

Spec: `../spec-1-frame.md`, sections 1 (the rows `style.css`, `macros.html` for `search_box` and `error_line`, `manifest.webmanifest`), 2 (all of it), 3.1–3.4, 4.6, the «Style and head» line of 10, the `code-map` line of 11, and the rows of 9 about 320 px, dark theme and reduced motion. Mockups:
- `../mockups/frame-chosen.html` — the reference;
- `../mockups/frame-controls.html` — variants К1, П1, Ф1 drawn large.

Terms — `CONTEXT.md`. ADRs to read: 0004 (HTMX and CSS). Standards — rules 10, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **Tokens and type** (2.1, 2.2). Write the custom properties of both themes on `:root`, plus `color-scheme`. Use the system font stack and the sizes. Replace every colour written in the stylesheet by its token.
2. **Cards, page width, breakpoint, safe-area sides** (2.3). Restyle `.card`. Set the 760 px content width and the 40rem phone rules (keep today's rules that still hold: full-width form buttons, the filter rows scrolling sideways with the chosen chip first).
3. **Rows** (2.4). Make `.poster-small` 36×54 with 6 px corners, the name bold, the other lines grey, rows at least 56 px. `PosterSize` does not change.
4. **Focus, links, motion** (2.5).
5. **Icons** (2.6). Create `templates/icons.html` with the macro `icon(name)` and the drawings of the reference (copy the paths from `frame-chosen.html`). In this ticket it serves `error_line` and the magnifier; ticket 02 uses the rest.
6. **Buttons** (3.1). Restyle the kinds. Add the classes `secondary` and `danger-outline`. `.button-link` takes the secondary look; `.link-button` loses its underline. The secondary buttons the frame names («Выйти», «На Ленту», «Открыть Список», «Скопировать сведения») come with tickets 02 and 03.
7. **Fields** (3.2) and the magnifier in `search_box`.
8. **Filter rows** (3.3). Make the chips for `filter_row` and for Search's kind switch (`:has`), and restyle `.chip` of «Входящие».
9. **Error lines and the warning block** (3.4). Add the macro `error_line(text, link=None)` and use it for every red line of the templates. Restyle today's `.status-warning` so the warning reads as the block of 3.4 (ticket 02 moves it).
10. **Head lines and manifest** (4.6): `viewport-fit=cover`, `color-scheme`, the two `theme-color` values; the manifest's colours.
11. **Docs.** In `docs/code-map.md`, «Not Python», describe `style.css` by its tokens and the 40rem breakpoint, and add `icons.html` and the macros. Update `docs/tests-map.md` if a test module is added.

## Done when

- [ ] Every page (Лента, Список, Архив, Поиск, the card of each kind, «Входящие», Настройки, the login, a message page) shows the colours, type, cards, buttons, fields and chips of the reference, in both themes, at 375 and 1280 px.
- [ ] No hard-coded colour is left in `style.css` outside the token blocks.
- [ ] No control under 44 px, no sideways scroll of the page at 320 px (the filter rows scroll inside themselves).
- [ ] Native controls are dark in the dark theme.
- [ ] The tests of the «Style and head» line of spec section 10 pass; pyflakes clean; code map rebuilt; the full suite green.

## Tests to add

The «Style and head» line of spec section 10: the head lines, the manifest's colours, no `style=` or `<style>` in the templates, every token in both themes, the CSP unchanged.

## Owner check

The session starts the test bot and writes the launch result in one line. In the browser on the PC, `http://localhost:8080`, signed in:

1. Open each page from the menu (it is still at the top: the new menu is ticket 02) and a card of a title. Check what should be:
   - the page is soft grey;
   - the blocks are white cards with rounded corners;
   - buttons are blue with rounded corners;
   - fields are grey;
   - the filters of Список and Архив are «таблетки», the chosen one blue;
   - posters in the rows are smaller.
2. In Windows, turn on the dark theme (Параметры → Персонализация → Цвета → «Тёмный»), reload the page. The page and the cards are dark, the text light, the buttons light blue with dark text.
3. Narrow the browser window to the width of a phone (or press F12 and pick a phone). Nothing sticks out to the right; the filter rows scroll sideways with a finger or the mouse wheel.

«Не так»: a page left in the old colours, white text on light blue, a field or a list that is white in the dark theme, a page that scrolls sideways.

## Decided while building

- A focused field shows the accent border and the ring of 3.2 (the mockup), without the second outline of 2.5; its outline is transparent, for a forced-colours mode.
- Search has its own form, not `search_box`: both put the magnifier in through the macro `search_field`.
- `error_line` also takes `id`, for the ZoG field that its line describes.
