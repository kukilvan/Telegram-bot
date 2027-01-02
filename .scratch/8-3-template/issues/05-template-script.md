# 05: The script of the template and the private repository

Status: open
Complexity: complex
Blocked by: 01, 02, 03, 04

Spec: `../spec.md`, sections 2, 8, 11.1, 12 (the rows of the script and of the tests on GitHub), 13. ADR 0029. `../checks.md` («GitHub», «Terms of the sources»).

After this ticket one command builds the template and checks it, and `kukilvan/release-tracker` exists, private, with its first commit and green tests.

## What to do

1. `tools/make_template.py <folder>` (2, 2.1): from the last commit of the current branch, the three lists, a file in no list stops it, `workshop:start` / `workshop:end` only in documents, `.gitignore` and `.dockerignore`.
2. The check (2.2): the seven rules; file, line and rule, never the text found; exit 0, 1, 2. `template-private.txt` is git-ignored; the owner fills it by a step-by-step instruction.
3. The guard of the test bot moves into `test-bot-guard.ps1`; `telegram_release_tracker.egg-info/` leaves git.
4. What stops the trial build is mended: tests that read `docs/nas-move.md` or `CONTEXT.md` are parted from the ones that go; paths into `.scratch/` in comments are removed (2.3). `docs/backups.md` and `docs/outside-access.md` get `workshop` marks, enough to pass the check (their rewriting is ticket 06).
5. The eight ADRs in Russian are translated in place, decisions unchanged; personal details leave all ADRs that go (9).
6. `template/`: `docs/development.md` (9, 2.3), `LICENSE`, `SECURITY.md`, `.github/` with the two issue forms and `workflows/tests.yml` of three jobs (8). The lists hold what is there; tickets 06 and 07 add their files.
7. The terms of Shikimori are read and written into `../checks.md`.
8. The clone `E:\LocalAI\Bionic\release-tracker` with its own `user.name` and `user.email` (2.4), set there only.
9. `docs/workflow.md`: how and when the template is renewed. While the repository is private, a later push replaces the one commit «Release Tracker 1.0.0», so the public history begins with one; after the publication — 1.1.0 and on.
10. After the owner's «ОК»: the private repository, About and topics, Issues on, Discussions, Wiki and Projects off, the mark «Template» not set, the first commit pushed; the three jobs watched to green.

## Done when

- [ ] Each rule of 2.2 stops the script on a planted example and does not print the value.
- [ ] A clean build: exit 0; in it the suite is green on Windows and on Linux.
- [ ] Uncommitted changes: said, the last commit is built. A wrong folder: refused, untouched.
- [ ] `tests/test_make_template.py` builds the template at every run of the tests.
- [ ] The repository is private, one commit by `kukilvan` with the hidden address; `tests`, `windows`, `docker` are green.

## Tests to add

`tests/test_make_template.py` (2.2, 13): the lists, each rule, the marks, the folders, the exit codes.

## Owner check

GitHub in the browser, signed in as `kukilvan`.

1. `kukilvan/release-tracker`: the label «Private», one commit, author `kukilvan`.
2. Actions: three green marks.
3. There is no `.scratch`, `.claude` or `CLAUDE.md` in the list of files.

«Не так» looks like: «Public»; a real mail in the commit; a red mark; a file of the workshop.

## For the session

Before creating the repository ask the owner's «ОК» in words, and again before each later push. The test bot's check of the ticket is short: `.\start-bot.ps1` still starts (the guard moved).
