# 05: English posts in «Входящие»

Status: in review
Complexity: complex
Blocked by: 01

Spec: `../spec.md`, sections 8, 10. The posts: `../posts.md`. What the sources answered: `../checks.md`. ADR 0010, 0019, 0027.

After this ticket an English post sent to the bot gives the right name first. Russian posts give exactly what they gave before.

## What to do

1. Split first: `tracker/candidates.py` (377 of 400 lines); `tracker/offers.py` (391) if the change grows it past the limit. No change of behaviour in the split.
2. Which rules a post gets, by its text alone (8.1); what is shared with the rules of today stays one copy.
3. The English rules in `tracker/candidates_english` (8.2, 8.3); the common words and markers beside `candidate_words`.
4. The search (8.4): TMDb in the language of the post (`language.using`), the variants then taken once more in the language of now when it is another, inside the 10 searches of an analysis; a post of today's rules is searched in Russian whatever the app speaks; a name message by the letters it is written in; the typo in the other language of the first search; «Найти» keeps the first candidate.
5. The 20 posts of `posts.md` as a fixture: the expected name first, a `Not` name never before it.
6. A known issue with a test: a title with `and` or another joining word outside a subtitle is split unless it stands in quotes, bold or a hashtag (`KNOWN_ISSUES.md`).
7. Docs: `CONTEXT.md` («Кандидат»), docstrings, the code map, the tests map.

## Done when

- [x] 20 of 20 posts of `posts.md`: the expected name first.
- [x] The fixtures of the Russian posts give today's candidates and variants, unchanged; no post of `tests/fixtures/` is taken for an English one.
- [x] An analysis makes at most 10 searches.
- [x] The full suite is green but for the known failures; pyflakes is clean.

## Tests to add

The test of 8.1 (the limit of Cyrillic letters and of service words); each rule of 8.2 and weight of 8.3 on a small example; the 20 posts; the language of each search, the second search of a variant, the typo.

## Owner check

The test bot in Telegram, the app in «Русский». The session puts into the check the exact text of two posts of `posts.md`, each in a code block, and the name expected first.

1. Send the first post. In a few seconds the list of variants comes, the expected name first.
2. Choose «English» in Settings and send the second post: the same, with the names of the variants in English.
3. Send a Russian post you have sent before: the variants are the same as then.

«Не так» looks like: a whole sentence as a name; the expected film not first or missing; a Russian post that now gives other variants.

## For the session

The review of 8.2 writes 10 more English posts after the rules are ready (spec 8.5): do not write them here.

## Comments

2027-01-01, the session. Where the rules say more than section 8 of the spec:
- **Full stop.** In an English post it ends a run after any word but an abbreviation («Mr.», «Bros.», «R.R.»), not after four letters: else «Breaking Bad. Bryan…» is one name.
- **The first line** is the first one with a name in it: «BREAKING 🚨» and «the wait is over» are not yet it.
- **Posts of names alone** hold no word outside the names and their joining words, so «The Bear», «The Boys», «The Office» in three lines stay under the rules of today.
- **Words that open a title** («Game of Thrones», «Breaking Bad», «Final Fantasy», «No Man's Sky») are a list of their own: they begin a name, alone they are none.
- **Also cut:** a platform («Silksong Nintendo Switch 2 Edition»), «Trailer», «Teaser», «DLC», the possessive of a shop or a service («Amazon's Fallout»). Single quotes are quotes too.
- **The names of now** are asked after all the candidates, with what the budget has left.

Tests changed, each for its reason: `test_tracker_candidates` (three tests read the source of one module, there are four now), `test_tracker_core_split` and `test_two_languages` (the lists of modules), `test_sources_two_languages` (the argument `english` of `suggest` is gone: the language of a search is that of its block, `language.using`).
