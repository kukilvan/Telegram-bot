# 12: The look («Просмотр») — a suggestion's page before adding, «Добавить в список» back to the Поиск

Status: open
Complexity: complex (a new facade method with the facade's lines freed first, a part per kind from the pollers, a new page in the card's look)
Blocked by: 11

Spec: `../spec-5-search.md`. This ticket needs these sections of it:
- 1 (the rows of 12);
- 3.2 (the link to the look);
- 4;
- 5.1 (`from=preview`);
- 6 (the look);
- 7 (the rows of the look);
- the «look» line of 8;
- 9 («Просмотр», code map).

Mockups: `../mockups/search-chosen.html`, part 2 «Страница просмотра» and the dark look.

Terms come from `CONTEXT.md` («Поиск», «Карточка»). ADRs to read: 0004. Standards: rules 2, 3, 5, 6 and 12. Read the card's spec 3, sections 2.3, 2.5, 2.6 and 6, for the cover, the fold and the platform rows.

## What to do

1. **The facade first**: free at least four lines of `core.py` without moving a rule in or raising the limit (4.2). Then add `preview(kind, external_id)`.
2. **The core**:
   - `previews.preview` (new);
   - `TitlePreview` and `PreviewPart` in `results.py`;
   - `Poller.preview_part(snapshot, today)` for the film, series, anime and game pollers, by the table of 4.2;
   - the platform rows from the card's own pure function (rule 5).
3. **The web**:
   - `search_preview.py` (new; route `search_preview`), with the 303 to the card of a title in the list and the failures of 4.4;
   - `card_blocks.source_link` takes a `SourceRef`;
   - the main part of a suggestion row not in the list links to the look;
   - the add form of the look sends `from=preview`, so `search.py` answers with a 303 to the search (5.1).
4. **Templates**: `search_preview.html`: the back bar, the head card with the cover, the description with «Ещё» and «Открыть в …», the part card, «Добавить в список».
5. **`style.css`**: the look (section 6).
6. **Docs** (section 9):
   - `CONTEXT.md` «Просмотр»;
   - the docstrings of `search_preview.py`, `previews.py`, `results.py`, the pollers and `card_blocks.py`, then `tools\code_map.py`;
   - «Not Python» of the code map;
   - `docs/tests-map.md`.

## Done when

- [ ] A press on a suggestion not in the list opens its look: the cover, the description, «Выход» or «Платформы», and «Открыть в TMDb / Shikimori / IGDB».
- [ ] The look of a title in the list leads to its card.
- [ ] «Добавить в список» adds and returns to the Поиск with the same suggestions, the notice, and «Убрать» at the row.
- [ ] «‹ Поиск» returns to the same suggestions.
- [ ] A source that failed or knows nothing shows the error card with «Назад к поиску».
- [ ] `core.py` stays within 470 lines.
- [ ] The tests of the «look» line of spec 8 pass. pyflakes is clean, the code map is rebuilt, and the full suite is green.

## Tests to add

The «look» line of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. On the phone, open «Поиск», choose «Фильмы» and type «дюна». Press the name of a film you do not have (not the button).
   - A page opens with «‹ Поиск» at the top.
   - The picture is large, over a blurred band.
   - Under it: the name, the original name with the year, the genres, then the description and «Открыть в TMDb».
   - Then the card «Выход» with «В кино — …» and «Дома — …».
   - At the bottom: «Добавить в список».
2. Press «‹ Поиск»: the same rows come back.
3. Open the same film again and press «Добавить в список».
   - You are back in the Поиск with «Добавлено в список: «…»».
   - That row has «✓ В списке · Хочу посмотреть» and «Убрать».
   - Press «Убрать» to take it back.
4. Choose «Сериалы», type «дюна» and open a series: «Выход» says how many seasons there are and whether it is still going.
5. Choose «Игры», type «hollow» and open a game.
   - The card «Платформы» lists the platforms with their dates.
   - «Открыть в IGDB» opens the game's page.

«Не так» looks like:
- the card of the title opening instead of the look for a title you do not have;
- the title appearing in «Список» before «Добавить в список»;
- «Добавить в список» opening the card;
- an empty page or a red error when the source works.
