# Spec 9.2e · 3: the sections open without the wait

Status: accepted

Part 3 of `description.md` (accepted). It takes idea 007 (`docs/ideas/007-fast-tabs.md`), but not its means: the measurement the description asked for found the cause, and the owner decided on 2026-12-23 to **remove what slows the sections and to write no script**. Where this file differs from the idea or the description, this file is right; section 7 lists the differences.

Terms come from `CONTEXT.md`. ADRs it leans on: 0025 (new: the sections stay pages, the posters of Shikimori come small from our own app; it supersedes 0022), 0004, 0013, 0020. No migration, no key, no `.env` name, nothing for `docs/nas-changes.md` (a new package in `requirements.lock` is a rebuild).

## 1. What the owner feels

By feel, on 2026-12-23, the real tracker through the domain:

| Where | Лента, Список | The other four |
|---|---|---|
| iPhone, home Wi-Fi | 600–1000 ms | 200–400 ms |
| iPhone, mobile internet | 1200–1500 ms | 400–600 ms |
| PC | 300–400 ms | 200–300 ms |

So two sections carry a delay of their own, and the rest is the way through the network.

## 2. What was measured (2026-12-23, the PC, the browser pane, signed in through the domain)

**The way and the server.** `/health` through the domain: 15–20 ms, against 100–200 ms on 2026-12-14. The app did not change in this respect, the network did. One probe a second for two minutes: the median is 20 ms, one of 169 ms, so neither the polling pass nor the check of Access holds the answers up.

| Section | Whole answer, median of 12, ms | A press on the menu: first byte, ms |
|---|---|---|
| Лента | 79 | 91–202 |
| Список | 146 | 132–250 |
| Поиск | 22 | 28 |
| Входящие | 41 | 49 |
| Архив | 64 | 79 |
| Настройки | 74 | 80 |

The page is parsed 10–30 ms after its first byte. The Лента takes the server no longer than Настройки, yet the owner feels it as much slower: the server is not the cause.

**The posters.** The time to load the posters of the first rows after a section is opened again:

| Site | ms | Why |
|---|---|---|
| TMDb, IGDB | 6–27 | small, and the browser may keep them for a year |
| Shikimori | 400–770 each, **at every opening** | the original, 700×990 dots for a place of 36×54, and `Cache-Control: private, no-store`: the browser has to load it anew each time |

The 23 anime of the owner: 6.7 MB of originals (19–532 KB each). That is the cause: of the six sections the Лента and the Список are the ones that show posters of anime at once. It also spends the mobile traffic. Whether the iPhone gains as much as the PC promises is seen only on the iPhone (section 8).

**The Список on the server.** Of its 130 ms on the NAS most is the reading of the seasons: all the episodes are read twice, once for «Выход» (`list_releases`) and once for the next release (`feed`), and each row is made a full record of the ORM. On the PC, on a copy of the test base: 28 ms now, 18 ms with one read of plain columns, with the same answer.

**The style and the scripts.** Cloudflare lets the browser keep them for 4 hours; after that the browser asks again before it draws the page. `htmx.min.js` has no fingerprint in its address.

**Looked at and left:** compression (on, by Cloudflare), the time of Настройки (reads the copies on the disk; 74 ms in all), the pictures of «Входящие» (posts of the owner: they stay `no-store`, and the owner has no complaint there), the poster on the full screen (asked for only when opened).

## 3. The posters of Shikimori, small, from our own app (ticket 09)

### 3.1. The address

The web makes the address of a picture by a function of its own, `picture_address(stored, size, site)` in `app/web/posters.py`; the global `poster_url` of the templates is this function. Everything but the case below goes to `poster_url` of the core as now. **The bot keeps the core's `poster_url`**: Telegram loads its posters itself and cannot sign in to the app.

- `LIST_SIZE` → `/poster/w108/<id>/<file>`: 36 px on a phone with 3 dots to a pixel.
- `CARD_SIZE` → `/poster/w342/<id>/<file>`: the width TMDb gives for the same place. The blurred cover and the small picture under the full-screen one use the same address.
- `FULL_SIZE` → the original at Shikimori, as now.

Only a stored address whose host is `shikimori.<zone>` (the test of `_on_site`, KI-21) and whose path is `/uploads/poster/animes/<id>/<file>` is turned: `<id>` 1–12 digits, `<file>` `[A-Za-z0-9_-]{1,100}` and `.jpeg`, `.jpg`, `.png` or `.webp`, no query. Any other address (a subdomain, an old path) stays as today. So it does when the web app was made without a picture source (tests, no valid `SHIKIMORI_BASE_URL`).

Nothing is stored in the base: the address follows from the stored one, so the titles in the Архив, the suggestions of the Поиск and the variants of «Входящие» get the small poster at once.

### 3.2. The answer

`GET /poster/{width}/{entry}/{file}` (route `poster`, module `app/web/small_posters.py`), behind the sign-in.

- `width` is `w108` or `w342`, `entry` and `file` as in 3.1; anything else is a bare 404, and nothing is asked. The host is never taken from the address: it is the site of `SHIKIMORI_BASE_URL`.
- `200`, `image/jpeg`, `Cache-Control: private, max-age=31536000, immutable`. The name of the file at Shikimori changes with the picture, so an address always means one picture.
- Failure: a bare 404 with `no-store`. The icon of the kind stays in the frame, as with any poster that did not load.
- It renews no session cookie (`request.session.modified = False`), for the reason of `inbox_picture`.
- It sends no `Vary: Cookie` either (`request.session.accessed = False`; found by ticket 09): every page renews the cookie, and Safari compares it before it takes a kept answer, so on the iPhone each poster would be loaded again after every page.
- `protect_requests` puts `no-store` only on an answer without a `Cache-Control` of its own. This route is the only one that sets it; a test holds that.

### 3.3. Loading and shrinking

- `app/providers/shikimori_pictures.py`: one `GET` of the original, the `User-Agent` of `SHIKIMORI_USER_AGENT`, 10 s, redirects not followed, at most 5 MB (read as a stream, dropped when it is longer). Any answer but 200, a timeout, no connection → an error of its own.
- At most 4 loads at a time; the others wait. The same picture asked twice at once is loaded once.
- Shrinking: Pillow, in a thread. Only JPEG, PNG and WebP are opened, at most 20 million dots (checked before decoding); fitted into the width with the proportions kept, never enlarged, RGB, JPEG of quality 82. Tried on real posters: 340 KB → 6–7 KB at 108 (5 ms), about 45 KB at 342.
- Kept in memory: the last 400 results, the oldest used goes first (about 6 MB at most in practice). Nothing on the disk: after a restart the browsers still have theirs, and a new device loads each once.
- A failure is remembered for 60 s, so a page with twenty posters does not knock at a dead site at every opening. When the site gives no answer at all (a timeout, no connection), no poster is asked for during those 60 s, those waiting their turn included (added by ticket 09): twenty posters by four would wait 50 s and hold the browser's few connections to the app. One line in the log per failure, without the address of the owner's page: `web poster: Shikimori did not give <id>: <reason>`.
- The stop of the app: the client is closed as those of the other sources are; a load in progress must not hold the stop up.

### 3.4. The package

`pillow>=12,<14` in `requirements.txt` with a comment, `requirements.lock` rebuilt by the command in its header, the image built and started on the PC. Checked today: version 13.0.0 installs on Python 3.12 from a wheel, no system package is needed.

## 4. The Список and the Лента read the seasons once (ticket 10)

- `storage.load_seasons_of` reads the episodes as plain columns (`season_id`, `number`, `air_at`, `timing`), not as records. What it returns does not change. Both sections gain.
- `Listing._list_titles` asks the poller of each kind once for both things it needs. `Poller.read_seasons(session, titles)` (base: nothing; `SeasonalPoller`: `load_seasons_of` of these titles), and `feed` and `list_releases` take what it gave as an optional argument; without it they read by themselves, as the Лента and other callers do now.
- `feed` counts the titles of `shown` only, so the titles in the Архив, which are among those read, give no pieces — as now.
- The rows, their order, the pills and the counts of the filters do not change.

## 5. The style and the scripts are kept for good (ticket 10)

- `/static/<name>?v=<fingerprint>` with the **current** fingerprint of that file answers `Cache-Control: public, max-age=31536000, immutable`. Any other address of the folder (no `v`, an old `v`) answers as today: an old address must not be bound for a year to a new content.
- `htmx.min.js` is loaded by such an address too (`static_address`).

## 6. The covers of IGDB in the rows (ticket 10)

`LIST_SIZE.igdb` becomes `t_cover_small_2x` (180×240, 14–16 KB) instead of `t_cover_big` (264×352, 26–31 KB): still more dots than the place has on a phone. The browser may keep them, so only the first look gains.

## 7. What differs from the idea and the description

- No script of the sections: ADR 0022 is superseded by 0025, no code of it was written. Rule 12 of `docs/coding-standards.md` stays with its two scripts.
- So these wishes of the idea go with it: a section comes back with its filter and its place from the menu (from a card «‹» brings the filters back since part 1), it renews itself, «Нет связи» with the last look, the loading ahead. The owner agreed on 2026-12-23. They come back only if the owner asks again.
- «200–300 ms at most, always» is no promise any more: through the mobile internet the way alone takes a part of it, and the other four sections take 400–600 ms there by the owner's feel. The aim now: the Лента and the Список are no slower than the other four.
- Two tickets instead of three.

## 8. Checks

**The time, by the same measure.** After the update of the NAS the session of ticket 09, and then of 10, repeats section 2 in the browser pane (the owner may have to sign in again) and writes the numbers under «After» here: the answers of the six sections (12 `fetch` each, the median) and the posters of the first rows after a new opening, by site.

**After ticket 09** (2026-12-23, `409c206` on the NAS, the browser pane through the domain):

| Section | Whole answer, median of 12, ms | Before |
|---|---|---|
| Лента | 75 | 79 |
| Список | 138 | 146 |
| Поиск | 22 | 22 |
| Входящие | 39 | 41 |
| Архив | 63 | 64 |
| Настройки | 71 | 74 |

The posters of anime: the first look of all at the 20 rows of the Список took 0.8–3.2 s a poster (the app loads the originals, four at a time), 6–10 KB each. Opened again, the Список (20) and the Лента (9) asked for none: 0 ms, 0 bytes, against 400–770 ms each before. The answers of the server did not change, as expected: that is ticket 10.

**After ticket 10** (2026-12-23, `8260da7` on the NAS, the browser pane through the domain):

| Section | Whole answer, median of 12, ms | After 09 | Before |
|---|---|---|---|
| Лента | 64 | 75 | 79 |
| Список | 91 | 138 | 146 |
| Поиск | 23 | 22 | 22 |
| Входящие | 39 | 39 | 41 |
| Архив | 62 | 63 | 64 |
| Настройки | 74 | 71 | 74 |

The Список opened again, its first rows: TMDb 0–15 ms (15 posters), IGDB 0–7 ms (9, 180×240), anime 7–8 ms (5), the style and the three scripts 5–6 ms — nothing comes through the network. The app and Cloudflare send `immutable` for all four files. The style, `copy.js` and `outside.js` did not change with this ticket, so their addresses did not either: until Cloudflare's copy of before the update expires, it answers them with its old `max-age=14400`.

**The owner, on the iPhone, on the NAS after «ОК» of ticket 09:** open the tracker from the icon, go through all six sections once (the first look still loads), then again: the Лента and the Список come as fast as the others, over Wi-Fi and over the mobile internet. If they do not, the session does not guess: the finding goes to the owner with what is still different between the sections.

## 9. Edge cases

| Case | What happens |
|---|---|
| Shikimori does not answer | the icon of the kind; after 60 s the next opening asks again |
| Shikimori moves to another address | the site of the setting is asked (KI-21) |
| A new picture of an anime | the poll stores its new address, so the browser asks for a new one |
| The picture is gone (404) | the icon; as now |
| A file that is no picture, or a huge one | dropped, 404, one line in the log |
| The sign-in has ended | the picture gets the redirect to the login like any address; the page itself leads to the login |
| «Выйти» | small posters stay in the browser's cache, as those of TMDb and IGDB do today; the pages do not |
| The bot | unchanged: the originals, loaded by Telegram |

## 10. Tests

| Ticket | Automated |
|---|---|
| 09 | the address: both sizes, the full size, a subdomain, an old path, a query, a strange file name, TMDb and IGDB unchanged, no picture source; the bot's address unchanged. The route: without sign-in; the headers of a 200 and of a 404; every page still `no-store`; no cookie renewed; a wrong width, number, file asks nothing; the host is always that of the setting. Loading with a fake transport: once for two askers at a time, at most 4 at once, a failure kept 60 s, more than 5 MB, a redirect, a timeout. Shrinking: a wide, a tall and a small picture, PNG with transparency, a file that is no picture, too many dots. The memory: 400, the oldest goes |
| 10 | the Список: the same rows in every order and filter as before (the existing tests), the number of reads of the episodes is one for a kind; a title in the Архив has no pill; the Лента unchanged. `/static/`: the current fingerprint, an old one, none; every page loads the three scripts by a fingerprint; `CONTEXT.md` words. The size of IGDB |

## 11. Docs

- Written by this session: ADR 0025, the note in 0022, idea 007, `description.md`, `docs/project-spec.md`, KI-110.
- Ticket 09: `CONTEXT.md` («Маленький постер»), «External services» of `PROJECT_CONTEXT.md` (Shikimori: the pictures), the code map, the tests map, KI-110 fixed.
- Ticket 10: the docstrings, the code map, the tests map.

## 12. Tickets

| # | Ticket | Complexity | Blocked by |
|---|---|---|---|
| 09 | The posters of anime come small from the tracker itself | complex | — |
| 10 | The Список is read once; the style, the scripts and the covers are lighter | medium | 09 |

After them the review of the whole stage 9.2e.
