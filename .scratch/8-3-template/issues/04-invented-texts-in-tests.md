# 04: Other people's texts out of the tests

Status: open
Complexity: medium
Blocked by: 03

Spec: `../spec.md`, sections 2.1 («Stays»), 7. ADR 0016. The kinds of posts: the real fixtures in `tests/fixtures/`.

After this ticket every test that will go to the template runs on invented texts, and proves what it proved before.

## What to do

1. The descriptions of TMDb, IGDB and Steam in the saved answers become invented ones of the same language («Выдуманное описание фильма 438631»); names, dates, numbers and the shape stay.
2. ZoG: two or three invented pages of the build of the real ones, with tests of their own (found by name and year, partial and full translation, «Ошибка», `windows-1251`). The real pages and `test_zog_pages.py` stay as they are.
3. Posts: 12 invented Russian posts of the kinds the real ones have, each with the expected first name. The tests of the real posts stay, in files of their own; tests that borrowed a real post take an invented one (`test_web_inbox_variants.py`, `test_tracker_candidates.py` and any other).
4. `template/THIRD-PARTY-NOTICES.md` (7).
5. Docs: the tests map.

## Done when

- [ ] No saved answer holds a real description.
- [ ] Every file of tests that reads a real page or post is known by its name, so that ticket 05 can list it in «Stays»; no other test holds 8 words in a row of one.
- [ ] 12 of 12 invented posts: the expected name first.
- [ ] The full suite is green; the real posts and pages still give what they gave; `app/` is unchanged.

## Tests to add

The invented ZoG pages; the 12 posts.

## Owner check

Nothing in the app changes. The session shows three of the invented posts and one invented description: they read like real ones of their kind and are nobody's text.

## For the session

A script for the 8-words-in-a-row search is of use again in ticket 05 (the rule «A text of somebody else»).
