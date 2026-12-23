# Review 9.2e: the owner's small wishes

Status: in review

## What was reviewed

- Commits `d928cce..ac3e70a` (spec 1 accepted → the measurement after ticket 10): tickets 01–10 (`issues/`) against `spec-1-card.md`, `spec-2-trailers.md`, `spec-3-sections.md`, `description.md` and `docs/coding-standards.md`.
- Two passes with the `code-review` skill (level high, the stage range): the correctness and standards angles over the whole diff of `app/`, then the three specs section by section against the code. The tests were not read whole: they were run.
- KI-107 and KI-109, left open by the tickets, for this review to decide.

## Tests

- At the start: 7466 pass, 3 skipped, the two known Windows failures.
- At the end: 7467 pass, 3 skipped, the same two known Windows failures (one new test).
- pyflakes clean; the code map up to date; `core.py` has 470 of its 470 lines.

## Verified by running, not only by reading

- The web alone on a copy of the test base with the real sources (no bot): the six sections and all 61 cards — no unexpected error, no `None` in the markup, no id twice.
- «Трейлер» of every card asked of its real source: 61 answers, always an address of YouTube (a video for 52, the search for 9), and the card opened again has it at once.
- Every link of «Продолжения», «Дополнения» and «Фильмы франшизы» of these cards opened: the card, the «Просмотр» or the Поиск, and «‹» there leads back to the card it was opened from.
- By presses in the browser pane at 375 px: the Список with a filter → a card → another card → «‹» → «‹ Список» with the same filter; a film of a franchise → the Поиск with its name and «‹ Созданный в Бездне»; the full-screen poster (the large file is asked for only at the press, a press at the bottom closes it); a name copied with its notice, which goes by itself; no sideways scroll, no error in the console.
- «Посмотрел», «Бросил» and «Начал играть» sent by hand for two films, a game and a series that are not out: refused with the words of the spec, the statuses in the base unchanged.
- The posters of anime: `/poster/w108/…` answers a small JPEG kept for a year.
- The test bot from this branch: «Готово», `/health` ok, `polling since 22:27: … 0 failed`, no error or warning in the log.

## Findings

- **F1** — the answers a shown card asks for («Трейлер», «Открыть в PlayStation Store») renewed the session cookie. They come up to 10 s after the card, so they could put back the session from before a press made meanwhile, in another tab above all: the notice lost, «×» after «+» refused. The same fault as F3 of review 9.2c. **Fix now**: they renew no cookie; test `test_the_late_answers_of_a_shown_card_renew_no_cookie`.
- **F2** — the head comment of `copy.js` still called it the one script of our own. **Fix now**.
- **F3** — the boxes «Done when» of tickets 02 and 10 were left empty though both are accepted. **Fix now**: ticked.
- **F4** — KI-107 (a film with garbage in its stored dates takes down the Лента and the Список). **Defer**, fix if met: only the tracker writes these dates, after a soft reading.
- **F5** — KI-109 (a stop within the 3 s of the trailers loses the list of variants). **Defer**, fix if met: the item stays in «Входящие» with the same variants.

No finding needs a fix round: the stage is done.

## Wishes for later stages

- 6.6: `core.py` is at its limit, so the next facade method has to move a group of methods out first (spec 2, section 1).
- The Лента and the delivery ask «Вышло» of every title with an event, though only a film's event has «Посмотрел»; if the Лента ever gets slow, ask it of the films alone.
- Left to the owner's phone: the Лента and the Список over the mobile internet after the small posters.
