# Changes for the NAS

For the NAS project and its update command (ADR 0017). An update of the app on the NAS is a rebuild of a `master` commit; migrations of the database run by themselves at start, after a copy. This file lists, newest first, every change that needs **more than that rebuild**, or that the NAS copy of the compose file must follow:

- a new, renamed or removed `.env` name (with its meaning and whether it is required);
- a change to `docker-compose.yml` (the NAS repeats its load-bearing parts in its own `compose.yaml`);
- a runtime setting of the `Dockerfile` (`ENV`, `EXPOSE`, `HEALTHCHECK`, `CMD`, a `USER` line);
- a one-off step on the NAS.

The session that makes such a change adds the entry in the same commit (`docs/workflow.md`, «End of a session»). The update command can compare this file, `docker-compose.yml` and `.env.example` between the running commit and the new one (on the PC, with git) and stop to show what changed instead of deploying.

Entry format: `## <date> — <stage or ticket>`, then what to do on the NAS; «Nothing to do» when the entry only announces.

## 2027-01-02 — ticket 8.3.01

Nothing to do; announced because `.env.example` is written anew: in English, with the four required names on top, and beside it `.env.example.ru`, the same in Russian. No name is new, renamed or removed, and no value of the NAS changes. What differs in the file: `BOT_TIMEZONE`, `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` are empty there.

- The country of the stores and the work days of an instance that has not chosen them now come from `BOT_TIMEZONE`. Migration 0026 first writes the values in force until now (Israel, Sunday to Thursday) into the base, so nothing changes on the NAS.
- The lines of the log are in English now: a script that looks for a Russian one has to follow (`остановлено` → `stopped`, `запуск не удался` → `the start failed`, `токен бота неверного вида` → `the bot token is malformed`).

## 2026-12-25 — ticket 8.1.01

Nothing to do; announced because `.env.example` has a new name, **not required**: `APP_LANGUAGE`, the language of the app and the bot, `ru` or `en` (ADR 0027). Without it the app is Russian, as before. On the NAS it stays unset: the owner will choose the language in Settings (ticket 8.1.07).

## 2026-12-24 — ticket 6.7.02

A new name in `.env`, **not required**: `STEAM_API_KEY`, the owner's Steam Web API key (ADR 0026, `.env.example`). With it and with «Профиль Steam» in Settings the app reads the owner's Steam library; without it the app works as before, so the update may go first.

On the NAS, once, by a session of the NAS project: the name goes into the `.env.example` of the stack `tracker`, the owner types the value (a secret, hidden input: `python E:\NAS\tools\nas.py env tracker STEAM_API_KEY`), and the containers are made again so the app reads it. Then Settings → «Игры» shows the line «Библиотека Steam: N игр…» within about two minutes.

## 2026-11-25 — answer to the NAS project (7.3)

Nothing to do; announced because the build changed:
- The image installs the packages from `requirements.lock` (exact versions with hashes, `pip install --require-hashes`), not from `requirements.txt`.
- The base image is pinned by an exact tag and its digest (`python:3.12.16-slim@sha256:…`), the Dockerfile frontend too (`docker/dockerfile:1.29@sha256:…`). A newer base image comes only by an entry here.
- The Google Drive archive is made at LZMA2 preset 6 instead of 9 (at most about 100 MiB of memory); old archives open as before.
- `docker-compose.override.example.yml`: the example path is `/volume1/…` (the HDD mirror on the owner's NAS).
