# Idea 008: the official trailer and the reviews of games on YouTube

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e)
Added: 2026-12-14

## Why

- To decide whether to watch or play a title, the owner goes to YouTube and types its name by hand: for the official trailer of a movie, a series, an anime or a game, and for reviews of a game.
- One press from the card or from the bot's message has to do it.

## Scenario

The card (web):
1. The owner opens the card of «Дюна: Часть третья». Under the description stands the button «▶ Трейлер».
2. They press it: the official trailer opens on YouTube — on the PC in a new tab, on the phone on YouTube.
3. In the card of an old series the source knows no official trailer. The same press opens the search of YouTube with «<name> трейлер» already typed, and the owner picks a video there.
4. In the card of «Hades II», which is out, «Обзоры» stands beside «Трейлер»: it opens the search of YouTube with «Hades II обзор».

The bot:
1. On a day off the message comes: an expansion of a game is announced. Under it, besides «👀 Следить» and «📄 Карточка», is «🎬 Трейлер»: the owner looks and decides whether to follow it.
2. The message that a game is out has «🎬 Трейлер» and «🔍 Обзоры».
3. The owner forwards a post; in «Нашёл в посте:» each variant has the word «трейлер» in its line, a link. They look and add the right one by its button, as now.

## Behaviour

Which video opens:
- The official trailer in Russian; without one, the official trailer in the original language of the title or in English. A trailer the source marks as not official (a dub, a foreign channel) is never opened directly.
- No such trailer, or the source did not answer in time: the search of YouTube.
- Several that fit: the newest one of the first language that has any; the source may give no date (IGDB, Shikimori) — the order is in «Open questions».
- A series or an anime: the trailer of the season the owner watches next — the first season without their mark. Every season marked: the last one, an announced one included. That season has no official trailer: the search with its number, «<name> сезон 3 трейлер», never the trailer of a later season (it may tell the story).
- A title in the Архив has the buttons too.

The search: `https://www.youtube.com/results?search_query=<text>`, the text encoded. The name is the one the card shows.

| Title | «Трейлер» | «Обзоры» |
|---|---|---|
| movie | «<name> <year> трейлер» | — |
| series, anime | «<name> сезон <N> трейлер» | — |
| game | «<name> трейлер» | «<name> обзор» |

The card (web):
- The buttons stand in the head card under the description (under the status and the score when there is no description), small, side by side: «▶ Трейлер», and for a game «Обзоры» with the icon of a search. The look of the link buttons of the card (`button-link small`).
- «Трейлер» is there for every title of every kind: it always leads somewhere.
- «Обзоры» is there only for a game that came out on any platform, early access included.
- Both open in a new tab, without telling YouTube where the press came from.

Messages of the bot (a message of its own only):
- «🎬 Трейлер» — a link button:
  - announcements: a sequel of a movie, an expansion, a new game of the series, a film of an anime's franchise. The trailer is of the **announced** title, not of the title it came from;
  - dates and releases: a date announced or moved, a movie out in cinemas or in digital, a season started, a film of an anime's franchise out, a game out or in early access. For a season — the trailer of that season.
- «🔍 Обзоры» — after «Трейлер», under «a game is out» and «early access».
- No button: an episode out, a season ended, a series closed, discounts and bundles, Russian in games, failures, copies, logins.
- The order: «Посмотрел» or «Следить», «Карточка», «Трейлер», «Обзоры», the stores.
- A message folded over several platforms has one «Трейлер».

The summary (15:00, the morning after the quiet hours): no trailers and no reviews, neither buttons nor links. Its ten buttons stay as they are.

The list of variants («Нашёл в посте:», «Нашёл:», «Возможно, вы имели в виду:»):
- The second line of each variant ends with « · трейлер», a link; the buttons do not change.
- A variant already in the list has it too. Of a series or an anime it is the trailer of the first season.

## What changes in existing behaviour

- The head card gets one row of buttons; the rest of the card moves down by it.
- A bot's message of the types above gets one or two more buttons; a message that had none but «Карточка» gets them after it.
- The text of the list of variants is plain today; it gets links, so the names in it must be escaped.
- `actions.event_actions` serves a message, the summary and the Лента (`feed_rows` reads the names of its actions): the new buttons must reach only a message of its own.
- No ADR is contradicted. No script of our own is needed (ADR 0020–0022).

## Data and external services

- No new key, no `.env` name, nothing for `docs/nas-changes.md`, nothing paid. YouTube itself is never asked by the app: its own search API needs a Google key, and its page is only linked.
- Checked on 2026-12-14 with the keys of the test bot:

| Source | What it gives | Found |
|---|---|---|
| TMDb | `/movie/{id}/videos`, `/tv/{id}/videos`, `/tv/{id}/season/{n}/videos` (`language=ru`, `include_video_language=ru,en,null,<original>`): `site`, `key`, `type` (`Trailer`, `Teaser`, …), `official`, `iso_639_1`, `published_at`. Also by `append_to_response`: `videos`, `season/2/videos` beside `season/2` in one request | of 48 popular titles 26 have an official trailer: 22 of 24 movies, 4 of 24 series (mostly old shows and talk shows). Russian ones are often `official: false` («Дюна: Часть третья», «Побег из Шоушенка») |
| IGDB | `videos.name`, `videos.video_id` (YouTube ids) in the request for a game | all 9 games asked have some. The names say what it is («Release Date Trailer», «Launch Trailer», «Trailer», «Teaser», «Gameplay Video»); no date, no language, no mark of being official |
| Shikimori | `videos { kind name url }` of an entry; `kind: pv` is a trailer; YouTube and VK links | all 6 anime asked. Many are dubs and subtitles of fans, with the team in brackets («PV1 (AniMedia) Озвучка»); the official ones are plain («PV1», «PV2») |
| AniList | `trailer { id site }`, one for an entry | 5 of 6 (none for «Ван-Пис»); the two looked at lie on the channel of the studio (TOHO animation) |

- A video that is gone: `https://www.youtube.com/oembed?url=…&format=json` answers 200 for a living one and an error for a wrong id, without a key.

## Edge cases

- The source does not answer, refuses or is slow: after a short wait (about 3 seconds) the search opens. The owner never sees an error page instead of YouTube.
- The bot's message never waits long for a trailer and is never lost because of it: no answer — the button leads to the search.
- A game without IGDB keys in `.env`: the search.
- The title is deleted while its card is open: the usual page of a title that is gone.
- A name with «&», «#», quotes, «+» or Cyrillic: encoded, the search shows it as it is.
- A very short or common name («Извне», «Оно»): the year or the season in the text helps; a wrong result is possible, the owner picks by hand.
- An address from a source is not trusted: only a YouTube video id of the known form is taken, and the address is built by the app. Vimeo and VK are skipped.
- The same press twice within a day: the second one asks nothing.
- No seasons known yet, or an anime whose next season is only announced: that season's trailer, else the search.
- A season of an anime made of several parts (Shikimori entries): the first part that has an official trailer, from the first one.
- The video is closed for the owner's country or was removed: YouTube says so; the search is not reached from there (see «Open questions»).

## Out of scope

- The «Просмотр» of the Поиск and «Входящие» on the web: the owner did not choose it.
- The Лента, the Список, the Архив rows.
- The summary.
- Reviews of movies, series and anime.
- A player inside the app; a list of all the videos of a title; a trailer button at each season.
- A message «a new trailer is out», and choosing a video by hand for a title.
- The card in the chat (chat mode, without `APP_URL`).

## Decisions

With the owner:
- The video directly, else the search (over the search always and over both links side by side).
- The official trailer first, Russian or not, over an unofficial Russian one.
- Reviews of games only, by the search, after the release.
- The card and the bot; in the bot — announcements, dates and releases, the list of variants; not each episode.
- In the summary nothing. The owner was told that on working days most events come in the summary of 15:00, so the buttons are seen only under messages sent alone (after 15:00, on days off).
- A link in the variant's line over a second button beside each.
- «Обзоры» also under the message that a game is out.
- Under the description of the head card, over a block «Видео» and over the menu «⋯».
- The season to watch next, over the newest and over a button at each season.
- On YouTube, over a player in the card.
- In stage 9.2e.

By the agent:
- On the web the trailer is looked for at the press, not by the polling: as «Открыть в PlayStation Store» (`card_playstation`, `app/tracker/playstation.py`, KI-37), with the answer kept for a day. So it works at once for every title, the Архив included, with no migration and no extra polling.
- In the bot the address is found just before the message goes and is the address of YouTube itself: a link through the app would stop at the sign-in of the domain.
- One caption «Трейлер» for the video and for the search: the card does not know which it will be before the press.
- A wrong video is worse than a search: whatever is not clearly the official trailer of this title and season gives way to the search.

## Owner check

On the test bot (PC and phone):
1. The card of a new movie: «Трейлер» opens the official video; the card stays open in its tab.
2. The card of an old series: «Трейлер» opens the search of YouTube with the name and «трейлер».
3. A series with the first season marked: the trailer is of season 2.
4. A game that is out: «Трейлер» and «Обзоры»; a game still to come: «Трейлер» alone.
5. An anime: the official trailer, not a fan dub.
6. A post with several names sent to the test bot: «трейлер» in each line opens the trailer of that variant; the buttons add as before.
7. A message of an announcement and one of a release, sent alone: the buttons are there; in the summary they are not.

## Tests

- The choice of the video: Russian official; none in Russian — the original language, then English; only unofficial — none; a teaser; several dates; another site; a malformed id.
- The season: none marked, some, all, an announced one; a season without a trailer gives the search with its number.
- Each source's answer read from a saved real one: TMDb movie, series and season; IGDB; Shikimori with fan dubs; AniList without a trailer.
- The text and the encoding of the search for the four kinds.
- The route of the card: a video, a search, a failed and a slow source, a title that is gone, no second request within a day; only a YouTube address ever comes out.
- The card: «Обзоры» for a game that is out, in early access, still to come, without a date; a title without a description.
- The bot: the buttons and their order for every event type, the announced title and not the parent; none in the summary and no change in the Лента; a slow source does not hold the delivery.
- The list of variants: the links, a name with `<`, `&` and quotes.

## Open questions for the stage

- Which video of IGDB counts as the official trailer and in what order («Launch Trailer», «Release Date Trailer», «Trailer»), and whether the last one in the answer is the newest.
- An anime: AniList first, or the plain «PV» of Shikimori; whether «PV1 (Crunchyroll) Sub» counts as official.
- Whether an official teaser counts when there is no official trailer yet (the agent: yes, for a title still to come).
- Whether the press on the phone opens the app of YouTube through the redirect of our own address; if it does not, the card may need the address of YouTube itself.
- Whether a video is checked to be alive (`oembed`) before it is opened.
- How long the bot waits for the trailers of five variants (TMDb is asked one by one); whether they all lead to the search when the source is slow.
- The mockup of the head card with the buttons: with a long description, without one, on the phone; together with ideas 005 and 006.
