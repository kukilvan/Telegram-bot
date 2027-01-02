# 06: The guides in two languages

Status: open
Complexity: medium
Blocked by: 05

Spec: `../spec.md`, sections 9 (the table of guides), 12 (a stranger without IGDB or Steam keys), 13. Sources: `docs/backups.md`, `docs/outside-access.md`, `docs/nas-move.md`, `.env.example`, the scripts. Words: `docs/english-texts.md`.

After this ticket a stranger has every guide in English and in Russian.

## What to do

1. `docs/keys.md`: BotFather, the own number, TMDb, IGDB, Steam, step by step; each name of `.env`. The pages of the services as they look on the day.
2. `docs/linux-nas.md`: the folder on a local disk, `.env`, `PUID`/`PGID`, start, update, copies on another disk, moving between machines, the problems of `docs/nas-move.md` anyone can meet.
3. `docs/backups.md` and `docs/outside-access.md`: written for a stranger, the owner's paths and the test bot between `workshop` marks; for the NAS project `outside-access.md` says the same as now.
4. The Russian ones in `docs/ru/`, the same names, sections and commands.
5. The lists of the script take the new files; the template is built and, after «ОК», pushed.

## Done when

- [ ] Four guides in two languages; a test finds the same sections in number and order and the same commands in each pair.
- [ ] Every command of a guide exists (script, file, name of `.env`).
- [ ] The build is clean (exit 0), the jobs on GitHub are green.

## Tests to add

The pairs of guides (13); the tests that read `backups.md` and `outside-access.md` follow.

## Owner check

Read `docs/ru/keys.md` as if you had never made a bot: every step says where to go and what to press. Glance at `docs/ru/linux-nas.md`.

«Не так» looks like: a step that cannot be followed; a word not explained; your domain or a folder of your PC.
