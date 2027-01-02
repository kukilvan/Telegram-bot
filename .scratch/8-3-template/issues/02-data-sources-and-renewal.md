# 02: «Источники данных» and the renewal of TMDb's texts

Status: in review
Complexity: complex
Blocked by: 01

Spec: `../spec.md`, sections 4, 5, 13. The terms of TMDb: `../checks.md` («Terms of the sources»). ADR 0027, 0028. Words: `docs/english-texts.md`.

After this ticket Settings name the sources as TMDb asks, and no text of TMDb stays older than 6 months.

## What to do

1. The block «Источники данных» at the end of Settings → «Приложение и вход» (4): the logo, the two lines, both languages, both themes. The logo is one of TMDb's approved SVG files, unchanged, served from `/static/` (open to anyone — a logo may be).
2. Migration 0027: `title_texts.asked_at`, empty for the rows of today; `title_texts.keep` writes it.
3. The second kind of work of `translation.py` (5): films and series whose row in either language was asked more than 150 days ago or never, after the translation, ten a pack, one request a title and a language, the same pace and lock. An empty text keeps the old one; statuses, marks, scores, dates and the next check stay; no event, message or line in Settings.
4. A title TMDb no longer has keeps its texts and is asked again in 150 days; TMDb silent — 30 minutes of waiting.
5. Docs: `CONTEXT.md` («Перевод тайтлов»), `docs/english-texts.md`, docstrings, the code map, the tests map.

## Done when

- [ ] The block is there in both languages and readable in the dark theme.
- [ ] A row never asked or older than 150 days is renewed, a newer one is not; archived titles are renewed too.
- [ ] A renewal changes only texts and posters and queues nothing.
- [ ] On the test bot's base the first pass asks all films and series once and then rests.
- [ ] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

The block in both languages; due, not due, a failure, a title that is gone, an empty text, no event; migration 0027.

## Owner check

The test bot and `http://localhost:8080`.

1. Settings → «Приложение и вход», to the end: «Источники данных», the logo of TMDb, both lines. A press on the logo opens themoviedb.org.
2. Архив and Список: names, descriptions and posters are in place.

«Не так» looks like: no logo or an unreadable one; a name or a poster gone; a message from the bot about the renewal.

## For the session

Downloading the logo file needs the owner's «да»: name, source and size first.
