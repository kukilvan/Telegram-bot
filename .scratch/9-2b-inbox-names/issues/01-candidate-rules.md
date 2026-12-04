# 01: The candidate rules — the names a person sees in a post (KI-86, 88, 89)

Status: in review
Complexity: medium (many small pure rules, each fully set out by the spec; two sets of samples must keep their results)
Blocked by: —

Spec: `../spec.md`, section 2 (all of it), the `candidates`, `candidate_links` and `candidate_words` rows of section 1, the «A name message in lower case» row of section 8, the «Кандидат», rule 7, `KNOWN_ISSUES.md`, code map and tests map lines of section 9, the «seven posts» and «each rule of section 2» lines of section 10. The posts: `../posts.md`. Terms — `CONTEXT.md`. ADRs to read: 0010 (rules, no AI). Standards — rules 5, 7, 11.

## What to do

Work in this order; each step leaves the suite green.

1. **`app/tracker/candidate_links.py` (new)** (1, 2.9): move `SourceLink`, `source_links`, the jut.su slugs, `STEAM`, `META`, `IMDB` out of `candidates.py` as they are; importers follow. A module of pure link reading.
2. **The posts fixture** `tests/fixtures/inbox_posts_9_2b.md` (2.10): a copy of `posts.md` (texts and bold pieces verbatim) with, per post, the kind and the two columns of the table of 2.10. The test of this ticket reads the posts and checks the written form; the «Searched» column is for ticket 03.
3. **The rules** (2.1–2.9) in `candidates.py`, the lists in `candidate_words.py` (`COUNT_WORDS`, `JOINING_WORDS`, the three groups of `STOP_NAMES`): the bold split with `BOLD_INSIDE` and a middle name inside a bold piece; the full stop; the number after a colon (KI-86); «From» after a kind word (KI-88); `SUBJECT_PENALTY`; the hyphen (KI-89); no capital and no digit; the stop groups and an engine; hashtags (`HASHTAG`); the Meta store slug (`SLUG`). Merging after the dropping rules (2.8).
4. **Docs.** `CONTEXT.md` «Кандидат»: the bold split and the new drops (the companies lowered are ticket 03, the normal form ticket 02); `docs/coding-standards.md` rule 7: the rows of `candidates`, `candidate_links`, `candidate_words`; `KNOWN_ISSUES.md`: KI-86, 88, 89 → `fixed (test: …)` (entries and index); `tools\code_map.py`; `docs/tests-map.md`.

## Done when

- [ ] The seven posts give the first candidates of 2.10 in their written form («Гарри Поттеру», «Ведьмака 4»), the other candidates of the table in its order; the weights of the table hold, except «Team Cherry» and «Facepunch», which are a quarter only after ticket 03 (here: four times the table's number), and «Larian», which the companies drop.
- [ ] The 18 samples of idea 001 (`tests/fixtures/inbox_samples.md`) keep their first four candidates exactly.
- [ ] Each rule of section 2 has a test on a made-up line; a name message in lower case («ведьмак 3») stays a candidate.
- [ ] A weight or an order that comes out different from the spec is told to the owner with the reason, not fitted silently.
- [ ] `candidates.py` and the other core modules are under their limits; pyflakes clean; code map rebuilt; the full suite green.

## Tests to add

The «seven posts» and «each rule of section 2» lines of section 10.

## Owner check

The session starts the test bot and writes the launch result in one line. The old items of «Входящие» keep their old query, so the posts are sent again. In Telegram, in the **test bot's** chat: forward the posts of `posts.md` (they are in this chat, from 4 December) once more, one at a time, and do not answer «Что это?»: each new post moves the previous one to «Входящие». After the last one send the word `стоп` and press «🗑 Не сохранять» under the question about it. Then in the browser, `http://localhost:8080`, «Входящие»: press «Найти» of each of the posts — the search field holds, by post: «Hollow Knight: Silksong», «Гарри Поттеру», «Rust», «Divinity», «Dispatch», «Ведьмака 4», «Глиноликий». «Гарри Поттеру» and «Ведьмака 4» keep their case until the next ticket, so the search may find nothing for them. «Не так»: a studio, a whole sentence or a tech word («FPS», «Unity») in the search field.
