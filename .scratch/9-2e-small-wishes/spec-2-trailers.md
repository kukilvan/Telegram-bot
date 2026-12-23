# Spec 9.2e · 2: trailers, reviews, and outside pages that close

Status: accepted

Part 2 of `description.md` (accepted). It takes ideas 008 and 010 (`docs/ideas/`). The scenarios, the reasons and the decisions with the owner stay there; this file gives the exact behaviour, the code places and the tests. Where they differ, this file is right; the differences are listed in section 9.

Terms come from `CONTEXT.md`. ADRs it leans on: 0004 (HTMX and CSS), 0020–0022 (scripts of our own), 0024 (the script that closes outside pages), 0013 (Cloudflare Access), 0017 (checks on the test bot). None is contradicted, none is new.

Mockups: `mockups/card.html` (the row under the description), `mockups/bot.html`. Real answers of the sources, asked on 2026-12-22 and cut to what matters: `answers/`.

No migration, no key, no `.env` name, nothing for `docs/nas-changes.md`.

## 1. Where the change lies

| Place | What changes | Ticket |
|---|---|---|
| `static/outside.js` (new), `base.html`, `app.py` | the script of the outside links (2) | 05 |
| `card_body.html`, `search_preview.html`, `inbox_item.html` | the mark `data-outside` on every outside link (2.1) | 05 |
| `app/tracker/videos.py` (new, pure) | the addresses of YouTube, the texts of the search (3) | 06 |
| `app/tracker/trailers.py` (new) | which trailer a title has: the season, the asking, the day it is kept (5) | 06 |
| `app/tracker/sources/tmdb_videos.py` (new, pure), `tmdb_movies.py`, `tmdb_series.py`, `providers/tmdb.py` | the trailers of TMDb (4.1, 4.2) | 06 |
| `cards.py` (`TitleCard.videos`), `listing.py`, `core.py` | the card's two addresses; one facade method (5.3) | 06 |
| `app/web/card.py`, `card_body.html`, `trailer_link.html` (new), `style.css` | the row of the head card (6) | 06 |
| `app/tracker/sources/shikimori_videos.py`, `igdb_videos.py` (new, pure), `shikimori_anime.py`, `igdb_games.py`, `providers/shikimori.py` | the trailers of an anime and a game (4.3, 4.4) | 07 |
| `actions.py`, `delivery_service.py` | the buttons under a message of its own (7.1) | 08 |
| `inbox_answers.py`, `results.py` (`VariantRow.trailer`), `app/bot/inbox_list.py` | «трейлер» in the list of variants (7.2) | 08 |

**Size of `core.py`** (462 of 470 lines). The new part takes 7 lines: an import, a field, its making, a method of three lines and a blank one. That is 469, under the limit, so no group of methods moves out (the rule of review 9.1b as 9.2b wrote it: «if it would pass»). The next facade method after this part has to move a group first; that is a job for the spec of 6.6. The sources need no new parameter of `Tracker`: each source of a kind gets one more method.

## 2. An outside page closes when the owner comes back (idea 010)

### 2.1. The mark

Every link with `target="_blank"` gets `data-outside` beside `rel="noopener"`: the stores, «Страница перевода», «Открыть в TMDb / Shikimori / IGDB» in the card and in the «Просмотр», the picture of a video post, «Пост ↗», later «Трейлер» and «Обзоры». No other link has it. Without the script every link works as today.

### 2.2. The script

A file of its own, `static/outside.js`, not a third job of `copy.js`: the two have nothing in common, and an error in one must not stop the other. It is loaded in `base.html` with `defer` and the fingerprint, as `copy.js`. One function, no `eval`, no request, nothing stored, nothing shown.

1. It works only in the app from the icon: `matchMedia("(display-mode: standalone)").matches` or `navigator.standalone === true`, asked at each press. Otherwise it does nothing.
2. A `click` on `a[data-outside]`, with the main button and no Ctrl, Shift, Alt or Meta, not already prevented:
   - `page = window.open("", "_blank")`. No handle (`null`), or an error: the script steps back, and the link opens by itself as today.
   - `page.opener = null`, then `page.location.replace(link.href)`; `preventDefault`; `page` is kept in a list. An error after the window was opened: it is closed, and the link opens by itself.
3. The owner is back: `visibilitychange` to `visible`, `pageshow`, and, where `navigator.standalone` is true, the first `pointerdown`. The last is there because the in-app tab may lie over the app without hiding it; a finger cannot reach the app under it.
   - Every window of the list gets `close()` (an error is swallowed), and the list is emptied.
4. Nothing is sent about where the press came from: `Referrer-Policy: same-origin` covers the blank window too.

### 2.3. What is not known, and how the ticket finds out

Whether the iPhone gives an app from the icon a handle that `close()` works on could not be learnt from open sources: web.dev says that `window.open` returns `null` there, and a WebKit bug (224274) speaks of such a handle as present. So the owner's iPhone decides, in one visit. For that check, and only for it, the build on the test bot gives the two ways to two links:

| Way | What it does | On |
|---|---|---|
| A | 2.2: a blank window, then its address | «Страница перевода» |
| B | `window.open(link.href, "_blank")`, then `page.opener = null` at once | the stores |

The way that works stays for all links, A if both do; the other is removed before «ОК».

**The fallback**, when neither closes the page: on the iPhone in the app from the icon a press goes to `yandexbrowser-open-url://<the address, encoded>`. If the app is still visible 1.5 s later, Yandex Browser did not take it, and the link opens as today (`window.open`, or `location` when that gives nothing). No documentation of this scheme was found, so it too is checked on the phone. If it does not work either, the links stay as they are today, `outside.js` is not shipped, ADR 0024 gets a note and the case goes to `KNOWN_ISSUES.md`.

**Some sites cut the tie themselves.** A page sent with `Cross-Origin-Opener-Policy: same-origin` (or `same-origin-allow-popups`) leaves the window that opened it without a hold on it, by the standard. Asked on 2026-12-22 with an iPhone's `User-Agent`: ZoG, Steam, PlayStation Store, Telegram and the mobile YouTube send no such header; Shikimori, IGDB and the Meta store do. Their pages may stay open after the return. They have no video that starts by itself, so this is accepted; it goes to `KNOWN_ISSUES.md` if the phone shows it.

**What the phone showed (ticket 05, 2026-12-23).** A blank window with its address put in after (way A) leaves an empty page over the tracker when an app takes the link; `window.open(href)` with the `opener` cut (way B) closes the page of ZoG with its video, and it is the one way kept. A store link and «Пост ↗» are taken by the phone's apps and are left to the link itself (`data-outside="app"`): opened by the script, Steam left an empty page, and without the script it goes straight back to the tracker. «Открыть в PlayStation Store» leaves an empty page without the script too (KI-108).

### 2.4. «Открыть в PlayStation Store»

This link leads to our own address, which answers with a redirect (KI-37). An app from the icon does not share its sign-in with the in-app tab, so the owner may meet the login page there. The ticket checks it on the phone. If it is so, ticket 06 gives the button the address of the store itself, in the way of 6.2: the page of the concept at first, the search in its place once the store has said that it has no such concept. If it is not so, nothing changes.

**What came of it (ticket 06, 2026-12-23).** No login page, but our redirect left an empty page over the tracker (KI-108); with the store's own address it is gone. So the button holds that address, and the shown card asks `card_playstation` for the checked one each time it is drawn (the core asks the store once a day).

## 3. The addresses

`videos.py`, pure:

- `watch_url(video_id)`: `https://www.youtube.com/watch?v=<id>`. An id is exactly 11 characters of `A–Z a–z 0–9 _ -`; anything else is no video. The address of a source is never passed on.
- `search_url(text)`: `https://www.youtube.com/results?search_query=<text>`, encoded with `quote_plus`. The name in it is cut to 100 characters (Telegram refuses a very long address).

| Title | «Трейлер» | «Обзоры» |
|---|---|---|
| movie | `<name> <year> трейлер` (no year known: without it) | — |
| series, anime | `<name> сезон <N> трейлер` (no season known: `<name> трейлер`) | — |
| a film of an anime's franchise | `<name of the film> трейлер` | — |
| game | `<name> трейлер` | `<name> обзор` |

YouTube itself is never asked. A check by `oembed` that a video is alive is **not** made: of 291 videos asked on 2026-12-22 one was gone (403, no picture either: «Унесённые призраками») and one that is there answered 401. One wrong press in some three hundred is not worth a request to YouTube before each trailer; the owner then searches by hand.

## 4. Which video is the trailer

A source answers with one id or none. None is an answer too: the search opens. «Ahead» below means that the source's own date of the title (the season, the entry) is after today or not known.

### 4.1. TMDb: a film

`GET /movie/{id}?append_to_response=videos&include_video_language=<list>`, one request, at once (`at_once`, as the search). The list is long and fixed, because the original language is known only from the answer: `ru,en,ja,ko,zh,cn,fr,de,es,it,pt,sv,da,no,fi,pl,tr,hi,th,nl,cs,uk,he,ar,fa,id,ta,te` (TMDb took it; 180 ms on average, 300 at most).

1. Only `site: YouTube`, `official: true`, an id of the known form.
2. Type `Trailer`; for a film ahead without one, type `Teaser`.
3. The first language that has any: Russian, English, the original one (the owner's choice of 2026-12-22: the English trailer of a foreign film mostly has subtitles, the original one none).
4. In Russian and English the name must say what it is: «trailer» or «трейлер», for a teaser also «teaser» or «тизер». TMDb marks advertising as trailers too («Buy It on Digital December 1», «The Plane»). In other languages the type is enough.
5. Of these the newest that was published not later than the day of the premiere (`release_date`). All are later: the earliest of them.

Rule 5 keeps away what comes after the premiere: a re-release, a black-and-white cut, «now on digital».

### 4.2. TMDb: a series

`GET /tv/{id}?append_to_response=videos,season/{n}/videos`, one request. The same rules, with the day of the season's premiere (`air_date` of the season in the same answer) and the videos of season `n`.

- For season 1 the videos of the series itself count too, those published not later than its premiere: TMDb keeps many first trailers there («Фонари», «Задача трёх тел»).
- Rule 5 matters more here: «Season 2 Midseason Trailer» of «Гангстерленд» tells half of the season; the one before the premiere is taken.
- No season known: the videos of the series alone, by its first day.

### 4.3. Shikimori: an anime

`animes(ids:) { id status videos { id kind name url } }`, all entries in one request (up to 50). AniList is not asked: it gives one video an entry, without a name to judge it by (now and then a dub's), it had nothing where Shikimori had nothing, and its client is slower.

1. Only `kind: pv` with an address of YouTube (`youtu.be/<id>`, `youtube.com/watch?v=<id>`); VK is skipped. The name may be `null`.
2. The official ones have a plain name; a fan's has the team in brackets («PV1 (AniMedia) Озвучка»). So the whole name must be `PV<number>`.
3. An entry that is out or running: the **lowest** number. Later ones are often about the second half («第2クールPV») and tell the story.
4. An entry ahead (`status: anons`): the highest `PV<number>`; without one the highest «Тизер <number>» (no number counts as 0), then «Анонс».
5. A season of several parts: the first part that has one, from the first part on.

A plain «PV» without a number is not taken: the one of «Ван-Пис» is a teaser of episode 1000 on a foreign channel.

### 4.4. IGDB: a game

`fields first_release_date,name,videos.name,videos.video_id; where id = (…); limit <number of games>;`, all games in one request, at once (without `limit` IGDB answers with 10 records at most). IGDB says neither the date, nor the language, nor whether a video is official; its names are of a fixed kind. The name is compared in lower case, without the name of the game in front and without «official». The first line that has any:

| # | Name |
|---|---|
| 1 | launch trailer |
| 2 | release date trailer |
| 3 | story trailer, cinematic trailer |
| 4 | trailer |
| 5 | announcement trailer, reveal trailer |
| 6 | gameplay trailer |
| 7 | teaser trailer, teaser — only for a game ahead |

Several of one line: for a game that is out the lowest `id` of the record (the first one added; later «Trailers» are updates and awards), for one ahead the highest. Anything else («Accolades Trailer», «Dev Diary», «TV Spot») is not a trailer here: the search.

Without the keys of IGDB nothing is asked: the search.

### 4.5. What the rules find

| Source | Asked on 2026-12-22 | Found |
|---|---|---|
| TMDb, films | 49 popular and new ones | 45 |
| TMDb, series (first and last season) | 58 seasons | 39 |
| Shikimori | 23 entries of the test base; 40 most popular | 22; 24 (old anime have no `PV<number>`) |
| IGDB | 27 games of the test base; 65 popular and awaited | 25; 59 |

The channels of the films' and series' videos looked at are those of studios, distributors and services. For old games IGDB sometimes has the right trailer on a stranger's channel; this is accepted.

## 5. The core

### 5.1. What is asked

`Trailers` (`trailers.py`) turns a title into a **subject**: the search address and what to ask the source, `TrailerAsk(kind, external_ids, season)`.

- A film, a game: its own id.
- A series, an anime: the season the owner watches next — the lowest season without their mark; all marked: the last one, an announced one included. For an anime `external_ids` are the Shikimori ids of its parts in their order.
- The name and the year are those of the card. A title in the archive is no different.

### 5.2. The asking

- Each source of a kind gets `trailers(asks) -> dict[TrailerAsk, str | None]` (an id of YouTube or none) and `TRAILERS_PER_REQUEST`: 1 for TMDb, 50 for Shikimori and IGDB. The core makes the packs and asks them side by side. A source without the method, or not configured, counts as «none»: the search, and nothing is asked again.
- An answer, «none» included, is kept in memory for a day by its `TrailerAsk`, as the answers of PlayStation Store are. A failure is not kept. What is out of date is dropped when a new answer is written.
- `links(subjects, seconds)` waits at most `seconds` for all of them together; whoever has not answered by then gets the search. It never raises: a failure is one line in the log, without the address of the request.

### 5.3. For the card

- `TitleCard.videos`: `CardVideos(trailer, known, reviews)`. `trailer` is an address, always there: the found video or «none» of the memory (`known=True`), else the search (`known=False`). `reviews`: the search for a game that is out (`released`), else empty. It costs one read of the seasons' parts for an anime and no request.
- `Tracker.trailer_link(title_id) -> str | None`: the address after asking the source, up to 10 s; `None` for a title that is gone, and when the source failed or was silent (the route then answers 204, 6.2; ticket 06). The one new facade method.

## 6. The card

### 6.1. The row

The last thing of `.head-rest`: `<p class="video-links">` with «Трейлер» (the icon `play`) and, for a game that is out, «Обзоры» (the icon `search`), both `button-link small`, side by side, as wide as their words on the phone too. Without a description it stands under the score, or under the status. Both have `target="_blank" rel="noopener" data-outside="app"`: on the iPhone the YouTube app takes them, and a window opened by the script stayed empty over the tracker (ticket 06). The «Просмотр» has no such row.

### 6.2. How the video gets into the button

1. The card is drawn at once. The button holds the search of YouTube. While `known` is false it stands in `<span hx-get="/titles/<n>/trailer" hx-trigger="load" hx-swap="outerHTML">`.
2. The page is on the screen; HTMX asks `card_trailer`. The answer is the same button with the found address, without `hx-get`. The words and the size are the same, so nothing moves.
3. A press before the answer opens the search.
4. A title that is gone, a failure, no answer in 10 s: status 204, HTMX changes nothing, the search stays. This address never answers with an error page or a notice.
5. A card drawn anew after a press (a season, a score) takes the address from the memory. A mark of a season changes the season to watch next: the new one is asked in the same way.
6. Opened again within a day: the found address is in the page from the start.

The button has the id `trailer-link`, so the keyboard's focus stays on it when it is replaced.

So the button always holds an address of YouTube, never ours: no login page and no Cloudflare Access in the in-app tab.

## 7. The bot

### 7.1. A message of its own

`actions.video_actions(event_type, trailer, reviews)` gives «🎬 Трейлер» and «🔍 Обзоры», link buttons. `event_actions` does not change, so the Лента and the summary cannot get them. `DeliveryService` puts them after «Карточка» («Следить» where there is no card) and before the stores.

| Event | The trailer of |
|---|---|
| `movie_sequel_announced`, `game_expansion_announced`, `game_sequel_announced` | the announced title (`sequel_id`, `sequel_title`, the year of `date`) |
| `anime_movie_announced`, `anime_movie_released` | the film (`shikimori_id`, `film`) |
| `movie_date_announced`, `movie_date_moved`, `movie_released`, `movie_digital` | the film |
| `series_date_announced`, `series_date_moved`, `series_season_started` (a series and an anime) | the season of the event (`season`); an anime's with `part`: of that part alone |
| `game_date_announced`, `game_date_moved`, `game_released`, `game_early_access` | the game; the last two also «Обзоры» |
| any other | no button |

- The events of a pass that go alone are asked together before the first send, 3 s for all, at most 10 titles; the rest get the search. The delivery waits no longer than that, and a failure of a source changes nothing but the address.
- A game folded over several platforms has one «Трейлер».
- An event without a title, or without the fields of the table (a sample of «Тестовое событие», an old event): no button.
- The summary has none, whatever it holds. A message already sent keeps its buttons.

### 7.2. The list of variants

- The second line of each variant ends with ` · <a href="…">трейлер</a>`, a variant in the list or just added included. For a series or an anime: season 1. For an expansion: its own.
- `InboxAnswers` fills `VariantRow.trailer` only for the list it hands to the bot (`InboxOutcome.VARIANTS`), after the variants are stored; the tab «Входящие» asks nothing. 3 s for all variants together, while the chat shows «печатает…».
- The text goes with `parse_mode="HTML"`: every name, date and heading is escaped, the line «Предыдущий…» too. The preview of links is switched off, or Telegram would hang a large picture of the first video under the list.
- The buttons do not change. A press changes only them, so the links stay.

## 8. Edge cases

| Case | What happens |
|---|---|
| A name with «&», «#», «+», quotes, `<`, Cyrillic | encoded in the address, escaped in the text |
| A malformed or foreign answer of a source | read softly: no video |
| The same title in two tabs at once | asked twice, no harm |
| The date of a film passes while the answer is kept | the old answer stays for up to a day |
| An anime season renumbered by Shikimori | the parts' ids are asked, not the number |
| TMDb has no such season yet | none: the search with its number |
| The app stops while the bot waits for trailers | nothing was sent yet; the events stay in the queue |
| The video is closed for the owner's country | YouTube says so; «Обзоры» and the search are not reached from there |

## 9. What differs from the ideas

- 008: the button of the card holds an address of YouTube, and the source is asked after the page is shown (the description decided this); the wait of 3 s remains only in the bot.
- 008: «the newest» became «the newest before the premiere», and the name must say «trailer» (4.1).
- 008: English before the original language, by the owner (4.1).
- 008: an anime is asked of Shikimori alone, and the first PV is taken for a season that is out, not the last (4.3).
- 008: no check that a video is alive (3).
- 010: a file of its own; one more sign of the return, the first touch (2.2); sites that cut the tie themselves (2.3).

## 10. For part 3

- The listeners of `outside.js` are on the document and the window, as those of `copy.js`: they work on a page put back.
- A card is not kept by part 3, so `hx-trigger="load"` runs once a card.
- The pages of the sections have the outside links of «Входящие»; they carry `data-outside` in their markup.

## 11. Tests

| Ticket | Automated |
|---|---|
| 05 | Every `target="_blank"` of the templates has `rel="noopener"` and `data-outside`, and nothing else has the mark. `static/` holds three scripts; every page loads them with `defer`; still no inline script, no `on…=`; the `Content-Security-Policy` is the same. `outside.js`: no `eval`, no request, no storage; it names both signs of the app from the icon |
| 06 | `videos`: the ids (10, 11, 12 characters, a foreign sign), the texts of the table, the encoding, the cut. The choice for TMDb on the saved answers: Russian official; none in Russian (a Japanese film: the English one; without it the original); only unofficial; a name without the word; after the premiere; a teaser ahead and of a film that is out; season 1 with the videos of the series; a midseason trailer; no season. The season to watch next: none marked, a gap, all, an announced one. `Trailers`: the day, a failure not kept, a slow source, a source without the method, the packs. The card: the row for the four kinds, with and without a description; «Обзоры» out, in early access, ahead; `hx-get` only while not known. The route: found, none, gone, failed, slow (204), one request within a day; only addresses of YouTube come out |
| 07 | The choice for Shikimori: fan names, `null`, VK, out and ahead, the parts, «PV» without a number. For IGDB: each line of the table, two of one line for a game out and ahead, the name of the game in front, no videos, no keys |
| 08 | The buttons and their order for every event type; the announced title, not its parent; a part; a folded game; none in the summary and in the Лента; a slow and a failing source do not hold or lose the message; more than 10 titles. The list: the links, `<`, `&` and quotes in the names, the preview off, the tab asks nothing |

By hand by the session: the card in the browser pane on the PC and at 375 px in both themes; the script with `display-mode: standalone` emulated where Chromium allows it, and in an ordinary tab, where nothing may change.

By the owner: «Owner check» of each ticket. On the NAS after «ОК»: the closing by the domain, in the app from the icon.

## 12. Docs

- `CONTEXT.md`: «Трейлер», «Обзоры», «Внешняя ссылка», «Приложение со значка», «Карточка» (their names in code; what is new in behaviour).
- `docs/coding-standards.md`: rule 7 (`trailers`, `videos` and the pure modules of the sources), rule 12 (the second script and its one job, ADR 0024).
- `docs/test-bot.md`: how the phone opens the test bot at home (`WEB_HOST=0.0.0.0` in the test `.env`).
- `PROJECT_CONTEXT.md`, «External services»: the videos of TMDb, IGDB and Shikimori.
- `KNOWN_ISSUES.md`: by what the phone shows (2.3, 2.4).
- Docstrings of the changed modules, then `tools\code_map.py`; `docs/tests-map.md`.

## 13. Tickets

| # | Ticket | Complexity | Blocked by |
|---|---|---|---|
| 05 | An outside page closes when the owner comes back | medium | — |
| 06 | «Трейлер» in the card: films and series; «Обзоры» | complex | 05 |
| 07 | «Трейлер» in the card: anime and games | medium | 06 |
| 08 | «Трейлер» and «Обзоры» in the bot | complex | 07 |

They are done in this order. Until 07, an anime and a game have the button with the search.
