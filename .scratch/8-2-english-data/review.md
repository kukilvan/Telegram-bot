# Review 8.2: English data of the titles, English posts in «Входящие»

Status: accepted

## What was reviewed

- Commits `7f5702d..098a92a` (slicing accepted → ticket 05 accepted): tickets 01–05 (`issues/`) against `spec.md`, ADR 0027 and 0028, `docs/coding-standards.md`.
- The `code-review` skill (level high, the stage range), two looks over the diff of `app/`.
- Ten new English posts (`posts-review.md`), written before the rules were run on them (spec 8.5).

## Tests

- At the start, in four parts at once, 198 s: 8619 passed, 3 skipped, the two failures known on Windows.
- At the end: the whole suite with the fixes, in four parts, 208 s: 8629 passed, 3 skipped, the same two failures. Then eleven more tests were added (the ten posts, the headline of KI-124), their file passes (123).
- pyflakes clean; the code map up to date.

## Verified by running, not only by reading

- **English posts:** 9 of the 10 new posts give the expected name first (the spec asks for 7), the 20 of the stage all. The miss is post 3 (F3, KI-124).
- **The whole translation from nothing,** on a copy of the test base with the live sources, no bot: 226 titles in 44 s. No Russian letter left in a name, a description, a genre, a season or a film. Back to Russian in 0.03 s with everything as it was; English again the same. Statuses, scores, snapshots and the count of events do not change.
- **The pages:** 232 (every section and all 226 cards) in both languages on the copy: all answer, no `None`. In English the Russian left is the posts and the variants of «Входящие», and the names of sequels, expansions and bundles, which change with their next check (spec 5.1, 5.2).
- **The rules on odd texts:** 40,000 random texts without an error; a text of 4,096 characters takes at most 0.11 s.

## Findings

- **F1** — an anime or a game could come back to Russian with a poster its source had replaced meanwhile: a poll in English renewed the address of the English texts only (`title_texts.renew_poster`). In the archive, which is not polled, it would stay broken. **Fix now**: a picture both languages share moves in both. Tests: `test_a_picture_both_languages_share_moves_in_both`, `test_a_poster_of_its_own_language_stays_when_the_other_one_moves`.
- **F2** — a date such as «12/10» was read as a score, and its line of an English post was dropped with the name in it (`candidates_english._SCORE`). **Fix now**: a score is from 0 to 10.
- **F3** — a heading in capitals («FREE GAME ALERT», «GAME NEWS: …») was the first name of a post. **Fix now**: more common words, and a common word in capitals is common anywhere. Post 3 gives «Control» first now; the edition cut off its name is **deferred**: KI-124.
- **F4** — «28 Years Later is out» gave «Years Later». **Fix now** for an ordinary sentence; in a headline **deferred**: KI-124.
- The tests of F2–F4: `test_a_day_a_number_of_a_title_and_a_shouted_word`, `test_a_shouted_heading_is_no_name`, `test_a_number_that_counts_in_a_headline_is_no_name`. The ten posts are a fixture now (`tests/fixtures/inbox_posts_english_review.md`).
- The boxes «Done when» of tickets 03 and 04 were left empty, though their history says the work was checked: ticked.

No finding needs a fix round.

## Not verified

- Nothing: the post with a shouted heading and a date, sent to the test bot, was the owner's check, accepted with «ОК».
