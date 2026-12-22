# Idea 006: films of a franchise and the follow lists lead to their titles

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e)
Added: 2026-12-14

## Why

- The card of an anime lists «Фильмы франшизы», but a film there is plain text: to open it or to add it, the owner goes to the Список or the Поиск and types its name.
- The names in «Продолжения» and «Дополнения» are plain text too: what a title is can be seen only after «Следить».

## Scenario

A film of an anime:
1. The owner opens the card of «Магическая битва». In «Фильмы франшизы» the film «Магическая битва 0. Фильм» has «✓ В списке · Посмотрел» under it and «›» at the right.
2. They press the row: the card of the film opens. Its back bar says «‹ Магическая битва» and leads back to the anime.
3. The film is not in the list: the same press opens the Поиск with «Фильмы» chosen, the film's name in the field and the suggestions already there. They add it with «+» or look at it first, and return by «‹ Магическая битва».

A sequel or an expansion:
1. In «Продолжения» or «Дополнения» of a film or a game the owner presses a name.
2. The title is in the list: its card opens. It is not: its «Просмотр» opens, with the back bar «‹ <name of the card>».
3. «Добавить в список» there adds it and opens the card they came from: the notice «Добавлено в список: «…»», and the row says «В списке».

## Behaviour

«Фильмы франшизы» (anime):
- The whole row is one link, with «›» at the right, as a row of the Поиск.
- Under the name, as now: the year, «анонсирован» for a film that is not out. New: «✓ В списке · <status>» when the film is in the list, in any status, the archive included; the words and the look of the Поиск.
- In the list: the link leads to the card of that movie title.
- Not in the list: to the Поиск, `kind=movie` and `q=` the film's name as the card shows it (the route and its parameters exist).

How a film is known in the list: among the titles of the kind «фильм», the same name (compared as `name_key` does: no case, no punctuation) and the same year. Nothing is asked from a source. No match — the Поиск opens, and there the film, if it is in the list under another name, has its «✓ В списке» and leads to its card.

«Продолжения» and «Дополнения» (a watched film, a game):
- The name with its date is a link: to the card when the title is in the list, else to its «Просмотр» (`/search/preview` with the kind of the card and the id of the row).
- «Следить» and «В списке» at the right stay as they are.

The back bar:
- A card, a «Просмотр» or the Поиск opened by one of these links (and by «В списке») says «‹ <name of the card it was opened from>» and leads there. A long name is cut with «…».
- The Поиск has no back bar today; it gets one only when opened from a card. It stays while the owner types another name, changes the kind or opens a suggestion and returns.
- A «Просмотр» opened from that Поиск keeps «‹ Поиск», as now, and the Поиск it returns to still has its «‹ <name>».
- Going back does not loop: the anime opened by «‹ Магическая битва» has its usual back bar («‹ Список», «‹ Архив»), not «‹ <film>».

## What changes in existing behaviour

- The rows of «Фильмы франшизы» and the names of the follow lists do nothing today when pressed; now they are links.
- The back bar of a card opened from another card says «‹ Список» or «‹ Архив» today; now the card it came from. The rule «a card is not one of the pages to go back to» (`BACK_PAGES` in `app/web/card.py`, the glossary's «Карточка» and «Просмотр») changes.
- The add from a «Просмотр» opened from a card goes back to the card, not to the Поиск.
- The Поиск remembers «Фильмы» as the kind of the last search, as after any search.
- No ADR is contradicted.

## Data and external services

- No new data, no migration, no key, no `.env` name, nothing for `docs/nas-changes.md`.
- No new requests by themselves: the Поиск and the «Просмотр» ask their source as now, only after a press.
- Checked on 2026-12-14 on TMDb's search (`language=ru-RU`) with the six films of the test base, by the names Shikimori gives:

| Name in the card | TMDb |
|---|---|
| Созданный в Бездне: Начало путешествия (2019) | one result, same name and date (526426) |
| Созданный в Бездне: Блуждающие сумерки (2019) | one result, same name and date (526429) |
| Созданный в Бездне: Рассвет глубокой души (2020) | one result, same name and date (573730) |
| Созданный в Бездне: Тайна пробуждения (2026) | one result, same name and date (1526917) |
| Магическая битва 0. Фильм (2021) | one result, same name and date (810693) |
| Созданный в бездне: Тайна пробуждения. Часть 2 (no date) | nothing: TMDb does not know it yet |

## Edge cases

- TMDb does not know the film: the Поиск says «Ничего не нашлось по запросу «…»…», the owner can shorten the name.
- A film without a date (announced): no year to compare, so it counts as in the list only when the name is the same and the title in the list has no year either (the spec decides whether the name alone is enough).
- Two films of the list with the same name and year: no «✓», the press opens the Поиск.
- A film whose year differs by one between the sources (a premiere at the end of December): no match, the Поиск opens (the spec may allow one year).
- The name is longer than the field takes (100 characters): cut, as any search.
- The film was deleted from the list while the card was open: the press opens the usual page of a title that is gone; the card drawn anew leads to the Поиск.
- The card the back bar names was deleted: the usual page of a title that is gone.
- The name of a card in the address must never become a link to another site or markup: the address carries the number of the title, and the name comes from the base.
- A press on the card that draws it again (a season, a score): the links and the back bar stay.
- No network or no source: the Поиск and the «Просмотр» show their usual errors, with the way back.
- The same press twice: the links change nothing by themselves.

## Out of scope

- The bot: its messages and its card stay text.
- The Лента: the row of an announced film leads to the anime, as now.
- The seasons of an anime or a series: not links.
- Adding a film right from the card of the anime, without the Поиск.
- The line «Дополнение к игре «…»» of an expansion keeps its link; only its way back follows the new rule, if the spec finds it costs nothing.
- Fewer messages when a film is both in an anime and a title of its own: each still reports for itself, as now.

## Decisions

With the owner:
- The Поиск opens in «Фильмы», not in «Аниме»: an anime is known by every film of its franchise (KI-2), so the Поиск of anime would lead back to the same card.
- The row has «›» and the status (over «›» alone and over the name as a coloured link).
- «Продолжения» and «Дополнения» as well (the agent proposed the films only).
- «‹» leads back to the card, from another card and from the Поиск alike.
- After «Добавить в список» of such a «Просмотр» — the card it was opened from (over the card of the added title).
- In stage 9.2e, beside idea 005.

By the agent:
- A film is matched by name and year: Shikimori gives a MAL id and TMDb its own number, and nothing here joins them. A wrong «В списке» is worse than a missing one, so a doubt means the Поиск.
- A sequel or an expansion opens the «Просмотр» and not the Поиск: its number at the source is known, so there is nothing to search for.
- The page a card was opened from is carried in the address, not read from the `Referer`: else the two cards would lead to each other for ever.

## Owner check

On the test bot's web, PC and phone:
1. The card of «Магическая битва»: press the film, the Поиск opens with «Фильмы», the name and the suggestion; add it; «‹ Магическая битва».
2. The film's row now says «✓ В списке · …»; press it, the film's card opens; «‹ Магическая битва» leads back, and there «‹» leads to the Список.
3. The card of «Созданный в Бездне»: the announced part 2 opens the Поиск that found nothing, with the way back.
4. A watched film with «Продолжения» and a game with «Дополнения»: press a name, look, add; the card comes back with «В списке» in the row.
5. A card opened from the Лента, the Список and the Поиск has the back bar it had before.

## Tests

- The match of a film: the same name and year; other case and punctuation; another year; no year; two matches; a title of another kind with the same name; a title in the archive.
- The card of an anime: the row's link and «✓ В списке · <status>» with a match, the address of the Поиск without one (a name with «&», quotes and Cyrillic encoded).
- The follow lists: the name's link for a title in the list and for one that is not; «Следить» still works.
- The back bar: from a card to a card, to the Поиск and to the «Просмотр»; no loop; a number that is no title, is deleted or is malformed falls back to today's rule; the old pages unchanged.
- The Поиск keeps the way back through typing, a change of the kind and a «Просмотр»; without it there is no back bar.
- The add from a «Просмотр» opened from a card: the card with the notice; a failed add goes back to the «Просмотр».

## Open questions for the stage

- How the Поиск opened from a card and from an item of «Входящие» live together (only one of them can be the origin).
- Whether the back bar of the anime can remember the page it was itself opened from (the Список with its filters), or returns to the plain Список.
- The whole row or the name alone as the link in the follow lists, which have a button at the right: a link must not hold a button.
