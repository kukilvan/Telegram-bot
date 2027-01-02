# 07: The pictures, the README, the page and the places

Status: open
Complexity: complex
Blocked by: 06

Spec: `../spec.md`, sections 8 (About, the badge), 9 (README), 10, 13. Words: `CONTEXT.md`, `docs/english-texts.md`.

After this ticket the template looks like a product: pictures, a README in two languages, a page ready to be published.

## What to do

1. `tools/demo.py` (stays): the web on an invented list in a temporary folder, about 15 titles of all kinds and statuses, posters drawn by itself, no request outside, no Telegram.
2. Pictures into `template/docs/images/`: the Лента, the card of a series, the Список on a phone, both languages; the message of the bot — the owner's, from the test bot by a step-by-step instruction, with an invented title.
3. The picture for links, 1280 × 640, under 1 MB.
4. `template/README.md` and `README.ru.md` in the order of section 9, Windows steps with `Unblock-File` and `Set-ExecutionPolicy -Scope Process Bypass`; each answer of the FAQ begins with the answer; what is said of other projects is checked on the day by their own pages.
5. `template/site/` (10): English and `ru/`, one HTML file each, no scripts, counters or foreign fonts, light and dark, title, description, `hreflang`, the picture for links, «SoftwareApplication» and «FAQPage», `sitemap.xml`. Its workflow publishes only a public repository, so nothing turns red while it is private.
6. `../places.md`: each place with its rules as read on the day, a ready text in its language, when to post.
7. The lists of the script take the new files; the template is built and, after «ОК», pushed.

## Done when

- [ ] Both README files have the same sections and commands and no dead pointer.
- [ ] No picture holds a poster, a name or a text of somebody else.
- [ ] Both pages open from the folder, on a phone width too, in light and dark.
- [ ] The build is clean, the jobs on GitHub are green.

## Tests to add

The README pair (13); the page: both languages, `hreflang`, the data, no script, every local file there.

## Owner check

1. Send the bot's picture by the instruction of the session.
2. Read `README.ru.md` on GitHub from top to bottom; look at the pictures.
3. Open the Russian page the session shows in the browser pane.

«Не так» looks like: a promise the app does not keep; a step that is not clear; a picture with something real in it.

## For the session

Say it plainly to the owner: nobody can promise a place in the results of a search (10).
