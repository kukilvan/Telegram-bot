# 03: Spoiled records, a test for every open entry, the suite on Linux

Status: in review
Complexity: medium
Blocked by: —

Spec: `../spec.md`, sections 6, 13. What the trial run showed: `../checks.md` («The trial template»). The entries: `KNOWN_ISSUES.md`, each by its `## KI-<n>` heading.

After this ticket one spoiled record no longer takes a page or a check down, every open entry says what pins it, and the suite runs on Linux.

## What to do

1. KI-107: a film whose dates cannot be read is skipped by the Лента and the Список with one line in the log; its card says «Не получилось».
2. KI-116: a game whose state cannot be read is skipped by the price check and the storing of the library; its price snapshot is kept.
3. KI-117, 119, 122: the three tests are mended as their entries say.
4. KI-93, 95, 102, 105, 109, 113, 115, 121: a test that pins what happens now; the entry names it, the status stays open. KI-96–99: the same (123 and 124 have tests).
5. KI-90, 91, 114: the entry says there is nothing to test. KI-112: stays open for the PC. KI-118: left to ticket 08.
6. The two tests that fail on Windows without any change are skipped there, with the reason; `PROJECT_CONTEXT.md` ("Environment") and `docs/workflow.md` say so.
7. The full suite once on Linux (`python:3.12-slim` in Docker, packages from `requirements.lock`); mend what fails.

## Done when

- [ ] A spoiled film and a spoiled game next to sound ones: the sound ones work.
- [ ] Every open entry of `KNOWN_ISSUES.md` names its test or says why it has none.
- [ ] The full suite: 0 failed on Windows and on Linux; pyflakes is clean.

## Tests to add

The two spoiled records; one pinning test per entry of step 4.

## Owner check

Nothing new is visible. The test bot: «📋 Сводка сейчас» answers; `http://localhost:8080`: Лента, Список and Архив open.

«Не так» looks like: a page with an error; a title gone from the list.
