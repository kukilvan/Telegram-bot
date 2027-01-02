# 08: The clean start by the README

Status: open
Complexity: medium
Blocked by: 07

Spec: `../spec.md`, section 11.2. `KNOWN_ISSUES.md`, KI-118.

After this ticket the instructions are proved by following them word for word, in both languages.

## What to do

1. The test bot stopped. The README followed word for word in an empty folder on the PC, from the ZIP of the private repository, with the test bot's token.
2. Then `docs/linux-nas.md` in a Linux container.
3. The same by the Russian texts.
4. Every stumble is mended in the README or a guide (or in the app, if the fault is there), not worked around; the template is built anew and, after «ОК», pushed.
5. KI-118: written in its entry whether it came back.
6. Everything made for the check is removed: its containers, images and folder; the test bot's base is untouched.

## Done when

- [ ] From the ZIP to a running app by the README alone: a message of the bot, a search, the web with its password, a copy of the base, stop.
- [ ] Linux: started, `/health` answers, updated by the guide's own steps.
- [ ] The list of stumbles, each with its mend, is under `## Comments`.
- [ ] The build is clean, the jobs on GitHub are green.

## Tests to add

For a mend in the app or a script only.

## Owner check

Read the list of stumbles and the changed places of `README.ru.md`: they are clear.

## For the session

Downloading the ZIP needs the owner's «да» (name, source, size). Values of `.env` are moved into the clean folder without being printed.
