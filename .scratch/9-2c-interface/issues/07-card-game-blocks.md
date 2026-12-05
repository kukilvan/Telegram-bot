# 07: The blocks of a game — platforms, Russian, ZoG, Steam, expansions and sequels in the new look; «Открыть в IGDB»

Status: accepted
Complexity: medium (small core changes in clear places: two fields split, one field asked from IGDB; the rest is markup)
Blocked by: 06

Spec: `../spec-3-card.md`, sections 2.6, 3.3 (the IGDB row and the paragraph under the table), the rows of 7 about games and IGDB, the «Game blocks» line of 8, and 9 (the code map). Mockup: `../mockups/card-chosen.html` (the game on the phone, dark, and on the PC), with the two texts the spec keeps as today (its «Mockups» paragraph). The real IGDB answer: `../answers/igdb-game-url.json`.

Terms — `CONTEXT.md` («Мои платформы», «играю здесь», Russian in games, Steam prices, expansions and sequels). ADRs to read: 0004, 0016. Standards — rules 5, 7, 10, 11, 12.

## What to do

1. **Platforms.** `PlatformRow.label` and `detail` instead of `text` (`game_rows.platform_rows`); `cards.platform_lines` joins them with « — » for the bot as today. `PLATFORMS_HINT` = «Галочка — играю здесь». The rows in two lines; the outside row and its hint; the store links as small secondary buttons.
2. **Russian.** `russian.Line.segments` and `RussianView.segments` (each segment with its first letter capitalised; «нет», «официально нет», «нет данных» as one segment); the chips. The check moments out of the hints: `RussianView.checked` — the latest moment as words («сегодня в 14:57»), at the heading's right.
3. **ZoG.** The form in `<details class="zog">` «Изменить страницу ZoG» when a page is set, open after a refused save; open without the details when no page is set.
4. **Steam.** `SteamView.checked` apart from `caption` (the caption loses « · проверено …»); the price line big; the moment at the heading's right.
5. **Follow blocks.** `follow_block` as a block card: the hint, rows with the name and the date in two lines, «Следить» / «В списке» at the right; «Дополнения» gets the hint «Проверяю раз в неделю» and its moment at the right (`FollowBlock.checked`).
6. **IGDB address.** `GAME_QUERY` asks `url`; `GameState.igdb_url` (stored only when given, read None from an old snapshot); `SourceRef.url` for a game; «Открыть в IGDB» in the menu only for an address on `https://www.igdb.com/`.
7. **Docs** (section 9): the docstrings of `card_blocks.py`, `game_rows.py`, `russian.py`, `pollers/game_russian.py`, `price_rows.py`, `games.py`, `igdb_games.py` where their first sentence changes, then `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] A game's card draws as the mockup's game frames at 375 and 1280 px, light and dark.
- [ ] The hint of the platforms is «Галочка — играю здесь»; no line «… — проверено …» stays under a block; the moments stand at the headings' right.
- [ ] A game with a ZoG page shows «Изменить страницу ZoG»; a wrong link opens it with the error under the field.
- [ ] After a game's next check «⋯» holds «Открыть в IGDB» leading to its page on IGDB.
- [ ] The bot's card of a game reads as before.
- [ ] The tests of the «Game blocks» line of 8 pass; pyflakes clean; the code map rebuilt; the full suite green.

## Tests to add

The «Game blocks» line of spec section 8.

## Owner check

The session starts the test bot and writes the launch result in one line. A game gets its IGDB address at its next check: the session waits for the first polling pass (about a minute after the start) or names the game that already has it.

1. In the browser on the PC, `http://localhost:8080`, open «Список» → «Игры» and press a game in «Хочу». «Платформы»: the hint «Галочка — играю здесь», each platform in bold with its date under it.
2. «Русский язык»: «Текст — официально» and the like as small grey tiles; at the right of the heading a small «сегодня в …»; no long «Steam — проверено …» line.
3. For a game whose ZoG page is found: «Изменить страницу ZoG»; press it — the field with the address, «Сохранить» and «Не та игра». Type `abc` and press «Сохранить»: a red line under the field, the field stays open.
4. «Steam» (a game with prices): the price in big letters, the country under it, the time at the right of the heading. «Дополнения»: «Проверяю раз в неделю», the time at the right, «Следить» at each row.
5. Press «⋯» → «Открыть в IGDB»: the game's page on IGDB opens in a new tab.
6. In Telegram, the **test bot**: «📚 Мои тайтлы» → the same game: its card reads as before. (This step could not be walked: with `APP_URL` set the menu has no «Мои тайтлы» since stage 7.2; the owner accepted without it, the bot's line is held by the tests.)

«Не так»: the long hint about the platforms; lines «проверено …» under the blocks; the ZoG field always open on a game with a found page; no «Открыть в IGDB» after the check.
